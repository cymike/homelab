#!/usr/bin/env python3
"""Folding@home fleet operator — Python replacement for the bash autoscaler.

Behaviour preserved from the hourly bash autoscaler: keep the fleet topped
up to TARGET jobs, but only act when fewer than FLOOR jobs are Running
(the hysteresis stops the controller flapping while jobs start/finish).

The decision logic (`plan`) is pure and unit-tested offline. Talking to
the cluster is isolated behind `KubectlFleet`, and the CLI defaults to
dry-run: it prints what it *would* do and changes nothing. Pass --apply
only from inside the cluster network, after review.

No third-party dependencies: Python 3.10+ standard library only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field

TARGET = 8   # desired Running jobs
FLOOR = 4    # act only when Running drops below this
NAMESPACE = "foldingathome"
JOB_PREFIX = "fah-"


@dataclass(frozen=True)
class Job:
    name: str
    phase: str  # Running | Pending | Succeeded | Failed | Unknown

    @property
    def active(self) -> bool:
        return self.phase in ("Running", "Pending")


@dataclass
class Plan:
    running: int
    pending: int
    to_start: list[str] = field(default_factory=list)
    reason: str = ""

    @property
    def noop(self) -> bool:
        return not self.to_start


def plan(jobs: list[Job], target: int = TARGET, floor: int = FLOOR,
         prefix: str = JOB_PREFIX) -> Plan:
    """Decide which job slots to (re)start. Pure function, no I/O.

    Slots are named <prefix><n>. A slot counts as occupied while its job
    is Running or Pending; Succeeded/Failed/missing slots are free.
    """
    running = sum(1 for j in jobs if j.phase == "Running")
    pending = sum(1 for j in jobs if j.phase == "Pending")
    result = Plan(running=running, pending=pending)

    if running >= floor:
        result.reason = f"{running} Running >= floor {floor}: no action"
        return result

    occupied = {j.name for j in jobs if j.active}
    deficit = target - running - pending
    slot = 1
    while len(result.to_start) < deficit:
        name = f"{prefix}{slot}"
        slot += 1
        if name not in occupied:
            result.to_start.append(name)
    result.reason = (
        f"{running} Running < floor {floor}: start "
        f"{len(result.to_start)} job(s) to reach target {target}"
    )
    return result


class KubectlFleet:
    """Cluster access via kubectl. Only used with --apply / --from-cluster."""

    def __init__(self, namespace: str = NAMESPACE, manifest_dir: str = "."):
        self.namespace = namespace
        self.manifest_dir = manifest_dir

    def list_jobs(self) -> list[Job]:
        out = subprocess.run(
            ["kubectl", "-n", self.namespace, "get", "pods",
             "-l", "app=foldingathome",
             "-o", "jsonpath={range .items[*]}{.metadata.name} {.status.phase}{\"\\n\"}{end}"],
            capture_output=True, text=True, check=True,
        ).stdout
        jobs = []
        for line in out.splitlines():
            if line.strip():
                name, phase = line.split()
                jobs.append(Job(name=name, phase=phase))
        return jobs

    def start(self, name: str) -> None:
        subprocess.run(
            ["kubectl", "-n", self.namespace, "apply",
             "-f", f"{self.manifest_dir}/{name}.yaml"],
            check=True,
        )


def load_state(path: str) -> list[Job]:
    """Load a fake fleet from JSON: [{"name": "fah-1", "phase": "Running"}]."""
    with open(path, encoding="utf-8") as fh:
        return [Job(name=j["name"], phase=j["phase"]) for j in json.load(fh)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--state", help="JSON fleet state file (offline dry-run)")
    ap.add_argument("--from-cluster", action="store_true",
                    help="read live fleet state via kubectl (read-only)")
    ap.add_argument("--apply", action="store_true",
                    help="actually start jobs (requires --from-cluster)")
    ap.add_argument("--target", type=int, default=TARGET)
    ap.add_argument("--floor", type=int, default=FLOOR)
    ap.add_argument("--namespace", default=NAMESPACE)
    ap.add_argument("--manifest-dir", default=".",
                    help="dir holding fah-<n>.yaml manifests, for --apply")
    args = ap.parse_args(argv)

    if args.apply and not args.from_cluster:
        ap.error("--apply requires --from-cluster (refusing to act on fake state)")
    if not args.state and not args.from_cluster:
        ap.error("give --state FILE for an offline dry-run, or --from-cluster")

    fleet = KubectlFleet(args.namespace, args.manifest_dir)
    jobs = load_state(args.state) if args.state else fleet.list_jobs()
    decision = plan(jobs, target=args.target, floor=args.floor)

    print(f"fleet: {decision.running} Running, {decision.pending} Pending")
    print(decision.reason)
    for name in decision.to_start:
        if args.apply:
            fleet.start(name)
            print(f"started {name}")
        else:
            print(f"dry-run: would start {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
