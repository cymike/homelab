# Monitoring — Grafana + Loki + Alloy (Objective B)

Log aggregation + visualization for the disk alerts. All three run as
host systemd services on **kubebase** (not in K3s), so no worker
resources are used and the dashboards are reachable from the workstation
browser on the public interface (10.0.0.206).

- **Grafana 13.3.0** (OSS) — `/opt/grafana`, http://10.0.0.206:3000.
  Default login is the Grafana default; it forces a password change on first login.
- **Loki 3.7.9** — `/usr/local/bin/loki`, :3100. Filesystem storage,
  TSDB schema v13, `auth_enabled: false`, replication factor 1.
- **Grafana Alloy 1.21.3** — `/usr/local/bin/alloy`, UI on 127.0.0.1:12345.
  Tails `/var/log/cluster_alerts.log`, parses each JSON line, labels
  `host` + `mountpoint`, pushes to Loki.

Promtail was deliberately NOT used: it went end-of-life in March 2026
and is no longer shipped with Loki 3.7.x. Alloy is Grafana's official
replacement and does the same job.

## Files

- `loki.yaml` → `/etc/loki/loki.yaml`
- `config.alloy` → `/etc/alloy/config.alloy`
- `grafana.ini` → `/etc/grafana/grafana.ini`
- `loki.service`, `alloy.service`, `grafana.service` → `/etc/systemd/system/`
- `grafana/provisioning/` → `/etc/grafana/provisioning/` (Loki datasource
  + "Cluster disk alerts" dashboard)

## Install / upgrade (kubebase has no internet)

Download on a machine with internet, transfer with
`scripts/kubebase-scp.sh`, then on kubebase:

```bash
# Loki + Alloy (zips):
python3 -m zipfile -e loki-linux-amd64.zip /tmp/loki-x
sudo install -m 0755 /tmp/loki-x/loki-linux-amd64 /usr/local/bin/loki
python3 -m zipfile -e alloy-linux-amd64.zip /tmp/alloy-x
sudo install -m 0755 /tmp/alloy-x/alloy-linux-amd64 /usr/local/bin/alloy
# Grafana (tarball, ~482 MB):
sudo rm -rf /opt/grafana
sudo tar -xzf grafana-13.3.0.linux-amd64.tar.gz -C /opt
sudo mv /opt/grafana-13.3.0 /opt/grafana
# Configs + units, then:
sudo mkdir -p /etc/loki /etc/alloy /etc/grafana /var/lib/loki /var/lib/alloy /var/lib/grafana /var/log/grafana
sudo cp loki.yaml /etc/loki/; sudo cp config.alloy /etc/alloy/
sudo cp grafana.ini /etc/grafana/; sudo cp -r grafana/provisioning /etc/grafana/
sudo cp loki.service alloy.service grafana.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now loki alloy grafana
```

The tunnel runs ~1.3 MB/s, so the Grafana transfer takes ~10 min. Allow
time for Grafana's first-run DB migrations (~2 min) before the login page
answers.

## Verify

```bash
curl -s http://localhost:3100/ready            # Loki: "ready"
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/login   # Grafana: 200
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:12345/        # Alloy UI: 200
# Data flow: post a test line to the :9001 listener, then query Loki:
#   curl 'http://localhost:3100/loki/api/v1/query_range?query={job="cluster_alerts"}&start=...&end=...&limit=5'
```

The dashboard's four panels (alerts-in-24h, lowest free %, free % by
host/mountpoint, recent alert lines) were verified working through
Grafana's API on 2026-11-17. Note: the alert log only records a line when
a filesystem drops below 10% free, so an empty dashboard means no alerts
— that's correct. Continuous disk-usage trends would need Prometheus;
that's a future step, not Objective B.
