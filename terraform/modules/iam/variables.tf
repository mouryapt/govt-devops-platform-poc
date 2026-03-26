variable "project" { type = string }
variable "environment" { type = string }
variable "oidc_provider_arn" { type = string }
variable "oidc_issuer_url" { type = string }
variable "permissions_boundary_arn" { type = string; default = null }
variable "tags" { type = map(string); default = {} }
