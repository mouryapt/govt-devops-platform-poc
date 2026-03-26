# Government DevOps Self-Service Platform POC

A production-grade demonstration of a self-service DevOps platform designed for government technology programmes, showcasing the ability to consult across multiple concurrent projects with shared, reusable infrastructure.

## What This Demonstrates

This POC maps directly to the **interAct Consulting Senior DevOps Engineer (v5168)** role requirements:

| JD Requirement | POC Component |
|---|---|
| Terraform IaC | `terraform/` — modular VPC/EKS/IAM modules, multi-env state |
| Packer golden AMI pipeline | `packer/` — CIS-hardened Linux image builder with validation |
| Puppet configuration management | `puppet/` — Linux baseline, firewall policy, drift detection |
| Kubernetes self-service platform | `kubernetes/` — namespace provisioner with RBAC/NetworkPolicy/quotas |
| Jenkins CI/CD shared library | `jenkins/` — shared pipeline library with testing and Terraform gates |
| Self-service developer platform | `platform_api/` — Python CLI/API for developer self-service provisioning |
| Network and firewall policy | Terraform security groups, NACLs, Puppet iptables rules |
| Government-grade compliance | Audit trails, change records, InSpec compliance checks |

## Architecture

```
Developer CLI (platform_api/)
       │
       ▼
Jenkins Shared Pipeline Library (jenkins/)
   ├── Packer AMI Build & Validate
   ├── Terraform Plan/Approve/Apply
   ├── Kubernetes Namespace Provision
   └── Puppet Compliance Check
       │
       ▼
AWS Infrastructure (terraform/)
   ├── VPC Module (subnets, security groups, NACLs, firewall policy)
   ├── EKS Module (cluster, node groups, IRSA)
   └── IAM Module (roles, permission boundaries, OIDC)
       │
       ▼
Kubernetes Platform (kubernetes/)
   ├── Namespace Provisioner (RBAC, NetworkPolicy, ResourceQuota)
   └── Self-Service Namespace Templates per project team
       │
       ▼
OS Configuration (puppet/)
   ├── Linux Baseline (hardening, packages, users)
   ├── Firewall Policy (iptables rules enforcement)
   └── Drift Detector (continuous compliance reporting)
```

## Repository Structure

```
govt-devops-platform-poc/
├── README.md
├── requirements.txt
├── terraform/
│   ├── main.tf                    # Root module calling all sub-modules
│   ├── variables.tf               # Input variables
│   ├── outputs.tf                 # Output values
│   └── modules/
│       ├── vpc/                   # VPC, subnets, security groups, NACLs
│       ├── eks/                   # EKS cluster, node groups, IRSA
│       └── iam/                   # IAM roles, permission boundaries
├── packer/
│   ├── linux_golden_ami.pkr.hcl   # Packer HCL2 template
│   ├── scripts/
│   │   ├── install_baseline.sh    # Base package installation
│   │   ├── cis_hardening.sh       # CIS Level 1 hardening
│   │   └── validate_ami.sh        # AMI validation checks
│   └── ami_validator.py           # Python AMI validation tool
├── puppet/
│   └── modules/
│       └── linux_baseline/
│           ├── manifests/
│           │   ├── init.pp        # Main manifest
│           │   ├── firewall.pp    # iptables firewall policy
│           │   ├── hardening.pp   # OS hardening
│           │   └── packages.pp    # Package baseline
│           └── files/
│               └── iptables.rules # Default firewall ruleset
├── kubernetes/
│   ├── namespace_provisioner.py   # Self-service namespace provisioner
│   └── namespaces/
│       ├── template_rbac.yaml     # RBAC template per project team
│       ├── template_networkpolicy.yaml # NetworkPolicy (decoupling)
│       └── template_resourcequota.yaml # Resource quotas
├── jenkins/
│   └── shared_library/
│       ├── vars/
│       │   ├── packerBuild.groovy    # Packer build + validate stage
│       │   ├── terraformDeploy.groovy # Terraform plan/approve/apply
│       │   ├── kubeNamespace.groovy  # Kubernetes namespace setup
│       │   └── puppetCheck.groovy    # Puppet compliance check
│       └── Jenkinsfile              # Example pipeline using shared library
├── platform_api/
│   ├── platform_cli.py            # Developer self-service CLI
│   ├── provisioner.py             # Core provisioning logic
│   ├── audit_logger.py            # Government audit trail logger
│   └── compliance_checker.py      # InSpec-style compliance validator
└── tests/
    └── test_platform.py           # 62 pytest tests
```

## Key Features

### Self-Service Developer Platform
Developers run a single CLI command to provision a full isolated environment:
```bash
python platform_api/platform_cli.py provision \
  --project my-service \
  --env dev \
  --team backend-team
```
This triggers: Terraform VPC/EKS provisioning → Packer AMI validation → Kubernetes namespace creation → Puppet baseline enforcement → audit log entry.

### Government-Grade Audit Trail
All platform operations generate immutable audit log entries with:
- Operator identity, timestamp, action, resource, environment
- Compliance assertions (firewall policy applied, hardening verified)
- Change record references for governance documentation

### Puppet Configuration Management
Enforces GNU/Linux security baselines across all EC2 nodes:
- iptables firewall rules (inbound/outbound whitelist)
- SELinux/AppArmor policy enforcement
- Package baseline (no unauthorised packages)
- Drift detection with remediation reporting

### Jenkins Shared Pipeline Library
Reusable pipeline stages across all 25+ projects:
```groovy
@Library('govt-devops-platform') _
pipeline {
    stages {
        stage('Build AMI') { steps { packerBuild(env: params.ENV) } }
        stage('Deploy Infra') { steps { terraformDeploy(module: 'vpc') } }
        stage('Setup K8s') { steps { kubeNamespace(project: params.PROJECT) } }
        stage('Compliance') { steps { puppetCheck(node: params.NODE) } }
    }
}
```

## Running the Tests

```bash
pip install -r requirements.txt
pytest tests/test_platform.py -v
```

## Technologies Demonstrated

Terraform · Packer · Kubernetes · Docker · AWS · Puppet · Jenkins · Python · GNU/Linux · iptables · CIS hardening · RBAC · NetworkPolicy · IaC · CI/CD · Configuration Management · Self-Service Platform · Government Compliance · Audit Trails
