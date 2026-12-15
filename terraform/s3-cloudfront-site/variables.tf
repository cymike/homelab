# Inputs. bucket_name has no default on purpose: S3 bucket names are
# globally unique across all of AWS, so picking one is an explicit choice.

variable "bucket_name" {
  description = "Name for the private origin bucket. Must be globally unique across AWS, lowercase, 3-63 chars, e.g. mike-homelab-site-2026. No default on purpose."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "bucket_name must be 3-63 chars of lowercase letters, numbers, hyphens or dots, starting and ending with a letter or number."
  }
}

variable "aws_region" {
  description = "AWS region for the S3 bucket. CloudFront itself is global; the bucket lives here. us-east-2 is Ohio."
  type        = string
  default     = "us-east-2"
}

variable "project_name" {
  description = "Name prefix for resources, and the Project default tag."
  type        = string
  default     = "homelab-s3-cloudfront-site"
}

variable "environment" {
  description = "Environment tag value (demo, dev, prod, ...). Cost guard: this module is a portfolio demo, not a live service."
  type        = string
  default     = "demo"
}

variable "price_class" {
  description = "CloudFront price class. PriceClass_100 (North America + Europe) is the cheapest; PriceClass_All adds every edge location worldwide."
  type        = string
  default     = "PriceClass_100"

  validation {
    condition     = contains(["PriceClass_100", "PriceClass_200", "PriceClass_All"], var.price_class)
    error_message = "price_class must be PriceClass_100, PriceClass_200, or PriceClass_All."
  }
}
