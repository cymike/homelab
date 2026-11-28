#!/usr/bin/env python3
"""Add a 'Send alert to log' HTTP Request node after 'Format alert'
in the storage-capacity workflow, wiring the TRUE branch to the
socat listener on kubebase:9000 (appends JSON lines to
/var/log/cluster_alerts.log)."""
import json
import os
import uuid

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

body_expr = (
    "={{ JSON.stringify({ alert: $json.alert, host: $json.host, "
    "mountpoint: $json.mountpoint, freePct: $json.freePct, "
    "availGb: $json.availGb, sizeGb: $json.sizeGb, "
    "time: $now.toISO() }) + '\\n' }}"
)

node = {
    "id": str(uuid.uuid4()),
    "name": "Send alert to log",
    "type": "n8n-nodes-base.httpRequest",
    "typeVersion": 4.2,
    "position": [1540, 200],
    "continueOnFail": True,
    "parameters": {
        "method": "POST",
        "url": "http://10.11.175.130:9000",
        "sendBody": True,
        "bodyContentType": "raw",
        "body": body_expr,
        "options": {"timeout": 3000},
    },
}

d["nodes"].append(node)
d["connections"]["Format alert"] = {
    "main": [[{"index": 0, "node": "Send alert to log", "type": "main"}]]
}

with open(PATH, "w") as f:
    json.dump(d, f)

print("nodes:", len(d["nodes"]))
print("new node id:", node["id"])
print("workflow id:", d.get("id"))
print("Format alert now points to:", d["connections"]["Format alert"])
