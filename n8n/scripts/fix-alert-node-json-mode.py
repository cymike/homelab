#!/usr/bin/env python3
"""Switch the 'Send alert to log' node from RAW body mode to JSON body mode.

Root cause: HttpRequest V2 builds the request body from
bodyParametersUi / bodyParametersJson (selected by the jsonParameters
flag), NOT from the top-level 'body' parameter. With jsonParameters
defaulting to false and bodyParametersUi unset, the node sent the
default empty field pair -> body {"":""}. JSON mode with an explicit
bodyParametersJson expression sends the real alert object.
"""
import json
import os

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

body_expr = (
    "={{ { alert: $json.alert, host: $json.host, "
    "mountpoint: $json.mountpoint, freePct: $json.freePct, "
    "availGb: $json.availGb, sizeGb: $json.sizeGb, "
    "time: $now.toISO() } }}"
)

for node in d["nodes"]:
    if node.get("name") == "Send alert to log":
        node["parameters"] = {
            "method": "POST",
            "url": "http://10.11.175.130:9001",
            "sendBody": True,
            "bodyContentType": "json",
            "jsonParameters": True,
            "bodyParametersJson": body_expr,
            "options": {"timeout": 3000},
        }
        print("updated node:", node["name"])
        print("params:", json.dumps(node["parameters"], indent=1))

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
