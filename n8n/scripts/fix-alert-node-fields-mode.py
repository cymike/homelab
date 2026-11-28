#!/usr/bin/env python3
"""Switch the 'Send alert to log' node to FIELDS mode (bodyParametersUi).

Both RAW and JSON body modes sent {"":""} in this n8n version, so use the
UI branch instead: jsonParameters=false + explicit bodyParametersUi
name/value pairs. The execute code builds requestOptions.body from those
pairs directly, which is the node's most native JSON-body path.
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
            "bodyParametersUi": {
                "parameter": [
                    {"name": name, "value": value} for name, value in fields
                ]
            },
            "options": {"timeout": 3000},
        }
        print("updated node:", node["name"])
        print("params:", json.dumps(node["parameters"], indent=1))

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
