# Objective A: baremetal storage-capacity tracking in n8n

Chosen 2026-10-29 (Objective A first; Grafana/Loki/Promtail stack deferred).

Two halves: (1) get Node Exporter onto kube1-3, (2) add the storage branch to n8n.

## 1. Deploy Node Exporter (air-gap flow)

On **kubebase** (it has the public-side interface):

```bash
mkdir -p /home/cy/k3s-airgap && cd /home/cy/k3s-airgap
wget https://github.com/prometheus/node_exporter/releases/download/v1.12.1/node_exporter-1.12.1.linux-amd64.tar.gz
```

Check https://github.com/prometheus/node_exporter/releases for the newest tag and
match `node_exporter_version` in the playbook to what you downloaded.

Run from kubebase with your existing inventory (remember the earlier lesson:
always pass `-i hosts.ini`; `become: true` is already in the play). This lab
escalates via `su`, not sudo, so use the same invocation Gemini had you use
for the backups playbook:

```bash
ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i hosts.ini node_exporter.yml --become-method=su -K
```

- `ANSIBLE_HOST_KEY_CHECKING=False` — skips the host-key prompt for lab nodes
  that get rebuilt (fine on the isolated lab; don't use it against untrusted hosts).
- `--become-method=su` — escalate with `su` instead of the default `sudo`.
- `-K` — prompts for the become (root) password up front.

The playbook targets the `k3s_agent` group by default (your workers:
10.11.175.101, .121, .149). If that ever changes, pass
`-e node_exporter_hosts=<your_group>`.

What it does per worker: dedicated `node_exporter` user, binary to
`/usr/local/bin`, systemd unit listening on `:9100`, enabled at boot, and a
verify step that `http://localhost:9100/metrics` returns 200.

Sanity check from kubebase afterward (isolated link):

```bash
curl -s http://<kube1-ip>:9100/metrics | grep node_filesystem_avail_bytes | head -3
```

## 2. Import the n8n workflow

File: `n8n-storage-workflow.json` — **live since 2026-11-17** (Active, threshold 10, "Send alert to log" posts to the Python listener on kubebase :9001, which writes `/var/log/cluster_alerts.log`).

In n8n: Workflows → ⋯ menu → Import from File → select the JSON.

Then:
1. The three worker IPs are already filled in and tagged kube1/2/3 in inventory
   order: kube1 = 10.11.175.101, kube2 = 10.11.175.121, kube3 = 10.11.175.149.
2. Wire the **TRUE** output of "Below threshold?" (via "Format alert") into your
   existing alert / If-filter path — that's the parallel branch Gemini described.
3. Adjust `THRESHOLD_PCT` at the top of the "Parse filesystem metrics" Code node
   (default 10) and the 5-minute schedule if you want a different cadence.
4. Execute once manually to confirm each worker returns metrics before activating.

## Defaults (all adjustable)

- Poll every 5 minutes.
- Alert when a filesystem drops below **10% free**.
- Tracks all local filesystems except tmpfs, overlay, squashfs, aufs, devtmpfs, nsfs.
- Output items carry: host, device, mountpoint, fstype, sizeGb, availGb, freePct, belowThreshold.

## Objective B — done 2026-11-17

Grafana 13.3.0 + Loki 3.7.9 + Grafana Alloy 1.21.3, all as host systemd services on kubebase (not K3s pods). Grafana at http://10.0.0.206:3000. Alloy tails `/var/log/cluster_alerts.log` into Loki; dashboard "Cluster disk alerts" (Homelab folder) shows alerts, lowest free %, and free % by host/mountpoint. Files in this folder: `loki.yaml`, `config.alloy`, `loki.service`, `alloy.service`, `grafana.service`, `grafana/` (grafana.ini + provisioning). Promtail was skipped — EOL March 2026, dropped from Loki 3.7.x; Alloy is its official replacement. Binaries: download on a machine with internet, transfer to kubebase with `~/workspace/kubebase-scp.sh` (kubebase has no internet); Grafana is ~482 MB, the tunnel runs ~1.3 MB/s, allow ~10 min.

## Notes

- Node Exporter runs as a **host systemd service**, not a K3s pod — deliberate,
  so disk metrics survive even if the cluster is unhappy, and it costs the
  workers nothing beyond one tiny binary.
- n8n runs in-cluster on the workers, so it reaches the workers' `:9100` over
  the isolated subnet with no extra routing.
- The workflow JSON was written against common n8n node versions; if your n8n
  build complains on import, the README recipe above lets you rebuild the same
  branch by hand in the canvas (trigger → 3× HTTP → tag → Code → If → alert).

## Gotchas found 2026-11-17 (CLI import vs. this n8n version)

- The HTTP Request node's body must be set via **`bodyParameters: {parameters: [{name, value}]}`** (v4.5-style). `bodyParametersUi`, the top-level `body`, and `bodyParametersJson` are all ignored and the node sends `{"":""}`. Use `bodyContentType: "json"`, `jsonParameters: false`.
- The Set node's fields must be set via **`fields.values`** (entries `{name, type: 'stringValue', stringValue: ...}`) plus `mode: 'manual'`. The legacy `assignments` parameter is ignored (tags/alert never set).
- Each CLI import creates a **new** workflow version and **deactivates** the workflow; trigger executions run the **latest** version, not `activeVersionId`. After import, re-activate (`active=true`, `activeVersionId` = newest) and restart n8n.
- The alert listener is the Python service on kubebase **:9001** (`alert-listener.py` + `alert-listener.service`), not the old socat :9000 (never answers, sed concatenates lines).
