# homelab

Infrastructure-as-code for Mike's air-gapped K3s homelab. This repo is the
source of truth for the lab: every component that was built and verified
live is defined here, so the lab can be rebuilt or extended from these
files alone.

## The lab

Dual-homed, air-gapped K3s cluster (v1.36.4+k3s1).

- **kubebase** — TrueNAS SCALE VM on TN2 (Salinas), control plane.
  Dual-homed by design: `ens3` 10.0.0.206/24 (LAN/NAS/public side),
  `ens4` 10.11.175.130/24 (isolated side), IP forwarding on. Tailscale (address not published).
- **kube1 / kube2 / kube3** — baremetal workers, isolated network only:
  kube1 = 10.11.175.101, kube2 = 10.11.175.121, kube3 = 10.11.175.149.
  Their gateway (10.11.175.1) does NOT route to the LAN — the .206 address
  is intentionally unreachable from the workers.
- **n8n + PostgreSQL 16** run on kube2 (pinned by nodeSelector).
  n8n at http://10.0.0.206:8080 (HAProxy → NodePort 30678).
- **Grafana + Loki + Alloy** run as host services on kubebase.
  Grafana at http://10.0.0.206:3000.

See `docs/homelab.md` for the full working note (topology, history,
failures registry, root causes, and next steps).

## Layout

| Path | What it is |
| --- | --- |
| `ansible/` | Node Exporter playbook + inventory. Deploys Node Exporter 1.12.1 as a host systemd service on kube1–3. |
| `n8n/` | The "Storage capacity tracking" workflow (JSON) + the one-off fix scripts that got it to its current state. |
| `monitoring/` | Loki, Alloy, and Grafana configs + systemd units + Grafana provisioning (Loki datasource, "Cluster disk alerts" dashboard, Prometheus datasource, "Batch compute" dashboard). |
| `foldingathome/` | Folding@home infra (client NOT installed): secondary network 10.11.176.0/24 netplan per node, vmbr2 notes, tinyproxy relay config + F@H-only filter. |
| `alerting/` | The Python HTTP listener on kubebase :9001 that receives n8n alerts and writes `/var/log/cluster_alerts.log`. |
| `proxmox/` | The kubeprox rebuild plan: Proxmox install guide + VM specs for kube1/kube4/kube5/kube6. |
| `kueue/` | The Kueue batch-compute platform: Kueue v0.20.6 manifest, Prometheus v3.16.0 + kube-state-metrics v2.20.0, queue manifests, benchmark Job, check script. |
| `demo/` | The public demo site (demolab.adhdsystems.com) — static files. |
| `terraform/vpc-demo/` | Terraform VPC + one demo workload, **code only — never applied, no spend**. The cloud/IaC evidence for the SRE/DevOps job goal. See its README before running anything. |
| `CHANGELOG.md` | Versioned changelog — every bug and its fix, following Keep a Changelog + Semantic Versioning. Current status: **ALPHA, 0.2.0-alpha**. |
| `docs/` | The working note (`homelab.md`), the run recipe, and the Grid Scheduler evaluation. |
| `scripts/` | SSH/scp helpers for reaching kubebase over the Tailscale tunnel proxy. |

## How the pieces fit (Objectives A + B)

**Objective A — storage tracking (complete 2026-11-17).** Node Exporter
on each worker exposes `:9100/metrics`. The n8n workflow polls all three
every 5 minutes, parses `node_filesystem_avail_bytes` /
`node_filesystem_size_bytes`, and alerts when a filesystem drops below
10% free. Alerts POST to the :9001 listener, which appends one clean JSON
line per alert to `/var/log/cluster_alerts.log`.

**Objective B — Grafana/Loki/Alloy (complete 2026-11-17).** Alloy tails
`/var/log/cluster_alerts.log`, parses each JSON line, labels `host` +
`mountpoint`, and ships it to Loki (:3100). Grafana (:3000) visualizes it
in the "Cluster disk alerts" dashboard. Promtail was deliberately NOT
used — it went end-of-life in March 2026 and is no longer shipped with
Loki 3.7.x; Alloy is Grafana's official replacement.

## Conventions (IaC)

- **No secrets in this repo.** Passwords, tokens, and keys live in the
  Secure Vault / Forgejo credentials, never in a file here. The n8n
  workflow JSON, the configs, and the inventory contain only private
  RFC1918 addresses and public version numbers.
- **Pin versions.** Node Exporter 1.12.1, Grafana 13.3.0, Loki 3.7.9,
  Alloy 1.21.3 — each is named in its file, not "latest".
- **Air-gap flow.** kubebase has no internet. Binaries are downloaded on a
  machine with internet, transferred to kubebase with `scripts/kubebase-scp.sh`,
  then installed. The same flow applies to upgrades.
- **One component per directory**, each with its own README that says
  what it is, where it runs, and how to (re)deploy it.
- **Docs live with the code.** `docs/homelab.md` is the working note; the
  per-component READMEs are the deploy guides. If you change the lab,
  update the matching doc in the same change.

## Deploying

Each component README has its own deploy steps. The common pattern is:
download the artifact on a machine with internet, copy it to kubebase with
`scripts/kubebase-scp.sh`, install it on kubebase (or run the Ansible
playbook from kubebase), then verify the service is up and the data flows.

Ansible runs from kubebase:
`ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i hosts.ini <playbook> --become-method=su -K`
(privilege escalation is via `su`, root password prompt, not sudo).

## Next steps

See "Next steps" in `docs/homelab.md`. At the time of writing: the
kubeprox rebuild (Proxmox on kube1, cluster 3→6 workers), the public demo
at demolab.adhdsystems.com, the Grid Scheduler evaluation, and optional
hardening (backup-script alerting, Secrets, narrowing n8n's cluster-admin).
