terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  backend "s3" {
    bucket         = "govt-platform-terraform-state"
    key            = "platform/terraform.tfstate"
    region         = "eu-west-2"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
      Programme   = "government-platform"
    }
  }
}

module "vpc" {
  source               = "./modules/vpc"
  project              = var.project
  environment          = var.environment
  vpc_cidr             = var.vpc_cidr
  public_subnet_cidrs  = var.public_subnet_cidrs
  private_subnet_cidrs = var.private_subnet_cidrs
  availability_zones   = var.availability_zones
  allowed_cidr_blocks  = var.allowed_cidr_blocks
}

module "iam" {
  source            = "./modules/iam"
  project           = var.project
  environment       = var.environment
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_issuer_url   = module.eks.oidc_issuer_url
  depends_on        = [module.eks]
}

module "eks" {
  source                 = "./modules/eks"
  project                = var.project
  environment            = var.environment
  cluster_role_arn       = module.iam.eks_cluster_role_arn
  node_role_arn          = module.iam.eks_nodes_role_arn
  private_subnet_ids     = module.vpc.private_subnet_ids
  node_security_group_id = module.vpc.eks_node_security_group_id
  kms_key_arn            = var.kms_key_arn
  custom_ami_id          = var.golden_ami_id
  oidc_thumbprint        = var.oidc_thumbprint
  desired_nodes          = var.desired_nodes
  min_nodes              = var.min_nodes
  max_nodes              = var.max_nodes
  depends_on             = [module.iam]
}
