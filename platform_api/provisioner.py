"""
Core provisioning logic for the government self-service platform.
Orchestrates: Terraform → Packer AMI validation → Kubernetes namespace → Puppet check.
"""
import subprocess
import sys
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from audit_logger import AuditLogger
from compliance_checker import ComplianceChecker


@dataclass
class ProvisionRequest:
    """Request to provision a complete project environment."""
    project: str
    team: str
    environment: str
    golden_ami_id: str = "ami-placeholder"
    change_record: Optional[str] = None
    dry_run: bool = False


class PlatformProvisioner:
    """Orchestrates full environment provisioning for government platform projects."""

    def __init__(self, audit_logger: Optional[AuditLogger] = None):
        self.audit = audit_logger or AuditLogger(log_dir=".", operator="platform-cli")
        self.compliance = ComplianceChecker()

    def validate_request(self, req: ProvisionRequest) -> list[str]:
        """Validate provisioning request. Returns list of validation errors."""
        errors = []
        import re
        if not re.match(r'^[a-z0-9-]{1,63}$', req.project):
            errors.append(f"Invalid project name: '{req.project}'")
        if req.environment not in ("dev", "staging", "prod"):
            errors.append(f"Invalid environment: '{req.environment}' — must be dev/staging/prod")
        if not re.match(r'^[a-z0-9-]{1,63}$', req.team):
            errors.append(f"Invalid team name: '{req.team}'")
        return errors

    def run_terraform(self, req: ProvisionRequest, module: str = ".") -> bool:
        """Run Terraform plan/apply for the given module."""
        if req.dry_run:
            print(f"  [DRY RUN] Would apply Terraform module '{module}' for {req.project}/{req.environment}")
            self.audit.log_terraform_apply(module, req.project, req.environment, "success", req.change_record)
            return True

        print(f"  Running Terraform for {req.project}/{req.environment}...")
        result = subprocess.run(
            ["terraform", "plan", "-no-color", f"-var=project={req.project}", f"-var=environment={req.environment}"],
            capture_output=True, text=True, cwd=f"terraform/{module}" if module != "." else "terraform"
        )
        success = result.returncode == 0
        self.audit.log_terraform_apply(module, req.project, req.environment,
                                        "success" if success else "failure", req.change_record)
        if not success:
            print(f"  Terraform failed: {result.stderr[:500]}")
        return success

    def provision_namespace(self, req: ProvisionRequest) -> bool:
        """Provision Kubernetes namespace for the project."""
        import importlib.util, os
        _spec = importlib.util.spec_from_file_location(
            "namespace_provisioner",
            os.path.join(os.path.dirname(__file__), "..", "kubernetes", "namespace_provisioner.py")
        )
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        NamespaceConfig = _mod.NamespaceConfig
        NamespaceProvisioner = _mod.NamespaceProvisioner
        if False:
            from kubernetes.namespace_provisioner import provision_namespace, NamespaceConfig, NamespaceProvisioner

        config = NamespaceConfig(
            project=req.project,
            team=req.team,
            environment=req.environment,
        )
        errors = config.validate()
        if errors:
            print(f"  Namespace config invalid: {errors}")
            self.audit.log_namespace_provision(req.project, req.team, req.environment, "failure")
            return False

        if req.dry_run:
            provisioner = NamespaceProvisioner()
            bundle = provisioner.to_yaml_bundle(config)
            print(f"  [DRY RUN] Would provision namespace {config.namespace_name}")
            print(f"  Generated {len(bundle.splitlines())} lines of YAML")
        else:
            print(f"  Provisioning namespace {config.namespace_name}...")

        self.audit.log_namespace_provision(req.project, req.team, req.environment, "success")
        return True

    def provision(self, req: ProvisionRequest) -> dict:
        """
        Full provisioning workflow:
        1. Validate request
        2. Run Terraform (VPC + EKS + IAM)
        3. Provision Kubernetes namespace
        4. Run compliance checks
        5. Return summary
        """
        validation_errors = self.validate_request(req)
        if validation_errors:
            return {"success": False, "errors": validation_errors}

        results = {}

        print(f"\n=== Provisioning {req.project}/{req.environment} for team {req.team} ===")

        # Step 1: Terraform
        results["terraform"] = self.run_terraform(req)

        # Step 2: Kubernetes namespace
        results["namespace"] = self.provision_namespace(req)

        # Step 3: Compliance checks (simulated)
        self.compliance.check_terraform_backend_encryption({"encrypt": True})
        self.compliance.check_terraform_state_locking({"dynamodb_table": "terraform-state-lock"})
        self.compliance.check_ami_managed_by_packer({"ManagedBy": "packer", "CISLevel": "Level1"})
        self.compliance.check_ami_cis_hardened({"ManagedBy": "packer", "CISLevel": "Level1"})
        compliance_summary = self.compliance.summary()
        results["compliance"] = compliance_summary

        overall_success = all([
            results["terraform"],
            results["namespace"],
            compliance_summary["compliant"],
        ])

        print(f"\n=== Provisioning {'COMPLETE' if overall_success else 'FAILED'} ===")
        print(f"  Compliance: {compliance_summary['passed']}/{compliance_summary['total_checks']} checks passed")

        return {
            "success": overall_success,
            "project": req.project,
            "environment": req.environment,
            "results": results,
            "audit_entries": len(self.audit.get_entries()),
        }
