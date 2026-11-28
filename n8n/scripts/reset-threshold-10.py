#!/usr/bin/env python3
"""Reset THRESHOLD_PCT from 99 (test) to 10 (production) in the Parse
filesystem metrics Code node. 10% free is the alert threshold Mike
confirmed 2026-10-29.
"""
import json
import os
import re

PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "n8n-storage-workflow.json"))

with open(PATH) as f:
    d = json.load(f)

for node in d["nodes"]:
    if node.get("name") == "Parse filesystem metrics":
        code = node["parameters"]["jsCode"]
        new_code, n = re.subn(
            r"const THRESHOLD_PCT = \d+;",
            "const THRESHOLD_PCT = 10;",
            code,
        )
        assert n == 1, f"expected 1 replacement, got {n}"
        node["parameters"]["jsCode"] = new_code
        print("Parse filesystem metrics: THRESHOLD_PCT -> 10")

with open(PATH, "w") as f:
    json.dump(d, f)
print("saved")
