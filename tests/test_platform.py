"""
Test suite for govt-devops-platform-poc
Tests: NamespaceProvisioner, ComplianceChecker, AuditLogger, AMIValidator,
       PlatformProvisioner, PlatformCLI, Terraform module schemas, Puppet manifests
"""
import sys
import json
import pytest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

# Adjust path so platform_api modules are importable
sys.path.insert(0, str(Path(__file__).parent.parent / "platform_api"))
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "packer"))
sys.path.insert(0, str(Path(__file__).parent.parent / "kubernetes"))


# ─────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────

@pytest.fixture
def audit_logger(tmp_path):
    from audit_logger import AuditLogger
    return AuditLogger(log_dir=str(tmp_path), operator="test-operator")


@pytest.fixture
def compliance_checker():
    from compliance_checker import ComplianceChecker
    return ComplianceChecker()


@pytest.fixture
def namespace_provisioner():
    from namespace_provisioner import NamespaceProvisioner
    return NamespaceProvisioner()


@pytest.fixture
def valid_config():
    from namespace_provisioner import NamespaceConfig
    return NamespaceConfig(project="my-service", team="backend", environment="dev")


@pytest.fixture
def ami_validator(tmp_path):
    from ami_validator import AMIValidator
    return AMIValidator(str(tmp_path / "manifest.json"))


# ─────────────────────────────────────────────────────
# NamespaceConfig Tests (8 tests)
# ─────────────────────────────────────────────────────

class TestNamespaceConfig:
    def test_namespace_name_format(self, valid_config):
        assert valid_config.namespace_name == "my-service-dev"

    def test_prod_namespace_name(self):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(project="api", team="platform", environment="prod")
        assert config.namespace_name == "api-prod"

    def test_valid_config_no_errors(self, valid_config):
        assert valid_config.validate() == []

    def test_invalid_project_name(self):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(project="My_Service!", team="backend", environment="dev")
        errors = config.validate()
        assert any("project" in e.lower() for e in errors)

    def test_invalid_environment(self):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(project="svc", team="team", environment="qa")
        errors = config.validate()
        assert any("environment" in e.lower() for e in errors)

    def test_invalid_team_name(self):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(project="svc", team="Team Name!", environment="dev")
        errors = config.validate()
        assert any("team" in e.lower() for e in errors)

    def test_default_resource_limits(self, valid_config):
        assert valid_config.cpu_limit == "4"
        assert valid_config.memory_limit == "8Gi"
        assert valid_config.pod_limit == 20

    def test_custom_resource_limits(self):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(project="bigapp", team="team", environment="prod",
                                 cpu_limit="8", memory_limit="16Gi", pod_limit=50)
        assert config.cpu_limit == "8"
        assert config.pod_limit == 50


# ─────────────────────────────────────────────────────
# NamespaceProvisioner Tests (12 tests)
# ─────────────────────────────────────────────────────

