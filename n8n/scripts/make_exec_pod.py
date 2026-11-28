#!/usr/bin/env python3
"""Build a one-off Pod manifest that runs `n8n execute --id=<workflow>`
with the same image + plain env vars as the live n8n Deployment,
so the workflow can be run from the database version without the
browser. Prints only the image name and env var count, never values."""
import json
import subprocess

dep = json.loads(subprocess.check_output(
    ["sudo", "kubectl", "get", "deploy", "n8n", "-n", "n8n", "-o", "json"]))
c = dep["spec"]["template"]["spec"]["containers"][0]
image = c["image"]
pod_env = []
for e in c.get("env", []):
    if "value" in e:
        pod_env.append({"name": e["name"], "value": e["value"]})
    else:
        print("SKIP non-plain env:", e["name"])

pod = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {"name": "n8n-execute-test", "namespace": "n8n"},
    "spec": {
        "restartPolicy": "Never",
        "containers": [{
            "name": "n8n",
            "image": image,
            "command": ["n8n", "execute", "--id=SMCnSplrEE372Rp1"],
            "env": pod_env,
        }],
    },
}
json.dump(pod, open("/tmp/n8n-exec-pod.json", "w"))
print("image:", image)
print("env vars copied:", len(pod_env))
