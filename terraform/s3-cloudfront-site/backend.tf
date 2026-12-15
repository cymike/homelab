# Remote state in S3 with DynamoDB locking — PLACEHOLDER VALUES.
#
# Nothing here points at a real bucket yet, and that is deliberate:
# local work (fmt / validate / test) always runs with
# `terraform init -backend=false`, so Terraform never tries to reach AWS.
#
# Before the first real apply, bootstrap the state bucket + lock table
# once (exact aws-cli commands are in README.md, "Bootstrap remote
# state"), then replace the two REPLACE-ME values below and run a plain
# `terraform init` to migrate state into S3.
#
# Backend blocks cannot use variables — that is why these are literals.

terraform {
  backend "s3" {
    bucket         = "homelab-tfstate-861341509539" # globally unique, created in the bootstrap step
    key            = "s3-cloudfront-site/terraform.tfstate"
    region         = "us-east-2"
    dynamodb_table = "homelab-tf-lock" # created in the bootstrap step
    encrypt        = true
  }
}
