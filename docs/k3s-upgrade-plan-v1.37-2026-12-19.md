# K3s staged upgrade plan — v1.36.4+k3s1 → v1.37.3+k3s1

Drafted 2026-12-19 from the Ideas card "Draft your staged K3s upgrade plan".
**Status: DRAFT — nothing has been upgraded. Execution waits on Mike's go.**
Live state below was checked read-only via kubebase SSH on 2026-12-19 ~10:52 PT.

## Recommendation in one paragraph

Upgrade one minor version, **v1.36.4+k3s1 → v1.37.3+k3s1**, by **binary
replacement** (not the install script, not system-upgrade-controller), one node
at a time: kubebase first, then a canary worker, then the folding VMs, with
kube2 (Postgres + n8n) last. Stage the new binary and the matching air-gap
image tarball on every node *before* touching anything, take a stopped-service
copy of the SQLite datastore + server token as the rollback point, and cordon
— but do **not** drain — each node while its agent restarts, so pinned
local-path workloads (Postgres, n8n, Prometheus, Folding@home checkpoints)
keep running instead of being evicted onto nodes their volumes can't follow.

## Why v1.37.3, not the card's v1.37.2

The card was written against v1.37.2+k3s1 (2026-11-03). K3s has since shipped
**v1.37.3+k3s1 (2026-12-02)**, the current 1.37 patch in the official release
notes as of 2026-12-19. Same minor, newer patch — there is no reason to land
on .2 and immediately owe another patch cycle. Pin the exact version at
execution time and re-check the release-notes page that day; if a newer 1.37
patch has shipped and soaked for a week or more, prefer it and update this
plan's version string everywhere. Do not use the `stable`/`latest` channels —
pin `v1.37.3+k3s1` explicitly so every node gets the identical build.

Component changes, current → target (official K3s release-notes tables):

| Component | v1.36.4+k3s1 (now) | v1.37.3+k3s1 (target) |
|---|---|---|
| Kubernetes | v1.36.4 | v1.37.3 |
| containerd | v2.3.4-k3s1.36 | v2.3.7-k3s1 |
| runc | v1.4.2 | v1.5.3 |
| Flannel | v0.28.4 | v0.28.11 |
| Traefik | v3.7.8 (chart 40.1.4) | v3.7.19 (chart 42.4.1) |
| CoreDNS | v1.14.6 | v1.15.0 |
| metrics-server | v0.9.0 | v0.9.1 |
| Helm-controller | v0.17.7 | v0.17.11 |
| Kine / SQLite | v0.16.4 / 3.53.4 | v0.17.8 / 3.54.1 |
| local-path-provisioner | v0.0.37 | v0.0.37 (unchanged) |
| Gateway API CRD | — | 1.7.1 (newly bundled in 1.37) |

## Live state verified 2026-12-19 (read-only)

- **All 7 nodes Ready**, all `v1.36.4+k3s1`, containerd `2.3.4-k3s1.36`:
  kubebase (control-plane, 10.11.175.130, Ubuntu 26.04.1), kube1 VM (.101),
  kube2 baremetal (.121), kube3 baremetal (.149), kube4/5/6 VMs (.141/.142/.143).
- **Datastore is SQLite, not embedded etcd.** `/var/lib/rancher/k3s/server/db/`
  holds `state.db` (+ `-wal`/`-shm`); there is no `etcd/` directory. So there
  is **no `k3s etcd-snapshot`** step — rollback is a file copy of `state.db*`
  plus the server token, taken with the service stopped (see Stage 1).
- **Two different agent config styles — this decides the method:**
  - kube1/kube4/kube5/kube6: `/etc/rancher/k3s/config.yaml` (server + token),
    unit is a plain `k3s agent`.
  - kube2/kube3: **no** `config.yaml`; server + token live in
    `/etc/systemd/system/k3s-agent.service.env`, plus a `registries.yaml`
    mirroring `10.11.175.130:5000`. Their unit files date from September.
  - kubebase: `config.yaml` sets only `node-ip: 10.11.175.130` and
    `flannel-iface: ens4`.
  - Re-running the install script would rewrite units/env files and risks
    clobbering the kube2/kube3 env-file config if invoked without the original
    options. **Binary replacement touches none of it** — same config, same
    unit, new binary. It is also the only method that works on the air-gapped
    workers, which cannot reach `get.k3s.io`.
