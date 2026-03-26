"""
Kubernetes Self-Service Namespace Provisioner
Creates isolated project namespaces with RBAC, NetworkPolicy, and ResourceQuotas.
Enables developer self-service without DevOps team involvement.
"""
import yaml
import json
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class NamespaceConfig:
    """Configuration for a self-service namespace."""
    project: str
    team: str
    environment: str
    cpu_limit: str = "4"
    memory_limit: str = "8Gi"
    cpu_request: str = "2"
    memory_request: str = "4Gi"
    pod_limit: int = 20
    service_limit: int = 10
    configmap_limit: int = 20
    secret_limit: int = 10
    allow_ingress_from: list[str] = field(default_factory=list)
    labels: dict = field(default_factory=dict)

    @property
    def namespace_name(self) -> str:
        return f"{self.project}-{self.environment}"

    def validate(self) -> list[str]:
        """Validate configuration. Returns list of errors."""
        errors = []
        if not re.match(r'^[a-z0-9-]{1,63}$', self.project):
            errors.append(f"Invalid project name '{self.project}' — must be lowercase alphanumeric + hyphens, max 63 chars")
        if self.environment not in ("dev", "staging", "prod"):
            errors.append(f"Invalid environment '{self.environment}' — must be dev, staging, or prod")
        if not re.match(r'^[a-z0-9-]{1,63}$', self.team):
            errors.append(f"Invalid team name '{self.team}'")
        return errors


class NamespaceProvisioner:
    """Provisions Kubernetes namespaces with government-grade isolation."""

    def generate_namespace(self, config: NamespaceConfig) -> dict:
        """Generate Namespace manifest."""
        return {
            "apiVersion": "v1",
            "kind": "Namespace",
            "metadata": {
                "name": config.namespace_name,
                "labels": {
                    "project": config.project,
                    "team": config.team,
                    "environment": config.environment,
                    "managed-by": "platform-provisioner",
                    **config.labels,
                },
                "annotations": {
                    "platform.govt/provisioned-by": "self-service-platform",
                    "platform.govt/team": config.team,
                    "platform.govt/project": config.project,
                },
            },
        }

    def generate_resource_quota(self, config: NamespaceConfig) -> dict:
        """Generate ResourceQuota manifest for namespace."""
        return {
            "apiVersion": "v1",
            "kind": "ResourceQuota",
            "metadata": {
                "name": f"{config.namespace_name}-quota",
                "namespace": config.namespace_name,
            },
            "spec": {
                "hard": {
                    "requests.cpu": config.cpu_request,
                    "requests.memory": config.memory_request,
                    "limits.cpu": config.cpu_limit,
                    "limits.memory": config.memory_limit,
                    "count/pods": str(config.pod_limit),
                    "count/services": str(config.service_limit),
                    "count/configmaps": str(config.configmap_limit),
                    "count/secrets": str(config.secret_limit),
                },
            },
        }

    def generate_rbac(self, config: NamespaceConfig) -> list[dict]:
        """Generate Role and RoleBinding for team access."""
        role = {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "Role",
            "metadata": {
                "name": f"{config.team}-developer",
                "namespace": config.namespace_name,
            },
            "rules": [
                {
                    "apiGroups": [""],
                    "resources": ["pods", "pods/log", "pods/exec", "services", "configmaps", "endpoints"],
                    "verbs": ["get", "list", "watch", "create", "update", "patch", "delete"],
                },
                {
                    "apiGroups": ["apps"],
                    "resources": ["deployments", "replicasets", "statefulsets"],
                    "verbs": ["get", "list", "watch", "create", "update", "patch", "delete"],
                },
                {
                    "apiGroups": [""],
                    "resources": ["secrets"],
                    "verbs": ["get", "list", "watch"],  # Read-only for secrets
                },
            ],
        }
        role_binding = {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "RoleBinding",
            "metadata": {
                "name": f"{config.team}-developer-binding",
                "namespace": config.namespace_name,
            },
            "roleRef": {
                "apiGroup": "rbac.authorization.k8s.io",
                "kind": "Role",
                "name": f"{config.team}-developer",
            },
            "subjects": [
                {
                    "kind": "Group",
                    "name": f"github-org:{config.team}",
                    "apiGroup": "rbac.authorization.k8s.io",
                },
            ],
        }
        return [role, role_binding]

    def generate_network_policy(self, config: NamespaceConfig) -> dict:
        """Generate NetworkPolicy for namespace isolation (decoupling)."""
        ingress_rules = [
            # Allow traffic from within the same namespace
            {"from": [{"podSelector": {}}]},
            # Allow traffic from ingress controller
            {"from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "ingress-nginx"}}}]},
        ]

        # Allow traffic from explicitly permitted namespaces
        for allowed_ns in config.allow_ingress_from:
            ingress_rules.append({
                "from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": allowed_ns}}}]
            })

        return {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "NetworkPolicy",
            "metadata": {
                "name": f"{config.namespace_name}-isolation",
                "namespace": config.namespace_name,
            },
            "spec": {
                "podSelector": {},
                "policyTypes": ["Ingress", "Egress"],
                "ingress": ingress_rules,
                "egress": [
                    # Allow DNS
                    {"to": [], "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}]},
                    # Allow HTTPS egress
                    {"to": [], "ports": [{"protocol": "TCP", "port": 443}]},
                    # Allow intra-namespace traffic
                    {"to": [{"podSelector": {}}]},
                ],
            },
        }

    def generate_limit_range(self, config: NamespaceConfig) -> dict:
        """Generate LimitRange to ensure all pods have resource limits."""
        return {
            "apiVersion": "v1",
            "kind": "LimitRange",
            "metadata": {
                "name": f"{config.namespace_name}-limits",
                "namespace": config.namespace_name,
            },
            "spec": {
                "limits": [
                    {
                        "type": "Container",
                        "default": {"cpu": "500m", "memory": "512Mi"},
                        "defaultRequest": {"cpu": "100m", "memory": "128Mi"},
                        "max": {"cpu": "2", "memory": "4Gi"},
                        "min": {"cpu": "10m", "memory": "32Mi"},
                    }
                ]
            },
        }

    def provision(self, config: NamespaceConfig) -> dict:
        """
        Generate all manifests for a self-service namespace.
        Returns dict with all generated Kubernetes objects.
        """
        errors = config.validate()
        if errors:
            raise ValueError(f"Invalid namespace config: {errors}")

        manifests = {
            "namespace": self.generate_namespace(config),
            "resource_quota": self.generate_resource_quota(config),
            "limit_range": self.generate_limit_range(config),
            "network_policy": self.generate_network_policy(config),
            "rbac": self.generate_rbac(config),
        }
        return manifests

    def to_yaml_bundle(self, config: NamespaceConfig) -> str:
        """Return all manifests as a YAML bundle (--- separated)."""
        manifests = self.provision(config)
        docs = []
        docs.append(manifests["namespace"])
        docs.append(manifests["resource_quota"])
        docs.append(manifests["limit_range"])
        docs.append(manifests["network_policy"])
        for rbac_obj in manifests["rbac"]:
            docs.append(rbac_obj)
        return "---\n" + "---\n".join(yaml.dump(doc, default_flow_style=False) for doc in docs)


def provision_namespace(project: str, team: str, environment: str, **kwargs) -> dict:
    """Convenience function for self-service namespace provisioning."""
    config = NamespaceConfig(project=project, team=team, environment=environment, **kwargs)
    provisioner = NamespaceProvisioner()
    return provisioner.provision(config)
