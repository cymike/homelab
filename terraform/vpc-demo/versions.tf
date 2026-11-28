# Terraform + AWS provider versions — pinned, never "latest".
# Code only: nothing here is applied, and no AWS account or credentials
# are needed to read, review, or show this module.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # No backend block on purpose: there is no state file, because nothing
  # is ever applied from this module. Add an S3 backend only when/if
  # Mike decides to run a real, costed apply.
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = var.project_name
      ManagedBy = "terraform"
      # Cost guard: this module is a portfolio demo, not a live service.
      Environment = "demo-code-only"
    }
  }
}
