"""
Compliance checker — InSpec-style assertions for government platform requirements.
Validates Terraform state, Kubernetes resources, and AMI configurations.
"""
from dataclasses import dataclass, field
from typing import Optional
import re


@dataclass
class ComplianceResult:
    """Result of a single compliance check."""
    check_id: str
    description: str
    passed: bool
    severity: str  # "critical" | "high" | "medium" | "low"
    detail: str = ""
    remediation: str = ""


class ComplianceChecker:
    """Runs government compliance checks against platform resources."""

    def __init__(self):
        self.results: list[ComplianceResult] = []

    def _add(self, check_id: str, description: str, passed: bool, severity: str,
             detail: str = "", remediation: str = "") -> ComplianceResult:
        result = ComplianceResult(check_id, description, passed, severity, detail, remediation)
        self.results.append(result)
        return result

    # --- Terraform / Infrastructure Checks ---

    def check_terraform_backend_encryption(self, backend_config: dict) -> ComplianceResult:
        """TF-001: S3 backend must have encryption enabled."""
        encrypted = backend_config.get("encrypt", False)
        return self._add(
            "TF-001", "Terraform S3 backend encryption enabled",
            passed=encrypted is True,
            severity="critical",
            detail=f"encrypt={encrypted}",
            remediation="Add 'encrypt = true' to the S3 backend configuration",
        )

    def check_terraform_state_locking(self, backend_config: dict) -> ComplianceResult:
        """TF-002: DynamoDB state locking must be configured."""
        has_lock = bool(backend_config.get("dynamodb_table"))
        return self._add(
            "TF-002", "Terraform state locking via DynamoDB",
            passed=has_lock,
            severity="high",
            detail=f"dynamodb_table={backend_config.get('dynamodb_table', 'MISSING')}",
            remediation="Configure dynamodb_table in Terraform backend",
        )

    def check_no_public_ec2(self, security_groups: list[dict]) -> ComplianceResult:
        """TF-003: No security group should allow 0.0.0.0/0 on SSH (22)."""
        violations = []
        for sg in security_groups:
            for rule in sg.get("ingress_rules", []):
                if "0.0.0.0/0" in rule.get("cidr_blocks", []) and rule.get("from_port") == 22:
                    violations.append(sg.get("name", "unknown"))
        return self._add(
            "TF-003", "No SSH open to 0.0.0.0/0",
            passed=len(violations) == 0,
            severity="critical",
            detail=f"Violating SGs: {violations}" if violations else "None",
            remediation="Restrict SSH ingress to management CIDR only",
        )

    # --- Kubernetes Checks ---

    def check_namespace_has_network_policy(self, namespace: str, network_policies: list[str]) -> ComplianceResult:
        """K8S-001: Every namespace must have a NetworkPolicy."""
        has_policy = namespace in network_policies
        return self._add(
            "K8S-001", f"Namespace {namespace} has NetworkPolicy",
            passed=has_policy,
            severity="high",
            remediation=f"Apply NetworkPolicy to namespace {namespace} using namespace_provisioner.py",
        )

    def check_namespace_has_resource_quota(self, namespace: str, quotas: list[str]) -> ComplianceResult:
        """K8S-002: Every namespace must have a ResourceQuota."""
        has_quota = namespace in quotas
        return self._add(
            "K8S-002", f"Namespace {namespace} has ResourceQuota",
            passed=has_quota,
            severity="medium",
            remediation=f"Apply ResourceQuota to namespace {namespace}",
        )

    def check_no_privileged_containers(self, pods: list[dict]) -> ComplianceResult:
        """K8S-003: No pods should run with privileged: true."""
        violations = []
        for pod in pods:
            for container in pod.get("containers", []):
                sec_ctx = container.get("securityContext", {})
                if sec_ctx.get("privileged", False):
                    violations.append(f"{pod.get('name')}/{container.get('name')}")
        return self._add(
            "K8S-003", "No privileged containers running",
            passed=len(violations) == 0,
            severity="critical",
            detail=f"Violations: {violations}" if violations else "None",
            remediation="Remove privileged: true from container securityContext",
        )

    def check_images_from_approved_registry(self, pods: list[dict], approved_registries: list[str]) -> ComplianceResult:
        """K8S-004: All container images must come from approved registries."""
        violations = []
        for pod in pods:
            for container in pod.get("containers", []):
                image = container.get("image", "")
                registry = image.split("/")[0] if "/" in image else "docker.io"
                if not any(image.startswith(reg) for reg in approved_registries):
                    violations.append(image)
        return self._add(
            "K8S-004", "All images from approved registries",
            passed=len(violations) == 0,
            severity="high",
            detail=f"Unapproved images: {violations}" if violations else "None",
            remediation=f"Use approved registries: {approved_registries}",
        )

    # --- AMI / OS Checks ---

    def check_ami_cis_hardened(self, ami_tags: dict) -> ComplianceResult:
        """AMI-001: AMI must have CISLevel=Level1 tag."""
        cis_level = ami_tags.get("CISLevel", "")
        valid = "Level1" in cis_level or "Level 1" in cis_level
        return self._add(
            "AMI-001", "AMI CIS Level 1 hardened",
            passed=valid,
            severity="high",
            detail=f"CISLevel={cis_level or 'MISSING'}",
            remediation="Rebuild AMI using Packer template with CIS hardening script",
        )

    def check_ami_managed_by_packer(self, ami_tags: dict) -> ComplianceResult:
        """AMI-002: AMI must be built by Packer (not manually created)."""
        managed_by = ami_tags.get("ManagedBy", "")
        return self._add(
            "AMI-002", "AMI built by Packer",
            passed=managed_by == "packer",
            severity="medium",
            detail=f"ManagedBy={managed_by or 'MISSING'}",
            remediation="All AMIs must be built via the Packer golden AMI pipeline",
        )

    def summary(self) -> dict:
        """Return compliance summary."""
        passed = [r for r in self.results if r.passed]
        failed = [r for r in self.results if not r.passed]
        critical_failures = [r for r in failed if r.severity == "critical"]
        return {
            "total_checks": len(self.results),
            "passed": len(passed),
            "failed": len(failed),
            "critical_failures": len(critical_failures),
            "compliant": len(critical_failures) == 0 and len(failed) == 0,
            "failures": [
                {"id": r.check_id, "desc": r.description, "severity": r.severity, "remediation": r.remediation}
                for r in failed
            ],
        }
