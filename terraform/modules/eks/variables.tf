variable "project" { type = string }
variable "environment" { type = string }
variable "cluster_role_arn" { type = string }
variable "node_role_arn" { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "node_security_group_id" { type = string }
variable "kms_key_arn" { type = string }
variable "kubernetes_version" { type = string; default = "1.28" }
variable "custom_ami_id" { type = string; description = "Packer-built golden AMI ID" }
variable "oidc_thumbprint" { type = string }
variable "desired_nodes" { type = number; default = 3 }
variable "min_nodes" { type = number; default = 2 }
variable "max_nodes" { type = number; default = 10 }
variable "tags" { type = map(string); default = {} }
