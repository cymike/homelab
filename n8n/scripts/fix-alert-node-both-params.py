#!/usr/bin/env python3
"""Set the send node body using BOTH parameter styles.

The old UI-created workflow (v4.5) stores body fields as
  "bodyParameters": {"parameters": [{name, value}, ...]}
while the v4.2 definition uses
  "bodyParametersUi": {"parameter": [{name, value}, ...]}
Set both so whichever the running node reads gets the real alert fields.
Values are the $json expressions again (static test proved the node ignores
body params entirely; this tests whether the v4.5-style name is the one
it actually reads).
"""
import json
import os

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

fields = [
    ("alert", "={{ $json.alert }}"),
    ("host", "={{ $json.host }}"),
    ("mountpoint", "={{ $json.mountpoint }}"),
    ("freePct", "={{ $json.freePct }}"),
    ("availGb", "={{ $json.availGb }}"),
    ("sizeGb", "={{ $json.sizeGb }}"),
    ("time", "={{ $now.toISO() }}"),
]

for node in d["nodes"]:
    if node.get("name") == "Send alert to log":
        node["parameters"] = {
            "method": "POST",
            "url": "http://10.11.175.130:9001",
            "sendBody": True,
            "bodyContentType": "json",
            "jsonParameters": False,
            "bodyParameters": {
                "parameters": [
                    {"name": name, "value": value} for name, value in fields
                ]
            },
            "bodyParametersUi": {
                "parameter": [
                    {"name": name, "value": value} for name, value in fields
                ]
            },
            "options": {"timeout": 3000},
        }
        print("updated node:", node["name"])

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
