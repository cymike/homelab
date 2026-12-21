# Homelab — air-gapped K3s lab

Source: Gemini thread pasted into the "Import homelab chat" side chat on 2026-10-27.
Status: distilled from that report, **verified live against the nodes 2026-11-16/17** (Objectives A and B complete — see below).
No passwords, keys, or tokens from the thread are recorded here.

PARA project: #10, "Build the homelab + vanity skill sites" — done = homelab running, sites live.
Objectives A (storage tracking in n8n) and B (Grafana/Loki/Alloy) are both complete as of 2026-11-17 — see below. Vanity skill sites are not covered in the Gemini report.

## Topology

Dual-homed, air-gapped K3s cluster. Management network 10.0.0.0/24, isolated baremetal plane 10.11.175.0/24.

- **kubebase** — TrueNAS SCALE VM on **TN2 (Salinas)**, control plane; bridges the network to the workers
  - 10.0.0.206 (public / management)
  - 10.11.175.130 (isolated link)
  - **CORRECTION 2026-11-17:** kubebase's LAN side (10.0.0.206) DOES reach the internet (verified live — example.com 200, DNS resolves, `apt install tinyproxy` worked directly on kubebase). Only the isolated side and the workers are air-gapped. The old "kubebase has no internet" note was stale/wrong for the LAN side; host packages on kubebase can come from apt, while K3s images and worker binaries still need the download-then-transfer path.
- **kubeprox** — Proxmox VE 9.2.2 host (was baremetal kube1), Dell Precision Tower 7810, 40 threads / 60 GB RAM; management 10.11.175.201/24 on vmbr0 (enp0s25), hostname kubeprox
- **kube1 VM, kube2, kube3, kube4, kube5, kube6** — the six workers (inventory group `k3s_agent`, all `ansible_user=cy`; `[k3s_server]` is commented out in hosts.ini, kubebase 10.11.175.130 not in inventory): kube1 VM = 10.11.175.101 (VMID 101 on kubeprox, 8 vCPU / 16 GB / 96 GB), kube2 = 10.11.175.121 (baremetal), kube3 = 10.11.175.149 (baremetal), kube4 = 10.11.175.141 (VMID 104), kube5 = 10.11.175.142 (VMID 105), kube6 = 10.11.175.143 (VMID 106) — kube4/5/6 are VMs on kubeprox (8 vCPU / 12 GB / 76 GB each). All K3s v1.36.4+k3s1, all Ready; Node Exporter :9100 returns 200 on all six.

## 2026-11-16 — rebuild plan (Mike)
- Lab work waits a few days.
- Plan: turn **kube1 into a Proxmox host** running a kube1 VM plus **kube4/5/6** VMs — cluster grows to six workers. **Done 2026-11-17 — see Next steps #1.**
- Also planned: observability work, gridengine-type work, attaching to a public site, and the interview/demo use (K3s portfolio Idea card — still held, lab unreachable from this VM until Mike provides a way in).
- **Update 2026-11-17:** the lab IS now reachable from this VM — Mike added Lytria's SSH key to cy on kubebase (over Tailscale), and Objectives A + B were built and verified from here. The "unreachable" blocker for the portfolio card is gone.
- **Public demo 2026-11-17:** Mike named the subdomain **demolab.adhdsystems.com** (DreamHost configuring it). The demo site is built (`homelab/demo/`: architecture, monitoring pipeline, live disk-status snapshot as of 2026-11-17 02:07 PST) and the IaC repo is live at a private Forgejo instance. **LIVE 2026-11-17 ~02:30 PST:** uploaded via rsync to DreamHost and verified — https://demolab.adhdsystems.com/ returns 200 with the correct page, status.json and style.css all 200. **Restyled 2026-11-17 ~03:10 PST:** dark theme, cool temp colors (Tron-inspired, matching the Grafana Tron theme) and the Forgejo URL REMOVED from the public page — the demo mentions the repo is versioned in a private Forgejo instance and source is available on request, but does not link the self-hosted URL (Mike does not want a potential employer seeing the Forgejo install URL right away). **GitHub mirror — DONE 2026-11-27:** the `homelab` repo is public at https://github.com/cymike/homelab (177 files, sanitized, CI lint green on the first push). Pushed by Lytria at Mike's request, authenticated as cymike via GitHub CLI. **SSH fix:** the egress proxy blocks outbound SSH, so DreamHost deploys must connect DIRECTLY (ProxyCommand=none) — the proxy was the blocker, not the login. DreamHost also rotates the shared-hosting host key between connections; if verification fails, `ssh-keygen -R <DreamHost host>` then reconnect with StrictHostKeyChecking=accept-new (per the Swapledger README). Deploy script: `homelab/demo/deploy.sh` (+ in the repo). (This is the "attaching to a public site / interview-demo" item from the plan.)
- **Forgejo IaC repo 2026-11-17:** all lab code/infra now in Forgejo as `cy/homelab` (TN1 primary, TN2 mirror — private Forgejo instance) — Ansible, n8n workflow + fix scripts, Loki/Alloy/Grafana configs + units, alert listener, Proxmox plan + VM specs, demo site, docs. No secrets in the repo. **TN1 back online 2026-11-21:** TN1 was completely offline from 2026-11-18 ~15:25 PST (even IPMI dark; site battery backup + a remote desktop still visible pointed at the TN1 gear itself — cause unproven). It returned after Mike's hoped-for onsite visit Fri 2026-11-20 evening (verified reachable Sat 2026-11-21 ~19:04 PT); Mike approved the sync that evening and all 18 staged files were uploaded to `cy/homelab` on TN1 and verified byte-identical. TN1 + TN2 both current; staged list cleared.

## What's running

- **n8n** — automation engine, in its own `n8n` namespace.
- **PostgreSQL 16** — in the `databases` namespace, stateful, 20Gi volume via the K3s local-path provisioner. This replaced a volatile SQLite setup, for transactional logging across node failures.
- **n8n config** — `N8N_SECURE_COOKIE=false`, so the UI works over plain HTTP at http://10.0.0.206:8080. That's a lab-only tradeoff, not something to copy to a public setup.
- **Grafana 13.3.0 + Loki 3.7.9 + Alloy 1.21.3** — host systemd services on kubebase (Objective B, complete 2026-11-17). Grafana at http://10.0.0.206:3000, dashboard "Cluster disk alerts".

## Access path (the part that took several fixes)

- Browser → kubebase HAProxy on port **8080** → cluster NodePort **30678**.
- Why 8080: TrueNAS SCALE's br0 bridge drops non-standard high ports, so direct 30678 timed out; port 80 conflicted with K3s's built-in Traefik. HAProxy on kubebase bypasses the br0 filter.
- Note: the report says HAProxy "binds globally" — the exact HAProxy config was not in the pasted report, so check it on kubebase before changing it.

## Backups

