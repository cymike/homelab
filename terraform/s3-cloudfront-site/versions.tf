# Terraform + AWS provider versions — pinned, never "latest".
# Same constraints as ../vpc-demo. The provider lock file
# (.terraform.lock.hcl) is committed so every machine resolves the exact
# same provider build; after the Dec 2026 HashiCorp incident, verify
# downloads and do not auto-upgrade.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      ManagedBy   = "terraform"
      Environment = var.environment
    }
  }
}
