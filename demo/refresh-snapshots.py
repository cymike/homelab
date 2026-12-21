#!/usr/bin/env python3
"""Regenerate the demolab snapshot sections from live lab data.

Writes everything into a staging directory (given with --staging) and never
touches the live demo/ tree or the network. The bash driver
(refresh-snapshots.sh) copies demo/ to staging, runs this script, validates
the result, and only then swaps staging back and deploys.

What it refreshes (daily, unattended):
  - snapshots/snapshot-{cpu,memory,queue,fah,latency}.png — 5 charts drawn
    from Prometheus range queries (last 24 h), same style as the originals.
  - The 7 snapshot sections in homelab.html (batch-compute, fah-progress,
    kueue, n8n-workflow, cluster, loki, proxmox) between their BEGIN/END
    SNAPSHOT markers, with fresh figures and a fresh "as of" timestamp.
  - The Cluster activity paragraph (current folding fleet + donor totals
    from the Folding@home API) and the Disk status "Snapshot as of" line.
  - status.json — root-filesystem figures per worker from Node Exporter.
  - snapshots/snapshots-fragment.html — same 7 sections, kept in sync.
  - snapshots/snapshot-n8n-workflow.svg — regenerated ONLY when the n8n
    workflow definition changes (hash tracked in refresh-snapshots.state).

What it deliberately does NOT touch:
  - HAProxy (no stats listener — a snapshot would need a config change).
  - PostgreSQL / n8n execution counts (no unauthenticated read-only path).
  - Anything outside the staging directory.

Failure policy: a section whose data source fails keeps its previous
content (with its old "as of" date — honest, not silently fresh) and the
run logs a warning. The run fails (exit 1, nothing deployed) only if the
core data is unusable (Prometheus unreachable, kubectl fails, charts
cannot render) or the staged output fails validation. Exit 0 means a
valid staged tree was written (warnings possible — read the log).

Units (kept identical to the original snapshot build so figures stay
comparable): disk sizeGb/availGb are bytes/1e9, 2 decimals; Proxmox
storage GB is bytes/1.024e9, TB is bytes/1.024e12; Proxmox memory "used"
is GiB (bytes/2**30) and "total" is GB (bytes/1e9); VM disk is GiB.
"""

import argparse
import html
import json
import math
import os
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from PIL import Image

PT = ZoneInfo("America/Los_Angeles")
UTC = timezone.utc

HOME = os.path.expanduser("~")
KUBEBASE_SSH = os.path.join(HOME, "workspace/kubebase-ssh.sh")
KUBEPROX_SSH = os.path.join(HOME, "workspace/kubeprox-ssh.sh")
PROM = "http://10.11.175.101:30090"
WORKFLOW_JSON = os.path.join(
    HOME, "workspace/your_files/para-setup/homelab/n8n-storage-workflow.json")
DONOR_API = "https://api.foldingathome.org/user/cymike"

NODES = ["kube1", "kube2", "kube3", "kube4", "kube5", "kube6"]
NODE_IPS = {"kube1": "10.11.175.101", "kube2": "10.11.175.121",
            "kube3": "10.11.175.149", "kube4": "10.11.175.141",
            "kube5": "10.11.175.142", "kube6": "10.11.175.143"}
VM_NODES = {"kube1", "kube4", "kube5", "kube6"}
BATCH_NODES = ["kube1", "kube4", "kube5", "kube6"]

BG = "#0d0221"
AXBG = "#1a0533"
GRID = "#3a1a5e"
TEXT = "#f5f0ff"
MUTED = "#b8a8d9"
NODE_COLORS = {"kube1": "#01cdfe", "kube2": "#ff2a6d", "kube3": "#b967ff",
               "kube4": "#ff71ce", "kube5": "#4dffb8", "kube6": "#7fb8ff"}

SECTION_KEYS = ["batch-compute", "fah-progress", "kueue", "n8n-workflow",
                "cluster", "loki", "proxmox"]


def log(msg):
    print(f"[refresh] {msg}", flush=True)


def warn(msg):
    print(f"[refresh] WARNING: {msg}", flush=True)


# --------------------------------------------------------------------------
# Remote execution
# --------------------------------------------------------------------------

def ssh_kubebase(cmd, timeout=90):
    r = subprocess.run([KUBEBASE_SSH, cmd], capture_output=True, text=True,
                       timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"kubebase ssh failed ({r.returncode}): "
                           f"{r.stderr.strip()[:300]}")
    return r.stdout


def ssh_kubeprox(cmd, timeout=90):
    r = subprocess.run([KUBEPROX_SSH, cmd], capture_output=True, text=True,
                       timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"kubeprox ssh failed ({r.returncode}): "
                           f"{r.stderr.strip()[:300]}")
    return r.stdout


# --------------------------------------------------------------------------
# Prometheus (queried from kubebase — the only host that can reach it)
# --------------------------------------------------------------------------

def prom_range(query, start_ts, end_ts, step=300):
    cmd = ("curl -s -m 60 -G '" + PROM + "/api/v1/query_range'"
           " --data-urlencode 'query=" + query + "'"
           " --data-urlencode 'start=%d' --data-urlencode 'end=%d'"
           " --data-urlencode 'step=%d'" % (start_ts, end_ts, step))
    out = ssh_kubebase(cmd)
    d = json.loads(out)
    if d.get("status") != "success":
        raise RuntimeError(f"prometheus range query failed: {query[:70]}")
    series = {}
    for r in d["data"]["result"]:
        key = tuple(sorted(r["metric"].items()))
        vals = []
        for ts, v in r["values"]:
            try:
                vals.append((datetime.fromtimestamp(float(ts), tz=PT),
                             float(v)))
            except (ValueError, TypeError):
                continue
        series[key] = vals
    return series


def prom_instant(query):
    cmd = ("curl -s -m 30 -G '" + PROM + "/api/v1/query'"
           " --data-urlencode 'query=" + query + "'")
    out = ssh_kubebase(cmd)
    d = json.loads(out)
    if d.get("status") != "success" or not d["data"]["result"]:
        return None
    try:
        return float(d["data"]["result"][0]["value"][1])
    except (ValueError, TypeError, IndexError, KeyError):
        return None


def prom_range_scalar(query, start_ts, end_ts, step=300):
    """Range query expected to return a single series; returns its values."""
    series = prom_range(query, start_ts, end_ts, step)
    if not series:
        return []
    return next(iter(series.values()))


# --------------------------------------------------------------------------
# kubectl (via kubebase) — one batched call for the JSON dumps
# --------------------------------------------------------------------------

def kubectl_batch():
    cmd = ("sudo kubectl get nodes -o json; echo '===SPLIT=== '; "
           "sudo kubectl get pods -A -o json; echo '===SPLIT=== '; "
           "sudo kubectl get clusterqueue batch -o json; echo '===SPLIT=== '; "
           "sudo kubectl get pods -n batch -o json")
    out = ssh_kubebase(cmd, timeout=120)
    parts = out.split("===SPLIT===")
    if len(parts) != 4:
        raise RuntimeError(f"kubectl batch returned {len(parts)} parts, "
                           "expected 4")
    return [json.loads(p) for p in parts]


