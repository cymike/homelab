# Static website: private S3 bucket behind CloudFront.
#
# What this builds:
#   one private S3 bucket (public access fully blocked, versioning on,
#   SSE-S3 encryption) holding the site files, and one CloudFront
#   distribution that is the ONLY reader of that bucket, via Origin
#   Access Control (OAC) with SigV4 signing. Viewers get HTTPS from the
#   default *.cloudfront.net domain; HTTP redirects to HTTPS.
#
# What it deliberately does NOT build (yet):
#   - No custom domain / ACM certificate. Adding one later means an ACM
#     cert in us-east-1 (CloudFront only reads certs from there) plus a
#     DNS record — a small, separate change.
#   - No WAF, no access logging bucket, no Lambda@Edge. Demo scope.
#   - The bucket is NOT an S3 website endpoint. Website hosting would
#     require a public bucket; OAC + the REST endpoint keeps it private.

locals {
  origin_id = "s3-${var.project_name}"

  common_tags = {
    Project = var.project_name
  }

  # Files uploaded from site/. Key = object key, value = content type.
  # Add a file here (and drop it in site/) to publish more pages.
  site_files = {
    "index.html" = "text/html"
    "error.html" = "text/html"
  }
}

# --- Origin bucket (private) ----------------------------------------------

resource "aws_s3_bucket" "site" {
  bucket = var.bucket_name

  # force_destroy stays false: with versioning on, `terraform destroy`
  # refuses to delete a non-empty bucket. That is a safety feature.
  # README.md "Teardown" shows how to empty it deliberately.

  tags = merge(local.common_tags, {
    Name = var.bucket_name
  })
}

# All four switches on: no public ACLs, no public policies, ever. The
# bucket policy below grants exactly one reader — this distribution.
resource "aws_s3_bucket_public_access_block" "site" {
  bucket = aws_s3_bucket.site.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "site" {
  bucket = aws_s3_bucket.site.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "site" {
  bucket = aws_s3_bucket.site.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # SSE-S3; free, no KMS key to manage
    }
  }
}

# --- CloudFront ------------------------------------------------------------

# OAC replaces the older Origin Access Identity. CloudFront signs every
# origin request with SigV4; the bucket policy checks the signature's
# source ARN, so only THIS distribution can read objects.
resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "${var.project_name}-oac"
  description                       = "OAC for the ${var.project_name} origin bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "${var.project_name} static site"
  default_root_object = "index.html"
  price_class         = var.price_class
  http_version        = "http2and3"

  origin {
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_id                = local.origin_id
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = local.origin_id
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    # AWS managed "CachingOptimized" policy: cache aggressively, no
    # cookies/query strings forwarded to the origin.
    cache_policy_id = "658327ea-f89d-4fab-a63d-7e88639e58f6"
  }

  # A private S3 origin answers 403 (not 404) for missing keys, so both
  # codes map to the error page, returned to the viewer as a real 404.
  custom_error_response {
    error_code            = 403
    response_code         = 404
    response_page_path    = "/error.html"
    error_caching_min_ttl = 10
  }

  custom_error_response {
    error_code            = 404
    response_code         = 404
    response_page_path    = "/error.html"
    error_caching_min_ttl = 10
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # Default *.cloudfront.net certificate. A custom domain later needs an
  # ACM certificate in us-east-1 and an `aliases` entry here.
  viewer_certificate {
    cloudfront_default_certificate = true
  }

  tags = merge(local.common_tags, {
    Name = "${var.project_name}-distribution"
  })
}

# The bucket's only reader: this CloudFront distribution, proven by the
# AWS:SourceArn condition on the signed request.
data "aws_iam_policy_document" "site_bucket" {
  statement {
    sid     = "AllowCloudFrontServicePrincipalReadOnly"
    effect  = "Allow"
    actions = ["s3:GetObject"]

    resources = ["${aws_s3_bucket.site.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = data.aws_iam_policy_document.site_bucket.json
}

# --- Site content ----------------------------------------------------------

resource "aws_s3_object" "site_files" {
  for_each = local.site_files

  bucket       = aws_s3_bucket.site.id
  key          = each.key
  source       = "${path.module}/site/${each.key}"
  content_type = each.value

  # etag tracks file content, so editing a page and re-applying uploads
  # only what changed. (CloudFront may still serve the cached copy until
  # it expires or is invalidated — see README.md.)
  etag = filemd5("${path.module}/site/${each.key}")
}