class TestNamespaceProvisioner:
    def test_generate_namespace_kind(self, namespace_provisioner, valid_config):
        ns = namespace_provisioner.generate_namespace(valid_config)
        assert ns["kind"] == "Namespace"

    def test_generate_namespace_name(self, namespace_provisioner, valid_config):
        ns = namespace_provisioner.generate_namespace(valid_config)
        assert ns["metadata"]["name"] == "my-service-dev"

    def test_namespace_has_managed_by_label(self, namespace_provisioner, valid_config):
        ns = namespace_provisioner.generate_namespace(valid_config)
        assert ns["metadata"]["labels"]["managed-by"] == "platform-provisioner"

    def test_resource_quota_kind(self, namespace_provisioner, valid_config):
        rq = namespace_provisioner.generate_resource_quota(valid_config)
        assert rq["kind"] == "ResourceQuota"

    def test_resource_quota_namespace(self, namespace_provisioner, valid_config):
        rq = namespace_provisioner.generate_resource_quota(valid_config)
        assert rq["metadata"]["namespace"] == "my-service-dev"

    def test_resource_quota_cpu_limit(self, namespace_provisioner, valid_config):
        rq = namespace_provisioner.generate_resource_quota(valid_config)
        assert rq["spec"]["hard"]["limits.cpu"] == "4"

    def test_rbac_returns_two_objects(self, namespace_provisioner, valid_config):
        rbac = namespace_provisioner.generate_rbac(valid_config)
        assert len(rbac) == 2

    def test_rbac_role_kind(self, namespace_provisioner, valid_config):
        role, _ = namespace_provisioner.generate_rbac(valid_config)
        assert role["kind"] == "Role"

    def test_rbac_rolebinding_kind(self, namespace_provisioner, valid_config):
        _, rb = namespace_provisioner.generate_rbac(valid_config)
        assert rb["kind"] == "RoleBinding"

    def test_network_policy_kind(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        assert np["kind"] == "NetworkPolicy"

    def test_network_policy_both_types(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        assert "Ingress" in np["spec"]["policyTypes"]
        assert "Egress" in np["spec"]["policyTypes"]

    def test_provision_returns_all_keys(self, namespace_provisioner, valid_config):
        result = namespace_provisioner.provision(valid_config)
        assert "namespace" in result
        assert "resource_quota" in result
        assert "network_policy" in result
        assert "rbac" in result
        assert "limit_range" in result


# ─────────────────────────────────────────────────────
# NetworkPolicy Tests (5 tests)
# ─────────────────────────────────────────────────────

class TestNetworkPolicy:
    def test_default_namespace_isolation(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        ingress = np["spec"]["ingress"]
        # First rule allows within-namespace traffic
        assert {"podSelector": {}} in ingress[0]["from"]

    def test_ingress_controller_allowed(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        ingress = np["spec"]["ingress"]
        ns_selectors = [
            r["from"][0].get("namespaceSelector", {}).get("matchLabels", {})
            for r in ingress if r.get("from")
        ]
        assert any("ingress-nginx" in str(s) for s in ns_selectors)

    def test_dns_egress_allowed(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        egress = np["spec"]["egress"]
        dns_rules = [r for r in egress if r.get("ports") and
                     any(p.get("port") == 53 for p in r["ports"])]
        assert len(dns_rules) >= 1

    def test_https_egress_allowed(self, namespace_provisioner, valid_config):
        np = namespace_provisioner.generate_network_policy(valid_config)
        egress = np["spec"]["egress"]
        https_rules = [r for r in egress if r.get("ports") and
                       any(p.get("port") == 443 for p in r["ports"])]
        assert len(https_rules) >= 1

    def test_custom_allowed_namespaces(self, namespace_provisioner):
        from namespace_provisioner import NamespaceConfig
        config = NamespaceConfig(
            project="api", team="team", environment="dev",
            allow_ingress_from=["monitoring", "logging"]
        )
        np = namespace_provisioner.generate_network_policy(config)
        ingress = np["spec"]["ingress"]
        all_ns = str(ingress)
        assert "monitoring" in all_ns
        assert "logging" in all_ns


# ─────────────────────────────────────────────────────
# ComplianceChecker Tests (12 tests)
# ─────────────────────────────────────────────────────

class TestComplianceChecker:
    def test_terraform_encryption_pass(self, compliance_checker):
        result = compliance_checker.check_terraform_backend_encryption({"encrypt": True})
        assert result.passed

    def test_terraform_encryption_fail(self, compliance_checker):
        result = compliance_checker.check_terraform_backend_encryption({"encrypt": False})
        assert not result.passed
        assert result.severity == "critical"

    def test_terraform_state_locking_pass(self, compliance_checker):
        result = compliance_checker.check_terraform_state_locking({"dynamodb_table": "lock"})
        assert result.passed

    def test_terraform_state_locking_fail(self, compliance_checker):
        result = compliance_checker.check_terraform_state_locking({})
        assert not result.passed

    def test_no_public_ec2_pass(self, compliance_checker):
        result = compliance_checker.check_no_public_ec2([])
        assert result.passed

    def test_public_ec2_ssh_violation(self, compliance_checker):
        sg = {"name": "open-sg", "ingress_rules": [
            {"from_port": 22, "to_port": 22, "cidr_blocks": ["0.0.0.0/0"]}
        ]}
        result = compliance_checker.check_no_public_ec2([sg])
        assert not result.passed

    def test_no_privileged_containers_pass(self, compliance_checker):
        result = compliance_checker.check_no_privileged_containers([])
        assert result.passed

    def test_privileged_container_violation(self, compliance_checker):
        pods = [{"name": "priv-pod", "containers": [
            {"name": "c1", "securityContext": {"privileged": True}}
        ]}]
        result = compliance_checker.check_no_privileged_containers(pods)
        assert not result.passed

    def test_ami_cis_hardened_pass(self, compliance_checker):
        result = compliance_checker.check_ami_cis_hardened({"CISLevel": "Level1"})
        assert result.passed

    def test_ami_cis_hardened_fail(self, compliance_checker):
        result = compliance_checker.check_ami_cis_hardened({"CISLevel": ""})
        assert not result.passed

    def test_ami_managed_by_packer_pass(self, compliance_checker):
        result = compliance_checker.check_ami_managed_by_packer({"ManagedBy": "packer"})
        assert result.passed

    def test_compliance_summary_structure(self, compliance_checker):
        compliance_checker.check_terraform_backend_encryption({"encrypt": True})
        compliance_checker.check_terraform_state_locking({"dynamodb_table": "lock"})
        summary = compliance_checker.summary()
        assert "total_checks" in summary
        assert "passed" in summary
        assert "failed" in summary
        assert "compliant" in summary
        assert summary["total_checks"] == 2
        assert summary["passed"] == 2


# ─────────────────────────────────────────────────────
# AuditLogger Tests (8 tests)
# ─────────────────────────────────────────────────────

class TestAuditLogger:
    def test_log_creates_entry(self, audit_logger):
        entry = audit_logger.log("deploy", "k8s/pod", "my-pod", "dev", "my-project")
        assert entry.action == "deploy"
        assert entry.resource_name == "my-pod"

    def test_log_entry_has_timestamp(self, audit_logger):
        entry = audit_logger.log("test", "aws/ec2", "instance-1", "prod", "proj")
        assert entry.timestamp is not None
        assert "T" in entry.timestamp  # ISO format

    def test_log_namespace_provision(self, audit_logger):
        entry = audit_logger.log_namespace_provision("api", "backend", "dev")
        assert entry.action == "namespace_provision"
        assert entry.outcome == "success"

    def test_log_terraform_apply(self, audit_logger):
        entry = audit_logger.log_terraform_apply("vpc", "api", "staging", change_record="CR-001")
        assert entry.action == "terraform_apply"
        assert entry.change_record == "CR-001"

    def test_log_packer_build(self, audit_logger):
        entry = audit_logger.log_packer_build("ami-abc123", "platform", "prod")
        assert entry.action == "packer_ami_build"
        assert entry.resource_name == "ami-abc123"

    def test_log_puppet_check_drift(self, audit_logger):
        entry = audit_logger.log_puppet_check("web-01.internal", "platform", drift_detected=True)
        assert entry.details["drift_detected"] is True

    def test_get_entries_returns_all(self, audit_logger):
        for i in range(3):
            audit_logger.log(f"action-{i}", "type", f"res-{i}", "dev", "proj")
        entries = audit_logger.get_entries()
        assert len(entries) == 3

    def test_compliance_report_structure(self, audit_logger):
        audit_logger.log_terraform_apply("vpc", "my-proj", "prod")
        audit_logger.log_namespace_provision("my-proj", "team", "prod")
        report = audit_logger.generate_compliance_report("my-proj", "prod")
        assert report["project"] == "my-proj"
        assert report["total_operations"] == 2
        assert "operations_by_type" in report


# ─────────────────────────────────────────────────────
# AMIValidator Tests (8 tests)
# ─────────────────────────────────────────────────────

class TestAMIValidator:
    def _write_manifest(self, tmp_path, builds: list) -> str:
        manifest = {"builds": builds}
        path = tmp_path / "manifest.json"
        path.write_text(json.dumps(manifest))
        return str(path)

    def test_valid_manifest_passes(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [{
            "name": "govt-platform",
            "custom_data": {
                "Project": "govt", "Environment": "prod",
                "CISLevel": "Level1", "BuildDate": datetime.now(timezone.utc).isoformat(),
                "ManagedBy": "packer", "EncryptBoot": "true",
            }
        }])
        validator = AMIValidator(path)
        assert validator.validate() is True

    def test_missing_cis_level_fails(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [{
            "name": "test", "custom_data": {"CISLevel": "", "ManagedBy": "packer",
                                             "Project": "p", "Environment": "e",
                                             "BuildDate": datetime.now(timezone.utc).isoformat()}
        }])
        validator = AMIValidator(path)
        validator.validate()
        report = validator.report()
        assert not report["valid"]

    def test_wrong_managed_by_fails(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [{
            "name": "test", "custom_data": {"CISLevel": "Level1", "ManagedBy": "manual",
                                             "Project": "p", "Environment": "e",
                                             "BuildDate": datetime.now(timezone.utc).isoformat()}
        }])
        validator = AMIValidator(path)
        validator.validate()
        assert not validator.report()["valid"]

    def test_missing_required_tags_fails(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [{"name": "test", "custom_data": {}}])
        validator = AMIValidator(path)
        validator.validate()
        assert not validator.report()["valid"]

    def test_old_ami_fails(self, tmp_path):
        from ami_validator import AMIValidator
        old_date = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
        path = self._write_manifest(tmp_path, [{
            "name": "test", "custom_data": {
                "CISLevel": "Level1", "ManagedBy": "packer",
                "Project": "p", "Environment": "e", "BuildDate": old_date,
            }
        }])
        validator = AMIValidator(path)
        validator.validate()
        assert not validator.report()["valid"]

    def test_missing_manifest_raises(self, tmp_path):
        from ami_validator import AMIValidator
        validator = AMIValidator(str(tmp_path / "nonexistent.json"))
        with pytest.raises(FileNotFoundError):
            validator.validate()

    def test_empty_builds_fails(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [])
        validator = AMIValidator(path)
        validator.validate()
        assert not validator.report()["valid"]

    def test_report_has_errors_and_warnings(self, tmp_path):
        from ami_validator import AMIValidator
        path = self._write_manifest(tmp_path, [{"name": "test", "custom_data": {}}])
        validator = AMIValidator(path)
        validator.validate()
        report = validator.report()
        assert "errors" in report
        assert "warnings" in report


# ─────────────────────────────────────────────────────
# PlatformProvisioner Tests (8 tests)
# ─────────────────────────────────────────────────────

class TestPlatformProvisioner:
    def test_validate_valid_request(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="my-svc", team="be-team", environment="dev")
        assert p.validate_request(req) == []

    def test_validate_bad_project(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="MY SVC!", team="team", environment="dev")
        errors = p.validate_request(req)
        assert len(errors) > 0

    def test_validate_bad_environment(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="svc", team="team", environment="uat")
        errors = p.validate_request(req)
        assert any("environment" in e.lower() for e in errors)

    def test_dry_run_provision_succeeds(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="test-svc", team="devs", environment="dev", dry_run=True)
        result = p.provision(req)
        assert result["success"] is True

    def test_dry_run_records_audit_entries(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        audit = AuditLogger(log_dir=".")
        p = PlatformProvisioner(audit_logger=audit)
        req = ProvisionRequest(project="test-svc", team="devs", environment="dev", dry_run=True)
        result = p.provision(req)
        assert result["audit_entries"] >= 2  # terraform + namespace

    def test_provision_with_change_record(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        audit = AuditLogger(log_dir=".")
        p = PlatformProvisioner(audit_logger=audit)
        req = ProvisionRequest(project="gov-svc", team="team", environment="staging",
                               change_record="CR-2026-001", dry_run=True)
        result = p.provision(req)
        entries = audit.get_entries()
        tf_entries = [e for e in entries if e.action == "terraform_apply"]
        assert any(e.change_record == "CR-2026-001" for e in tf_entries)

    def test_invalid_request_returns_failure(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="INVALID NAME", team="t", environment="dev")
        result = p.provision(req)
        assert result["success"] is False
        assert "errors" in result

    def test_compliance_checks_run_in_provision(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        p = PlatformProvisioner(audit_logger=AuditLogger(log_dir="."))
        req = ProvisionRequest(project="svc", team="team", environment="dev", dry_run=True)
        result = p.provision(req)
        assert "compliance" in result["results"]
        assert result["results"]["compliance"]["total_checks"] > 0


# ─────────────────────────────────────────────────────
# Platform CLI Tests (9 tests)
# ─────────────────────────────────────────────────────

class TestPlatformCLI:
    def test_provision_dry_run_exits_zero(self):
        from platform_cli import main
        rc = main(["provision", "--project", "test-svc", "--team", "be-team",
                   "--environment", "dev", "--dry-run"])
        assert rc == 0

    def test_provision_invalid_env_exits_nonzero(self):
        from platform_cli import main
        with pytest.raises(SystemExit):
            main(["provision", "--project", "svc", "--team", "team",
                  "--environment", "invalid"])

    def test_namespace_cmd_stdout_yaml(self, capsys):
        from platform_cli import main
        rc = main(["namespace", "--project", "my-svc", "--team", "devs", "--environment", "dev"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "Namespace" in out

    def test_namespace_cmd_output_file(self, tmp_path):
        from platform_cli import main
        out_file = str(tmp_path / "ns.yaml")
        rc = main(["namespace", "--project", "api", "--team", "team",
                   "--environment", "staging", "--output", out_file])
        assert rc == 0
        assert Path(out_file).exists()

    def test_compliance_cmd_exits_zero(self):
        from platform_cli import main
        rc = main(["compliance", "--project", "my-svc", "--environment", "dev"])
        assert rc == 0

    def test_audit_report_cmd(self):
        from platform_cli import main
        rc = main(["audit-report", "--project", "my-svc", "--environment", "dev"])
        assert rc == 0

    def test_no_command_exits_nonzero(self):
        from platform_cli import main
        rc = main([])
        assert rc == 1

    def test_provision_with_change_record(self):
        from platform_cli import main
        rc = main(["provision", "--project", "gov-api", "--team", "team",
                   "--environment", "staging", "--change-record", "CR-001", "--dry-run"])
        assert rc == 0

    def test_build_parser_has_subcommands(self):
        from platform_cli import build_parser
        parser = build_parser()
        assert parser is not None


# ─────────────────────────────────────────────────────
# Terraform Module Schema Tests (5 tests)
# ─────────────────────────────────────────────────────

class TestTerraformModules:
    BASE = Path(__file__).parent.parent / "terraform"

    def test_vpc_main_tf_exists(self):
        assert (self.BASE / "modules" / "vpc" / "main.tf").exists()

    def test_vpc_variables_tf_exists(self):
        assert (self.BASE / "modules" / "vpc" / "variables.tf").exists()

    def test_vpc_outputs_tf_exists(self):
        assert (self.BASE / "modules" / "vpc" / "outputs.tf").exists()

    def test_eks_module_exists(self):
        assert (self.BASE / "modules" / "eks" / "main.tf").exists()

    def test_iam_module_exists(self):
        assert (self.BASE / "modules" / "iam" / "main.tf").exists()


# ─────────────────────────────────────────────────────
# Puppet Manifest Tests (4 tests)
# ─────────────────────────────────────────────────────

class TestPuppetManifests:
    BASE = Path(__file__).parent.parent / "puppet" / "modules" / "linux_baseline" / "manifests"

    def test_init_pp_exists(self):
        assert (self.BASE / "init.pp").exists()

    def test_firewall_pp_exists(self):
        assert (self.BASE / "firewall.pp").exists()

    def test_hardening_pp_exists(self):
        assert (self.BASE / "hardening.pp").exists()

    def test_packages_pp_exists(self):
        assert (self.BASE / "packages.pp").exists()


# ─────────────────────────────────────────────────────
# Packer Template Tests (4 tests)
# ─────────────────────────────────────────────────────

class TestPackerTemplate:
    BASE = Path(__file__).parent.parent / "packer"

    def test_packer_hcl_exists(self):
        assert (self.BASE / "linux_golden_ami.pkr.hcl").exists()

    def test_install_baseline_script_exists(self):
        assert (self.BASE / "scripts" / "install_baseline.sh").exists()

    def test_cis_hardening_script_exists(self):
        assert (self.BASE / "scripts" / "cis_hardening.sh").exists()

    def test_validate_ami_script_exists(self):
        assert (self.BASE / "scripts" / "validate_ami.sh").exists()


# ─────────────────────────────────────────────────────
# Jenkins Shared Library Tests (4 tests)
# ─────────────────────────────────────────────────────

class TestJenkinsSharedLibrary:
    BASE = Path(__file__).parent.parent / "jenkins" / "shared_library"

    def test_packer_build_groovy_exists(self):
        assert (self.BASE / "vars" / "packerBuild.groovy").exists()

    def test_terraform_deploy_groovy_exists(self):
        assert (self.BASE / "vars" / "terraformDeploy.groovy").exists()

    def test_kube_namespace_groovy_exists(self):
        assert (self.BASE / "vars" / "kubeNamespace.groovy").exists()

    def test_puppet_check_groovy_exists(self):
        assert (self.BASE / "vars" / "puppetCheck.groovy").exists()


# ─────────────────────────────────────────────────────
# Kubernetes YAML Template Tests (4 tests)
# ─────────────────────────────────────────────────────

class TestKubernetesTemplates:
    BASE = Path(__file__).parent.parent / "kubernetes" / "namespaces"

    def test_rbac_template_exists(self):
        assert (self.BASE / "template_rbac.yaml").exists()

    def test_networkpolicy_template_exists(self):
        assert (self.BASE / "template_networkpolicy.yaml").exists()

    def test_resourcequota_template_exists(self):
        assert (self.BASE / "template_resourcequota.yaml").exists()

    def test_rbac_template_has_role_kind(self):
        content = (self.BASE / "template_rbac.yaml").read_text()
        assert "kind: Role" in content


# ─────────────────────────────────────────────────────
# Integration Tests (8 tests)
# ─────────────────────────────────────────────────────

class TestIntegration:
    def test_full_namespace_yaml_bundle(self):
        from namespace_provisioner import NamespaceConfig, NamespaceProvisioner
        config = NamespaceConfig(project="api-gateway", team="platform", environment="staging")
        prov = NamespaceProvisioner()
        bundle = prov.to_yaml_bundle(config)
        assert "Namespace" in bundle
        assert "ResourceQuota" in bundle
        assert "NetworkPolicy" in bundle
        assert "Role" in bundle
        assert "---" in bundle

    def test_invalid_config_raises_in_provision(self):
        from namespace_provisioner import NamespaceConfig, NamespaceProvisioner
        config = NamespaceConfig(project="INVALID!", team="team", environment="dev")
        prov = NamespaceProvisioner()
        with pytest.raises(ValueError):
            prov.provision(config)

    def test_full_compliance_report_no_failures(self):
        from compliance_checker import ComplianceChecker
        checker = ComplianceChecker()
        checker.check_terraform_backend_encryption({"encrypt": True})
        checker.check_terraform_state_locking({"dynamodb_table": "lock-table"})
        checker.check_no_public_ec2([])
        checker.check_no_privileged_containers([])
        checker.check_ami_cis_hardened({"CISLevel": "Level1"})
        checker.check_ami_managed_by_packer({"ManagedBy": "packer"})
        summary = checker.summary()
        assert summary["compliant"] is True
        assert summary["passed"] == 6

    def test_full_compliance_report_with_failures(self):
        from compliance_checker import ComplianceChecker
        checker = ComplianceChecker()
        checker.check_terraform_backend_encryption({"encrypt": False})
        checker.check_no_public_ec2([{"name": "open-sg", "ingress_rules": [
            {"from_port": 22, "cidr_blocks": ["0.0.0.0/0"]}
        ]}])
        summary = checker.summary()
        assert summary["compliant"] is False
        assert summary["failed"] == 2

    def test_audit_trail_across_operations(self, tmp_path):
        from audit_logger import AuditLogger
        audit = AuditLogger(log_dir=str(tmp_path), operator="ci-pipeline")
        audit.log_packer_build("ami-123", "platform", "prod")
        audit.log_terraform_apply("vpc", "platform", "prod", change_record="CR-2026-100")
        audit.log_namespace_provision("platform", "platform-team", "prod")
        # log_puppet_check uses environment="production" internally
        audit.log_puppet_check("web-01", "platform", drift_detected=False)
        entries = audit.get_entries()
        assert len(entries) == 4
        # Report for "prod" captures packer, terraform, namespace (3 entries)
        report = audit.generate_compliance_report("platform", "prod")
        assert report["total_operations"] == 3
        # Report for "production" captures the puppet check (1 entry)
        report_prod = audit.generate_compliance_report("platform", "production")
        assert report_prod["total_operations"] == 1

    def test_network_policy_allows_multiple_namespaces(self):
        from namespace_provisioner import NamespaceConfig, NamespaceProvisioner
        config = NamespaceConfig(
            project="frontend", team="ui-team", environment="prod",
            allow_ingress_from=["backend-prod", "auth-prod"]
        )
        prov = NamespaceProvisioner()
        np = prov.generate_network_policy(config)
        bundle = str(np["spec"]["ingress"])
        assert "backend-prod" in bundle
        assert "auth-prod" in bundle

    def test_end_to_end_dry_run_all_checks_pass(self):
        from provisioner import PlatformProvisioner, ProvisionRequest
        from audit_logger import AuditLogger
        audit = AuditLogger(log_dir=".")
        prov = PlatformProvisioner(audit_logger=audit)
        req = ProvisionRequest(
            project="govt-portal", team="digital-team", environment="staging",
            change_record="CR-GOVT-2026-042", dry_run=True
        )
        result = prov.provision(req)
        assert result["success"] is True
        assert result["results"]["compliance"]["compliant"] is True

    def test_multiple_project_namespaces_isolated(self):
        from namespace_provisioner import NamespaceConfig, NamespaceProvisioner
        prov = NamespaceProvisioner()
        projects = [
            ("project-a", "team-a", "dev"),
            ("project-b", "team-b", "dev"),
            ("project-c", "team-c", "staging"),
        ]
        namespace_names = []
        for project, team, env in projects:
            config = NamespaceConfig(project=project, team=team, environment=env)
            result = prov.provision(config)
            namespace_names.append(result["namespace"]["metadata"]["name"])

        # All namespace names must be unique
        assert len(namespace_names) == len(set(namespace_names))
        # Check isolation: each NetworkPolicy should only allow its own pods by default
        for project, team, env in projects:
            config = NamespaceConfig(project=project, team=team, environment=env)
            np = prov.generate_network_policy(config)
            assert np["metadata"]["namespace"] == f"{project}-{env}"