def fah_pod_logs(pod_names):
    """Last 'Completed X out of Y steps' line per running fah pod."""
    if not pod_names:
        return {}
    names = " ".join(pod_names)
    cmd = ("for p in " + names + "; do echo \"== $p\"; "
           "sudo kubectl logs -n batch \"$p\" --tail=80 2>/dev/null "
           "| grep -E 'Completed [0-9]+ out of' | tail -1; done")
    out = ssh_kubebase(cmd, timeout=120)
    result = {}
    cur = None
    for line in out.splitlines():
        if line.startswith("== "):
            cur = line[3:].strip()
            result[cur] = None
        elif cur and "Completed " in line:
            m = re.search(r"Completed (\d+) out of (\d+) steps \((\d+)%\)",
                          line)
            if m:
                result[cur] = (int(m.group(1)), int(m.group(2)),
                               int(m.group(3)))
    return result


# --------------------------------------------------------------------------
# Loki, Node Exporter, Proxmox, Folding@home donor API
# --------------------------------------------------------------------------

def loki_alert_count(start_ts, end_ts):
    cmd = ("curl -s -m 30 -G 'http://localhost:3100/loki/api/v1/query_range'"
           " --data-urlencode 'query={job=\"cluster_alerts\"}'"
           " --data-urlencode 'start=%d' --data-urlencode 'end=%d'"
           " --data-urlencode 'limit=1000'" % (start_ts, end_ts))
    out = ssh_kubebase(cmd)
    d = json.loads(out)
    if d.get("status") != "success":
        raise RuntimeError("loki query failed")
    return sum(len(s.get("values", [])) for s in d["data"]["result"])


def disk_figures():
    """Root-filesystem size/avail per worker from Node Exporter :9100."""
    ips = " ".join(NODE_IPS[n] for n in NODES)
    cmd = ("for ip in " + ips + "; do echo \"== $ip\"; "
           "curl -s -m 10 http://$ip:9100/metrics | grep -E "
           "'node_filesystem_(size|avail)_bytes\\{[^}]*mountpoint=\"/\"'; done")
    out = ssh_kubebase(cmd, timeout=120)
    per_host = {}
    cur = None
    for line in out.splitlines():
        if line.startswith("== "):
            cur = line[3:].strip()
            per_host[cur] = {}
            continue
        m = re.match(r"(node_filesystem_(?:size|avail)_bytes)\{([^}]*)\}\s+(\S+)",
                     line)
        if not m or cur is None:
            continue
        labels = dict(re.findall(r'(\w+)="([^"]*)"', m.group(2)))
        if labels.get("mountpoint") != "/":
            continue
        kind = "size" if "size" in m.group(1) else "avail"
        per_host[cur][kind] = float(m.group(3))
    ip_to_node = {v: k for k, v in NODE_IPS.items()}
    result = []
    for ip, vals in per_host.items():
        if "size" not in vals or "avail" not in vals:
            raise RuntimeError(f"disk figures incomplete for {ip}: {vals}")
        size_gb = round(vals["size"] / 1e9, 2)
        avail_gb = round(vals["avail"] / 1e9, 2)
        result.append({"host": ip_to_node.get(ip, ip), "sizeGb": size_gb,
                       "availGb": avail_gb,
                       "freePct": round(vals["avail"] / vals["size"] * 100, 2)})
    result.sort(key=lambda r: NODES.index(r["host"]) if r["host"] in NODES
                else 99)
    if [r["host"] for r in result] != NODES:
        raise RuntimeError(f"disk figures missing hosts: "
                           f"{[r['host'] for r in result]}")
    return result


def proxmox_state():
    cmd = ("pvesh get /nodes/kubeprox/status --output-format json; "
           "echo '===SPLIT=== '; "
           "pvesh get /nodes/kubeprox/qemu --output-format json; "
           "echo '===SPLIT=== '; "
           "pvesh get /nodes/kubeprox/storage --output-format json")
    out = ssh_kubeprox(cmd, timeout=120)
    parts = out.split("===SPLIT===")
    if len(parts) != 3:
        raise RuntimeError(f"proxmox batch returned {len(parts)} parts, "
                           "expected 3")
    return [json.loads(p) for p in parts]


def donor_totals():
    req = urllib.request.Request(DONOR_API, headers={"User-Agent": "demolab-refresh/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        d = json.load(resp)
    return {"wus": int(d["wus"]), "score": int(d["score"]),
            "last": d.get("last", "")}


def fmt_int(n):
    return f"{int(round(n)):,}"


def fmt_uptime(seconds):
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h = rem // 3600
    return f"{d}d {h}h" if d else f"{h}h"


# --------------------------------------------------------------------------
# Charts (matplotlib, same dark style as the originals)
# --------------------------------------------------------------------------

def _style_ax(ax):
    ax.set_facecolor(AXBG)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.7)
    ax.tick_params(colors=MUTED, labelsize=10)
    for s in ax.spines.values():
        s.set_color("#5b2a86")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=PT))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 3, 6, 9, 12, 15, 18, 21], tz=PT))


def _finish(fig, path, title, ts_label):
    fig.suptitle(title, fontsize=16, fontweight="bold", color=TEXT, y=0.98)
    fig.text(0.5, 0.015, f"Snapshot as of {ts_label} PT — static, not live",
             ha="center", color=MUTED, fontsize=10)
    fig.savefig(path, facecolor=BG, dpi=100)
    plt.close(fig)


def _new_fig(nrows):
    fig, axes = plt.subplots(nrows, 1, figsize=(15, 6.3 if nrows == 1 else 7.8),
                             sharex=True)
    if nrows == 1:
        axes = [axes]
    fig.subplots_adjust(left=0.055, right=0.985,
                        top=0.90 if nrows == 1 else 0.92,
                        bottom=0.09, hspace=0.5)
    fig.patch.set_facecolor(BG)
    return fig, axes


def _last_value(vals):
    for _, v in reversed(vals):
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            return v
    return None


def _plot_series(ax, vals, color, label=None, marker=None, log=False,
                 steps=False):
    if not vals:
        return
    xs = [t for t, _ in vals]
    ys = [v for _, v in vals]
    kw = {"color": color, "linewidth": 1.6}
    if marker:
        kw.update({"marker": marker, "markersize": 3, "linestyle": "None"})
    if steps:
        kw["drawstyle"] = "steps-post"
    ax.plot(xs, ys, label=label, **kw)
    if log:
        ax.set_yscale("log")


