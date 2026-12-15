# Offline tests — mock provider, no AWS account or credentials needed.
# Run: terraform init -backend=false && terraform test
#
# These assert the security-relevant shape of the plan: the bucket can
# never be public, only CloudFront (signing every request) can read it,
# and viewers always land on HTTPS.

mock_provider "aws" {}

variables {
  bucket_name = "example-homelab-site-test"
}

run "bucket_is_fully_private" {
  command = plan

  assert {
    condition     = aws_s3_bucket_public_access_block.site.block_public_acls == true
    error_message = "block_public_acls must be true"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.site.block_public_policy == true
    error_message = "block_public_policy must be true"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.site.ignore_public_acls == true
    error_message = "ignore_public_acls must be true"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.site.restrict_public_buckets == true
    error_message = "restrict_public_buckets must be true"
  }
}

run "bucket_versioning_and_encryption" {
  command = plan

  assert {
    condition     = aws_s3_bucket_versioning.site.versioning_configuration[0].status == "Enabled"
    error_message = "bucket versioning must be Enabled"
  }

  assert {
    condition     = one(one(aws_s3_bucket_server_side_encryption_configuration.site.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256"
    error_message = "default encryption must be SSE-S3 (AES256)"
  }
}

run "cloudfront_origin_access_control" {
  command = plan

  assert {
    condition     = aws_cloudfront_origin_access_control.site.signing_behavior == "always"
    error_message = "OAC signing_behavior must be \"always\" so every origin request is signed"
  }

  assert {
    condition     = aws_cloudfront_origin_access_control.site.signing_protocol == "sigv4"
    error_message = "OAC signing_protocol must be sigv4"
  }

  assert {
    condition     = aws_cloudfront_origin_access_control.site.origin_access_control_origin_type == "s3"
    error_message = "OAC origin type must be s3"
  }
}

run "distribution_serves_site_over_https" {
  command = plan

  assert {
    condition     = aws_cloudfront_distribution.site.enabled == true
    error_message = "distribution must be enabled"
  }

  assert {
    condition     = aws_cloudfront_distribution.site.default_root_object == "index.html"
    error_message = "default_root_object must be index.html"
  }

  assert {
    condition     = aws_cloudfront_distribution.site.default_cache_behavior[0].viewer_protocol_policy == "redirect-to-https"
    error_message = "viewer_protocol_policy must redirect HTTP to HTTPS"
  }

  assert {
    condition     = aws_cloudfront_distribution.site.price_class == "PriceClass_100"
    error_message = "default price class must be the cheapest, PriceClass_100"
  }

  assert {
    condition = length([
      for r in aws_cloudfront_distribution.site.custom_error_response :
      r if r.error_code == 403 && r.response_page_path == "/error.html"
    ]) == 1
    error_message = "403 from the private origin must map to /error.html"
  }

  assert {
    condition = length([
      for r in aws_cloudfront_distribution.site.custom_error_response :
      r if r.error_code == 404 && r.response_page_path == "/error.html"
    ]) == 1
    error_message = "404 must map to /error.html"
  }
}
