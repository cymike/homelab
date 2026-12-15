# S3 + CloudFront static site (Terraform)

A static website on AWS, managed end to end by Terraform: a **private** S3
bucket as the origin, **CloudFront** as the only public face. First AWS
project for the homelab — chosen over VPC + EC2 because it costs roughly
nothing at demo traffic and there is no server to patch or babysit.

Status: code complete and tested offline (`terraform test` with a mock
provider). **Not applied yet** — that waits on AWS credentials and the
one-time remote-state bootstrap below.

## What it builds

| Resource | Purpose |
|---|---|
| `aws_s3_bucket.site` | Origin bucket in `us-east-2` (variable). Versioning on, SSE-S3 default encryption. |
| `aws_s3_bucket_public_access_block.site` | All four public-access switches on — the bucket can never be public. |
| `aws_cloudfront_origin_access_control.site` | OAC: CloudFront signs every origin request with SigV4 (`signing_behavior = "always"`). |
| `aws_cloudfront_distribution.site` | The public site. `index.html` default root, HTTP → HTTPS redirect, `PriceClass_100`, managed CachingOptimized cache policy, default `*.cloudfront.net` certificate. |
| `aws_s3_bucket_policy.site` | Grants `s3:GetObject` to the CloudFront service principal **only** when `AWS:SourceArn` is this distribution. |
| `aws_s3_object.site_files` | Uploads `site/index.html` and `site/error.html` with content types and content-hash etags. |

Missing pages: a private S3 origin answers **403** (not 404) for keys that
don't exist, so the distribution maps both 403 and 404 to `/error.html`,
returned to the viewer as a real 404.

Deliberately not built yet: custom domain + ACM certificate (cert must live
in `us-east-1` for CloudFront), WAF, access logging, Lambda@Edge. Each is a
small, separate addition when wanted.

## Architecture

```
viewer ──HTTPS──▶ CloudFront distribution (PriceClass_100, CachingOptimized)
                     │  SigV4-signed request (OAC)
                     ▼
                  private S3 bucket (us-east-2)
                  public access blocked · versioning · SSE-S3
                  bucket policy: only this distribution may read

Terraform state ──▶ S3 state bucket (versioned, encrypted)
                    + DynamoDB table for state locking
```

The bucket is **not** an S3 website endpoint — website hosting requires a
public bucket. OAC against the REST endpoint is the current AWS-recommended
pattern and keeps the origin unreachable except through CloudFront.

## Monthly cost at demo traffic

Roughly **$0–1/month**:

- **CloudFront** — Always Free covers 1 TB data transfer out and
  10 million requests/month, every month, indefinitely. A demo site uses a
  rounding error of that. `PriceClass_100` (North America + Europe edges)
  is the cheapest tier beyond the free allowance.
- **S3** — a few KB of HTML: storage is fractions of a cent; requests are
  negligible. Versioning keeps old copies of tiny files.
- **State bucket + DynamoDB lock table** — pennies (on-demand DynamoDB,
  a handful of lock operations per apply).
- No Route 53 hosted zone (default CloudFront domain), no certificate
  fees, no load balancer, no always-on compute. Nothing bills by the hour.

The account's Free Plan credits ($100 at signup, 6 months) cover this many
times over; the Always Free CloudFront allowance keeps it near zero after
the credits expire. Set the billing + budget alarms **before** the first
apply anyway — that is the seatbelt, not an afterthought.

## Local checks (no AWS account needed)

```bash
terraform init -backend=false   # never touches AWS; backend.tf is placeholders
terraform fmt -check -recursive
terraform validate
terraform test                  # mock provider; asserts the security shape
```

The tests assert: all four public-access-block settings true, versioning
enabled, SSE-S3 default encryption, OAC `signing_behavior = "always"` with
SigV4, default root object `index.html`, HTTP→HTTPS redirect, cheapest
price class, and both error-code mappings.

## Bootstrap remote state (one time, before first apply)

Terraform state needs a home that exists before Terraform runs — the
classic chicken-and-egg. Create it once with the AWS CLI (pick globally
unique names; region `us-east-2`):

