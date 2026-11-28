import json, urllib.request

BASE = "http://10.11.175.101:30090/api/v1"

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return json.load(r)

t = get("/targets")
jobs = {}
for tgt in t["data"]["activeTargets"]:
    jobs.setdefault(tgt["labels"]["job"], []).append(tgt["health"])
print("TARGETS:")
for job in sorted(jobs):
    print(f"  {job}: {jobs[job]}")

def q(expr):
    d = get("/query?query=" + urllib.parse.quote(expr))
    return d["data"]["result"]

import urllib.parse
print("KUEUE admitted_workloads_total samples:", len(q("kueue_admitted_workloads_total")))
print("KUEUE pending_workloads samples:", len(q("kueue_pending_workloads")))
print("KSM job succeeded:", q('kube_job_status_succeeded{job_name="prime-benchmark-1"}'))
r = q("count(node_cpu_seconds_total)")
print("node_cpu series count:", r[0]["value"][1] if r else 0)
r = q('count by (node) (node_cpu_seconds_total{mode="idle"})')
print("nodes reporting cpu metrics:", sorted(x["metric"]["node"] for x in r))