- Daily at midnight, root cron on kubebase.
- Ignores the broken cluster control proxy, SSHes to kube2 (fixed 2026-11-17 — it targeted kube1 even though Postgres moved to kube2), runs `pg_dump` inside the live container via `crictl`, compresses on the fly.
- Output: valid, non-zero `.sql.gz` dumps in `/home/cy/k3s-backups/`, with a 30-day prune rule.
- Verify before relying on it: that the cron job and the prune are actually still running, and that a recent dump restores.
- **Backup-failure alerting — BUILT + EMAIL LIVE 2026-11-18.** The
  script now has `set -o pipefail` (before, the pipeline's exit code
  was gzip's, so a failed dump looked like success) and a FAIL
  validation block: pg_dump/ssh pipeline exits nonzero, output file
  missing, size < 1,024 bytes (the old silent failure was 20 bytes),
  `gzip -t` fails, or fewer than 10 COPY statements (a good backup has
  ~132). On failure it alerts to the cluster log (POST to
  http://10.11.175.130:9001 → `/var/log/cluster_alerts.log` → Alloy →
  Loki → Grafana) AND by email via **msmtp** (host smtp.dreamhost.com,
  port 587, TLS, user/from **shiny@adhdsystems.com** — Mike's account
  for all alerts; config `/root/.msmtprc`, root-only mode 600). Test
  email verified 2026-11-18 (DreamHost 250 Ok, queued, 21:36 UTC).
  **Tonight's midnight backup (2026-11-19 00:00) is the first with
  alerting live.** The password lives ONLY in `/root/.msmtprc` — never
  in any doc, repo, or chat summary.
- **Shiny mailbox morning check — DONE 2026-11-18 (IMAP from
  kubebase).** Script `/home/cy/check-shiny-mail.py` (root-owned 700;
  local copy `~/workspace/check-shiny-mail.py`, repo copy
  `foldingathome/check-shiny-mail.py`), run as root via sudo; reads the
  password from `/root/.msmtprc` at runtime, IMAP SSL
  `imap.dreamhost.com:993`, searches SUBJECT "n8n backup FAILED",
  dedupes by Message-ID in `/home/cy/.shiny-seen`, prints `OK` / `ALERT`
  / `ERROR`. End-to-end tested with a TEST failure alert (subject
  `...FAILED (TEST-IGNORE)`): detected as ALERT with date/subject/reason
  parsed, then deleted from the inbox and the seen-state reset; re-run
  reports OK, 0 failure emails. Daily cron
  **`shiny-mailbox-backup-check`**, daily ~09:42 PT, owner
  goal `air-gapped-k3s-homelab`, delivers to the kube homelab chat,
  silent unless a new failure alert arrives (ERROR also reported, so
  Mike knows if monitoring itself is blind). **First run Thu
  2026-11-19 09:42 PST.**

## Telemetry today

- An in-cluster n8n workflow queries the K3s API for memory and node reachability.
  - Caveat: the API address in the report is truncated (`https://10.11.175`) — get the full address/port before reusing it.
  - Caveat: the workflow's ServiceAccount was bound to `cluster-admin` to fix a 403. That works, but it's very broad; a least-privilege role is a later hardening step, not a blocker for the lab.
  - **CORRECTION 2026-11-17 (hardening audit, H2):** the cluster-admin grant is on the WRONG account — ClusterRoleBinding `n8n-api-reader` (2026-09-10) grants cluster-admin to `default` in `kube-system`, which no pod uses; n8n runs as `default` in the `n8n` namespace with NO binding. It is a dangling grant, not n8n's permission.
- A `socat` listener on kubebase port 9000 used to receive streams, strip HTTP metadata with `sed`, and write pure JSON lines to `/var/log/cluster_alerts.log`. **Retired 2026-11-17** — replaced by a Python HTTP listener on kubebase **:9001** (systemd `alert-listener`), which answers 200 immediately and writes one clean JSON line per POST. The socat process is still running but no longer used.
- Gap closed by Objective A (2026-11-17): the "Storage capacity tracking" n8n workflow now polls Node Exporter on kube1–3 every 5 min and alerts below 10% free, so baremetal drive health is covered.

## Failures and corrections registry (from the Gemini thread)

1. **Air-gapped image distribution** — `ctr push` failed with "no basic auth credentials" against the local registry. Fix: abandoned registry pushes; Ansible now downloads image layers to kubebase, tars them, copies them to workers over the isolated link, and injects them with `k3s ctr`.
2. **Ansible inventory skipped workers** — "Provided hosts list is empty." Fix: always pass `-i hosts.ini`, verify `[k3s_cluster:children]` syntax, and add `become: true` (tasks were running as user `cy`, not root).
3. **Port timeouts** — direct 30678 timed out (br0 drops high ports); port 80 clashed with Traefik. Fix: HAProxy entrance on 8080, as above.
4. **n8n CrashLoopBackOff (0/1)** — two causes: local-path volumes owned by root (app permission errors), and a stale `/home/node/.n8n/config` with an old encryption signature vs. the new `N8N_ENCRYPTION_KEY`. Fix: an initContainer running `chown -R 1000:1000` before app start, plus deleting the old config file on kube1 via Ansible.
5. **API 403** — default ServiceAccount couldn't read cluster-wide data. Fix: ClusterRoleBinding to `cluster-admin` (see hardening caveat above). **CORRECTION 2026-11-17 (H2):** the binding (`n8n-api-reader`) grants cluster-admin to `default` in `kube-system`, which no pod uses — n8n runs as `default` in the `n8n` namespace with no binding. Dangling grant; the 403 fix it was meant to be does not actually cover n8n.
6. **Postgres auth failure for `n8n_admin`** — old volume preserved out-of-sync passwords from failed boots. Fix: recovery playbook dropped the deployments, purged host storage paths on workers, and redeployed with synchronized credentials.
7. **Port 30678 refused on all workers** — `k3s-agent` hung during a graceful systemd restart. Fix: Ansible ad-hoc `killall -9 k3s-agent k3s` across workers, then reload routing.

## Roadmap — decision made 2026-10-29: Objective A first

Mike chose **Objective A (baremetal storage-capacity tracking in n8n)** first;
Objective B (Grafana/Loki/Promtail) followed. **Both are now complete (2026-11-17)** — see "Objective A — complete" and "Objective B — complete" below.

Prepared in `homelab/`:
- `node_exporter.yml` — Ansible playbook, Node Exporter 1.12.1 (version var),
  air-gap tar-copy install as a host systemd service on kube1-3, staging dir
  `/home/cy/k3s-airgap` on kubebase.
- `n8n-storage-workflow.json` — import-ready n8n workflow (5-min poll, 10% free
  threshold, tmpfs/overlay excluded); wire its TRUE branch into the existing
  alert path.
- `README.md` — run recipe, placeholders to fill (worker IPs), defaults.

Threshold confirmed 2026-10-29: alert at 10% free, all local filesystems except tmpfs/overlay-style mounts.

Deployed 2026-11-15: playbook ran clean on all three workers (ok=11, changed=7, failed=0, unreachable=0 each) — Node Exporter 1.12.1 is live as a host systemd service on :9100. The `skipped=1` per host is the "fail if tarball missing" pre-task, skipped because the tarball was present. Verified live from kubebase 2026-11-16: `curl` to each worker's `:9100/metrics` returns `node_filesystem_avail_bytes` — kube2 `/` (ext4) 223 GB avail, kube3 `/` (ext4 on LVM) 85 GB avail. **Objective A is complete — see "Objective A — complete 2026-11-17" below.**

## Objective A — complete 2026-11-17

Workflow "Storage capacity tracking" (id SMCnSplrEE372Rp1) is **Active**, threshold **10% free**, running every 5 min. Verified end-to-end: at test threshold 99 it wrote clean JSON alert lines to `/var/log/cluster_alerts.log` with correct host + alert text (e.g. `{"alert":"LOW DISK on kube1 /: 91.04% free (446.07 GB of 490 GB)","host":"kube1",...}`); at production threshold 10 the log stays empty (all filesystems 80–91% free) and trigger executions succeed. Alert path is now a Python HTTP listener on kubebase **:9001** (systemd service `alert-listener`, script `/home/cy/alert-listener.py`) — returns 200 immediately, appends one clean JSON line per POST to the log, and records the full raw request in `/var/log/cluster_alerts_debug.log`. The old socat :9000 listener is still running but no longer used (it never answers, and its sed filter concatenated lines).

Root causes found and fixed (all in this n8n version, all CLI-import related):
- **Wrong body parameter name:** HttpRequest V2 uses `bodyContentType` (`raw`/`json`), not `specifyBody` — the UI dropped the body on save.
- **The node reads `bodyParameters`, not `bodyParametersUi`/`body`/`bodyParametersJson`:** this n8n's HTTP Request node (even at typeVersion 4.2) builds the body from `bodyParameters: {parameters: [{name, value}]}` (v4.5-style, plural inner key). `bodyParametersUi` (`{parameter: [...]}` singular), the top-level `body`, and `bodyParametersJson` were all ignored — every one of those modes sent the body `{"":""}` (a single empty name/value pair). Fix: set `bodyParameters` (kept `bodyParametersUi` too, harmless). Proved with the listener's debug log, which records the exact bytes each request sends.
- **Set nodes read `fields.values`, not `assignments`:** SetV2 (typeVersion 3.2) manual mode reads `fields.values` (entries `{name, type: 'stringValue', stringValue: ...}`) plus `mode: 'manual'`. The stored `assignments` were ignored, so the tag nodes set nothing (host came out "unknown") and Format alert set nothing (no `alert` field). Fix: switched tag kube1/2/3 + Format alert to `fields.values` + `mode: 'manual'`.
- **Executions run the LATEST imported version, not `activeVersionId`:** each `n8n import:workflow` creates a new `workflow_history` version, and trigger executions use that newest version. Updating the old published row (60e88b80) by SQL surgery targeted a stale version and never took effect. The import alone creates the running version — just re-activate (`active=true`, `activeVersionId` = newest) after import and restart.
- **CLI import deactivates:** every re-import deactivates the workflow; re-activate after each import.

Files: `homelab/n8n-storage-workflow.json` is the live workflow (threshold 10, send node posts to :9001 with `bodyParameters`); `homelab/alert-listener.py` + `homelab/alert-listener.service` are the listener; `homelab/fix-*.py` are the one-off fix scripts for the body/Set/threshold changes.

## Objective B — complete 2026-11-17

Grafana + Loki + log shipper, all running as **host systemd services on kubebase** (not in K3s — avoids the kubebase-pod ClusterIP quirk and keeps worker resources untouched). Reachable from the workstation browser at **http://10.0.0.206:3000** (Grafana, default login — change the default login password on first login). Loki on :3100, shipper UI on 127.0.0.1:12345.

- **Grafana 13.3.0** (OSS) — `/opt/grafana`, config `/etc/grafana/grafana.ini`, data `/var/lib/grafana`. Loki datasource provisioned (uid `loki-local`, default) + dashboard **"Cluster disk alerts"** (uid `cluster-disk-alerts`, Homelab folder): alerts-in-24h stat, lowest free % stat, free % at alert time by host/mountpoint (LogQL `avg_over_time(... | json | unwrap freePct [5m])`), recent alert lines. All four panel queries verified working through Grafana's API.
- **Loki 3.7.9** — `/usr/local/bin/loki`, config `/etc/loki/loki.yaml`, data `/var/lib/loki` (filesystem, TSDB schema v13). Single binary, `auth_enabled: false`, replication factor 1.
- **Grafana Alloy 1.21.3** (the shipper) — `/usr/local/bin/alloy`, config `/etc/alloy/config.alloy`. Tails `/var/log/cluster_alerts.log`, parses each JSON line (`stage.json`), labels `host` + `mountpoint`, pushes to Loki at `http://localhost:3100/loki/api/v1/push`. **Promtail was NOT used** — it went end-of-life March 2026 and is no longer shipped with Loki 3.7.x; Alloy is Grafana's official replacement and does the same job.
- Verified end-to-end 2026-11-17: a test alert posted to the :9001 listener landed in the log, Alloy shipped it to Loki (correct labels), and Grafana queried it back (logs + metric `unwrap freePct` both work). The test entry was then cleaned out (log truncated, Loki data dir wiped, Loki + Alloy restarted) so the system starts empty — no fake alerts in the dashboard.
- Note: the alert log only records a line when a filesystem drops below 10% free, so the dashboard is empty when nothing is wrong — that's correct. Continuous disk-usage trends (not just alert events) would need Node Exporter metrics in Prometheus; that's a possible future step, not part of Objective B.
- Install artifacts in `homelab/`: `loki.yaml`, `config.alloy`, `loki.service`, `alloy.service`, `grafana.service`, `grafana/` (grafana.ini + provisioning: Loki datasource + dashboard). Binaries were downloaded on this VM and transferred to kubebase via the scp helper (`~/workspace/kubebase-scp.sh`); kubebase has no internet, so upgrades use the same download-then-transfer path. Grafana is ~482 MB to transfer; the tunnel runs ~1.3 MB/s, so allow ~10 min. **CORRECTION 2026-11-17:** kubebase's LAN side reaches the internet, so host packages can come from apt directly; the download-then-transfer path is still needed for K3s images and worker binaries (the workers stay air-gapped).

## 2026-11-18 update — F@H folding, panels, non-root, backup alerting live, sdb

- **Folding@home is FOLDING — proven 2026-11-18.** fah-test-1 was
  deleted (pod terminated; PVC `fah-data-1` left Bound) and resubmitted
  as **`fah-test-2`** (fresh PVC `fah-data-2`, 5 Gi; same image, proxy,
  anonymous team 0, 2 CPU / 1 Gi, bounded 2 h window). Pod
  `fah-test-2-xzrcd`, 1/1 Running on **kube4**, Kueue admitted. The
  assign server gave it work server **129.32.209.200 again — and the
  download went straight through**: project **15503** (Run 15, Clone 41,
  Gen 24), Gromacs core (`mdrun -nt 2`), `Completed 1 out of 500000
  steps (0%)`, pod at **1997m CPU / 118Mi** — full 2 cores.
  **CORRECTION: the work server was NOT dead — only transiently
  down.** The 2026-11-17 "dead" conclusion came from a single outage
  window; the same IP served a WU fine on resubmit. Every doc that said
  "dead" now carries this correction (CHANGELOG Known issues fixed).
- **WU duration finding (fah-test-2's log):** ~5,000 steps per ~8.5 min,
  so project 15503's 500k-step WU needs **~14 h**. A 2 h window proves
  folding but cannot finish a whole WU — fah-test-2 entered its finish
  phase ~15:24 PST and will be quit mid-WU when its 60-min grace
  expires. A future longer run is needed for a full WU completion.
- **F@H Grafana panels — DONE 2026-11-18:** "Batch compute" grew
  **11 → 17 panels** (F@H job active, F@H jobs completed, F@H pod
  Running, F@H CPUs allocated, F@H node CPU % (kube4), F@H job elapsed;
  all six queries verified live against Prometheus). **Finding:
  Prometheus does NOT scrape kubelet/cAdvisor, so per-container
  CPU/memory series do not exist** — panels use kube-state-metrics
  job/pod series + node CPU. Step-level progress lives only in the
  FAHClient pod log, not in Prometheus. kube4 CPU verified **25.4%
  while folding vs 0.6% on idle kube1**. "Coming next" text panel
  updated (F@H line replaced with a live note). File:
  `monitoring/grafana/provisioning/dashboards/batch-compute.json`
  (repo + `/etc/grafana/provisioning/dashboards/` on kubebase,
  md5-verified identical; Grafana picked it up via its 30 s provision
  reload). **Mike confirmed 2026-11-18 the Batch compute page loads
  some data with his login.**
- **F@H non-root hardening — DONE 2026-11-18:** Job **`fah-test-3`**
  (PVC `fah-data-3`, 5 Gi), same image/window, but `securityContext`
  runAsUser/runAsGroup 1000, runAsNonRoot true, fsGroup 1000,
  allowPrivilegeEscalation false, capabilities drop ALL. Verified live:
  pod `fah-test-3-ll7fn` on **kube5**, `id` inside = uid=1000
  gid=1000(abc), downloaded project 15503 (Run 5, Clone 8, Gen 44),
  Gromacs `mdrun -nt 2`, steps progressing, **1994m CPU**. Non-root is
  now the template for future F@H jobs. Files:
  `foldingathome/fah-test-3.yaml`, `foldingathome/fah-pvc-3.yaml`
  (also on kubebase `/home/cy/foldingathome/`).
- **sdb added as Proxmox storage — DONE 2026-11-18.** sdb was the old
  baremetal kube1's OS disk (WDC WD40EZRZ, 3.64 TiB; VG `ubuntu-vg`, LV
  `ubuntu-lv` 100 GB, 11 GB used) — inspected read-only first, then
  wiped on Mike's authorization ("safe to wipe sdb — I thought the os
  was already cleared when we installed proxmox"; the Proxmox install
  had targeted sda only). Now Proxmox lvmthin pool **`sdb-thin`**,
  ~3.6 TB total, 0% used; `local`/`local-lvm` and sda untouched.
- **Stale root known_hosts entries removed 2026-11-18:** 3 entries for
  10.11.175.101 (old baremetal kube1 host key) removed from root's
  `/root/.ssh/known_hosts` on kubebase (`ssh-keygen -R`, original kept
  as `known_hosts.old`); verified 0 remaining. Still open: labelling
  the root automation SSH key (`id_root_automation`).
- **DHCP moved dnsmasq → ISC — DONE 2026-11-18 evening.** Mike turned
  off DHCP on the Linksys (10.11.175.1) and handed DHCP to Lytria to
  monitor/maintain. Testing proved **dnsmasq 2.92 receives DHCPDISCOVERs
  but never sends an offer** (real dhclient discover from a throwaway
  macvlan interface + tcpdump on ens4: discovers on the wire, zero
  replies, before and after a dnsmasq restart). The 2026-11-17 full-DHCP
  switch was never verified with a real discover — only assumed.
  **DHCP is now ISC DHCP server 4.4.3-P1** (`isc-dhcp-server`, enabled,
  ens4 only, config `/etc/dhcp/dhcpd.conf`, repo copy `pxe/dhcpd.conf`):
  pool 10.11.175.100–.199/24, 24h leases, router + DNS 10.11.175.1,
  next-server 10.11.175.130, PXE bootfile matched on vendor class (BIOS
  → `undionly.kpxe`, UEFI → `ipxe.efi`). Reservations for all six
  workers (kube1 .101, kube2 .121, kube3 .149, kube4 .141, kube5 .142,
  kube6 .143). **dnsmasq now serves TFTP only** (DHCP lines commented
  out in `/etc/dnsmasq-pxe.conf`). **Proof:** kube3 was reconfigured
  live and got .149 from server 10.11.175.130, node Ready; tcpdump
  showed the full discover/offer/request/ack exchange. Monitor:
  `/home/cy/check-dhcp.sh` (repo `scripts/check-dhcp.sh`), daily cron
  `dhcp-monitor` ~09:47 PT, silent on OK.