```bash
STATE_BUCKET=<your-unique-state-bucket-name>
LOCK_TABLE=<your-lock-table-name>

# State bucket: versioned (state history = undo), encrypted, private.
aws s3api create-bucket --bucket "$STATE_BUCKET" --region us-east-2 \
  --create-bucket-configuration LocationConstraint=us-east-2
aws s3api put-bucket-versioning --bucket "$STATE_BUCKET" \
  --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$STATE_BUCKET" \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-public-access-block --bucket "$STATE_BUCKET" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# Lock table: on-demand, one hash key named LockID (Terraform's contract).
aws dynamodb create-table --table-name "$LOCK_TABLE" --region us-east-2 \
  --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH
```

Then put the two names into `backend.tf` (replace the `REPLACE-ME-…`
placeholders — backend blocks can't use variables, so they are literals).

## Apply (when credentials exist)

Prerequisites: AWS CLI authenticated (short-lived login or an IAM user's
keys in the environment/profile — never committed to the repo), billing +
budget alarms set, bootstrap above done, `backend.tf` placeholders filled.

```bash
terraform init        # now with the real S3 backend; migrates state if any
terraform plan -var="bucket_name=<globally-unique-site-bucket>"
terraform apply -var="bucket_name=<globally-unique-site-bucket>"
terraform output site_url
```

CloudFront distributions take several minutes to deploy worldwide on first
create; the URL works once the distribution status is `Deployed`.
Verify: open the `site_url`, check `/no-such-page` returns the error page
with a 404, and confirm the bucket itself refuses direct access
(`https://<bucket>.s3.us-east-2.amazonaws.com/index.html` → 403).

Updating content: edit files in `site/`, re-run `terraform apply` (etags
upload only what changed), then invalidate the cache if you need the new
version immediately:

```bash
aws cloudfront create-invalidation \
  --distribution-id "$(terraform output -raw cloudfront_distribution_id)" \
  --paths "/*"
```

## Teardown

```bash
# Versioning means the bucket must be emptied (all versions) first —
# force_destroy is deliberately left off as a safety feature.
aws s3api list-object-versions --bucket <site-bucket>   # inspect first
# ... delete objects + versions, then:
terraform destroy -var="bucket_name=<globally-unique-site-bucket>"
```

CloudFront disable/delete also takes minutes; Terraform waits for it.
Delete the state bucket and lock table **last**, by hand, only when no
module uses them anymore — destroying state storage first orphans
everything it tracked.

## Security notes

- Origin bucket is private by construction: public access block (all four
  settings), no website hosting, bucket policy scoped to one distribution
  ARN. There is no public URL for the bucket contents.
- OAC + SigV4 replaces the legacy Origin Access Identity; every origin
  fetch is signed, `signing_behavior = "always"`.
- Viewers are redirected HTTP → HTTPS; TLS uses the default CloudFront
  certificate (fine for `*.cloudfront.net`; a custom domain later needs an
  ACM cert in `us-east-1`).
- Versions are pinned (`>= 1.5.0`, AWS provider `~> 5.0`) and
  `.terraform.lock.hcl` is committed, so provider builds are reproducible.
  After the Dec 2026 HashiCorp incident: self-managed Terraform was not
  impacted, but verify download checksums and don't auto-upgrade.
- State lives in a versioned, encrypted, private bucket with DynamoDB
  locking — concurrent applies can't corrupt it, and state history gives
  an undo path. State can contain sensitive values; treat the state
  bucket as a secret store.
- Credentials never enter the repo: no keys in `.tf` files, no
  `terraform.tfvars` with secrets (bucket name is passed with `-var`).

## What this demonstrates

- Infrastructure as code end to end: providers, variables with validation,
  resources, data sources, outputs, remote state with locking.
- The modern private-origin pattern for static sites (OAC + bucket policy
  with `AWS:SourceArn`), instead of the legacy public-bucket website setup.
- Cost-aware cloud design: serverless/static hosting inside Always Free
  allowances, cheapest price class, nothing billing by the hour.
- Testing infrastructure code offline with Terraform's mock provider —
  security properties asserted in CI-style tests before any apply.
- Operational thinking: cache invalidation, error-response mapping for
  private origins, deliberate teardown order, billing alarms first.
