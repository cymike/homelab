# Remote state in S3 with S3-native lockfile locking.
#
# Bootstrapped 2026-12-14 (state bucket created versioned + encrypted +
# public-access-blocked); first apply 2026-12-19. Locking migrated from
# the DynamoDB table (homelab-tf-lock, now deprecated by the provider)
# to use_lockfile on 2026-12-20. The DynamoDB table still exists;
# retiring it is a separate decision.
#
# Backend blocks cannot use variables — that is why these are literals.

terraform {
  backend "s3" {
    bucket       = "homelab-tfstate-861341509539"
    key          = "s3-cloudfront-site/terraform.tfstate"
    region       = "us-east-2"
    use_lockfile = true
    encrypt      = true
  }
}
