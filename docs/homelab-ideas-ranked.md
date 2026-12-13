# Ten homelab ideas, ranked for SRE / DevOps / Platform roles

Written 2026-12-13. Source: Joplin note "AWS free tier + 10 more homelab
projects — resume ideas" (id `b92499021c8b417ea487fc4b6bc89c87`, read
directly via the Joplin Data API for this ranking). Mike marked this
ranking + scaffold "do it" on 2026-12-08 (Ideas card 215).

## How the scoring works

Each idea scores 0–5 on the five skills the target postings keep asking
for: **Python, Kubernetes, IaC, observability, CI/CD**. Python and
Kubernetes are the shared gates across the target list, so ties break
toward whichever idea exercises both, and toward work that is real
(running system, measurable result) over tutorial-shaped work. Scores
are judgement calls for prioritisation, not measurements.

## Ranking

| Rank | Idea | Python | K8s | IaC | Obs. | CI/CD | Total |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Python F@H operator (rewrite the bash autoscaler) | 5 | 5 | 2 | 3 | 2 | **17** |
| 2 | GitOps with Argo CD | 1 | 5 | 4 | 2 | 5 | **17** |
| 3 | CI gates beyond lint (terraform test, kubeconform, OPA, Trivy) | 2 | 4 | 5 | 1 | 5 | **17** |
| 4 | Prometheus alerting + SLOs (Alertmanager) | 2 | 4 | 2 | 5 | 2 | **15** |
| 5 | Serverless API on Always Free (Lambda + API Gateway + DynamoDB, Terraform) | 4 | 0 | 5 | 2 | 3 | **14**¹ |
| 6 | Secrets management (Sealed Secrets / Vault) | 1 | 5 | 3 | 1 | 3 | **13** |
| 7 | Ingress + TLS (Traefik/NGINX + cert-manager, local CA) | 0 | 5 | 3 | 2 | 2 | **12** |
| 8 | Postgres backup restore drill (RTO/RPO) | 3 | 3 | 1 | 3 | 1 | **11** |
| 9 | Chaos / game-day drills | 2 | 4 | 1 | 4 | 0 | **11** |
| 10 | Cost observability (OpenCost + AWS Budgets) | 1 | 3 | 2 | 4 | 0 | **10** |

¹ Deferred despite its score: it needs an AWS account Mike hasn't opened
yet (blocked on his project choice + credentials via secure entry), and
it exercises no Kubernetes. Revisit once the account exists — see the
free-tier note below.

## Winner: #5, the Python F@H operator

Three ideas tie at 17. The operator wins the tie-break because:

- **It is the only one that maxes both shared gates.** Python 5 +
  Kubernetes 5. Argo CD and CI gates are strong Platform/DevOps signals
  but teach almost no Python, and Python is the named gap.
- **It is real, not a tutorial.** It replaces the hourly bash autoscaler
  that already tops the Folding@home fleet back up to 8 jobs when fewer
  than 4 are Running. Same behaviour, but as a tested Python controller
  with a reconcile loop — exactly the shape of SRE interview stories
  ("here's the controller I wrote, here's its test suite").
- **It is scaffoldable and testable locally** with no cluster access and
  no spend: the decision logic is pure, so it unit-tests offline and
  dry-runs against a fake fleet state before it ever touches K3s.
- It leaves room to grow into the other ideas later: Prometheus metrics
  from the operator feed idea #4, and its CronJob manifest is a natural
  first Argo CD app for idea #1.

Runner-up order if Mike wants the next two after this: Argo CD (biggest
Platform-Engineer signal the lab lacks), then CI gates (builds on the
mirror CI already shipped). Alerting + SLOs is partly covered already —
`observability-demo/` (built 2026-11-29, not deployed) has burn-rate
rules and SLOs; what's missing there is deployment, not design.

## AWS free tier — corrected limits (verified from the source note)

The Nov 24 brief's free-tier framing is superseded. Per the Joplin note
(checked live 2026-11-27): AWS restructured the free tier on
2025-07-15. A new account does **not** get the old 12 months of free
EC2/RDS. It gets a Free Plan: $100 credits at signup, up to $100 more
for onboarding tasks, lasting 6 months or until credits run out, then
the account closes unless upgraded to Paid. Always Free survives:
Lambda 1M requests/month, DynamoDB 25 GB, CloudFront 1 TB transfer,
SNS/SQS 1M requests. Gotchas: public IPv4 ≈ $3.60/month each; old-guide
12-month clocks start at account creation. This is why idea #10
(serverless) is framed as Always Free only, and why any VPC+EC2 work
burns credits rather than free hours. First step after any signup: $0
billing alarm + budget alarm.

## What was scaffolded

`fah-operator/` in this repo: a stdlib-only Python controller with the
reconcile decision as pure, unit-tested logic, a dry-run CLI against a
JSON fleet state, and a CronJob manifest for later deployment. Nothing
was deployed to the live cluster. See `fah-operator/README.md`.
