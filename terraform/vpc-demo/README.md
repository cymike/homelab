# Terraform VPC demo module

A small, documented Terraform module: one VPC and one demo workload,
written so an interviewer can read it and see real cloud infrastructure
code — **without anything ever being applied, and without spending
anything**.

## Status: code only — NOT applied

- No AWS account, credentials, or `terraform apply` are needed to read
  or review this module.
- There is no state file and no backend block. Nothing exists in AWS.
- Do **not** run `terraform apply` from this directory unless Mike
  explicitly decides to, with a costed plan in hand.

## Layout

| File | What it is |
| --- | --- |
| `versions.tf` | Pinned Terraform (>= 1.5) + AWS provider (~> 5.0). |
| `variables.tf` | Inputs. `admin_cidr` has **no default** — SSH access must be an explicit `/32`. NAT is **off** by default (see below). |
| `main.tf` | VPC, internet gateway, 2 public + 2 private subnets across 2 AZs, route tables, demo security group, one `t3.micro` demo instance serving a static page on port 80. |
| `outputs.tf` | VPC/subnet IDs and the demo instance's address. |

## What it builds (if ever applied)

- VPC `10.20.0.0/16` (kept clear of the homelab's `10.0.0.0/24` and
  `10.11.0.0/16`), DNS hostnames on.
- Public subnets `10.20.0.0/24`, `10.20.1.0/24`; private subnets
  `10.20.16.0/24`, `10.20.17.0/24` — one of each per AZ.
- Public route table → internet gateway. Private route table → local
  only (no internet in or out) unless NAT is enabled.
- Security group: HTTP 80 open to the world (it serves a demo page),
  SSH 22 open only to `var.admin_cidr`.
- One Amazon Linux 2023 `t3.micro` running httpd with a one-line page.

## Cost, if it were applied

- `t3.micro` + its EBS volume: a few dollars a month, and it can be
  destroyed right after a demo.
- NAT gateway: **~$32/month even idle** — that is why
  `enable_nat_gateway` defaults to `false`. Turning it on is a
  deliberate, costed decision, not a default.

## Safe way to look at it (no account, no spend)

```sh
terraform init -backend=false   # downloads only the provider, creates no state
terraform validate              # syntax + config check, no credentials needed
terraform fmt -check -recursive # formatting check
```

`terraform plan` is the first step that needs AWS credentials — do not
run it until an apply has actually been decided on.

## Talking points for interviews

- Multi-AZ public/private split, and *why* the private subnets have no
  internet route by default (least privilege, and NAT costs money).
- Version pinning and `default_tags` instead of `latest` / untagged
  resources.
- SSH locked to one explicit `/32` with no default, and no key pair
  baked into the module.
- The homelab parallel: this is the cloud version of the same
  discipline as the on-prem lab (Ansible, K3s, versioned configs in
  `cy/homelab`) — the gap this module closes is Terraform + AWS
  evidence, which the SRE/DevOps postings ask for.

## Next steps (not done here)

- `terraform validate` / `fmt` once Terraform is installed on a
  machine with internet (not installed on this VM yet).
- Decide, with Mike, whether to ever apply it — and if so, add an S3
  backend, a key pair or SSM access, and a destroy-after-demo step.
- Possible follow-on: a second module reusing this VPC for a real
  workload (e.g. the static-site S3 + CloudFront pattern from the
  2026-11-24 AWS brief).
