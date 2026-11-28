#!/usr/bin/env python3
"""Diagnostic: set the send node's bodyParametersUi values to STATIC strings.

If the listener then receives the static values, the parameter structure
works and the problem is the $json expressions (input items). If it still
receives {"":""}, the node is not reading bodyParametersUi at all.
"""
import json
import os

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

fields = [
    ("alert", "STATIC_ALERT"),
    ("host", "STATIC_HOST"),
    ("mountpoint", "STATIC_MOUNT"),
    ("freePct", "STATIC_FREE"),
    ("availGb", "STATIC_AVAIL"),
    ("sizeGb", "STATIC_SIZE"),
    ("time", "STATIC_TIME"),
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

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