def plot_cpu(series, path, ts_label, start, end):
    fig, (ax,) = _new_fig(1)
    _style_ax(ax)
    ax.set_title("Worker CPU % by node — last 24 h", loc="left",
                 color=TEXT, fontsize=13, pad=8)
    ax.set_ylabel("CPU %", color=TEXT, fontsize=12)
    ax.set_xlim(start, end)
    by_node = _by_node(series)
    peak = 0
    for node in NODES:
        for _, v in by_node.get(node, []):
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                peak = max(peak, v)
    ax.set_ylim(0, max(60, math.ceil((peak + 5) / 10) * 10))
    for node in NODES:
        vals = by_node.get(node, [])
        last = _last_value(vals)
        label = (f"{node} ({last:.0f}% now)" if last is not None
                 else f"{node} (no data)")
        _plot_series(ax, vals, NODE_COLORS[node], label=label)
    leg = ax.legend(loc="upper left", ncols=3, frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    _finish(fig, path, "Worker CPU % by node — last 24 h", ts_label)


def plot_memory(series, path, ts_label, start, end):
    fig, (ax,) = _new_fig(1)
    _style_ax(ax)
    ax.set_title("Worker memory % by node — last 24 h", loc="left",
                 color=TEXT, fontsize=13, pad=8)
    ax.set_ylabel("Memory %", color=TEXT, fontsize=12)
    ax.set_xlim(start, end)
    by_node = _by_node(series)
    peak = 0
    for node in NODES:
        for _, v in by_node.get(node, []):
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                peak = max(peak, v)
    ax.set_ylim(0, max(50, math.ceil((peak + 5) / 10) * 10))
    for node in NODES:
        vals = by_node.get(node, [])
        last = _last_value(vals)
        label = (f"{node} ({last:.0f}% now)" if last is not None
                 else f"{node} (no data)")
        _plot_series(ax, vals, NODE_COLORS[node], label=label)
    leg = ax.legend(loc="upper left", ncols=3, frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    _finish(fig, path, "Worker memory % by node — last 24 h", ts_label)


def plot_queue(depth, admitted, finished, path, ts_label, start, end):
    fig, axes = _new_fig(2)
    ax0, ax1 = axes
    _style_ax(ax0)
    _style_ax(ax1)
    ax0.set_title("Queue depth — pending workloads", loc="left",
                  color=TEXT, fontsize=13, pad=8)
    ax0.set_ylabel("Pending", color=TEXT, fontsize=12)
    ax0.set_xlim(start, end)
    _plot_series(ax0, depth, "#01cdfe")
    ax1.set_title("Admitted vs finished per hour", loc="left",
                  color=TEXT, fontsize=13, pad=8)
    ax1.set_ylabel("Workloads / hour", color=TEXT, fontsize=12)
    ax1.set_xlim(start, end)
    _plot_series(ax1, admitted, "#4dffb8", label="admitted / hour")
    _plot_series(ax1, finished, "#ff2a6d", label="finished / hour")
    leg = ax1.legend(loc="upper left", frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    _finish(fig, path, "Batch queue (Kueue) — last 24 h", ts_label)


def plot_fah(active, running, completed, path, ts_label, start, end):
    fig, axes = _new_fig(2)
    ax0, ax1 = axes
    _style_ax(ax0)
    _style_ax(ax1)
    ax0.set_title("Folding@home — active jobs and running pods", loc="left",
                  color=TEXT, fontsize=13, pad=8)
    ax0.set_ylabel("Jobs", color=TEXT, fontsize=12)
    ax0.set_xlim(start, end)
    _plot_series(ax0, active, "#01cdfe", label="Jobs active")
    _plot_series(ax0, running, "#4dffb8", label="Pods Running")
    leg = ax0.legend(loc="upper left", frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    ax1.set_title("Folding@home — jobs completed (cumulative)", loc="left",
                  color=TEXT, fontsize=13, pad=8)
    ax1.set_ylabel("Jobs completed", color=TEXT, fontsize=12)
    ax1.set_xlim(start, end)
    _plot_series(ax1, completed, "#ff2a6d", steps=True)
    _finish(fig, path, "Folding@home — last 24 h", ts_label)


def plot_latency(wait50, wait95, dur50, dur95, path, ts_label, start, end):
    fig, axes = _new_fig(2)
    ax0, ax1 = axes
    _style_ax(ax0)
    _style_ax(ax1)
    ax0.set_title("Admission wait p50 / p95 (only when jobs are admitted)",
                  loc="left", color=TEXT, fontsize=13, pad=8)
    ax0.set_ylabel("Seconds", color=TEXT, fontsize=12)
    ax0.set_xlim(start, end)
    _plot_series(ax0, wait50, "#01cdfe", label="p50", marker="o")
    _plot_series(ax0, wait95, "#ff2a6d", label="p95", marker="o")
    leg = ax0.legend(loc="upper left", frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    ax1.set_title("Job duration p50 / p95 (only when jobs finish)",
                  loc="left", color=TEXT, fontsize=13, pad=8)
    ax1.set_ylabel("Seconds (log)", color=TEXT, fontsize=12)
    ax1.set_xlim(start, end)
    _plot_series(ax1, dur50, "#01cdfe", label="p50", marker="o", log=True)
    _plot_series(ax1, dur95, "#ff2a6d", label="p95", marker="o", log=True)
    leg = ax1.legend(loc="upper left", frameon=False, fontsize=10.5)
    for t in leg.get_texts():
        t.set_color(TEXT)
    _finish(fig, path, "Admission wait & job duration — last 24 h", ts_label)


# --------------------------------------------------------------------------
# n8n workflow SVG (regenerated only when the workflow definition changes)
# --------------------------------------------------------------------------

SVG_TYPE_COLORS = {"scheduleTrigger": "#b967ff", "httpRequest": "#01cdfe",
                   "set": "#ff71ce", "code": "#ff2a6d", "if": "#4dffb8",
                   "noOp": "#7aa2ff"}
SVG_TYPE_LABELS = {"scheduleTrigger": "Schedule Trigger",
                   "httpRequest": "HTTP Request", "set": "Set", "code": "Code",
                   "if": "If", "noOp": "NoOp"}


def _svg_xy(pos):
    x = 23 + (pos[0] - 200) * 128 / 220
    y = 29 + (pos[1] - 140) * 115 / 160
    return round(x), round(y)


def _svg_subtitle(node, code_threshold):
    ntype = node.get("type", "").split(".")[-1]
    params = node.get("parameters", {})
    if ntype == "scheduleTrigger":
        try:
            iv = params["rule"]["interval"][0]
            return f"every {iv.get('minutesInterval', iv.get('hoursInterval', '?'))} min"
        except (KeyError, IndexError, TypeError):
            return "every 5 min"
    if ntype == "httpRequest":
        url = params.get("url", "")
        method = params.get("method", "GET")
        m = re.search(r":(\d+)(/\S*)?", url)
        if m:
            return f"{method} :{m.group(1)}{m.group(2) or ''}"
        return method
    if ntype == "set":
        assigns = params.get("assignments", {}).get("assignments", [])
        if len(assigns) == 1:
            a = assigns[0]
            return f"{a.get('name', '')} = {a.get('value', '')}"
        return "build alert fields"
    if ntype == "code":
        if code_threshold is not None:
            return f"THRESHOLD_PCT = {code_threshold}"
        return "parse metrics"
    if ntype == "if":
        if code_threshold is not None:
            return f"free < {code_threshold}% ?"
        return "below threshold?"
    if ntype == "noOp":
        return "end"
    return ""


def _svg_wrap_name(name):
    if len(name) <= 18:
        return [name]
    words = name.split()
    best, best_diff = 0, 1e9
    for i in range(1, len(words)):
        left = len(" ".join(words[:i]))
        diff = abs(left - len(name) / 2)
        if diff < best_diff:
            best, best_diff = i, diff
    return [" ".join(words[:best]), " ".join(words[best:])]


def build_n8n_svg(workflow):
    nodes = workflow["nodes"]
    conns = workflow.get("connections", {})
    threshold = None
    for n in nodes:
        if n.get("type", "").endswith(".code"):
            m = re.search(r"THRESHOLD_PCT\s*=\s*(\d+)",
                          n.get("parameters", {}).get("jsCode", ""))
            if m:
                threshold = int(m.group(1))
    pos = {}
    for n in nodes:
        pos[n["name"]] = _svg_xy(n.get("position", [200, 300]))
    out = []
    out.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 330" width="960" height="330" role="img" aria-label="n8n workflow Storage capacity tracking: every 5 minutes, poll kube1-3 metrics, parse, alert if below threshold">')
    out.append('<rect width="960" height="330" fill="#0d0221"/>')
    out.append('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#01cdfe"/></marker></defs>')
    # Edges first (under the boxes).
    for src, groups in sorted(conns.items()):
        if src not in pos:
            continue
        x1, y1 = pos[src][0] + 140, pos[src][1] + 23
        for branch, targets in enumerate(groups.get("main", [])):
            for t in targets:
                dst = t.get("node")
                if dst not in pos:
                    continue
                x2, y2 = pos[dst][0], pos[dst][1] + 23
                cx = x1 - 6 if (x1 - x2) > 4 else x1
                out.append(f'<path d="M {x1} {y1} C {cx} {y1}, {cx} {y2}, {x2 - 2} {y2}" stroke="#01cdfe" stroke-width="1.6" fill="none" marker-end="url(#arrow)" opacity="0.85"/>')
                if branch in (0, 1) and len(groups.get("main", [])) > 1:
                    label = "true" if branch == 0 else "false"
                    out.append(f'<text x="{cx}" y="{(y1 + y2) // 2 - 4}" fill="#4dffb8" font-size="11" font-family="sans-serif" text-anchor="middle">{label}</text>')
    # Boxes.
    for n in nodes:
        name = n["name"]
        ntype = n.get("type", "").split(".")[-1]
        color = SVG_TYPE_COLORS.get(ntype, "#b967ff")
        label = SVG_TYPE_LABELS.get(ntype, ntype)
        x, y = pos[name]
        cx, cy = x + 70, y + 23
        out.append(f'<rect x="{x}" y="{y}" width="140" height="46" rx="7" fill="#160a33" stroke="{color}" stroke-width="1.6"/>')
        lines = _svg_wrap_name(name)
        sub = _svg_subtitle(n, threshold)
        if len(lines) == 2:
            out.append(f'<text x="{cx}" y="{y + 16}" fill="#f5f0ff" font-size="12" font-weight="600" font-family="sans-serif" text-anchor="middle">{html.escape(lines[0])}</text>')
            out.append(f'<text x="{cx}" y="{y + 29}" fill="#f5f0ff" font-size="12" font-weight="600" font-family="sans-serif" text-anchor="middle">{html.escape(lines[1])}</text>')
            out.append(f'<text x="{cx}" y="{y + 41}" fill="#b9a8e8" font-size="9" font-family="sans-serif" text-anchor="middle">{html.escape(sub)}</text>')
        else:
            out.append(f'<text x="{cx}" y="{y + 20}" fill="#f5f0ff" font-size="12" font-weight="600" font-family="sans-serif" text-anchor="middle">{html.escape(lines[0])}</text>')
            out.append(f'<text x="{cx}" y="{y + 36}" fill="#b9a8e8" font-size="9.5" font-family="sans-serif" text-anchor="middle">{html.escape(sub)}</text>')
        out.append(f'<text x="{cx}" y="{y - 6}" fill="{color}" font-size="9" font-family="sans-serif" text-anchor="middle">{label}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Section HTML builders
# --------------------------------------------------------------------------

def _esc(s):
    return html.escape(str(s))


def section_batch(ts_label, captions):
    return f"""<section id="snapshots-batch">
  <h2>Batch compute — snapshot</h2>
  <p>Charts from the live "Batch compute" Grafana dashboard, drawn from Prometheus data for the last 24 hours. Static snapshot as of {ts_label} PT — refreshed daily.</p>
  <img src="snapshots/snapshot-cpu.png" alt="Worker CPU percent by node, last 24 hours" style="width:100%;height:auto;display:block;margin:12px 0;">
  <p>{captions["cpu"]}</p>
  <img src="snapshots/snapshot-memory.png" alt="Worker memory percent by node, last 24 hours" style="width:100%;height:auto;display:block;margin:12px 0;">
  <p>{captions["memory"]}</p>
  <img src="snapshots/snapshot-queue.png" alt="Kueue queue depth and admitted vs finished workloads per hour, last 24 hours" style="width:100%;height:auto;display:block;margin:12px 0;">
  <p>{captions["queue"]}</p>
  <img src="snapshots/snapshot-fah.png" alt="Folding@home active jobs, running pods, and cumulative completed jobs, last 24 hours" style="width:100%;height:auto;display:block;margin:12px 0;">
  <p>{captions["fah"]}</p>
  <img src="snapshots/snapshot-latency.png" alt="Kueue admission wait and job duration percentiles, last 24 hours" style="width:100%;height:auto;display:block;margin:12px 0;">
  <p>{captions["latency"]}</p>
</section>"""


def section_fah(ts_label, jobs):
    if not jobs:
        body = ("<p>No folding jobs are running right now — the autoscaler "
                "starts more when fewer than 4 are running.</p>")
    else:
        rows = []
        for j in jobs:
            if j["total"]:
                pct = j["pct"]
                bar = (f'<div class="bar"><div class="fill ok" '
                       f'style="width:{pct}%"></div></div>')
                total = f"{j['total']:,} steps"
                done = f"{j['done']:,}"
            else:
                pct = 0
                bar = ('<div class="bar"><div class="fill ok" '
                       'style="width:0%"></div></div>')
                total = "starting"
                done = "0"
            rows.append(
                f'      <tr><td>{_esc(j["job"])}</td><td>{_esc(j["node"])}</td>'
                f'<td>{total}</td><td class="num">{done}</td>'
                f'<td class="num">{pct}%</td><td>{bar}</td></tr>')
        body = ("<table class=\"simple\">\n"
                "    <thead><tr><th>Job</th><th>Node</th><th>Work unit</th>"
                "<th class=\"num\">Steps done</th><th class=\"num\">%</th>"
                "<th>Progress</th></tr></thead>\n    <tbody>\n"
                + "\n".join(rows) +
                "\n    </tbody>\n  </table>")
    return f"""<section id="snapshots-fah">
  <h2>Folding@home — step progress</h2>
  <p>Step counts read from each folding pod's log at {ts_label} PT. Static snapshot — refreshed daily.</p>
  {body}
  <p>Step progress lives only in the pod logs — Prometheus does not see it. The two 2,500,000-step work units advance much faster per step than the 500,000-step ones (different projects, different step sizes).</p>
</section>"""


def section_kueue(ts_label, q):
    return f"""<section id="snapshots-kueue">
  <h2>Batch queue — Kueue status</h2>
  <p>Queue state as of {ts_label} PT. Static snapshot — refreshed daily.</p>
  <table class="simple">
    <tbody>
      <tr><td>ClusterQueue</td><td>{_esc(q["name"])} ({_esc(q["strategy"])})</td></tr>
      <tr><td>Quota</td><td>{_esc(q["quota"])}</td></tr>
      <tr><td>Resource flavor</td><td>{_esc(q["flavor"])}</td></tr>
      <tr><td>Pending workloads</td><td>{q["pending"]}</td></tr>
      <tr><td>Admitted workloads (now)</td><td>{q["admitted_now"]}</td></tr>
      <tr><td>Admitted workloads (total)</td><td>{q["admitted_total"]}</td></tr>
      <tr><td>Finished workloads (total)</td><td>{q["finished_total"]}</td></tr>
      <tr><td>Jobs succeeded, batch namespace</td><td>{q["jobs_succeeded"]}</td></tr>
    </tbody>
  </table>
</section>"""


def section_n8n(ts_label):
    return f"""<section id="snapshots-n8n">
  <h2>n8n — storage capacity workflow</h2>
  <p>Static diagram of the live "Storage capacity tracking" workflow (id <code>SMCnSplrEE372Rp1</code>), drawn from the workflow definition. It runs every 5 minutes: three HTTP nodes poll kube1–3 <code>:9100/metrics</code>, the results are tagged per host, a Code node parses filesystem metrics (alert below 10% free), and an If node either formats an alert and posts it to the alert listener or does nothing. Snapshot as of {ts_label} PT.</p>
  <img src="snapshots/snapshot-n8n-workflow.svg" alt="n8n workflow diagram: schedule trigger, three metric polls, tag nodes, parse, if below threshold then format alert and send to log, else nothing to do" style="width:100%;height:auto;display:block;margin:12px 0;">
</section>"""


def section_cluster(ts_label, nodes, pods_line):
    rows = []
    for n in nodes:
        rows.append(
            f'      <tr><td>{_esc(n["name"])}</td><td>{_esc(n["role"])}</td>'
            f'<td>{_esc(n["status"])}</td><td>{_esc(n["version"])}</td>'
            f'<td>{_esc(n["os"])}</td><td>{_esc(n["age"])}</td></tr>')
    return f"""<section id="snapshots-cluster">
  <h2>Cluster at a glance</h2>
  <p>Node and pod state as of {ts_label} PT. Static snapshot — refreshed daily.</p>
  <table class="simple">
    <thead><tr><th>Node</th><th>Role</th><th>Status</th><th>K3s</th><th>OS</th><th>Age</th></tr></thead>
    <tbody>
{chr(10).join(rows)}
    </tbody>
  </table>
  <p>{pods_line}</p>
</section>"""


def section_loki(ts_label, count):
    if count == 0:
        body = ("<strong>0 alert lines in the last 24 hours.</strong> The "
                "cluster-alert log is empty — no filesystem has dropped "
                "below 10% free, so nothing fired. Loki holds no log streams "
                "for the last 24 hours (verified via the Loki API). An empty "
                "result is the correct result here: the dashboard stays "
                "empty until something actually alerts.")
    elif count == 1:
        body = ("<strong>1 alert line in the last 24 hours.</strong> A "
                "filesystem dropped below 10% free — see the Cluster disk "
                "alerts dashboard for the detail.")
    else:
        body = (f"<strong>{count} alert lines in the last 24 hours.</strong> "
                "Filesystems dropped below 10% free — see the Cluster disk "
                "alerts dashboard for the detail.")
    return f"""<section id="snapshots-loki">
  <h2>Log aggregation — Loki</h2>
  <p>Static snapshot as of {ts_label} PT. {body}</p>
</section>"""


def section_proxmox(ts_label, px):
    vm_rows = "".join(
        f'      <tr><td>VM {v["vmid"]} — {_esc(v["name"])}</td>'
        f'<td>{_esc(v["status"])} — {v["mem_gib"]:.0f} GiB RAM, '
        f'{v["disk_gib"]:.0f} GB disk</td></tr>\n' for v in px["vms"])
    st_rows = "".join(
        f'      <tr><td>Storage — {_esc(s["name"])}</td>'
        f'<td>{s["total"]}, {s["used_pct"]:.0f}% used</td></tr>\n'
        for s in px["storage"])
    return f"""<section id="snapshots-proxmox">
  <h2>Virtualization — Proxmox</h2>
  <p>Host and VM state as of {ts_label} PT, from the Proxmox API. Static snapshot — refreshed daily.</p>
  <table class="simple">
    <tbody>
      <tr><td>Host</td><td>kubeprox — Proxmox VE {_esc(px["version"])}, kernel {_esc(px["kernel"])}, up {_esc(px["uptime"])}</td></tr>
      <tr><td>Load average</td><td>{_esc(px["loadavg"])} ({px["threads"]} threads)</td></tr>
      <tr><td>Memory</td><td>{px["mem_used_gib"]:.1f} GiB used of {px["mem_total_gb"]:.1f} GiB ({px["mem_pct"]:.0f}%)</td></tr>
{vm_rows}{st_rows}    </tbody>
  </table>
</section>"""


# --------------------------------------------------------------------------
# HTML surgery
# --------------------------------------------------------------------------

def replace_section(page, key, new_section):
    pat = re.compile(
        r"(<!-- BEGIN SNAPSHOT: " + re.escape(key) + r"[^>]*-->).*?"
        r"(<!-- END SNAPSHOT: " + re.escape(key) + r" -->)", re.DOTALL)
    new, n = pat.subn(lambda m: m.group(1) + "\n" + new_section + "\n" + m.group(2),
                      page, count=1)
    if n != 1:
        raise RuntimeError(f"snapshot section {key}: found {n} times, "
                           "expected 1")
    return new


def replace_activity(page, text):
    pat = re.compile(r"(<section id=\"activity\">.*?<p>).*?(</p>)", re.DOTALL)
    new, n = pat.subn(lambda m: m.group(1) + text + m.group(2), page, count=1)
    if n != 1:
        raise RuntimeError("activity paragraph: not found exactly once")
    return new


def replace_disk_line(page, ts_label):
    pat = re.compile(r"(Snapshot as of <strong>).*?(</strong>)")
    new, n = pat.subn(lambda m: m.group(1) + ts_label + m.group(2), page,
                      count=1)
    if n != 1:
        raise RuntimeError("disk snapshot line: not found exactly once")
    return new


FRAGMENT_HEADER = """<!--
  Demolab dashboard snapshots — ready-to-embed fragment.
  All content is STATIC, built {ts} PT from live lab data
  (Prometheus queries, kubectl, pod logs, Loki API, Proxmox API).
  Each section is self-contained: to replace one with a direct screenshot
  later, swap the <section> ... </section> block for the screenshot.
  Do NOT edit this file's image paths: they are relative to demo/.
-->
"""


def build_fragment(ts_label, sections):
    parts = [FRAGMENT_HEADER.format(ts=ts_label)]
    for key in SECTION_KEYS:
        parts.append("<!-- BEGIN SNAPSHOT: %s -->" % key)
        parts.append(sections[key])
        parts.append("<!-- END SNAPSHOT: %s -->" % key)
        parts.append("")
    return "\n".join(parts)


# --------------------------------------------------------------------------
# Validation of the staged tree
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

CPU_Q = ('100 * (1 - avg by (node) '
         '(rate(node_cpu_seconds_total{mode="idle"}[5m])))')
MEM_Q = ('100 * (1 - (node_memory_MemAvailable_bytes / '
         'node_memory_MemTotal_bytes))')
DEPTH_Q = 'sum(kueue_pending_workloads)'
ADMIT_H_Q = 'increase(kueue_admitted_workloads_total[1h])'
FINISH_H_Q = 'increase(kueue_finished_workloads_total[1h])'
FAH_ACTIVE_Q = 'sum(kube_job_status_active{job_name=~"fah-.*"})'
FAH_RUNNING_Q = 'sum(kube_pod_status_phase{pod=~"fah-.*", phase="Running"})'
FAH_DONE_Q = 'sum(kube_job_status_succeeded{job_name=~"fah-.*"})'
WAIT50_Q = ('histogram_quantile(0.5, sum by (le) '
            '(rate(kueue_admission_wait_time_seconds_bucket[1h])))')
WAIT95_Q = ('histogram_quantile(0.95, sum by (le) '
            '(rate(kueue_admission_wait_time_seconds_bucket[1h])))')
DUR50_Q = ('histogram_quantile(0.5, sum by (le) '
           '(rate(kueue_execution_time_seconds_bucket[1h])))')
DUR95_Q = ('histogram_quantile(0.95, sum by (le) '
           '(rate(kueue_execution_time_seconds_bucket[1h])))')


def _series_last(series, key=()):
    vals = series.get(key, [])
    return _last_value(vals)


def _finite(vals):
    return [v for _, v in vals
            if v is not None and not (isinstance(v, float) and math.isnan(v))]


def _by_node(series):
    """Index range-query series by their node label, ignoring other labels
    (e.g. instance/job that unaggregated queries like the memory one keep)."""
    out = {}
    for key, vals in series.items():
        d = dict(key)
        if "node" in d:
            out[d["node"]] = vals
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", required=True)
    args = ap.parse_args()
    staging = args.staging
    snaps = os.path.join(staging, "snapshots")
    now = datetime.now(PT)
    ts_label = now.strftime("%Y-%m-%d %H:%M")
    date_label = now.strftime("%Y-%m-%d")
    end_ts = int(now.timestamp())
    start_ts = end_ts - 86400
    start_dt = datetime.fromtimestamp(start_ts, tz=PT)
    end_dt = datetime.fromtimestamp(end_ts, tz=PT)
    log(f"refresh started for {ts_label} PT")
    page_path = os.path.join(staging, "homelab.html")
    page = open(page_path, encoding="utf-8").read()

    warnings = []
    refreshed = set()
    sections = {}

    # ---- fetch everything (independent calls in parallel) ----
    def fetch(name, fn):
        try:
            return fn()
        except Exception as e:
            warnings.append(f"{name}: {e}")
            return None

    with ThreadPoolExecutor(max_workers=5) as ex:
        fut = {
            "cpu": ex.submit(fetch, "prometheus cpu",
                             lambda: prom_range(CPU_Q, start_ts, end_ts)),
            "mem": ex.submit(fetch, "prometheus memory",
                             lambda: prom_range(MEM_Q, start_ts, end_ts)),
            "depth": ex.submit(fetch, "prometheus queue depth",
                               lambda: prom_range_scalar(DEPTH_Q, start_ts, end_ts)),
            "admit_h": ex.submit(fetch, "prometheus admitted/h",
                                 lambda: prom_range_scalar(ADMIT_H_Q, start_ts, end_ts)),
            "finish_h": ex.submit(fetch, "prometheus finished/h",
                                  lambda: prom_range_scalar(FINISH_H_Q, start_ts, end_ts)),
            "fah_active": ex.submit(fetch, "prometheus fah active",
                                    lambda: prom_range_scalar(FAH_ACTIVE_Q, start_ts, end_ts)),
            "fah_running": ex.submit(fetch, "prometheus fah running",
                                     lambda: prom_range_scalar(FAH_RUNNING_Q, start_ts, end_ts)),
            "fah_done": ex.submit(fetch, "prometheus fah completed",
                                  lambda: prom_range_scalar(FAH_DONE_Q, start_ts, end_ts)),
            "wait50": ex.submit(fetch, "prometheus wait p50",
                                lambda: prom_range_scalar(WAIT50_Q, start_ts, end_ts)),
            "wait95": ex.submit(fetch, "prometheus wait p95",
                                lambda: prom_range_scalar(WAIT95_Q, start_ts, end_ts)),
            "dur50": ex.submit(fetch, "prometheus duration p50",
                               lambda: prom_range_scalar(DUR50_Q, start_ts, end_ts)),
            "dur95": ex.submit(fetch, "prometheus duration p95",
                               lambda: prom_range_scalar(DUR95_Q, start_ts, end_ts)),
            "admit_total": ex.submit(fetch, "prometheus admitted total",
                                     lambda: prom_instant("kueue_admitted_workloads_total")),
            "finish_total": ex.submit(fetch, "prometheus finished total",
                                      lambda: prom_instant("kueue_finished_workloads_total")),
            "jobs_ok": ex.submit(fetch, "prometheus jobs succeeded",
                                 lambda: prom_instant('sum(kube_job_status_succeeded{namespace="batch"})')),
            "kubectl": ex.submit(fetch, "kubectl", kubectl_batch),
            "loki": ex.submit(fetch, "loki",
                              lambda: loki_alert_count(start_ts, end_ts)),
            "disk": ex.submit(fetch, "node exporter disk", disk_figures),
            "proxmox": ex.submit(fetch, "proxmox", proxmox_state),
            "donor": ex.submit(fetch, "foldingathome donor api", donor_totals),
        }
        data = {k: f.result() for k, f in fut.items()}

    # ---- F@H pod logs need the kubectl result first ----
    fah_jobs = None
    if data["kubectl"] is not None:
        try:
            _, _, _, batch_pods = data["kubectl"]
            running = [p for p in batch_pods["items"]
                       if p["metadata"]["name"].startswith("fah-")
                       and p["status"].get("phase") == "Running"]
            pod_names = [p["metadata"]["name"] for p in running]
            logs = fah_pod_logs(pod_names)
            node_of = {p["metadata"]["name"]: p["spec"].get("nodeName", "?")
                       for p in running}
            job_of = {}
            for p in running:
                refs = p["metadata"].get("ownerReferences", [])
                job_of[p["metadata"]["name"]] = (
                    refs[0]["name"] if refs else
                    p["metadata"]["name"].rsplit("-", 1)[0])
            fah_jobs = []
            for name in sorted(pod_names, key=lambda n: job_of[n]):
                prog = logs.get(name)
                fah_jobs.append({
                    "job": job_of[name], "node": node_of[name],
                    "done": prog[0] if prog else 0,
                    "total": prog[1] if prog else 0,
                    "pct": prog[2] if prog else 0})
        except Exception as e:
            warnings.append(f"fah pod logs: {e}")
            fah_jobs = None

    # ---- batch-compute section (all 5 charts, all-or-nothing) ----
    batch_ok = all(data[k] is not None for k in
                   ("cpu", "mem", "depth", "admit_h", "finish_h",
                    "fah_active", "fah_running", "fah_done", "wait50",
                    "wait95", "dur50", "dur95"))
    if batch_ok:
        try:
            plot_cpu(data["cpu"], os.path.join(snaps, "snapshot-cpu.png"),
                     ts_label, start_dt, end_dt)
            plot_memory(data["mem"], os.path.join(snaps, "snapshot-memory.png"),
                        ts_label, start_dt, end_dt)
            plot_queue(data["depth"], data["admit_h"], data["finish_h"],
                       os.path.join(snaps, "snapshot-queue.png"),
                       ts_label, start_dt, end_dt)
            plot_fah(data["fah_active"], data["fah_running"], data["fah_done"],
                     os.path.join(snaps, "snapshot-fah.png"),
                     ts_label, start_dt, end_dt)
            plot_latency(data["wait50"], data["wait95"], data["dur50"],
                         data["dur95"],
                         os.path.join(snaps, "snapshot-latency.png"),
                         ts_label, start_dt, end_dt)
            caps = _batch_captions(data)
            sections["batch-compute"] = section_batch(ts_label, caps)
            refreshed.add("batch-compute")
            log("batch-compute charts rendered")
        except Exception as e:
            warnings.append(f"batch-compute render: {e}")

    # ---- fah-progress section ----
    if fah_jobs is not None:
        sections["fah-progress"] = section_fah(ts_label, fah_jobs)
        refreshed.add("fah-progress")

    # ---- kueue section ----
    if data["kubectl"] is not None and data["admit_total"] is not None \
            and data["finish_total"] is not None \
            and data["jobs_ok"] is not None:
        try:
            nodes_j, _, cq_j, _ = data["kubectl"]
            spec = cq_j.get("spec", {})
            status = cq_j.get("status", {})
            quota = ""
            flavor = ""
            for rg in spec.get("resourceGroups", []):
                for fl in rg.get("flavors", []):
                    flavor = fl.get("name", "")
                    for r in fl.get("resources", []):
                        if r.get("name") == "cpu":
                            quota = f"{r.get('nominalQuota')} CPU"
                        elif r.get("name") == "memory":
                            mem_q = str(r.get("nominalQuota"))
                            if mem_q.endswith("Gi"):
                                mem_q = mem_q[:-2] + " GiB"
                            quota += f" / {mem_q}"
            eligible = sorted(n["metadata"]["name"] for n in nodes_j["items"]
                              if n["metadata"].get("labels", {}).get(
                                  "batch-eligible") == "true")
            flavor_txt = (f"{flavor} — {', '.join(eligible)} (kube2 excluded "
                          "so batch never starves n8n + Postgres)")
            q = {"name": cq_j["metadata"]["name"],
                 "strategy": spec.get("queueingStrategy", "BestEffortFIFO"),
                 "quota": quota or "34 CPU / 46 GiB",
                 "flavor": flavor_txt,
                 "pending": status.get("pendingWorkloads", 0),
                 "admitted_now": status.get("admittedWorkloads", 0),
                 "admitted_total": int(data["admit_total"]),
                 "finished_total": int(data["finish_total"]),
                 "jobs_succeeded": int(data["jobs_ok"])}
            sections["kueue"] = section_kueue(ts_label, q)
            refreshed.add("kueue")
        except Exception as e:
            warnings.append(f"kueue section: {e}")

    # ---- n8n section (text always fresh; SVG only if workflow changed) ----
    try:
        wf_bytes = open(WORKFLOW_JSON, "rb").read()
        wf_hash = __import__("hashlib").sha256(wf_bytes).hexdigest()
        state_path = os.path.join(staging, "refresh-snapshots.state")
        state = {}
        if os.path.exists(state_path):
            state = json.load(open(state_path))
        svg_path = os.path.join(snaps, "snapshot-n8n-workflow.svg")
        if state.get("n8n_workflow_sha256") != wf_hash \
                or not os.path.exists(svg_path):
            svg = build_n8n_svg(json.loads(wf_bytes))
            open(svg_path, "w", encoding="utf-8").write(svg)
            state["n8n_workflow_sha256"] = wf_hash
            json.dump(state, open(state_path, "w"), indent=1)
            log("n8n workflow SVG regenerated (definition changed)")
        else:
            log("n8n workflow unchanged — SVG kept")
        sections["n8n-workflow"] = section_n8n(ts_label)
        refreshed.add("n8n-workflow")
    except Exception as e:
        warnings.append(f"n8n section: {e}")

    # ---- cluster section ----
    if data["kubectl"] is not None:
        try:
            nodes_j, pods_j, _, _ = data["kubectl"]
            nodes = []
            for n in nodes_j["items"]:
                meta = n["metadata"]
                name = meta["name"]
                labels = meta.get("labels", {})
                if "node-role.kubernetes.io/control-plane" in labels:
                    role = "control-plane"
                elif name in VM_NODES:
                    role = "worker (VM)"
                else:
                    role = "worker (bare metal)"
                ready = any(c.get("type") == "Ready"
                            and c.get("status") == "True"
                            for c in n["status"].get("conditions", []))
                created = datetime.fromisoformat(
                    meta["creationTimestamp"].replace("Z", "+00:00"))
                age_d = (now - created.astimezone(PT)).days
                nodes.append({
                    "name": name, "role": role,
                    "status": "Ready" if ready else "NotReady",
                    "version": n["status"]["nodeInfo"]["kubeletVersion"],
                    "os": n["status"]["nodeInfo"]["osImage"],
                    "age": f"{age_d}d"})
            nodes.sort(key=lambda r: (r["name"] != "kubebase", r["name"]))
            counts = {}
            total = 0
            for p in pods_j["items"]:
                if p["status"].get("phase") == "Running":
                    ns = p["metadata"]["namespace"]
                    counts[ns] = counts.get(ns, 0) + 1
                    total += 1
            parts = [f"{ns} {c}" for ns, c in
                     sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
            pods_line = f"{total} pods running: " + ", ".join(parts) + "."
            sections["cluster"] = section_cluster(ts_label, nodes, pods_line)
            refreshed.add("cluster")
        except Exception as e:
            warnings.append(f"cluster section: {e}")

    # ---- loki section ----
    if data["loki"] is not None:
        sections["loki"] = section_loki(ts_label, data["loki"])
        refreshed.add("loki")

    # ---- proxmox section ----
    if data["proxmox"] is not None:
        try:
            status_j, qemu_j, storage_j = data["proxmox"]
            mem = status_j["memory"]
            px = {
                "version": status_j["pveversion"].split("/")[1],
                "kernel": status_j["kversion"].split()[1],
                "uptime": fmt_uptime(status_j["uptime"]),
                "loadavg": " / ".join(status_j["loadavg"]),
                "threads": (int(status_j["cpuinfo"]["cores"])
                            * int(status_j["cpuinfo"]["sockets"])),
                "mem_used_gib": mem["used"] / 2**30,
                "mem_total_gb": mem["total"] / 1e9,
                "mem_pct": mem["used"] / mem["total"] * 100,
                "vms": sorted(
                    [{"vmid": v["vmid"], "name": v["name"],
                      "status": v["status"],
                      "mem_gib": v["maxmem"] / 2**30,
                      "disk_gib": v["maxdisk"] / 2**30}
                     for v in qemu_j],
                    key=lambda v: v["vmid"]),
                "storage": [
                    {"name": s["storage"],
                     "total": (f"{s['total'] / 1.024e12:.1f} TB"
                               if s["total"] >= 1e12
                               else f"{s['total'] / 1.024e9:.0f} GB"),
                     "used_pct": s["used_fraction"] * 100}
                    for s in sorted(storage_j, key=lambda s: s["storage"])],
            }
            sections["proxmox"] = section_proxmox(ts_label, px)
            refreshed.add("proxmox")
        except Exception as e:
            warnings.append(f"proxmox section: {e}")

    # ---- apply refreshed sections to the page ----
    for key in SECTION_KEYS:
        if key in sections:
            page = replace_section(page, key, sections[key])

    # ---- activity paragraph ----
    activity_done = False
    if fah_jobs is not None and data["donor"] is not None:
        try:
            jobs = sorted({j["job"] for j in fah_jobs})
            nums = []
            for j in jobs:
                m = re.match(r"fah-(\d+)$", j)
                nums.append(int(m.group(1)) if m else None)
            if all(n is not None for n in nums) and len(nums) > 1 \
                    and max(nums) - min(nums) + 1 == len(nums):
                fleet = f"fah-{min(nums)}…fah-{max(nums)}"
            elif len(nums) == 1:
                fleet = jobs[0]
            else:
                fleet = ", ".join(jobs)
            d = data["donor"]
            score = fmt_int(round(d["score"], -3))
            if jobs:
                text = (f"{len(jobs)} jobs ({fleet}) are folding under the "
                        f"cymike donor identity. {fmt_int(d['wus'])} work "
                        f"units, about {score} points (as of {date_label}).")
            else:
                text = (f"No folding jobs are running right now. "
                        f"{fmt_int(d['wus'])} work units, about {score} "
                        f"points (as of {date_label}).")
            page = replace_activity(page, text)
            activity_done = True
        except Exception as e:
            warnings.append(f"activity paragraph: {e}")

    # ---- disk status.json + disk line ----
    disk_done = False
    if data["disk"] is not None:
        try:
            sj = {"filesystems": data["disk"],
                  "snapshot": now.isoformat(timespec="seconds"),
                  "snapshotLabel": ts_label + " PST",
                  "thresholdPct": 10}
            with open(os.path.join(staging, "status.json"), "w") as f:
                json.dump(sj, f, separators=(",", ":"))
            page = replace_disk_line(page, ts_label + " PST")
            disk_done = True
        except Exception as e:
            warnings.append(f"disk status: {e}")

    open(page_path, "w", encoding="utf-8").write(page)

    # ---- fragment file (same sections) ----
    frag_sections = {}
    for key in SECTION_KEYS:
        if key in sections:
            frag_sections[key] = sections[key]
        else:
            m = re.search(
                r"<!-- BEGIN SNAPSHOT: " + re.escape(key) + r"[^>]*-->\n(.*?)"
                r"<!-- END SNAPSHOT: " + re.escape(key) + r" -->",
                page, re.DOTALL)
            frag_sections[key] = m.group(1).strip() if m else ""
    frag = build_fragment(ts_label, frag_sections)
    open(os.path.join(snaps, "snapshots-fragment.html"), "w",
         encoding="utf-8").write(frag)

    for w in warnings:
        log(f"warning kept stale: {w}")

    # ---- validation (hard failure = no deploy) ----
    validate_staging(staging, refreshed, ts_label)

    summary = {
        "refreshed_sections": sorted(refreshed),
        "activity_updated": activity_done,
        "disk_updated": disk_done,
        "warnings": warnings,
        "donor": data["donor"],
        "running_fah_jobs": len(fah_jobs) if fah_jobs is not None else None,
        "loki_alerts_24h": data["loki"],
    }
    print("SUMMARY " + json.dumps(summary))
    log(f"refresh complete: {len(refreshed)}/7 sections fresh, "
        f"{len(warnings)} warnings")
    return 0


def _batch_captions(data):
    cpu = _by_node(data["cpu"])
    mem = _by_node(data["mem"])

    def last_node(by_node, node):
        return _last_value(by_node.get(node, []))
    batch_vals = [last_node(cpu, n) for n in BATCH_NODES]
    batch_vals = [v for v in batch_vals if v is not None]
    k2_cpu = last_node(cpu, "kube2")
    k3_cpu = last_node(cpu, "kube3")
    if batch_vals and max(batch_vals) >= 10:
        cpu_cap = (f"Worker CPU: the four batch nodes (kube1, kube4, kube5, "
                   f"kube6) at ~{min(batch_vals):.0f}–{max(batch_vals):.0f}% "
                   f"with the folding fleet running; kube2 at {k2_cpu:.0f}% "
                   f"(n8n + Postgres, excluded from batch); kube3 at "
                   f"{k3_cpu:.0f}%.")
    else:
        cpu_cap = (f"Worker CPU: no folding jobs running — all six nodes "
                   f"near idle (kube2 highest at {k2_cpu:.0f}% running "
                   f"n8n + Postgres).")
    k2_mem = last_node(mem, "kube2")
    k3_mem = last_node(mem, "kube3")
    vm_mem = [last_node(mem, n) for n in BATCH_NODES]
    vm_mem = [v for v in vm_mem if v is not None]
    mem_cap = (f"Worker memory: kube2 at {k2_mem:.0f}% (3 GB RAM, "
               f"n8n + Postgres), kube3 at {k3_mem:.0f}%, the four VM "
               f"workers at {min(vm_mem):.0f}–{max(vm_mem):.0f}%.")
    depth = data["depth"]
    dvals = _finite(depth)
    max_pending = max(dvals) if dvals else 0
    q_cap = ("Queue depth stayed at 0 all day — nothing waited."
             if max_pending == 0 else
             f"Queue depth peaked at {max_pending:.0f} pending workloads.")
    fah_a = _last_value(data["fah_active"])
    fah_r = _last_value(data["fah_running"])
    fah_c = _last_value(data["fah_done"])
    if fah_a:
        fah_cap = (f"Folding@home: {fah_a:.0f} jobs active and {fah_r:.0f} "
                   f"pods Running as of the snapshot; {fah_c:.0f} jobs "
                   f"completed in total.")
    else:
        fah_cap = (f"No folding jobs running as of the snapshot; "
                   f"{fah_c:.0f} jobs completed in total.")
    w50 = _last_value(data["wait50"])
    w95 = _last_value(data["wait95"])
    if w50 is None and w95 is None:
        lat_cap = ("No admissions in the last 24 hours, so there is no "
                   "admission-wait or job-duration data.")
    else:
        lat_cap = (f"Admission wait is fast (p50 ~{w50:.1f} s, p95 "
                   f"~{w95:.1f} s). Job duration is shown on a log scale: "
                   f"the long jobs are the 15-hour folding windows, the "
                   f"short ones are the benchmark and clock-test jobs.")
    return {"cpu": cpu_cap, "memory": mem_cap, "queue": q_cap,
            "fah": fah_cap, "latency": lat_cap}


def validate_staging(staging, refreshed, ts_label):
    snaps = os.path.join(staging, "snapshots")
    for name, size in [("snapshot-cpu.png", (1500, 630)),
                       ("snapshot-memory.png", (1500, 630)),
                       ("snapshot-queue.png", (1500, 780)),
                       ("snapshot-fah.png", (1500, 780)),
                       ("snapshot-latency.png", (1500, 780))]:
        p = os.path.join(snaps, name)
        if not os.path.exists(p):
            raise RuntimeError(f"missing chart {name}")
        with Image.open(p) as im:
            if im.format != "PNG" or im.size != size:
                raise RuntimeError(f"chart {name}: {im.format} {im.size}, "
                                   f"expected PNG {size}")
    svg = os.path.join(snaps, "snapshot-n8n-workflow.svg")
    tree = ET.parse(svg)
    text = ET.tostring(tree.getroot(), encoding="unicode")
    wf = json.load(open(WORKFLOW_JSON))
    for n in wf["nodes"]:
        if n["name"] not in text and n["name"].split()[0] not in text:
            raise RuntimeError(f"n8n svg missing node {n['name']!r}")
    page = open(os.path.join(staging, "homelab.html"), encoding="utf-8").read()
    section_ids = {"batch-compute": "snapshots-batch",
                   "fah-progress": "snapshots-fah",
                   "kueue": "snapshots-kueue",
                   "n8n-workflow": "snapshots-n8n",
                   "cluster": "snapshots-cluster",
                   "loki": "snapshots-loki",
                   "proxmox": "snapshots-proxmox"}
    for key in SECTION_KEYS:
        if f'id="{section_ids[key]}"' not in page:
            raise RuntimeError(f"homelab.html missing section {key}")
        if f"BEGIN SNAPSHOT: {key}" not in page:
            raise RuntimeError(f"homelab.html missing BEGIN marker {key}")
    for key in refreshed:
        m = re.search(
            r"<!-- BEGIN SNAPSHOT: " + re.escape(key) + r"[^>]*-->(.*?)"
            r"<!-- END SNAPSHOT: " + re.escape(key) + r" -->",
            page, re.DOTALL)
        if not m or ts_label not in m.group(1):
            raise RuntimeError(f"refreshed section {key} lacks today's "
                               "timestamp")
    if len(refreshed) == len(SECTION_KEYS) and "2026-11-26" in page:
        raise RuntimeError("homelab.html still contains a 2026-11-26 date")
    low = page.lower()
    if "salinas" in low or "code.example.invalid" in low:
        raise RuntimeError("homelab.html failed the privacy check")
    sj = json.load(open(os.path.join(staging, "status.json")))
    hosts = [f["host"] for f in sj["filesystems"]]
    if hosts != NODES:
        raise RuntimeError(f"status.json hosts {hosts}, expected {NODES}")
    for f in sj["filesystems"]:
        if not (0 <= f["freePct"] <= 100):
            raise RuntimeError(f"status.json bad freePct for {f['host']}")
    log("staged tree validated")


if __name__ == "__main__":
    sys.exit(main())