- **kube-state-metrics liveness probe softened — DONE 2026-11-18
  evening.** The probe (`initialDelaySeconds: 5`, `failureThreshold: 3`,
  `periodSeconds: 10`) killed KSM on the first short network blip.
  Trigger: all 6 workers went NodeNotReady ~18:56 PST for ~5–9 min (see
  below); KSM was the only pod killed by its probe. Fix: live patch +
  rollout — `initialDelaySeconds` 5 → 30, `failureThreshold` 3 → 5,
  `periodSeconds` 10 → 15. New pod `kube-state-metrics-5b4c885c68-lcndz`,
  1/1 Running, **0 restarts**. Manifest updated in the repo
  (`kueue/ksm-deployment.yaml`). The "13 restarts in 23h" were several
  container restarts per network event, not 13 separate events.
- **Cluster-wide primary-net outage ~18:56 PST, self-recovered
  (2026-11-18 evening).** All 6 workers went NodeNotReady for ~5–9 min;
  all self-recovered, no action taken. Likely cause: the Linksys
  restarting its network when Mike disabled DHCP (timing fits — he
  flipped it ~18:55–19:00, outage ~18:56–19:05) — **UNPROVEN**.
  Supporting evidence: kubeprox nic0 showed a Link-is-Up event ~18:59
  PST but NO new e1000e hang messages (last hangs were the Nov 17
  incident) — so this was not a recurrence of the e1000e hang. KSM was
  the only pod killed (its probe — see above); everything else rode it
  out.
- **F@H now folding as cymike — fah-test-4, DONE 2026-11-18 evening.**
  Mike created the Secret **`fah-identity`** himself on kubebase
  (namespace `batch`, 2 keys: username + passkey); the username is
  **`cymike`**, and the passkey value was never printed, read, or
  recorded anywhere — the manifests reference the Secret only by
  name/key. Job **`fah-test-4`** (PVC `fah-data-4`, 5 Gi, non-root uid
  1000, 2 CPU / 1 Gi, Kueue-admitted): pod `fah-test-4-ldwdz`, 1/1
  Running on **kube6**, project 15503 (Run 17, Clone 71, Gen 1),
  Gromacs, **1955m CPU**; pod log shows user `cymike`. Two changes vs
  fah-test-3: (1) wrapper uses **`--send-command shutdown`** instead
  of `quit` (`quit` only closes the command connection — the bug that
  left test-2/test-3 Running past their windows); clean shutdown to be
  verified when this Job's window ends. (2) **15 h window + up to 2 h
  finish grace** (project 15503 needs ~14 h), so this Job should
  complete and the WU credit to `cymike`. fah-test-2 (kube4) and
  fah-test-3 (kube5) still Running and folding anonymously past their
  windows; they will go idle when their WUs finish — cleanup is a later
  decision. Files: `foldingathome/fah-test-4.yaml`,
  `foldingathome/fah-pvc-4.yaml` (also on kubebase
  `/home/cy/foldingathome/`).
- **ISC DHCP natural-renewal proof — CLOSED 2026-11-19.** The
  scheduled 08:42 morning check found the journal ACKs: kube2
  DHCPREQUEST/DHCPACK 10.11.175.121 (MAC d8:9e:f3:18:0e:2f) at 04:25
  PT and kube3 ACK 10.11.175.149 at 07:31 PT; `check-dhcp.sh` OK.
  Static fixed-address hosts don't write dynamic lease entries (the
  leases file holds only .101 abandoned / .102 free / .130 active) —
  the journal ACKs are the proof. This closes the "kube2 natural
  renewal proof" open item from 2026-11-18.
- **e1000e hang RECURRED ~01:10 PT 2026-11-19 — SECOND occurrence,
  reset via secondary net.** Same known Intel I217-LM / e1000e driver
  bug as 2026-11-17: kube1/kube4/kube5/kube6 NotReady (last heartbeat
  09:08–09:10 UTC) for ~7.5 h, kubeprox 10.11.175.201 unreachable on
  the primary net; secondary net fine (kube2 pinged 10.11.176.201, 0%
  loss). dmesg hang count 1074 (was 117 on 2026-11-18 evening — ~957
  new hang messages overnight). Fix: SSH'd via the secondary path
  (`ssh -J cy@10.11.175.121 root@10.11.176.201` from kubebase) and ran
  the documented reset (`ip link set nic0 down; sleep 3; ip link set
  nic0 up`). Verified: kubeprox primary pings 0% loss, ALL 7 nodes
  Ready. F@H pods were recreated during the outage as new pods
  (~08:20 PT: fah-test-2-4cxdl, fah-test-3-x4h4z, fah-test-4-42fgq).
  fah-test-4 (cymike) RESUMED its WU from the PVC checkpoint — project
  15503 (Run 17, Clone 71, Gen 1), 435281/500000 = 87% at check, 1984m
  CPU. The two anonymous jobs lost their WUs and fetched fresh ones:
  fah-test-2 → project 15503 (Run 7, Clone 75, Gen 2, 0%); fah-test-3
  → project 15501 (Run 1, Clone 73, Gen 122, 2,500,000 steps — a much
  bigger WU, 0%).
- **e1000e watchdog — DONE 2026-11-19; THIRD hang same day.** The hang
  struck again at 10:45:44 PT (journald), after the ~08:45 PT reset:
  kube1/4/5/6 NotReady, kubeprox 10.11.175.201 unreachable on the
  primary net, ~3h15m down. Built the quick mitigation during the
  outage (via the secondary path): script
  `/usr/local/sbin/e1000e-watchdog.sh` (root:root 750) + systemd
  `e1000e-watchdog.service` (oneshot) / `e1000e-watchdog.timer`
  (OnBootSec=2min, OnUnitActiveSec=1min, Persistent=true), enabled +
  active. Detection triggers on EITHER a hang-count increase OR a hang
  line with a newer kernel timestamp than last seen — the timestamp
  trigger matters because during an ongoing hang the dmesg buffer
  saturates (pinned at 1074 lines, ~36 min of buffer) and the count
  never increases (journald counted 5,899 hang messages since 08:50).
  300s cooldown, first-run-baseline-only, count-decrease =
  re-baseline, silent on OK. Tests passed: manual run no-reset
  (baseline 1074), FORCE_RESET restored ping (100% → 0% loss) and
  doubled as the restore (~14:03 PT), timer run at 14:05:27 a quiet
  no-op; all 7 nodes Ready after. Future hangs should self-heal in
  ~1–2 min. Repo copies `scripts/e1000e-watchdog.sh` + `.service` +
  `.timer` (md5-identical to kubeprox). F@H fallout: pods recreated
  again during the outage — fah-test-4-fxs8v Running (WU at
  110000/500000 = 22% at ~14:05 PT), fah-test-3-krdvf Running
  (project 15503 Run 5 Clone 36 Gen 22, 0%), **fah-test-2 Job FAILED**
  (pod gone, backoffLimit 0, 2m38s). Whether the original cymike WU
  (15503 Run 17 Clone 71 Gen 1, 87% at 08:45 PT) completed and
  credited is UNCONFIRMED — the 12:42 donor-page check (during the
  outage) found no page; recheck in flight.
- **kubebase ens4 DHCP lease loss — isolated net dark ~9.5 h, backup
  failed, ens4 now static (2026-11-21).** kubebase's ens4 lost its
  IPv4 address entirely (link-local IPv6 only): ens4 was a DHCP client
  (netplan `dhcp4: true`) for 10.11.175.130/24 — originally from the
  Linksys, since 2026-11-18 from kubebase's own ISC server. The lease
  failed sometime before midnight and the client looped (DISCOVER →
  OFFER on .130 every ~60 s, never completing the ACK — same-host
  client/server quirk); kubebase uptime 75 days, NO reboot. All 6
  workers + kubeprox unreachable from kubebase (100% loss), all
  NotReady; Postgres/n8n never died (Postgres 4d13h, 0 restarts — just
  unreachable). The midnight backup failed:
  `n8n_prod_backup_20261121_000001.sql.gz` is 20 bytes (pipeline exit
  255); Nov 20 (29.2 MB) + Nov 19 (21.8 MB) backups good. The 09:42
  shiny-mailbox check reported the failure email (00:02:25 +0000) —
  **alerting worked, first real failure alert**. Fix (applied +
  verified): runtime `ip addr add 10.11.175.130/24 dev ens4` restored
  connectivity (all 7 Ready within ~1 min); permanent — netplan
  `00-installer-config.yaml` now has ens4 `dhcp4: false` + static
  `10.11.175.130/24` (backup `00-installer-config.yaml.bak.20261121`,
  generate + apply OK, ens3 kept 10.0.0.206/24); dhcpd.conf gained a
  `host kubebase` reservation (MAC 00:a0:98:3c:db:8b → .130) so .130
  is never offered from the .100–.199 pool (backup
  `dhcpd.conf.bak.20261121`, `dhcpd -t` CONFIG-OK, isc-dhcp-server
  restarted active, `check-dhcp.sh` OK). Trigger UNPROVEN. Repo:
  `pxe/dhcpd.conf` pulled live verbatim, new
  `kubebase/00-installer-config.yaml` (live netplan). **fah-test-4 Job
  COMPLETED** (pod `fah-test-4-fxs8v` 0/1 Completed, 43h — the 15 h
  window + `shutdown` wrapper worked); cymike credit **CONFIRMED
  2026-11-23** (donor page exists: 3.1K points, 1 WU).
- **Folding@home scale-up — 8 jobs — DONE 2026-11-24.** Mike chose
  "Run 8 folding jobs" (2026-11-24 19:28 PT). Jobs `fah-5` … `fah-12`
  (namespace `batch`, Kueue queue `batch`), built from the proven
  fah-test-4 template: non-root uid 1000, cymike identity from the
  `fah-identity` Secret, `<fold-anon value="false"/>`, proxy
  10.11.175.130:8888, `<gpu value="false"/>`, `<cpus v="2"/>`, 2 CPU
  / 1 Gi, 15 h window + up to 2 h finish grace, `shutdown` not
  `quit`. Each job has its own fresh 5 Gi local-path PVC
  (`fah-data-5` … `fah-data-12`); manifests in
  `foldingathome/fah-N.yaml` + `fah-pvc-N.yaml`. **fah-test-3
  retired** (`kubectl delete job fah-test-3 -n batch`; PVC
  `fah-data-3` left Bound) — anonymous, and its 500k-step WU had
  just hit 100%. **Verified live before submitting:** all 7 nodes
  Ready, ClusterQueue `batch` admitted 1 / pending 0, image present
  on all 5 batch nodes (checked via `ctr -n k8s.io images ls` —
  `crictl` is not installed on the VMs). **Verified folding:** all 8
  pods 1/1 Running within ~100 s, ~1990–1998m CPU each, no tinyproxy
  denials; every pod log shows a downloaded WU + Gromacs `mdrun` +
  user cymike. Placement: kube1 ×2 (fah-6, fah-9), kube4 ×2 (fah-5,
  fah-10), kube5 ×2 (fah-7, fah-11), kube6 ×2 (fah-8, fah-12); kube3
  got none, kube2 excluded by design. Seven 15503 (500k steps) + one
  15501 (2.5M steps, fah-6). Expected ~11–14 WUs/day on 500k-step
  projects.
- **Folding@home — Job fah-13 — DONE 2026-11-26.** Mike chose "Do it"
  on the Ideas-tab card "I can run your next folding job to
  completion" (idea_ead1c5a42c3f454aa8a6598a4d7b5e71). Single run from
  the proven fah-test-4 / fah-5 template: non-root uid 1000, cymike
  identity, 2 CPU / 1 Gi, 15 h window + up to 2 h finish grace,
  `shutdown` not `quit`; fresh 5 Gi PVC `fah-data-13`. Pod
  `fah-13-czv2b` 1/1 Running on kube1, project 15501 (Run 1, Clone 0,
  Gen 1468), 2.5M steps. Window ends ~01:19 PT Fri 2026-11-27;
  completion check scheduled as one-off cron `fah-13-completion-check`
  ~04:00 PT that morning.
- **Folding@home autoscaler — hourly fleet keeper — DONE 2026-11-26.**
  Mike asked for an alert that pulls more folding jobs when the
  current ones finish, keeping 4–8 running at any time. Cron
  `fah-autoscaler`, hourly: counts Running `fah-*` pods; if fewer
  than 4, submits (8 − Running) new Jobs from the fah-test-4
  template, each with a fresh 5 Gi PVC, numbered from the highest
  existing `fah-N` + 1, verified folding before reporting. Silent
  when 4+ are Running; one short line in the kube homelab chat on a
  top-up; reports and stops if a new job fails to start. First run
  ~11:34 PT 2026-11-26 — 1 job was Running then (fah-13), so the
  first top-up is 7 jobs (fah-14…fah-20).
