# n8n — "Storage capacity tracking" workflow

The Objective A workflow. Polls Node Exporter on kube1–3 every 5 minutes,
alerts when a filesystem drops below 10% free, and POSTs the alert to the
kubebase :9001 listener.

## Files

- `n8n-storage-workflow.json` — the live workflow (id `SMCnSplrEE372Rp1`).
  12 nodes: schedule trigger → 3× HTTP (kube1/2/3 :9100/metrics) → tag
  nodes → "Parse filesystem metrics" Code node (`THRESHOLD_PCT = 10`) →
  "Below threshold?" If → TRUE: "Format alert" (Set) → "Send alert to log"
  (HTTP POST to http://10.11.175.130:9001); FALSE: "OK - nothing to do".
- `scripts/` — one-off fix scripts from the 2026-11-16/17 debugging.
  Kept for the record; the JSON is the current state, not the scripts.

## Update procedure (the one that works)

Each `n8n import:workflow` creates a NEW `workflow_history` version and
deactivates the workflow, and trigger executions run the LATEST imported
version (not `activeVersionId`). So after editing the JSON:

1. Copy the JSON into the n8n pod:
   `kubectl cp n8n-storage-workflow.json n8n/<pod>:/tmp/n8n-storage-workflow.json`
2. Import: `kubectl exec -n n8n <pod> -- n8n import:workflow --input=/tmp/n8n-storage-workflow.json`
   (Do NOT use `--userId` on a re-import — it fails with a misleading
   "credential already owned" error.)
3. Activate the newest version:
   `UPDATE workflow_entity SET active=true, "activeVersionId"=<newest workflow_history versionId> WHERE id='SMCnSplrEE372Rp1';`
4. Restart n8n: `kubectl rollout restart deploy/n8n -n n8n`, wait ~6 min,
   verify executions succeed and the alert log behaves as expected.

## Gotchas (learned the hard way, 2026-11-16/17)

- This n8n's HTTP Request node builds its JSON body from **`bodyParameters`
  `{parameters: [{name, value}]}`** (v4.5-style, plural inner key).
  `bodyParametersUi`, the top-level `body`, and `bodyParametersJson` are
  all ignored — every one of those modes sent the body `{"":""}`.
  Use `bodyContentType: "json"`, `jsonParameters: false`.
- The Set node (typeVersion 3.2) reads **`fields.values`** (entries
  `{name, type: 'stringValue', stringValue: ...}`) plus `mode: 'manual'`.
  The legacy `assignments` parameter is ignored (tags/alert never set).
- The workflow JSON needs a top-level `id`, or the import fails on a
  null-id constraint.
- Refresh/close the workflow tab in the UI after any CLI import before
  editing there — a stale open tab can silently overwrite the import.

Full root-cause write-up: `docs/homelab.md`, "Objective A — complete 2026-11-17".
