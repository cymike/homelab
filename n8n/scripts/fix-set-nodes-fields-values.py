#!/usr/bin/env python3
"""Fix the Set nodes (tag kube1/2/3 + Format alert) to the fields.values
structure that SetV2 (typeVersion 3.2) actually reads.

Root cause: SetV2 manual mode reads getNodeParameter('fields.values'),
NOT the legacy 'assignments' parameter the nodes were storing. With no
'fields', it set nothing, so Parse saw host='unknown' and the send node
saw no $json.alert. Also sets mode='manual' explicitly.
Threshold stays 99 for this verification cycle; reset to 10 after.
"""
import json
import os

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

ALERT_EXPR = (
    "={{ 'LOW DISK on ' + $json.host + ' ' + $json.mountpoint + ': ' "
    "+ $json.freePct + '% free (' + $json.availGb + ' GB of ' "
    "+ $json.sizeGb + ' GB)' }}"
)

for node in d["nodes"]:
    name = node.get("name")
    if name in ("tag kube1", "tag kube2", "tag kube3"):
        host = name.split()[-1]  # kube1 / kube2 / kube3
        node["parameters"] = {
            "mode": "manual",
            "fields": {
                "values": [
                    {"name": "host", "type": "stringValue", "stringValue": host}
                ]
            },
            "includeOtherFields": True,
            "options": {},
        }
        print("updated:", name, "-> host", host)
    elif name == "Format alert":
        node["parameters"] = {
            "mode": "manual",
            "fields": {
                "values": [
                    {"name": "alert", "type": "stringValue", "stringValue": ALERT_EXPR}
                ]
            },
            "includeOtherFields": True,
            "options": {},
        }
        print("updated: Format alert")

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
