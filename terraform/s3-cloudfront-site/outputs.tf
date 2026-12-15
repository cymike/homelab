# Outputs — the identifiers an interviewer (or a next module) would ask for.

output "cloudfront_domain_name" {
  description = "Public hostname of the site, e.g. d111111abcdef8.cloudfront.net. The site is https://<this>/."
  value       = aws_cloudfront_distribution.site.domain_name
}

output "site_url" {
  description = "Ready-to-open URL of the site."
  value       = "https://${aws_cloudfront_distribution.site.domain_name}/"
}

output "cloudfront_distribution_id" {
  description = "Distribution ID — needed for cache invalidations (aws cloudfront create-invalidation)."
  value       = aws_cloudfront_distribution.site.id
}

output "bucket_name" {
  description = "Name of the private origin bucket."
  value       = aws_s3_bucket.site.id
}

output "bucket_arn" {
  description = "ARN of the private origin bucket."
  value       = aws_s3_bucket.site.arn
}
