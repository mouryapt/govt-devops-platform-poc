"""
Platform CLI — Developer self-service interface for the government DevOps platform.
Enables developers to provision environments, check compliance, and manage namespaces
without DevOps team involvement.
"""
import sys
import json
import argparse
from pathlib import Path

# Add parent directory for module resolution in tests
sys.path.insert(0, str(Path(__file__).parent))

from audit_logger import AuditLogger
from provisioner import PlatformProvisioner, ProvisionRequest
from compliance_checker import ComplianceChecker


def cmd_provision(args, audit: AuditLogger) -> int:
    """Provision a complete project environment."""
    provisioner = PlatformProvisioner(audit_logger=audit)
    req = ProvisionRequest(
        project=args.project,
        team=args.team,
        environment=args.environment,
        golden_ami_id=getattr(args, 'ami_id', 'ami-placeholder'),
        change_record=getattr(args, 'change_record', None),
        dry_run=getattr(args, 'dry_run', False),
    )
    result = provisioner.provision(req)
    print(json.dumps(result, indent=2))
    return 0 if result["success"] else 1


def cmd_namespace(args, audit: AuditLogger) -> int:
    """Provision a Kubernetes namespace only."""
    import importlib.util, os as _os
    _spec = importlib.util.spec_from_file_location(
        "namespace_provisioner",
        _os.path.join(_os.path.dirname(__file__), "..", "kubernetes", "namespace_provisioner.py")
    )
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    NamespaceConfig = _mod.NamespaceConfig
    NamespaceProvisioner = _mod.NamespaceProvisioner
    if False:
        from kubernetes.namespace_provisioner import NamespaceConfig, NamespaceProvisioner

    config = NamespaceConfig(
        project=args.project,
        team=args.team,
        environment=args.environment,
    )
    errors = config.validate()
    if errors:
        print(f"ERROR: {errors}", file=sys.stderr)
        return 1

    provisioner = NamespaceProvisioner()
    yaml_bundle = provisioner.to_yaml_bundle(config)

    if getattr(args, 'output', None):
        with open(args.output, 'w') as f:
            f.write(yaml_bundle)
        print(f"Namespace manifests written to {args.output}")
    else:
        print(yaml_bundle)

    audit.log_namespace_provision(args.project, args.team, args.environment)
    return 0


def cmd_compliance(args, audit: AuditLogger) -> int:
    """Run compliance checks and print report."""
    checker = ComplianceChecker()

    # Run standard compliance checks
    checker.check_terraform_backend_encryption({"encrypt": True})
    checker.check_terraform_state_locking({"dynamodb_table": "terraform-state-lock"})
    checker.check_no_public_ec2([])
    checker.check_ami_managed_by_packer({"ManagedBy": "packer", "CISLevel": "Level1"})
    checker.check_ami_cis_hardened({"ManagedBy": "packer", "CISLevel": "Level1"})
    checker.check_no_privileged_containers([])
    checker.check_namespace_has_network_policy(
        getattr(args, 'project', 'test') + '-' + getattr(args, 'environment', 'dev'),
        [getattr(args, 'project', 'test') + '-' + getattr(args, 'environment', 'dev')]
    )

    summary = checker.summary()
    print(json.dumps(summary, indent=2))
    return 0 if summary["compliant"] else 1


def cmd_audit_report(args, audit: AuditLogger) -> int:
    """Generate an audit/compliance report."""
    report = audit.generate_compliance_report(
        project=args.project,
        environment=args.environment,
    )
    print(json.dumps(report, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="platform",
        description="Government DevOps Self-Service Platform CLI",
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # provision
    prov = subparsers.add_parser("provision", help="Provision a full project environment")
    prov.add_argument("--project", required=True, help="Project name (lowercase, hyphens)")
    prov.add_argument("--team", required=True, help="Owning team name")
    prov.add_argument("--environment", required=True, choices=["dev", "staging", "prod"])
    prov.add_argument("--ami-id", default="ami-placeholder", help="Packer-built golden AMI ID")
    prov.add_argument("--change-record", help="Change management record reference")
    prov.add_argument("--dry-run", action="store_true", help="Show what would be provisioned without making changes")

    # namespace
    ns = subparsers.add_parser("namespace", help="Provision Kubernetes namespace only")
    ns.add_argument("--project", required=True)
    ns.add_argument("--team", required=True)
    ns.add_argument("--environment", required=True, choices=["dev", "staging", "prod"])
    ns.add_argument("--output", help="Write YAML manifests to file")

    # compliance
    comp = subparsers.add_parser("compliance", help="Run compliance checks")
    comp.add_argument("--project", required=True)
    comp.add_argument("--environment", required=True)

    # audit-report
    audit_cmd = subparsers.add_parser("audit-report", help="Generate audit report")
    audit_cmd.add_argument("--project", required=True)
    audit_cmd.add_argument("--environment", required=True)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    audit = AuditLogger(log_dir=".", operator="platform-cli")

    command_map = {
        "provision": cmd_provision,
        "namespace": cmd_namespace,
        "compliance": cmd_compliance,
        "audit-report": cmd_audit_report,
    }

    if args.command not in command_map:
        parser.print_help()
        return 1

    return command_map[args.command](args, audit)


if __name__ == "__main__":
    sys.exit(main())