- **Folding@home — eviction fix + autoscaler improvements — DONE 2026-11-27.**
  Mike: folding must be fully automated, no further input. The
  fah-13/15/16/17/19/20 failures were the e1000e hang recurring
  2026-11-26 ~18:33 PT (4th occurrence; the Monday "0 real fires"
  verdict is now stale) — kube1/4/5/6 NotReady, TaintManager evicted
  the pods, backoffLimit 0 failed the Jobs instantly. Fix: 30-min
  NotReady/Unreachable tolerations + backoffLimit 3 in the template
  and the autoscaler's clone source; verified with test job fah-test-5
  (pod deleted at 15,000/500,000 steps, replacement resumed at 8,851
  and kept folding). fah-test-5 was created for that test, own PVC
  fah-data-test-5, still Running — no cleanup needed. Autoscaler now
  also garbage-collects PVCs of Complete / terminal-Failed Jobs
  (fah-data-1 + fah-data-3 deleted by hand first) and deletes a
  Running pod with no step progress for 60+ min (Job recreates it on
  the same PVC); posts only if the same Job stalls twice. New
  work-server 403s were already auto-handled. One Joplin note
  ("Folding@home — finalizing full automation") records what "fully
  automated" means — 3 items resolved, 1 open for Mike: keep the
  stuck-job chat exception, or go fully silent?
- **Workbench photo — diagram overlay (chat-only) — 2026-11-26.**
  Mike corrected the hardware IDs in the workbench photo: MacBook Pro
  on TN2 + kubeprox (Dell 7810); 8-bay JBOD + 8-port switch carrying
  the secondary network; 2080 build in the background, not part of
  this lab; keyboard on the kube2/kube3 Dell SFF boxes. A chat-only
  overlay version was built and shown in chat: blank screens, labels,
  and orange dashed secondary-net lines switch → kubeprox / kube2 /
  kube3. File `demo/workbench-diagram-overlay.html` (not deployed to
  the page). kube2 top / kube3 bottom order unconfirmed — awaiting
  Mike's word.