- **Workload placement (why node order matters):**
  - kube2: PostgreSQL 16 (20Gi local-path PVC) **and** n8n (10Gi), both
    nodeSelector-pinned to kube2. Highest blast radius → upgrade last.
  - kube6: Prometheus (10Gi local-path PVC) + 2 F@H jobs.
  - kube3: kube-state-metrics only. No F@H, no pinned stateful workload →
    canary worker.
  - kube1/kube4/kube5: Folding@home jobs only (7 Running cluster-wide at
    check time, fah-202…208, each with a 5Gi local-path checkpoint PVC).
  - kubebase: CoreDNS, Traefik, metrics-server, local-path-provisioner,
    Kueue controller. Plus host services (Grafana/Loki/Alloy/HAProxy/DHCP)
    that are **not** K3s and are untouched by this upgrade.
- **Backups are healthy:** latest midnight pg_dump
  `n8n_prod_backup_20261219_000001.sql.gz`, 163 MB, in `/home/cy/k3s-backups/`.
- **kubebase disk is the tightest resource:** 39G total, 74% used, 9.7G free
  (the 30-day pg_dump retention is ~4.3G of that). Workers are 5–16% used.
  Stage artifacts with this in mind; do not leave multiple tarball copies on
  kubebase.
- **1.37 breaking-change screen (all clear for this lab):**
  - `scheduling.k8s.io/v1alpha2` removed in 1.37 — lab serves only
    `scheduling.k8s.io/v1` PriorityClass. Nothing to delete.
  - No GA/beta APIs stop being served in 1.37; the only deprecated-API metric
    firing is core `endpoints` v1 with no removal release. Kueue/Traefik CRDs
    (48 CRDs total) are unaffected.
  - `SELinuxMount` GA/on-by-default — Ubuntu nodes, no SELinux enforcing, and
    local-path is not a CSI driver opting in. No action.
  - K3s 1.37.1 rejects **anonymous** requests to the supervisor router
    (spegel/pprof/metrics on :6443). No repo monitoring config scrapes :6443
    unauthenticated; re-verify Prometheus targets after Stage 2 anyway.
  - Traefik chart 40.1.4 → 42.4.1 and the newly bundled Gateway API CRDs
    arrive with the server upgrade. The one Ingress (`n8n-ingress`, class
    traefik) must be re-verified after Stage 2.
  - containerd 2.3.4 already satisfies the 2.0+ floor (also the 1.38 rule
    from the 2026-12-13 readiness check). No hand-set `cgroupDriver` exists.

## Method and ground rules

1. **One minor at a time.** 1.36 → 1.37 only. (1.38 is a separate, later
   change; do not stack it onto this window.)
2. **Server first, then agents, one at a time** (K3s docs). Kubelet 1.36
   against apiserver 1.37 is within version skew during the rollout.
3. **Cordon, don't drain.** Pods keep running while `k3s`/`k3s-agent` is
   stopped; draining would evict local-path-pinned pods (Postgres, n8n,
   Prometheus, F@H) that cannot reschedule elsewhere and would sit Pending
   until uncordon — pure downtime for no benefit. Cordon only prevents *new*
   scheduling during the restart. DaemonSet pods (svclb-traefik) ignore
   cordons and keep serving.
4. **Never reboot kubebase as part of this.** The QXL console-driver wedge
   (2026-12-15) can hang a kubebase shutdown/reboot until the prevention fix
   Mike picks is applied. This plan only restarts the `k3s` *service*.
5. **e1000e watch:** kube1/kube4/kube5/kube6 hang off kubeprox's I217-LM NIC.
   If any of them drops NotReady mid-rollout, **stop the rollout** and
   diagnose the network first — never stack an upgrade on a network fault.
   The watchdog has cleared the recent short recurrences; a hang that does
   not clear in ~5 minutes is an abort, not a wait.
6. **Pause the F@H autoscaler** (hourly cron) for the window so it doesn't
   submit/top-up jobs onto cordoned nodes or garbage-collect PVCs mid-change.
   Resume it in Stage 7 and confirm it tops the fleet back up.
