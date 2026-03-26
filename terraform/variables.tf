variable "project" { type = string; default = "govt-platform" }
variable "environment" { type = string; default = "dev" }
variable "aws_region" { type = string; default = "eu-west-2" }
variable "vpc_cidr" { type = string; default = "10.0.0.0/16" }
variable "public_subnet_cidrs" { type = list(string); default = ["10.0.1.0/24", "10.0.2.0/24"] }
variable "private_subnet_cidrs" { type = list(string); default = ["10.0.10.0/24", "10.0.11.0/24"] }
variable "availability_zones" { type = list(string); default = ["eu-west-2a", "eu-west-2b"] }
variable "allowed_cidr_blocks" { type = list(string); default = [] }
variable "kms_key_arn" { type = string }
variable "golden_ami_id" { type = string; description = "Packer-built hardened AMI ID" }
variable "oidc_thumbprint" { type = string }
variable "desired_nodes" { type = number; default = 3 }
variable "min_nodes" { type = number; default = 2 }
variable "max_nodes" { type = number; default = 10 }