- **Demolab tweaks — DONE 2026-11-23.** Mike said "start tweaking the
  demolab page today"; both noted items applied, deployed, and
  verified live at https://demolab.adhdsystems.com/. (1) **Color
  direction:** palette reworked to his reference image
  (`demolab-color-reference.png`) — hot magenta sun (#ff26d9), deep
  purple/navy, cyan road/outlines (#01cdfe); all yellow/orange dropped
  (h1 gradient pink→magenta, diagram panel navy→purple→magenta, flow
  arrows/pulses cyan, VM boxes cyan-outlined, flow boxes magenta,
  warn bar purple, hover cyan). Layout/diagram/animation/
  `prefers-reduced-motion` unchanged. (2) **Monitoring pipeline:** one
  line naming the six F@H panels (job active/completed, pod Running,
  CPUs allocated, node CPU, job elapsed); static text only. Disk
  snapshot refreshed from live Node Exporter data — **2026-11-23
  13:54 PST**, 15 rows (kube1 / 95.90% free, kube2 88.57%, kube3
  80.02%, kube4 94.77%, kube5 94.79%, kube6 94.19%); HTML fallback
  table + snapshot dates updated. Privacy verified live ("salinas"
  0, "private Forgejo URL" 0). Repo copies under `demo/`; both items
  marked DONE in `demolab-tweaks-pending.md`.
- **Demolab — workbench photo + Mike's notes — DONE 2026-11-26.**
  Mike sent a photo of the hardware on his workbench plus a Joplin
  note ("demolab page update notes:") with 7 items — all applied,
  deployed, and verified live at https://demolab.adhdsystems.com/:
  (1) counter towards the top (42 bugs found & fixed, 84 changes
  logged, 14 needed a human's call — counted from the changelog);
  (2) new Cluster activity section (Folding@home: 8 jobs finished
  their windows, 3 WUs / ~4,000 points as of 2026-11-25 morning, no
  jobs running right now); (3) top text changed to Mike's exact
  wording ("segmented network"); (4) "(the air gap)" removed from
  the diagram box, page wording aligned to "segmented network";
  (5) de-redundancy trims, stale "F@H data path ready" lines updated
  to live folding; (6) disk table simplified to one row per hostname
  (6 rows) with status.json trimmed to match; (7) network diagram
  overlaid on the workbench photo (`demo/workbench.jpg`, 1200×901),
  labels hostnames only, flow strip removed. `deploy.sh` now rsyncs
  workbench.jpg. Privacy verified live ("salinas" 0,
  "private Forgejo URL" 0). Mike's Joplin note wiped back to its first
  line only after the deploy verified, per his instruction.
- **Demolab — title pink toned down — DONE 2026-11-27.**
  Mike: the pink in the main header and section titles was a bit
  bright. Header h1 gradient + h2 titles (and their underlines and
  the header's bottom border) are now dusty rose (#d98aa9 / #c47a97);
  TOC pink and other accents unchanged. Deployed live, verified.
- **Demolab — sticky table of contents — DONE 2026-11-26.**
  Mike: a static ToC on the left that hovers in place while the page
  scrolls, for jumping between sections. "On this page" sidebar with
  all 12 sections as anchor links; sticky on wide screens, a chip
  row above the content under 900 px. No JavaScript.
- **Demolab — Networks row simplified — DONE 2026-11-26.**
  Mike: the Networks section should just show the simple IP range,
  like the two rows above it. The secondary row now reads only
  `10.11.176.0/24`.
- **Demolab — counter method text removed — DONE 2026-11-26.**
  Mike: the text below the count boxes is not needed. The
  counting-method line under the counter strip was removed; the
  numbers stay clickable to their detail pages.
- **Demolab — dashboard snapshot sections — DONE 2026-11-26.**
  Mike: expand the page with sections on the services that have
  dashboards, showing snapshots (direct screenshots may come later).
  Seven new sections, all static approximations from live lab data
  as of ~12:12 PT: Batch compute charts (5, from Prometheus, last
  24 h), Folding@home step progress (from pod logs), Kueue queue
  status, n8n workflow diagram (from the workflow definition),
  Cluster at a glance, Loki (0 alert lines in 24 h — correct),
  Proxmox host/VM/storage. True Grafana screenshots are blocked on
  a login (anonymous API 401, no image-renderer plugin); n8n has no
  screenshot API. HAProxy has no stats listener; Postgres/n8n
  execution counts need credentials. Stale local dashboard JSON
  refreshed (11 → 17 panels). Verified live: page + all 6 snapshot
  files HTTP 200, all 7 sections present, privacy greps clean.
- **Demolab — daily snapshot refresh — DONE 2026-11-27.**
  Mike: snapshots should be refreshed daily for items with changing
  data. `demo/refresh-snapshots.sh` + `demo/refresh-snapshots.py`
  rebuild all seven snapshot sections from live data (Prometheus
  charts, F@H step progress from pod logs, Kueue, n8n SVG, cluster
  counts, Loki 24h alert count, Proxmox), plus the Cluster activity
  paragraph (running jobs + donor WUs/points, via the F@H API) and
  the `status.json` disk figures. Builds in a staging copy, validates,
  deploys via `deploy.sh` only on success, verifies live, rolls back
  on failure; a failed data source leaves that section on its previous
  content with its old "as of" date. Test-run 2026-11-27 17:02 PT:
  7/7 sections fresh, 0 warnings, verified live — donor cymike 16 WUs,
  41,416 points. Daily cron `demolab-snapshots-daily-refresh` ~07:26 PT,
  silent unless the run fails.
- **Demolab — counter links to changelog detail pages — DONE 2026-11-26.**
  Mike: the top counter should click through to a changelog page per
  grouping. Three new pages generated from CHANGELOG.md:
  `changelog-bugs.html` (Fixed entries), `changelog-changes.html`
  (Added + Changed + Fixed + Security — the full log),
  `changelog-human.html` (entries naming Mike). Recount at build time:
  bugs 42 (unchanged), changes 84 → 89, human's call 14 → 19 (+5 each
  from today's entries). Detail pages redact a few private items for
  the public page (location, private Forgejo URL, secondary-network
  range, DreamHost host, mailboxes); verified live, all four pages 200.
- **Demolab — cleaned workbench photo + labelled overlay + Mike's new notes — DONE 2026-11-26.**
  Mike approved the cleaned workbench photo (blank dark screens, desk
  decluttered, red mug / plane poster / 2080 tower+monitor removed, the
  one remaining monitor unlabelled) and added 9 more items to the same
  Joplin note — all applied, deployed, and verified live at
  https://demolab.adhdsystems.com/: photo replaced (WebP → JPEG
  1200×905, q80); photo later renamed `workbench.jpg` →
  `workbench-v2.jpg` per Mike's versioned-filename rule (new name
  forces a fresh fetch and shows the version; old file removed from
  the server); the diagram is now the photo with the approved
  overlay ported in (HTML label chips + orange dashed secondary-network
  lines: MacBook Pro / remote admin - agents, kubebase / TrueNAS VM,
  kubeprox / hosts kube1, kube4–6 (VMs), 4-port switch / main network,
  8-port switch / secondary network, 8-bay JBOD / NAS storage, kube2,
  kube3; legend "secondary network", no IP). Secondary-network range
  `10.11.176.0/24` + per-node secondary IPs stripped from the page
  (photo overlay only — restored to the Networks section 2026-11-26
  per Mike; the photo legend stays IP-free).
  The 9 items: counter description removed; diagram text shortened to
  "The lab at a glance:"; monitoring-pipeline flowchart moved into
  Architecture (pipeline section removed); "live topology" comment
  removed; Batch compute as bullet points; Cluster activity text
  simplified; "What this demonstrates" section removed; public
  GitHub/GitLab mirror line removed; footer removed. Privacy verified
  live ("salinas" 0, "private Forgejo URL" 0, "10.11.176" 0); photo
  HTTP 200 image/jpeg, md5 matches local. Joplin note wiped back to
  its first line again after the deploy verified, per his instruction.
- **e1000e hang — FIFTH occurrence, longest yet, watchdog could not clear
  it — FIXED 2026-12-11.** Began 2026-12-09 ~06:04 PT, cleared
  2026-12-11 ~12:13 PT (~54 h). kubeprox nic0 (Intel I217-LM, e1000e)
  hit "Detected Hardware Unit Hang" again: kube1/4/5/6 NotReady,
  kubeprox 10.11.175.201 unreachable on the primary net. This time the
  watchdog's link resets did NOT clear it — it reset nic0 every ~6 min
  for over two days (hang count pinned at 1087–1088, dmesg buffer
  saturated) with no recovery, unlike occurrences #1–#4, each cleared
  by a single link reset. F@H fleet at 0 Running (6 jobs Suspended by
  Kueue, fah-135/138 Completed); donor cymike frozen at 88 WUs /
  411,304 points. Demolab snapshot refresh failed Dec 9, 10, 11; the
  live page stayed on the Dec 8 snapshots. **Fix attempts, both at
  Mike's pick:** (1) 2026-12-11 11:56 PT — e1000e driver reload via the
  secondary net (`modprobe -r e1000e` + `modprobe e1000e`, watchdog
  timer paused during the reload and restarted after): nic0 came back
  with the same name/MAC, link UP 1000/full — but hang lines resumed
  immediately and ping to kubebase still failed. The reload did NOT
  fix it. (2) 2026-12-11 11:58 PT — kubeprox rebooted (`systemctl
  reboot` via secondary net). Primary net came back clean (ping 3/3,
  0 hang lines) — BUT the 4 K3s VMs did NOT autostart: all stopped,
  started manually with `qm start 101/104/105/106` (see the onboot
  finding below). kube1/4/5 Ready by ~12:06, 4 F@H pods Running;
  kube6's network dropped after briefly responding and it never came
  Ready at first. The hang recurred at 12:08 PT (watchdog RESET,
  count 36); by 12:09 PT ping was failing again, 73 hang lines,
  kube1/4/5 NotReady again — the reboot bought ~7 min. At 12:13 PT a
  further watchdog RESET (count 191) cleared it, and there have been
  no new hang lines since (count still 191 at ~14:20 PT, 2+ h
  stable). **Verified live 2026-12-11 ~14:20 PT:** all 7 nodes Ready,
  6 F@H jobs Running (fah-134/136/137/139/140/141), fah-135
  Completed, ping kubeprox↔kubebase fine. The next demolab refresh
  (~07:26 PT Dec 12) should get fresh data again. **Root cause still
  UNPROVEN** beyond "e1000e hang on the I217-LM; link resets and a
  driver reload did not clear #5; a reboot plus a further watchdog
  reset did". Pattern change worth noting: hangs #1–#4 cleared with
  one link reset and stayed clear for hours/days; #5 survived 2 days
  of resets and recurred within minutes of a reboot before clearing.
  **Broadcom NIC move remains the fallback** if it recurs (Mike's
  2026-11-19 decision — move the primary connection to a Broadcom
  port, leaving 1 Broadcom port on the secondary net). **Durable
  finding: the 4 K3s VMs do NOT autostart on kubeprox boot** —
  verified 2026-12-11: `qm config` for VMIDs 101/104/105/106 shows
  no `onboot` line on any of them (Proxmox default is off), so after
  any kubeprox reboot the VMs must be started by hand (`qm start 101
  104 105 106`). Setting `onboot: 1` is a Mike decision — not changed.
- **Autostart audit — kubeprox VM autostart + HAProxy boot-enable —
  DONE 2026-12-14.** Mike's pick (and the PCI reset stays on hold
  while the cluster is stable). The 4 K3s VMs now autostart on
  kubeprox boot: `onboot: 1` on all four, staggered
  `startup: order=1..4,up=30` (kube1/101 first, then kube4/104,
  kube5/105, kube6/106 — 30 s apart). Set via the secondary net
  (`qm set <vmid> --onboot 1 --startup order=N,up=30`), verified
  with `qm config` on each VMID: all four show `onboot: 1` and
  `startup: order=N,up=30`. Background: on the 2026-12-11 kubeprox
  reboot the VMs did NOT autostart (no `onboot` line on any of
  them — see the hang #5 Fixed entry) and were started by hand.
  Mike then asked for a full autostart audit; verified live:
  kubebase services k3s, grafana, loki, alloy, alert-listener,
  tinyproxy, isc-dhcp-server, dnsmasq-pxe, pxe-http, apt-cacher-ng,
  chrony, joplin-api all enabled+active; ssh socket-activated
  (ssh.socket enabled+active); root midnight backup cron present.
  kubeprox: e1000e-watchdog.timer, chrony, ssh, pve-cluster,
  pvedaemon all enabled+active. All 6 workers: k3s-agent +
  node_exporter enabled+active; time sync enabled (timesyncd on
  the 4 VMs, chrony on kube2/kube3). K3s workloads self-heal
  (Deployments), F@H resumes via the hourly autoscaler, and the
  demolab/mirror/mailbox/DHCP checks are crons. One gap found and
  fixed: HAProxy on kubebase was running but NOT enabled at boot
  (enabled=disabled, active=active) — the n8n access path on :8080
  would not have survived a kubebase reboot. Fixed with
  `sudo systemctl enable haproxy`; verified enabled+active and
  http://10.0.0.206:8080/ returns 200. The next reboot or power
  blip now brings the cluster, folding, and n8n access back without
  a human. Not reboot-tested — Mike did not ask for a test reboot.
  Three gaps cannot be verified or fixed remotely and stay open
  (see Known issues): kubebase's VM autostart flag on TN2, BIOS
  AC-power-recovery on kubeprox + kube2/kube3, TN2 app autostart.
  Mike's directive (2026-12-14): everything fully automated on the
  software side; no new hardware or hardware changes until after he
  has an income again — the Broadcom NIC move and GPU sourcing are
  parked until then, software automation continues. Watchdog note:
  since the 2026-12-11 recovery the e1000e hang recurred 3 more
  times and the watchdog cleared each one (resets 2026-12-13
  01:35:56 count 205, 2026-12-13 12:33:41 count 244, 2026-12-14
  03:35:43 count 245), cluster 7/7 Ready through all of them — the
  watchdog is holding again for these shorter recurrences;
  Broadcom NIC move remains the fallback if a hang stops clearing.
- **Autostart gaps that need hands or the TrueNAS UI** (2026-12-14,
  from the autostart audit). The software side is now fully
  automated (see Changed), but three things cannot be verified or
  fixed remotely: (1) kubebase's VM autostart flag on TN2 — no
  TrueNAS API access for Salinas, needs a one-time check/toggle in
  the TrueNAS UI; if TN2 reboots and kubebase does not autostart,
  the control plane stays down until started by hand. (2) BIOS
  AC-power-recovery setting on kubeprox + kube2/kube3 — no IPMI,
  needs a physical BIOS check; after a power outage the baremetal
  boxes may stay off. (3) TN2 app autostart (forgejo, linkwarden)
  — unverifiable without API, not cluster-critical. Mike's
  directive (2026-12-14): no new hardware or hardware changes
  until after he has an income again, so these wait; software
  automation continues.

- **AWS start — account created, S3 + CloudFront chosen, module
  built/tested locally — 2026-12-14.** Mike created an AWS account
  (region us-east-2) and chose the S3 + CloudFront static site as
  the first project over VPC + EC2 (lower cost). Terraform v1.17.3
  installed locally (pinned, SHA256-verified); `terraform/vpc-demo/`
  validated clean; new `terraform/s3-cloudfront-site/` module
  (private bucket, CloudFront + OAC, mock-provider tests 4/4
  passing) built and tested locally, NOT applied. The VPC + EC2
  plan is the Joplin note "AWS VPC + EC2 — project plan" (Joplin
  only, no repo file). Next: Mike picks the AWS auth route, then
  billing + budget alarms before any apply.
- **Autostart reboot test — Phase 1 PASS, Phase 2 FAILED —
  2026-12-15 ~03:00 PT.** Mike's directive was to test the
  2026-12-14 autostart changes in a slow window. Pre-state 7/7
  Ready, F@H 5 Running, e1000e hang count 245. Phase 1 (kubeprox):
  rebooted 03:00:17, back 03:08:52; all 4 VMs autostarted unaided
  in order (kube1 immediate, kube4 03:09:34, kube5 03:10:08, kube6
  03:10:42); 7/7 nodes Ready 03:14:42; F@H back to 5 Running by
  ~03:18; hang count 0 since boot, no watchdog reset needed — VM
  autostart is reboot-proven. Phase 2 (kubebase): rebooted
  03:18:21 and never answered SSH again (32 polls over ~21 min,
  still unreachable when rechecked ~03:40). The HAProxy
  boot-enable is therefore still unverified, and the control plane
  is unreachable pending Mike checking the kubebase VM state in
  the TN2 GUI (kubebase is a TrueNAS VM on TN2; TN2's own state is
  unconfirmed). Cause unknown. Do not re-run the test without
  Mike's go-ahead. (Mike had confirmed 2026-12-14 evening that
  kubebase start-on-boot is checked in the TN2 GUI and TN2 apps
  autostart by default; BIOS AC-power-recovery on
  kubeprox/kube2/kube3 still needs a physical check, not before
  2026-12-26.)
- **kubebase recovered + RCA — QXL console driver wedged shutdown
  — 2026-12-15 ~14:45 PT.** Mike found the VM hung at the login
  prompt and force-reset it; it recovered cleanly (7/7 Ready,
  F@H 5, HAProxy :8080 200 unaided — boot-enable proven; full
  service stack enabled+active; DHCP + backup-mail checks OK;
  Joplin API answering; demolab snapshots refreshed). RCA from
  the journal: the 03:18 reboot never restarted the guest (one
  boot ID 2026-09-07 → force-reset). Shutdown stopped sshd,
  tailscaled, k3s, HAProxy, DHCP, getty, then PID 1 blocked
  writing to the console (fbcon → drm_modeset_lock) on a mutex
  held by a kworker stuck in qxl_fence_wait
  (drm_fb_helper_damage_work); hung-task trace 03:22:23 PT.
  QXL (64M VRAM) has logged TTM buffer-eviction failures since
  2026-09-11. Kernel/Loki/Grafana lived all day; console frame
  froze at the login prompt. Fix not yet applied — options:
  blacklist qxl (console on simpledrm), raise QXL VRAM in TN2
  VM config, or systemd ShowStatus=no; Mike's pick, then
  slow-window reboot test. Until then any kubebase
  reboot/shutdown can wedge the same way.

- **Cleanups + hardening wave 2 — DONE 2026-12-20 evening.**
  Mike unparked hardening remotely (training stays his focus;
  physical BIOS check Dec 28/29). Cleanups: Terraform backend
  locking migrated DynamoDB → S3 `use_lockfile` (plan: no
  changes, nothing applied, AWS spend $0.00; `homelab-tf-lock`
  table idle, retirement is Mike's call); module README current;
  `tfplan` gitignored; demolab cron time corrected to ~07:26 PT
  in docs; root-automation key labelled on kube2; stale
  `demo/workbench.jpg` deleted from both Forgejos. Hardening,
  all verified live, backups in `~/hardening-backups-20261220/`
  on kubebase: **H3** n8n/Postgres creds now Kubernetes Secrets
  (`n8n-secrets`, `postgres-secrets`, secretKeyRef; plaintext
  annotations + 12 old ReplicaSets deleted; backup run proven).
  **M3** Loki :3100/:9096 bound to 127.0.0.1 (LAN/ens4 refuse;
  Grafana/Alloy/demolab refresh unaffected). **L4**
  Grafana/Loki/Alloy run as dedicated system users (HAProxy
  already dropped privileges). **M4** kubebase ufw live:
  default-deny incoming; LAN gets 22/8080/3000 only; isolated
  net gets cluster + lab services; lo/tailscale0/flannel.1/cni0
  trusted; routed ACCEPT (K3s forwarding untouched); stale
  30678-anywhere rule deleted; verified fresh SSH, 7/7 Ready,
  F@H Running, DHCP OK, worker→tinyproxy 200 before cancelling
  the 15-min auto-rollback. Remaining plan-only: M1 (accepted,
  Mike's exclusion), M2 residual (6443 firewall-blocked from
  LAN; bind scoping needs a restart window), L6 Proxmox 2FA
  (needs Mike), M4 forwarding/NodePort-DNAT residual, DynamoDB
  table retirement. Details in CHANGELOG Security/Known issues.

## Grafana "Batch compute" dashboard — done 2026-11-17

Prometheus is now wired into Grafana, and the Kueue "Batch compute"
dashboard is live (the next step from the Kueue install).

- **Prometheus datasource** (uid `prometheus`, URL
  http://10.11.175.101:30090 — kube1 VM NodePort; any worker IP works
  since NodePort is on all nodes), provisioning file
  `/etc/grafana/provisioning/datasources/prometheus.yaml`. Loki stays the
  default datasource.
- **Dashboard "Batch compute"** (uid `batch-compute`, Homelab folder,
  provisioning `/etc/grafana/provisioning/dashboards/batch-compute.json`),
  **11 panels at first, 17 panels as of 2026-11-18** (6 F@H panels added
  — see "2026-11-18 update" above): Pending workloads, Admitted total, Finished total, Jobs
  succeeded (batch ns), Queue depth over time, Admitted vs finished per
  hour, Admission wait p50/p95, Job duration p50/p95, Worker CPU % by
  node, Worker memory % by node, plus a "Coming next" text panel (F@H +
  2080 panels planned; first benchmark job took 125s).
- Verified: datasource in the Grafana DB, dashboard provisioned, queries
  tested against Prometheus. Has data: Pending 0, Admitted 1, Finished 1,
  Jobs succeeded 1, Queue depth 0, Worker CPU % (all 6 nodes 0.6–1.8%),
  Worker memory % (all 6 nodes 4.5–37.6%, kube2 highest). Legitimately
  empty at rest: admitted/finished per hour (0), admission wait p50/p95
  (NaN), job duration p50/p95 (NaN).
- Two flags: (1) the Grafana admin account was temporarily locked by
  failed `admin`/`admin` login attempts during the install (Mike changed
  the password; the block clears on its own — Mike needs to log in himself
  to see the dashboard; no end-to-end render check was possible through
  the API). (2) Admission-wait data quality — FIXED 2026-11-17 evening
  by the clock sync (see "Clock sync" below): the Kueue controller pod's
  clock ran ~7.5 h behind kubebase, so the admission-wait histogram sum
  was negative (−27143 s) and the p50/p95 panels were NaN/misleading;
  the sum is now +0.7505 s and the panels will populate with more jobs.
  The execution-time histogram was always fine (126 s, matching the
  125 s job).
- Provisioning files synced to the repo under
  `monitoring/grafana/provisioning/`. Existing Loki datasource +
  "Cluster disk alerts" dashboard untouched.

## Folding@home infra — ready 2026-11-17 (client NOT installed)

The secondary inter-node network now has IPv4, and the kubebase relay is
up — Folding@home can be installed whenever Mike says go.

- **Secondary network 10.11.176.0/24:** kube1 VM eth1 .176.1, kube2
  enp1s0f1 .176.2, kube3 enp1s0f1 .176.3, kube4 VM eth1 .176.4, kube5 VM
  eth1 .176.5, kube6 VM eth1 .176.6; **vmbr2 on kubeprox (10.11.176.201)**,
  backed by nic1 (Broadcom) — both Broadcom ports were DOWN at first and
  needed `ip link set up` + an autoneg kick; nic1 verified on the
  secondary switch by test IPs + ping to kube2/kube3. Second vNIC
  hotplugged to all 4 VMs (no reboots). Persistent via netplan
  `/etc/netplan/60-secondary.yaml` (mode 600) on each node. NO default
  gateway on any secondary interface. Full-mesh ping 0% loss; primary
  isolated-net IPs still work; K3s stayed healthy.
- **kubebase relay — tinyproxy 1.11.3** on kubebase, listening on
  10.11.175.130:8888, enabled (survives reboot). Lockdown: `Allow` only
  10.11.175.0/24 and 10.11.176.0/24; `Filter` whitelist only
  foldingathome.org with `FilterDefaultDeny Yes`; `ConnectPort` 443 + 8080
  only. AppArmor fix (`/etc/apparmor.d/local/tinyproxy`) to allow reading
  `/etc/tinyproxy/fah-filter`. End-to-end tests: assign1/assign2 via proxy
  → HTTP 200; example.com via proxy blocked (000); google.com 403; direct
  (no proxy) from kube1 to F@H → HTTP 000 (air gap holds). Caveat: the
  filter matches foldingathome.org hostnames — if a future F@H work server
  is addressed by bare IP, the filter will refuse it (denial in
  `/var/log/tinyproxy/tinyproxy.log`; whitelist that IP then).
- **F@H client proxy address for the future install:**
  http://10.11.175.130:8888. No F@H account or passkey created; run
  anonymous (team 0), smallest project/dataset first, as bounded Kueue
  Jobs in the `batch` namespace.
- Configs in the repo under `foldingathome/` (README, tinyproxy.conf,
  fah-filter, apparmor-local-tinyproxy, netplan per node).
- **e1000e incident 2026-11-17 evening (fixed):** during final
  verification, kubeprox's nic0 (Intel I217-LM, e1000e driver) hit the
  known "Detected Hardware Unit Hang" — dmesg every ~2 s, NIC stopped
  passing traffic, kubeprox (10.11.175.201) + all 4 VMs went NotReady on
  their primary IPs (kubebase couldn't ARP them). kube2/kube3 (baremetal)
  unaffected. Diagnosis: the secondary network was the only way in —
  kube2 could ping kubeprox's vmbr2 (10.11.176.201) + all VM secondary
  IPs, proving host + VMs were alive and only the primary net was dead.
  SSH to kubeprox via `ssh -J cy@10.11.175.121 root@10.11.176.201` found
  vmbr0 UP with its IP but nic0 hung. Fix: `ip link set nic0 down; sleep
  3; ip link set nic0 up` — link back up 1000 Mbps full duplex, hang
  messages stopped, ping restored. All 4 VMs + kubeprox pingable, all 7
  K3s nodes Ready, all pods Running, Node Exporter :9100 200 on all 6
  workers. Known Intel I217-LM driver bug, may recur; the reset is the
  fix. The secondary net proved its worth as a diagnostic path when the
  primary net died.

## Folding@home client — installed 2026-11-17 evening; FOLDING as of 2026-11-18

**Update 2026-11-18: it folds.** fah-test-1 was deleted and resubmitted
as fah-test-2; on kube4 it downloaded project 15503 from the SAME work
server 129.32.209.200 and is computing at full 2 cores. **CORRECTION:
the work server was NOT dead — only transiently down.** The 2026-11-17
"dead" conclusion came from a single outage window. See "2026-11-18
update" above for the full record (WU ~14 h, so a 2 h window cannot
finish one; non-root fah-test-3 also folding on kube5).

- **Image:** `lscr.io/linuxserver/foldingathome:7.6.21-ls38` (pinned,
  45.1 MiB), imported into containerd on all 5 batch-eligible workers
  (kube1/kube3/kube4/kube5/kube6) + kubebase; SHA256 of the transferred
  tarball matched.
- **Job `fah-test-1`**, namespace `batch`, label
  `kueue.x-k8s.io/queue-name: batch` — workload admitted (Reserved in
  `batch`); pod `fah-test-1-nlqkx` 1/1 Running on kube5 (10.42.4.12); PVC
  `fah-data-1` Bound (5 Gi, local-path). Resources 2 CPU / 1 Gi. The pod
  is idle (2m CPU / 2 Mi memory) — just retrying. Anonymous, team 0, no
  F@H account or passkey created; smallest project/dataset; bounded Job
  (2 h folding window, then finish + quit). The 2080 box was not used.
- **Why it was not folding (2026-11-17 evening):** the client was
  assigned to work server **129.32.209.200**, which did not respond to
  ping (100% loss), port 80 (timeout), or port 8080 (timeout) — verified
  BOTH through the tinyproxy relay AND directly from kubebase (which has
  LAN internet). The assign server (assign1.foldingathome.org, which
  works fine, HTTP 200) kept assigning the same IP. The client got
  "Received short response, expected 512 bytes, got 0" (error 10002) and
  retried every ~60 s. **CORRECTED 2026-11-18: the server was only
  transiently down, not dead** — fah-test-2 downloaded a WU from it
  straight through on resubmit (see the update at the top of this
  section). Also: intermittent DNS failures for
  assign3.foldingathome.org ("Temporary failure in name resolution") from
  the pod.
- **Proxy filter fix (the blocker):** the client was assigned to the bare
  IP 129.32.209.200 and tinyproxy refused it (403, "Proxying refused on
  filtered url") because the filter only matched foldingathome.org
  hostnames. Added `129.32.209.200` to `/etc/tinyproxy/fah-filter` and
  reloaded tinyproxy — the 403 is gone (the log confirms the request is
  now allowed, no refusal after 05:33:49). The filter fix only removes
  the proxy as a suspect; **CORRECTED 2026-11-18: the work server was
  not dead** — fah-test-2 downloaded from it fine.
- **Two proxy bugs found and fixed during the install:** (1) FAHClient
  v7's proxy defaults to disabled — `<proxy-enable value="true"/>` is
  required, or the client ignores the proxy and tries direct connections;
  (2) `<proxy>` must be host:port only, no scheme —
  `http://10.11.175.130:8888` made FAHClient try to DNS-resolve the whole
  string as a hostname; changed to `10.11.175.130:8888`. The slot also
  needed an explicit `<cpus v="2"/>` (FAHClient detected the node's 8
  CPUs, not the cgroup limit of 2).
- **Deviations from the design doc:** the image is FAHClient v7 (7.6.21),
  not v8 as the design assumed (so v7 syntax applies — config.xml,
  `FAHClient --send-command finish` / `quit`); state lives at `/config`,
  not `/fah` (the linuxserver image uses /config; the PVC is mounted at
  /config); the container runs as root (the linuxserver `abc` user is
  bypassed because the wrapper overrides `command:`) — harden to a
  non-root uid later, a follow-up, not a blocker. **DONE 2026-11-18:
  fah-test-3 runs as uid 1000 and folds** (see "2026-11-18 update"
  above); non-root is now the template for future F@H jobs.
- Approval note: the first install attempt was blocked because a
  registry-access approval timed out; the image was pulled directly (it
  went through without a timeout) and the install re-started.
- Manifests: `foldingathome/fah-pvc.yaml`,
  `foldingathome/fah-test-1.yaml` (also on kubebase
  `/home/cy/foldingathome/`); image tarball
  `~/workspace/foldingathome/foldingathome-7.6.21-ls38.tar`.

## Clock sync — done 2026-11-17 evening, all clocks aligned

Before: kubebase correct (~05:09 UTC); kubeprox −7 h 32 m, kube1 VM
−7 h 32 m, kube2 −7 h 17 m, kube3 −6 h 40 m, kube4/5/6 VMs −7 h 32 m.
After: all 8 clocks agree within a few seconds (kubebase 05:19:18, kube1
05:19:18, kube2 05:19:19, kube3 05:19:20, kube4 05:19:21, kube5 05:19:21,
kube6 05:19:22, kubeprox 05:19:23).

- **kubebase is the lab NTP server** (chrony, already synced to Canonical
  NTP via the LAN side, stratum 3; added `allow 10.11.175.0/24` +
  `allow 10.11.176.0/24` to `/etc/chrony/chrony.conf` so it serves NTP on
  UDP 123).
- **kubeprox:** chrony, `server 10.11.175.130 iburst`,
  `makestep 1 -1`.
- **kube2/kube3:** chrony, same — but chrony initially refused to select
  kubebase because Ubuntu's
  `/etc/chrony/sources.d/ubuntu-ntp-pools.sources` (NTS `pool … nts
  prefer` entries, unreachable on the isolated net) interfered with source
  selection; fix was to manually set the date from kubebase's epoch, then
  disable the pool file (`ubuntu-ntp-pools.sources.disabled`) and
  `chronyc reload sources`.
- **VMs (kube1/4/5/6):** systemd-timesyncd, `NTP=10.11.175.130` — they
  did NOT follow kubeprox via kvm-clock, so timesyncd was required.
- Kueue admission-wait histogram sum is now +0.7505 s (was −27143 s);
  test Job `clock-test-1` admitted and Complete in 15 s; p50/p95 panels
  will populate with more jobs. The n8n pod clock now matches within 1 s
  (was ~7 h behind), so alert-log timestamps will be correct. No reboots,
  no timezone changes.
- Minor notes: `clock-test-1` is left in the `batch` namespace (Complete)
  as verification evidence; root's known_hosts on kubebase had a stale
  entry for 10.11.175.101 (old baremetal kube1 host key) — **removed
  2026-11-18** (`ssh-keygen -R 10.11.175.101` as root; original kept as
  `known_hosts.old`; verified 0 remaining).

## Hardening audit — 2026-11-17 evening (findings; safe batch applied the same evening)

Read-only audit across kubebase, all 6 workers, and kubeprox (SSH,
listening ports, firewall, K3s RBAC, Grafana, n8n, Proxmox).

**Fixes applied 2026-11-17 evening (all 7 verified live):** H1 — kubeprox
root SSH keys-only (`PermitRootLogin prohibit-password`,
`PasswordAuthentication no`; `sshd -t` valid before restart; key-based
SSH verified working after, password auth refused). H2 —
ClusterRoleBinding `n8n-api-reader` deleted (NotFound confirmed; n8n
still 1/1 Running, UI 200). L1 — alert listener :9001 bound to
10.11.175.130 only (was 0.0.0.0); POST to the isolated IP → 200 and lands
in the log; POST to the LAN IP (10.0.0.206:9001) → refused (000); log
cleaned to 0 lines after testing. L2 — apt-cacher-ng bound to localhost
(`BindAddress: localhost`); now on 127.0.0.1:3142 only, LAN refuses; no
apt client is configured to use it. L3 — old socat :9000 listener
(systemd service `alert-logger.service`, running since Nov 13) stopped
and disabled; :9000 no longer listening; :9001 still works. L5 — rpcbind
disabled on kubeprox (service + socket); :111 no longer listening;
confirmed only the portmapper was registered (no NFS). L7 —
`/home/cy/k3s-airgap/jumpbox-setup.sh` chmod 755 (was `-rwxrwxrwx`, now
`-rwxr-xr-x`). Final verification: all 7 nodes Ready, n8n + Postgres
Running, alert listener works, Node Exporter :9100 200 on all 6 workers,
key-based SSH to kubeprox works. **Explicitly NOT touched:** M1 (Mike
said ignore cy account fixes), H3 (Secrets), M3 (Loki auth), M4
(firewall). No passwords changed, no users created/deleted, no reboots
(only restarts of sshd, alert-listener, apt-cacher-ng, and stops of
alert-logger/rpcbind).

- **High — H1:** kubeprox root SSH with password allowed
  (`PermitRootLogin yes` + `PasswordAuthentication yes`; mitigated —
  kubeprox has no LAN NIC).
- **High — H2:** cluster-admin bound to the WRONG ServiceAccount.
  ClusterRoleBinding `n8n-api-reader` (2026-09-10) grants cluster-admin to
  `default` in `kube-system`, which no pod uses; n8n itself runs as
  `default` in the `n8n` namespace with NO binding — so the grant does
  not serve its original 403-fix purpose. It is a dangling cluster-admin
  grant. (Supersedes the old "n8n ServiceAccount is bound to
  cluster-admin" note — the binding is on the wrong account.)
- **High — H3:** n8n + Postgres credentials are plaintext env vars in the
  Deployment manifests, not Secrets.
- **Medium — M1:** password auth ON for cy on kubebase (reachable from
  the LAN + Tailscale, cy has passwordless sudo; same on kube2/kube3; the
  4 VMs already have it OFF).
- **Medium — M2:** K3s API :6443 exposed on the LAN side (auth required,
  401 for anonymous — good — but the surface is exposed).
- **Medium — M3:** Loki :3100 has no auth and is reachable from the LAN
  (anyone can read/pollute alert logs).
- **Medium — M4:** no host firewall anywhere; kubebase forwards freely
  LAN↔isolated net (the isolated net is protected by routing only — a LAN
  host adding a static route via 10.0.0.206 gets full access).
- **Low — L1:** alert listener :9001 on 0.0.0.0 (LAN-reachable; fake
  alerts possible). **L2:** apt-cacher-ng :3142 on 0.0.0.0. **L3:** old
  socat :9000 listener still running (unused, since Nov 13). **L4:**
  Grafana/Loki/HAProxy run as root on kubebase. **L5:** rpcbind :111 on
  kubeprox. **L6:** no 2FA on the Proxmox web UI. **L7:**
  `/home/cy/k3s-airgap/jumpbox-setup.sh` is world-writable
  (`-rwxrwxrwx`).
- Checked and fine: Grafana default password CHANGED (default login returns 401 — Mike changed it); anonymous K3s API access off (401);
  Docker registry :5000 requires auth; all SSH keys identified (the
  unlabelled key is the root automation key for the nightly backup cron);
  flannel fix confirmed in place; workers clean (only :22, :9100, :10250
  + loopback); n8n UI on the LAN by design (HAProxy :8080 → NodePort
  30678, login required); unattended-upgrades enabled but inert (no
  internet on the isolated side); Node Exporter :9100 not reachable from
  the LAN by default.
- Suggested safe first batch: H1, H2, M1, L1–L3, L5, L7 — applied
  2026-11-17 evening EXCEPT M1, which Mike excluded (cy account fixes
  ignored). H3 (Secrets) and M3/M4 (Loki auth, firewall) are bigger
  changes for after. Full findings in the CHANGELOG (Unreleased, Security
  section).

## Next steps (current as of 2026-11-17)
**Bugs and fixes:** every bug and its fix (including all past ones) is now
kept in a versioned changelog, `homelab/CHANGELOG.md` (also at the repo
root as `CHANGELOG.md`). It follows Keep a Changelog + Semantic Versioning.
Current status: **ALPHA, version 0.2.0-alpha** — in active development, not
feature-complete (Proxmox rebuild complete, Kueue platform installed,
Grafana "Batch compute" dashboard live, **Folding@home folding as of
2026-11-18** (fah-test-2, project 15503; the work server was only
transiently down, not dead — see "2026-11-18 update" above), hardening
safe batch applied, clocks synced, Terraform/AWS starts next week), so
it stays alpha, not beta.
Rule: a new bug goes under `Known issues` with the date; when it is fixed
and verified live, it moves to `Fixed` with the root cause and the fix.
1. **kubeprox rebuild — COMPLETE 2026-11-17 evening.** Proxmox VE **9.2.2** installed on kube1 (now **kubeprox**) from a new USB stick written with BalenaEtcher, UEFI boot via F12 (after a Rufus/DD-mode stick failed with "selected boot device failed" and PXE install proved impossible — the installer initrd has no network drivers, see below). Management **10.11.175.201/24** on the Intel I217-LM (enp0s25) via **vmbr0** (not vmbr1 as planned — Proxmox created vmbr0 as the default bridge), hostname kubeprox; 40 threads, 60 GB RAM free. Proxmox has no internet on the isolated net — updates deferred/offline. **Four VMs built and joined to K3s (all Ubuntu 24.04.5 LTS via cloud-init, all Running):** kube1 VM (VMID 101, 8 vCPU / 16 GB / 96 GB, 10.11.175.101 — takes over the baremetal identity), kube4 (VMID 104, 8 vCPU / 12 GB / 76 GB, 10.11.175.141), kube5 (VMID 105, 8 vCPU / 12 GB / 76 GB, 10.11.175.142), kube6 (VMID 106, 8 vCPU / 12 GB / 76 GB, 10.11.175.143). Totals 32 vCPU / 52 GB / 324 GB (shrunk from the planned 340 GB to fit local-lvm's 338 GB; thin provisioning leaves ~336 GB still available). **Cluster now 7 nodes Ready** (all K3s v1.36.4+k3s1): kubebase + kube1 VM + kube2 + kube3 + kube4/5/6. kube1 joined as a fresh node (old baremetal node object deleted; no uncordon needed). **Node Exporter :9100 returns HTTP 200 on all 6 workers.** n8n + Postgres still Running on kube2. SSH to the VMs works as cy with the hatch key (helpers `~/workspace/kubeprox-ssh.sh`, `~/workspace/vm-ssh.sh`; cloud image `~/workspace/vmbuild/noble-server-cloudimg-amd64.img`). `hosts.ini` now lists all six workers in `k3s_agent`. **Build fixes 2026-11-17:** kubeprox-ssh.sh quoting bug (helper rewritten); Proxmox `local` storage lacked the `images` content type (`pvesm set` fixed it); kube1 node-password conflict (deleted old node object + `kube1.node-password.k3s` secret); kube1 images tarball wiped accidentally (re-copied from kubebase). kube1 cert "not valid before" warning is cosmetic (VM clock skew, left as-is). **PXE history (2026-11-17):** the Proxmox ISO would not boot from a Ventoy USB, so kubebase became the PXE server — dnsmasq 2.92 + Python HTTP on 10.11.175.130:8081 serving boot.ipxe, linux26/initrd, and the full Proxmox VE 9.2 ISO (SHA256 verified). iPXE built from source (BIOS + UEFI). **DHCP history:** dnsmasq started as proxy-DHCP but never sent an offer (tcpdump: zero packets on port 67; the Linksys at 10.11.175.1 answered with an IP but no bootfile — hence "no boot filename received"); it was then switched to a full DHCP server, but that was never verified with a real discover — and on 2026-11-18 evening, after Mike turned off DHCP on the Linksys, testing proved **dnsmasq 2.92 receives DHCPDISCOVERs but never sends an offer** (real dhclient discover from a throwaway macvlan interface + tcpdump on ens4: discovers on the wire, zero replies, before and after a dnsmasq restart). **DHCP is now ISC DHCP server 4.4.3-P1** (`isc-dhcp-server`, enabled, ens4 only, config `/etc/dhcp/dhcpd.conf`, repo copy `pxe/dhcpd.conf`): pool 10.11.175.100–.199/24, 24h leases, router + DNS 10.11.175.1, next-server 10.11.175.130, PXE bootfile matched on vendor class (BIOS → `undionly.kpxe`, UEFI → `ipxe.efi`). Reservations for all six workers (kube1 .101, kube2 .121, kube3 .149, kube4 .141, kube5 .142, kube6 .143); the VM reservations exist so dhcpd can never offer a VM's static IP to a dynamic client. **dnsmasq now serves TFTP only** (DHCP lines commented out in `/etc/dnsmasq-pxe.conf`). **Proof:** kube3 was reconfigured live and got .149 from server 10.11.175.130, node Ready; tcpdump showed the full discover/offer/request/ack exchange. Monitor: `/home/cy/check-dhcp.sh` (repo `scripts/check-dhcp.sh`), daily cron `dhcp-monitor` ~09:47 PT, silent on OK. **UEFI iPXE scripting BROKEN:** on the 7810's UEFI firmware, iPXE.efi fetches autoexec.ipxe ("ok") but never executes it — proven with a diagnostic script (nothing printed, no prompt, just a cursor); **always use legacy/BIOS NIC boot** — undionly.kpxe executes autoexec.ipxe fine. **PXE install of Proxmox does NOT work:** the VE 9.2 installer initrd has **no network drivers** (verified by extraction: zero .ko files under drivers/net/ — no bnx2, e1000e, igb), so `ip a` shows only loopback and the installer ends "no device with valid iso found". A Debian 13 netboot test hit the same wall — the PXE server is proven good; the initrds just cannot bring up a NIC on this hardware. **Install is via USB (BalenaEtcher worked) or DVD.** autoexec.ipxe currently chains to boot-debian.ipxe (the test); boot.ipxe (Proxmox) still exists. **Linksys DHCP is OFF as of 2026-11-18 evening** (Mike, router UI); ISC on kubebase is now the sole DHCP server on the isolated net, monitored daily. Full note: `pxe/README.md` (+ in the repo under `pxe/`). **Pre-checks done 2026-11-17:** kube1 cordoned, n8n/Postgres on kube2, fresh pg_dump 9.4 MB / 132 tables (valid). **Backup script fixed the same day:** it still targeted kube1 even though Postgres moved to kube2 — that is why the Nov 15/16 nightly backups were empty 20-byte files. It now targets kube2, root's automation key is authorized on kube2, and the nightly cron works again.
2. **Hardware scan + upgrades — scanned 2026-11-17.** kube1 (now the Proxmox host **kubeprox** — rebuild complete 2026-11-17): 40 threads / 60 GB, Quadro K620 (2 GB, 45W, no driver installed — idle), 3 NICs mapped. kube2/kube3: 4 CPU / 3 GB RAM each, Intel HD 630 only (no discrete GPU), 238 GB SSD. **Secondary inter-node network — IPs ASSIGNED 2026-11-17 evening (see "Folding@home infra" above):** kube1 has 2 ports (Broadcom, enp11s0f0/f1), kube2/kube3 have 3 each (Intel I350, enp1s0f1/2/3) — all cabled to a switch, all links UP. Static IPs on **10.11.176.0/24** (.176.1–.176.6, vmbr2 on kubeprox at .176.201), persistent via netplan; no gateway on the secondary interfaces. Full-mesh ping 0% loss. **Low-power GPU options** (≤75W, slot-powered): Tesla T4 (70W, 16 GB) or RTX A2000 (70W, 6/12 GB) are the meaningful upgrades; keep the K620 for now if the goal is just to have a GPU (install the driver first). Full note: `homelab/hardware-scan-and-upgrades.md` (+ in the repo under `docs/`).
3. **Public demo — LIVE 2026-11-17 ~02:30 PST.** https://demolab.adhdsystems.com/ is up (200, correct page, status.json + style.css 200). **Restyled ~03:10 PST:** dark theme, cool colors (Tron-inspired). Forgejo URL removed from the public page (repo mentioned, no link — Mike does not want a potential employer seeing the self-hosted Forgejo URL right away). **Privacy (2026-11-17):** no PII or specific locations on the public page — "Salinas" was removed (it said "TrueNAS SCALE VM on the Salinas NAS"); the page now says "TrueNAS SCALE VM. Dual-homed by design:". Verified live, zero matches. Logged in the CHANGELOG. **GitHub mirror — DONE 2026-11-27** (https://github.com/cymike/homelab, 177 files, sanitized, CI green). **Restyled again 2026-11-17 evening (synthwave):** whole page outrun/synthwave (deep purple-black #0d0221, hot pink #ff2a6d, neon pink #ff71ce, yellow #f9c74f, cyan #01cdfe); diagram moved FIRST, simplified, animation dialed up (thick yellow dashes + pulse dots); diagram in a sunset-gradient panel to stand out. **Factual refresh 2026-11-17 evening:** secondary network now LIVE (not "planned"), Kueue/Batch compute + F@H data-path-ready added, status.json snapshot 21:10 PST; synthwave theme + animation untouched. **Mike has notes/tweaks for the demolab page — deferred to next week, do not chase.** Color direction (2026-11-17 22:35 PST): page colors should be more like the synthwave reference image he sent (hot magenta sun, deep purple/blue, cyan outlines/road; no yellow/orange) — reference `homelab/demolab-color-reference.png`, running list `homelab/demolab-tweaks-pending.md`.
4. **Kueue batch compute — platform INSTALLED 2026-11-17 evening, verified.** Kueue **v0.20.6** (`kueue-system` namespace, controller pod 1/1 Running on kube1, `imagePullPolicy` changed Always → IfNotPresent for the air gap), **kube-state-metrics v2.20.0** (`monitoring` namespace, pod 1/1 Running on kube4), **Prometheus v3.16.0** (`monitoring`, pod 1/1 Running on kube6, 10 Gi local-path PVC Bound, NodePort **30090** — Grafana on the kubebase host can reach it at any worker IP:30090; retention **15 days + 8 GB size cap**). Queues: ResourceFlavor `cpu-workers` (nodeLabels `batch-eligible=true` on kube1/kube3/kube4/kube5/kube6 — kube2 deliberately excluded so batch work can never starve n8n + Postgres), ClusterQueue `batch` quota **34 CPU / 46 Gi** (the 5 eligible nodes' allocatable is 36 CPU / ~49.5 Gi, leaving headroom), queueing BestEffortFIFO, LocalQueue `batch` in namespace `batch`; at rest 0 pending, 0 admitted. **Benchmark Job `prime-benchmark-1` proved admission:** python:3.13-alpine, ~2 min prime-sieve CPU burn, 2 CPU / 512 Mi — admitted ~5 s after submission, ran, Complete 1/1 in 2m5s (3884 sieve passes in 120.0s, primes counted 578455772). Prometheus scraping verified (kueue, kube-state-metrics, node-exporter x6, prometheus targets all up; `kueue_admitted_workloads_total`, `kueue_pending_workloads`, `kube_job_status_succeeded{job_name="prime-benchmark-1"} = 1` confirmed). **Deviation from the design doc:** Prometheus runs in-cluster, not as a host service on kubebase — the kubebase host cannot reach ClusterIPs, and Kueue's :8443/metrics needs a service-account bearer token; both are trivial in-cluster and awkward on the host. **Flannel fix (2026-11-17, found by this install):** kubebase's flannel public IP was 10.0.0.206 (the LAN side), so return traffic from worker pods to kubebase pods went to the intentionally-unreachable LAN address and the Kueue mutating webhook timed out on every create — NO pods could be created at all while it was broken (NodePort traffic had masked it, since kube-proxy masquerades the source to the node IP; same class of bug as the Objective A node-ip fix). Fix: added `flannel-iface: ens4` to `/etc/rancher/k3s/config.yaml` on kubebase, restarted k3s (API back in ~10 s); verified kubebase flannel-ip is now 10.11.175.130 and the webhook responds. n8n + Postgres untouched, still Running on kube2. **Folding@home client — INSTALLED 2026-11-17 evening; FOLDING as of
2026-11-18** (see "Folding@home client" above): fah-test-2 on kube4,
project 15503, full 2 cores — **CORRECTION: the work server
129.32.209.200 was only transiently down, not dead**. The 2080 feed is
deferred ~1 month. **Grafana Prometheus datasource + "Batch compute"
dashboard — DONE 2026-11-17 evening, 17 panels as of 2026-11-18** (see
the dashboard section above). Manifests in the repo under `kueue/` (+
`/home/cy/kueue/` on kubebase). Full note:
`homelab/kueue-batch-compute-design.md` (+ in the repo under `docs/`).
5. **Terraform + AWS — starts next week** (Mike, 2026-11-17). The cloud/IaC gap for the SRE/DevOps job goal (the homelab is on-prem Ansible + git; postings want Terraform + a cloud, AWS most requested). Not started yet.
6. **Grid Scheduler — evaluated 2026-11-17, verdict SKIP.** The linked project (Open Grid Scheduler) is dead (last release 2011.11p1); the live fork (Open Cluster Scheduler 9.1) is the wrong shape for a 3–6 node K3s cluster (a second, uncoordinated scheduler that would over-commit the same nodes). Use K3s Jobs/CronJobs; if queueing ever becomes a real need, add Kueue (Kubernetes-native). Full note: `homelab/grid-scheduler-evaluation.md` (+ in the repo under `docs/`).
7. **Hardening — AUDITED 2026-11-17 evening; safe batch APPLIED the same evening.** Read-only audit found 3 High (kubeprox root SSH + password; cluster-admin bound to the wrong ServiceAccount — `n8n-api-reader` grants it to `default` in kube-system, which no pod uses; n8n + Postgres credentials plaintext env, not Secrets), 4 Medium (password auth for cy on kubebase/kube2/kube3; K3s API :6443 on the LAN side; Loki :3100 no auth, LAN-reachable; no host firewall, kubebase forwards freely), 7 Low. Safe batch applied + verified live: H1, H2, L1, L2, L3, L5, L7. NOT touched: M1 (Mike said ignore cy account fixes), H3 (Secrets), M3 (Loki auth), M4 (firewall) — bigger changes, Mike's call. Full findings in the "Hardening audit" section above + CHANGELOG Security section. **Backup-failure alerting — BUILT + EMAIL LIVE 2026-11-18** (see "Backups" above): failures alert to the cluster log AND by email to shiny@adhdsystems.com via msmtp; the shiny mailbox is checked every morning ~09:42 PT by the `shiny-mailbox-backup-check` cron (first run 2026-11-19).

## Parked for later

- **Grid Scheduler** — evaluated 2026-11-17, verdict SKIP (see "Next steps" #3 and `homelab/grid-scheduler-evaluation.md`). The linked project is dead; the live fork is the wrong shape for this cluster. Revisit only if a dedicated, non-K3s compute pool appears.

## n8n login recovery (fixed 2026-11-16)

The n8n UI owner password was never in the Gemini report and is hashed in Postgres — it can't be read back. Don't confuse it with the `n8n_admin` Postgres user password; that's a different credential.

If "Forgot password" on the login page says email isn't set up, SMTP isn't configured and the web reset can't work. The recovery is the n8n CLI, run inside the pod:

```bash
kubectl get pods -n n8n
kubectl exec -it <n8n-pod> -n n8n -- n8n user-management:reset
kubectl delete pod -n n8n <n8n-pod>   # let the deployment recreate it
```

Then open the UI fresh and complete the owner setup wizard with a new password. The reset removes user accounts but keeps workflows, credentials, and execution history intact. Before doing it, worth one check of your own records — the n8n manifest/values or `kubectl get secrets -n n8n` — in case the login was set up with basic-auth env vars instead of an owner account.

2026-11-16 attempt — two gotchas, reset did NOT run:
- `kubectl exec` failed with `502 Bad Gateway` dialing kube1 (10.11.175.101:10250) — the API server proxy couldn't reach kube1's kubelet. Same flaky "broken control proxy" the backup script works around via SSH. Check `kubectl get nodes` / kubelet status on kube1 first; if k3s-agent is hung again, the known fix is `killall -9 k3s-agent k3s` (registry item 7) or `systemctl restart k3s-agent`.
- The command was also missing the binary: it's `-- n8n user-management:reset`, not `-- user-management:reset`.
- The pod was deleted before the reset ran, so the replacement pod still has the old owner login. Re-run the exec (corrected) against the NEW pod name once it's Running.
- Second attempt (new pod n8n-7fb7cdb68-mp7bf, corrected command) failed with the same 502 — kubelet on kube1 still unreachable via the proxy. Fallback if the kubelet stays down: SSH to kube1 and run the reset with crictl directly, bypassing the API proxy the same way the backup script does: `crictl ps | grep n8n`, then `crictl exec -it <container-id> n8n user-management:reset`.
- Diagnostics 2026-11-16 (K3s v1.36.4+k3s1, nodes 72d old): all nodes Ready; n8n pod 1/1 Running on kube1 (10.42.4.38). Kubelet on kube1 is ALIVE — `curl https://10.11.175.101:10250/healthz` returns "Unauthorized" (expected without auth). k3s-agent is running (since Nov 15 17:42 UTC, containerd + shims alive) — NOT hung. The real fault is the agent's remotedialer tunnel to `wss://10.0.0.206:6443`: `dial tcp 10.0.0.206:6443: connect: network is unreachable`. That's the tunnel `kubectl exec` needs, hence the 502. "Network is unreachable" means kube1 has no route to 10.0.0.206 — check `ip route get 10.0.0.206` and `ping 10.0.0.206` from kube1, and what server URL the agent joined with (`systemctl cat k3s-agent`, `/etc/rancher/k3s/config.yaml`). Node stays Ready, so this may flap — retrying the exec once is cheap.
- **FIXED 2026-11-16 (Lytria, live via SSH):** tunnel + move done. Tunnel: `/etc/rancher/k3s/config.yaml` on kubebase now sets `node-ip: 10.11.175.130`; k3s restarted, kubebase INTERNAL-IP is 10.11.175.130, `kubectl exec` verified working on kube1/kube2/kube3 (no agent restarts needed). Move: kube1 cordoned (SchedulingDisabled, stays that way until the Proxmox rebuild), kube3 uncordoned. n8n + Postgres moved to **kube2** with a `nodeSelector: kubernetes.io/hostname: kube2` on both Deployments (scheduler first tried kubebase, so the pin is explicit). Postgres: fresh pg_dump taken + verified (131 COPYs), Deployment scaled to 0, PVC deleted/recreated, pod rebuilt on kube2, dump restored (RESTORE_EXIT:0, 131 tables, 1 workflow + 1 credential preserved, user table post-reset state, setup screen still shows). n8n: PVC recreated fresh on kube2 (encryption key is an env var, not in the volume, so nothing lost), pod Running on kube2, UI HTTP 200 with owner setup screen. The Traefik svclb DaemonSet pod reappeared on kube1 after deletion (DaemonSet ignores the cordon) — harmless, dies with the rebuild. Node Exporter :9100 returns 200 on all three workers. **Workflow import 2026-11-16:** owner account created by Mike; workflow imported via `n8n import:workflow` inside the pod (id SMCnSplrEE372Rp1, "Storage capacity tracking", inactive, role workflow:owner). Two gotchas: the prepared JSON had no top-level `id` (first attempt failed on a null-id constraint, and the --userId attempt failed with a misleading credential error) — fixed by adding a generated id, and the saved JSON in the workspace now carries that id so re-imports work. Remaining for Objective A: execute once in the UI to confirm per-mountpoint items, wire the TRUE/"Format alert" output into the existing alert path, flip Active. **Alert path wired 2026-11-16:** the old socat listener on kubebase:9000 (alive since Nov 13, `socat -u TCP4-LISTEN:9000,fork,reuseaddr - | sed -u -n '/^{/p' >> /var/log/cluster_alerts.log`) was dormant — log empty since Sep 11, old workflow's form-encoded body never matched the `{`-line filter and its CRITICAL branch likely never fired. Verified live: raw JSON line + curl POST both land in the log (each send must end with a newline or entries concatenate). New node "Send alert to log" (HTTP POST to http://10.11.175.130:9000, raw JSON body + trailing newline, 3s timeout, Continue on Fail — socat never sends an HTTP response, so the node waits out the timeout then continues) added after "Format alert"; re-imported in place (12 nodes, still inactive, still owned by Mike). Re-import gotcha: `import:workflow --userId` fails on an existing workflow with a misleading "credential already owned" error — use no --userId for updates. **ROOT CAUSE — CLI import does not publish (2026-11-16):** scheduled runs never fired — not a tab problem, not the send node. The n8n server's startup index reported "0 draft workflows, 0 published workflows" and `workflow_published_version` has 0 rows: the CLI import writes `workflow_entity` but creates no published version (`activeVersionId` stays NULL), so the scheduler has nothing to execute. Raw `UPDATE ... SET active=true` + restart also failed — the flag alone doesn't publish. Manual UI executions work because the editor sends the workflow definition directly, bypassing versioning. **Fix: activate ONLY via the UI (or the public API with an API key) — flipping Active publishes the current version.** This also explains the old "My workflow": never published either, so its hourly trigger never ran on schedule — that's why the socat log was empty since Sep 11 (not just the form-encoding issue). Rule: after any CLI import, refresh the tab, confirm the node count, then activate in the UI. Side note: kube2/n8n pod clock runs ~7h behind kubebase (DB/log timestamps lag real time by ~7h) — doesn't affect the 5-min interval, but timestamps in n8n look wrong. (FIXED 2026-11-17 evening — clocks synced; see "Clock sync" below.) This is a log, not a notification — phone/email alert needs a kubebase relay or a pod egress exception (air-gap decision, Mike's call). n8n logs show only air-gap DNS noise (api.n8n.io / Rudder unreachable) — expected, not an error. Flags: pg_dump backups Nov 15 + Nov 16 were empty (20-byte gzips) — script fails silently when the dump errors; Nov 17 midnight + fresh run both good. DB password + n8n encryption key are plaintext env values in the Deployment manifests (not Secrets) — small hardening item for later. Pre-existing cosmetic log spam: kubelet "failed to validate secondaryNodeIP" for a stale IPv6 address every 10s on kubebase.
- **Design review 2026-11-16 (Mike's correction, verified live):** kubebase is dual-homed BY DESIGN to air-gap the nodes from the NAS — ens3 10.0.0.206/24 (LAN/NAS/public side) + ens4 10.11.175.130/24 (isolated side), IP forwarding ON. Isolated net is /24 (confirmed from live interface config on kubebase + kube1, despite Mike not remembering the range). Workers live only on the isolated net; their gateway 10.11.175.1 does NOT route to the LAN — the .206 address is intentionally unreachable from workers. The node-ip fix is compatible: it only changes which address K3s advertises, no routing/firewall change, .206 keeps serving NAS/public (HAProxy, SSH) unchanged, workers still can't reach the LAN. **kube1 rebuild:** kube1 baremetal will be wiped and reinstalled as Proxmox host **kubeprox**, with kube1 as a VM on it plus kube4/5/6 VMs (cluster 3→6 workers). Per-node kube1 fixes are throwaway; the server-side node-ip fix is the durable one and makes the future kube1 VM + kube4/5/6 join cleanly. FLAG for the rebuild: n8n + Postgres currently run ON kube1 and Postgres's 20Gi local-path volume lives on kube1's disk — the daily pg_dump backups on kubebase (/home/cy/k3s-backups/) are the safety net, but the move needs a plan before the wipe.

### Objective A: Baremetal storage capacity tracking in n8n — COMPLETE 2026-11-17, see "Objective A — complete" above.
- Deploy Node Exporter (or a small custom scraper) on each baremetal node via Ansible, to report true host disk state.
- Add a parallel branch to the active n8n workflow: scrape storage data, calculate remaining capacity, pass anomalies through the same If-filter nodes used for memory/reachability.

### Objective B: Grafana + Loki + Promtail monitoring stack — COMPLETE 2026-11-17, see "Objective B — complete" above. (Promtail was replaced by Grafana Alloy — Promtail is EOL and no longer ships with Loki 3.7.x.)
- Deploy the whole stack on the **kubebase VM**, not on the workers, so no worker resources are used and the dashboards are reachable from the workstation browser on the public interface (10.0.0.206).
- Promtail on kubebase tails `/var/log/cluster_alerts.log` in real time, extracts JSON fields (timestamp, host, value, metrics), and ships them to Loki; Grafana visualizes from Loki.
- This turns the raw log file into graphs/trends; it does not by itself add host disk metrics — that's Objective A.

## Before running the next playbook

- Confirm the full K3s API address (report truncated it).
- Confirm the HAProxy config and the backup cron/dump recency on kubebase.
- Confirm which worker hosts the live n8n/Postgres pods today (the report names kube1 for backups and for the old config delete; don't assume it hasn't moved).
- Keep the air-gap image flow in mind: any new image (Node Exporter, Grafana, Loki, Promtail) needs the tar-copy + `ctr` inject path, not a registry push or a direct pull from the workers.
- Ansible invocation on this lab: `ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i hosts.ini <playbook> --become-method=su -K` — privilege escalation is via `su` (root password prompt), not sudo.