7. Keep the old binary on every node (`/usr/local/bin/k3s.v1.36.4`) until the
   soak in Stage 7 completes. Rollback should never depend on a download.

## Stage 0 — Prep (no cluster changes; can be done days ahead)

- [ ] Re-check https://docs.k3s.io/release-notes/v1.37.X and pin the target
      patch. Read the Kubernetes 1.37 Urgent Upgrade Notes linked there.
- [ ] On kubebase (LAN side has internet), download for the pinned version:
      the `k3s` binary, `k3s-airgap-images-amd64.tar.zst`, and the release
      `sha256sum-amd64.txt`. Verify both checksums before staging anything.
      The air-gap tarball is mandatory: workers cannot pull the new
      Traefik/CoreDNS/metrics-server/klipper-helm/pause images, and the
      tarball must match the binary version exactly.
- [ ] Confirm kubebase free space first (9.7G at draft time). If staging
      would push it past ~85%, prune old pg_dumps or stage from another host
      — Mike's call, don't silently delete backups.
- [ ] Copy binary + tarball to every node over the isolated link
      (`/home/cy/k3s-airgap/v1.37.3/`), verify checksums again on each node.
- [ ] On each node: `sudo cp -a /usr/local/bin/k3s /usr/local/bin/k3s.v1.36.4`
      and confirm the copy reports `v1.36.4+k3s1`.
- [ ] Record pre-change state into the change record (template below):
      `kubectl get nodes -o wide`, `kubectl get pods -A -o wide`,
      `kubectl get pvc,svc,ingress -A`, and a full manifest export
      (`kubectl get all,cm,secret,ingress,pvc -A -o yaml` — store it
      root-only on kubebase; it contains Secrets, never commit it).
