packer {
  required_plugins {
    amazon = {
      source  = "github.com/hashicorp/amazon"
      version = "~> 1.0"
    }
  }
}

variable "aws_region" { default = "eu-west-2" }
variable "base_ami" { default = "ami-0aaa5410833cd5a19" }  # Ubuntu 22.04 LTS eu-west-2
variable "instance_type" { default = "t3.medium" }
variable "environment" { default = "prod" }
variable "project" { default = "govt-platform" }
variable "puppet_version" { default = "8" }

locals {
  timestamp = regex_replace(timestamp(), "[: ]", "-")
  ami_name  = "${var.project}-hardened-ubuntu-${local.timestamp}"
}

source "amazon-ebs" "ubuntu_hardened" {
  region        = var.aws_region
  instance_type = var.instance_type
  source_ami    = var.base_ami
  ssh_username  = "ubuntu"

  ami_name        = local.ami_name
  ami_description = "CIS Level 1 hardened Ubuntu 22.04 for ${var.project} — built by Packer"

  encrypt_boot = true

  tags = {
    Name        = local.ami_name
    Project     = var.project
    Environment = var.environment
    BaseAMI     = var.base_ami
    BuildDate   = timestamp()
    CISLevel    = "Level1"
    ManagedBy   = "packer"
  }

  launch_block_device_mappings {
    device_name           = "/dev/sda1"
    volume_size           = 20
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }
}

build {
  name    = "govt-platform-golden-ami"
  sources = ["source.amazon-ebs.ubuntu_hardened"]

  provisioner "shell" {
    script = "scripts/install_baseline.sh"
    environment_vars = [
      "PUPPET_VERSION=${var.puppet_version}",
      "PROJECT=${var.project}",
    ]
  }

  provisioner "shell" {
    script = "scripts/cis_hardening.sh"
  }

  provisioner "shell" {
    script = "scripts/validate_ami.sh"
  }

  post-processor "manifest" {
    output     = "packer-manifest.json"
    strip_path = true
  }
}
