# Alerting — the :9001 listener

A small Python HTTP server on kubebase that receives alert POSTs from the
n8n storage workflow and writes them to the alert log. It replaced the
old socat :9000 listener, which never sent an HTTP response and whose
`sed` filter concatenated log lines.

## Files

- `alert-listener.py` → `/home/cy/alert-listener.py` (runs as root)
- `alert-listener.service` → `/etc/systemd/system/alert-listener.service`

## Behavior

- Listens on 0.0.0.0:9001. On POST (any path) it appends the request body
  as ONE clean line to `/var/log/cluster_alerts.log` and returns 200 "OK"
  immediately.
- It also appends a full raw-request record (method, path, headers, body
  as JSON) to `/var/log/cluster_alerts_debug.log` — that debug log is what
  cracked the n8n body bug (it showed the node was sending `{"":""}`).
- The log file is root:adm; `cy` is in the adm group, so
  `tail -f /var/log/cluster_alerts.log` works as cy.

## Install

```bash
sudo cp alert-listener.py /home/cy/alert-listener.py
sudo cp alert-listener.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now alert-listener
```

## Verify

```bash
curl -s -X POST http://10.11.175.130:9001/ -H 'Content-Type: application/json' \
  -d '{"alert":"TEST","host":"test","mountpoint":"/test","freePct":42.5,"availGb":10.0,"sizeGb":23.5,"time":"2026-11-17T01:40:00-05:00"}'
# → OK, and the line appears in /var/log/cluster_alerts.log
```

## Alert line format

```json
{"alert":"LOW DISK on kube1 /: 91.04% free (446.07 GB of 490 GB)","host":"kube1","mountpoint":"/","freePct":91.04,"availGb":446.07,"sizeGb":490,"time":"2026-11-16T20:20:28.316-05:00"}
```

The `time` field carries a -05:00 offset (the n8n pod clock runs ~7h
behind kubebase); it does not affect the 5-minute poll interval. Loki
uses ingestion time for these entries, so the offset is cosmetic.