- [ ] Confirm the most recent midnight pg_dump succeeded and passes
      `gzip -t` with a sane COPY count (the backup script already validates;
      eyeball the newest file's size against the ~163 MB norm).
- [ ] Confirm all 7 nodes Ready, 0 Pending pods, e1000e watchdog quiet,
      DHCP check OK. Any red here postpones the window.

## Stage 1 — Rollback point (kubebase, brief API outage)

Combine the backup with the Stage 2 binary swap so the API is down once.

- [ ] Pause the F@H autoscaler cron; note the time in the change record.
- [ ] Fresh on-demand pg_dump of the n8n database (don't rely solely on last
      night's), verified the same way as Stage 0.
- [ ] `sudo systemctl stop k3s` on kubebase. Pods keep running; the API,
      scheduler, and Traefik config updates pause. HAProxy/n8n data path on
      kube2 is unaffected.
- [ ] Copy the rollback set to a dated, root-only directory, e.g.
      `/root/k3s-pre-upgrade-v1.36.4-2026-12-19/`:
      `state.db`, `state.db-wal`, `state.db-shm` (from
      `/var/lib/rancher/k3s/server/db/`), the server token
      (`/var/lib/rancher/k3s/server/token`), `/etc/rancher/k3s/config.yaml`,
      and `/etc/systemd/system/k3s.service{,.env}`. The datastore is useless
      for restore without the token that encrypted its bootstrap data — they
      travel together or not at all.
- [ ] Optional, Mike's call: TrueNAS snapshot of the kubebase VM on TN2
      before proceeding. Strongest rollback, but needs the TrueNAS UI and
      disk headroom on TN2; the file copy above is sufficient on its own.
- [ ] Place the air-gap tarball in `/var/lib/rancher/k3s/agent/images/` on
      kubebase (create the directory if absent) so the new packaged-component
      images import on first start. Optionally `touch .cache.json` there so
      future restarts skip re-importing unchanged tarballs.

**Gate:** rollback set exists, checksummed, and readable. If not, restart
`k3s` on the old binary and stop — no harm done.

## Stage 2 — kubebase (control plane)

- [ ] Install the new binary: `sudo install -m 755 k3s /usr/local/bin/k3s`
      (from the staged copy), `k3s --version` shows `v1.37.3+k3s1`.
- [ ] `sudo systemctl start k3s`; watch `journalctl -u k3s -f` until the API
      answers (`kubectl get nodes`).
- [ ] Verify: kubebase Ready on v1.37.3; all 6 agents still Ready on
      v1.36.4 (expected skew); packaged components roll to the new images
      (Traefik 3.7.19, CoreDNS 1.15.0, metrics-server 0.9.1,
      klipper-helm new build) with no ImagePullBackOff — if an image is
      missing, the air-gap tarball didn't import; fix that before proceeding,
      do not let nodes try to pull from the internet.
- [ ] Verify: `n8n-ingress` still has addresses, n8n UI answers on
      http://10.0.0.206:8080 (HAProxy path), DNS resolves from a pod,
      `kubectl top nodes` works (metrics-server), Kueue controller Running,
      Prometheus targets all up (supervisor-router auth change).
- [ ] **Soak 30 minutes minimum.** Watch for CrashLoopBackOff, repeated
      restarts, or Flannel errors in the journal.

**Abort/rollback trigger:** API doesn't come back within ~10 minutes, or
packaged components can't start. → Rollback procedure below.

## Stage 3 — Canary worker: kube3

kube3 first: baremetal, only kube-state-metrics, no F@H, and it exercises the
env-file config style (the riskier of the two).

- [ ] `kubectl cordon kube3`
- [ ] On kube3: place air-gap tarball in `/var/lib/rancher/k3s/agent/images/`,
      install new binary, `sudo systemctl restart k3s-agent`.
- [ ] Verify: kube3 Ready on v1.37.3, containerd 2.3.7, svclb-traefik pod
      Running, kube-state-metrics Running, node-exporter :9100 answers,
      `registries.yaml` mirror untouched.
- [ ] `kubectl uncordon kube3`. Soak ~15 minutes.

If kube3 fails, only one agent is affected and the env-file path is the prime
suspect — fix or revert kube3's binary before touching any other node.

## Stage 4 — kube1 (first VM, config.yaml style)

- [ ] Same cordon → tarball → binary → restart → verify → uncordon cycle.
      kube1's F@H pod should ride through the agent restart; confirm it is
      still Running with the same pod name and its step count advancing.
- [ ] This validates the config.yaml agent style. Soak ~15 minutes.

## Stage 5 — kube4, kube5, kube6 (one at a time, in that order)

- [ ] Repeat the cycle per node, verifying Ready + version + F@H pod
      continuity each time. Never two kubeprox VMs at once — they share the
      e1000e NIC, and a hang mid-rollout must leave a clean diagnosis.
- [ ] kube6 last in this group: additionally verify Prometheus is Running,
      its PVC intact, and targets scraping after the restart.

## Stage 6 — kube2 last (Postgres + n8n)

- [ ] Fresh pg_dump immediately before, verified. Confirm n8n UI healthy.
- [ ] Cordon kube2 (its pinned workloads stay put; cordon only blocks new
      scheduling), tarball, binary, `systemctl restart k3s-agent`.
- [ ] Verify: kube2 Ready on v1.37.3; Postgres and n8n pods **same names,
      0 new restarts** (they should never have stopped); n8n UI 200 via
      HAProxy :8080; "Storage capacity tracking" workflow still Active;
      a manual test execution or the next 5-minute cycle succeeds.
- [ ] Uncordon kube2.

## Stage 7 — Close-out and soak

- [ ] `kubectl get nodes` — all 7 Ready, all `v1.37.3+k3s1`, containerd
      2.3.7 everywhere. No node left SchedulingDisabled.
- [ ] `kubectl get pods -A` — nothing Pending/CrashLoopBackOff; restart
      counts unchanged except packaged components that legitimately rolled.
- [ ] Resume the F@H autoscaler; confirm within the hour that it sees the
      fleet correctly and tops up if needed. F@H step progress advancing.
- [ ] Confirm host services untouched and healthy: Grafana :3000, Loki,
      Alloy, HAProxy, ISC DHCP (`check-dhcp.sh` OK), alert listener :9001.
- [ ] Next midnight pg_dump succeeds (first backup on the new version);
      demolab daily snapshot refresh picks up the new version string.
- [ ] Update the docs the same day: `docs/homelab.md` topology/version lines,
      CHANGELOG entry, demolab page if it names the version, and file this
      plan as the change record with actual times/outcomes filled in.
- [ ] After a clean week: delete `k3s.v1.36.4` binaries, staged tarballs,
      and (Mike's call) the Stage 1 rollback set. Until then they stay.

## Rollback

Downgrade is **not** a rolling operation — rollback means restoring the
pre-upgrade datastore and matching binary. Any cluster changes made after
Stage 1 (new jobs, secret edits, workflow changes) are lost in a server
rollback, which is why the window should be kept change-frozen.

- **Single agent fails, server healthy:** cordon the node, restore
  `/usr/local/bin/k3s.v1.36.4` over `/usr/local/bin/k3s`, restart
  `k3s-agent`, verify Ready on v1.36.4, uncordon. Kubelet 1.36 against
  apiserver 1.37 is supported skew, so this is safe at any point.
- **Server fails in Stage 2 (no agents upgraded yet):** stop `k3s`, restore
  `state.db*` + token + config from the Stage 1 rollback set, restore the
  old binary, start `k3s`, verify all 7 nodes Ready on v1.36.4. Agents
  never changed, so nothing else to unwind.
- **Server fails after some agents upgraded:** revert those agents first
  (per-agent procedure above), then the server restore. Do not run a
  restored 1.36 apiserver against 1.37 kubelets — that skew direction is
  unsupported.
- **Workload-level failure only** (e.g. Traefik chart misbehaves but API and
  nodes are healthy): prefer fix-forward within the soak window; full
  rollback is for control-plane/datastore failure, not a single add-on.

## Abort criteria (stop the rollout, keep what's already upgraded)

- Any node NotReady for >5 minutes unrelated to its own restart, or an
  e1000e hang that the watchdog doesn't clear.
- ImagePullBackOff on packaged components (air-gap staging problem — fix
  staging, don't improvise pulls).
- Postgres or n8n pod restarts unexpectedly at any stage.
- F@H pods start failing en masse (single-job failure is normal churn;
  fleet-wide is a signal).
- Anything requiring a kubebase reboot to fix (QXL wedge risk) — pause and
  get Mike's call instead.

## Decisions waiting on Mike

1. **Go / no-go and window.** Suggested: a morning when Mike is around for
   the first hour; Stages 0–2 are the only parts needing attention, the rest
   is mechanical. Total hands-on estimate 1.5–2.5 hours including soaks —
   an estimate, not a commitment; the soaks are the point.
2. **Target patch:** v1.37.3 as drafted, or hold for a later 1.37 patch.
3. **TrueNAS VM snapshot** of kubebase in Stage 1 (optional extra rollback).
4. **Soak split:** all stages in one window, or overnight soak after Stage 2
   (server on 1.37, agents on 1.36 — supported skew) before workers.
5. **kubebase disk:** if staging needs room, prune pg_dump retention from
   30 days or stage artifacts elsewhere.

## Change record (fill in during execution)

| Item | Planned | Actual |
|---|---|---|
| Date / window | | |
| Target version | v1.37.3+k3s1 | |
| Stage 0 staging verified (checksums, all nodes) | | |
| Rollback set location | `/root/k3s-pre-upgrade-v1.36.4-<date>/` | |
| Fresh pg_dump (pre) | | |
| kubebase upgraded + verified | | |
| kube3 / kube1 / kube4 / kube5 / kube6 / kube2 | | |
| n8n UI + workflow verified | | |
| F@H autoscaler resumed | | |
| First midnight backup on new version | | |
| Deviations / incidents | | |

## Sources

- K3s v1.37 release notes (versions/components table, upgrade notice):
  https://docs.k3s.io/release-notes/v1.37.X
- K3s v1.36 release notes (current-version components):
  https://docs.k3s.io/release-notes/v1.36.X
- K3s manual upgrades (server-first order, skew policy, binary method,
  pods keep running while K3s is stopped): https://docs.k3s.io/upgrades/manual
- K3s air-gap image import (`/var/lib/rancher/k3s/agent/images/`, `.cache.json`):
  https://docs.k3s.io/blog/2025/11/11/strategies-for-large-images
- Lab state: live read-only checks 2026-12-19 (this plan) and
  `docs/kubernetes-1-38-readiness-2026-12-13.md`, `docs/homelab.md`.
