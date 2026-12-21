# K3s upgrade readiness checklist — 1.36 → 1.37 → 1.38

Filed 2026-12-20 from the Ideas card "Before you upgrade K3s, I can map
blockers" (idea_b971971e8b284025af598b6cf4bd46ce).
**Status: AUDIT ONLY — no upgrade, no reboot, no service restart was applied.**
Live state checked read-only via kubebase SSH on 2026-12-20 ~17:21 PT,
including a config grep on all six agents reached through kubebase.

Companion docs: `docs/k3s-upgrade-plan-v1.37-2026-12-19.md` (the detailed
1.37 execution plan — still the plan of record, with the target-patch update
below) and `docs/kubernetes-1-38-readiness-2026-12-13.md` (pre-release check;
its cgroup-driver warning did **not** land in final 1.38 — see below).

## Verdict in one paragraph

**Nothing in the lab's own config blocks the upgrade. The blocker is
upstream: there is no GA K3s 1.38 to upgrade to yet.** Kubernetes 1.38.0
shipped 2026-12-16, but as of 2026-12-20 K3s 1.38 exists only as
`v1.38.0-rc1+k3s1` (2026-12-17, pre-release). The lab should not run an RC.
The correct staged path is: **(1)** 1.36.4 → 1.37.x using the Dec 19 plan
when Mike picks a window, **(2)** soak, **(3)** 1.37 → 1.38 only after a GA
K3s 1.38 release has itself soaked (first upstream 1.38 patch is planned
2027-01-12, so a January move is the realistic earliest). No removed
feature gate is set anywhere in the lab, and the card's QXL premise is
stale — that was fixed 2026-12-19 (verified live again below).

## Verified current state (2026-12-20, read-only)

- **All 7 nodes Ready, all `v1.36.4+k3s1`**, containerd `2.3.4-k3s1.36`:
  kubebase (control-plane, 10.11.175.130, Ubuntu 26.04.1, kernel
  7.0.0-48), kube1/kube4/kube5/kube6 VMs (Ubuntu 24.04.5, 6.8.0-147),
  kube2/kube3 baremetal (Ubuntu 26.04.1, 7.0.0-30).
- **23 pods, none Pending/CrashLooping.** Workloads: Postgres 16 + n8n
  (kube2-pinned), Prometheus + kube-state-metrics, Kueue v0.20.6
  controller + webhooks, CoreDNS 1.14.6, Traefik 3.7.8 (chart 40.1.4),
  metrics-server 0.9.0, local-path-provisioner 0.0.37, svclb-traefik ×7,
  5 Folding@home jobs. One Ingress (`n8n-ingress`, class traefik). No PDBs.
- **Datastore is SQLite, not embedded etcd** (`state.db` + `-wal`/`-shm`,
  ~39 MB total in `/var/lib/rancher/k3s/server/db/`). There is no
  `k3s etcd-snapshot` step; rollback = stopped-service copy of
  `state.db*` + server token, per the Dec 19 plan.
- **Backups healthy:** newest midnight pg_dump is the Dec 21 00:00 UTC /
  Dec 20 16:00 PT run, 163 MB, same size class as prior nights.
- **kubebase disk:** 39G total, 74% used, 9.5G free — still the tightest
  resource; staging two air-gap tarballs (1.37, later 1.38) must not pile
  up copies here.
- **QXL is fixed, not a blocker.** `/etc/modprobe.d/blacklist-qxl.conf`
  present (`blacklist qxl` + `install qxl /bin/true`), qxl module not
  loaded, and the 2026-12-19 clean-reboot test already passed unaided in
  ~3 minutes with 7/7 Ready. Upgrades restart the `k3s` *service* only;
  no kubebase reboot is needed or planned.

## Removed feature gates: none set anywhere ✅

A removed gate in `--feature-gates`/`featureGates` stops the component
from starting, so this was checked three ways:

1. **Config grep on all 7 nodes** (`/etc/rancher/k3s/`, systemd units and
   env files, server manifests): zero matches for `feature-gates`,
   `featureGates`, or `cgroupDriver`. kubebase's `config.yaml` sets only
   `node-ip` and `flannel-iface`; agents carry only server/token (or the
   kube2/kube3 env-file + `registries.yaml` mirror). No match in the
   homelab repo either.
2. **Effective kubelet config (`configz`) on all 7 nodes:**
   `featureGates: null`, `eventRecordQPS: 50` (not the `0` whose meaning
   flips in 1.37), `cgroupDriver: systemd`, `failCgroupV1: true`.
3. **Named-gate screen** against the gates 1.37 and 1.38 remove —
   including 1.37's `SidecarContainers`, `JobSuccessPolicy`,
   `PodLifecycleSleepAction`, `SchedulerQueueingHints`,
   `PreventStaticPodAPIReferences`, `AnyVolumeDataSource`,
   `RetryGenerateName`, `ConsistentListFromCache`,
   `OrderedNamespaceDeletion`, and 1.38's `SeparateTaintEvictionController`,
   `SupplementalGroupsPolicy`, `DynamicResourceAllocation`,
   `RecoverVolumeExpansionFailure`, `CustomResourceFieldSelectors`,
   `CRDValidationRatcheting`, `PodSchedulingReadiness`, `ExecProbeTimeout`,
   `KubeletTracing`, `MatchLabelKeysInPodAffinity`,
   `RelaxedEnvironmentVariableValidation`, `ServiceAccountTokenPodNodeInfo`,
   `SystemdWatchdog`, `AllowOverwriteTerminationGracePeriodSeconds`,
   `WindowsHostNetwork`, `WinDSR`, `WinOverlay`, `NodeSwap`,
   `PodGroupPreemptionPolicy`, `AggregatedDiscoveryRemoveBetaType` —
   **none present in any config on any node. Nothing to remove.**

## Other 1.37 / 1.38 breaking-change screen (all clear)

| Check | Result |
|---|---|
| `scheduling.k8s.io/v1alpha2` (removed 1.37) | Not served; only `scheduling.k8s.io/v1` PriorityClass. Nothing stored to delete. |
| Removed APIs 1.38 (`metrics.k8s.io/v1alpha1`, `apidiscovery.k8s.io/v2beta1`) | Lab serves `metrics.k8s.io/v1beta1` only; no workload API is removed in 1.38. No manifest changes needed. |
| Deprecated-API usage metric | Only core `endpoints` v1, no removal release. |
| cgroup version / driver | cgroup v2 (`cgroup2fs`) on all 7 nodes; containerd 2.3.4 ≥ 2.0 floor. The feared 1.38 `cgroupDriver` rejection was postponed to 1.39, and no hand-set value exists anyway. |
| Static pods referencing API objects (1.37) | No `/etc/kubernetes/manifests/`; K3s packaged manifests only. |
| `eventRecordQPS: 0` semantics (1.37) | 50 everywhere. |
| SELinuxMount GA (1.37) | Ubuntu nodes, no SELinux enforcing; local-path is not an opting-in CSI driver. |
| User-namespace subuid overflow (1.38) | No offending `kubelet` range on kubebase; no pod uses `hostUsers: false`. |
| Env-file strict parsing / `fileKeyRef` (1.38) | No pod uses `fileKeyRef`. |
| Pod-level resources + swap (1.38) | No pod sets pod-level `spec.resources`; swap change does not apply. |
| kubectl WebSocket opt-outs removed (1.38) | Neither `KUBECTL_*_WEBSOCKETS` variable set in server config. |
| CRDs (48) | Traefik/Gateway API/Kueue/helm.cattle.io/k3s.cattle.io; stored versions are current (Kueue `v1beta2`, Gateway `v1`). Unaffected by either minor. |

Watch items, not blockers: Traefik chart and bundled-component jumps that
ride the K3s binary (verify `n8n-ingress` + DNS + Prometheus targets after
the server step, per Dec 19 plan); Kueue v0.20.6 webhooks — re-confirm
Kueue's supported Kubernetes range at execution time; renamed
cAdvisor/API-server metrics in 1.37 may silently unmatch dashboard/alert
expressions; kube-proxy implicit-mode warnings (K3s-managed, informational);
`n8n:latest` is unpinned (pre-existing risk, separate from this upgrade).

## Blockers and decisions awaiting Mike

1. **HARD BLOCKER for 1.38: no GA K3s 1.38 exists yet** (RC only,
   2026-12-17). Do not put the lab on an RC. Re-check the K3s releases
   page in January; prefer a GA build that has soaked ≥1 week, ideally
   after upstream 1.38.1 (planned 2027-01-12).
2. **1.37 target patch moved since the Dec 19 plan:** `v1.37.4+k3s1`
   shipped 2026-12-16 (the plan pins v1.37.3, 2026-12-02). Mike's pick:
   go with soaked **1.37.3**, or wait until ~Dec 23+ for 1.37.4 to clear
   the plan's one-week soak rule and pin that instead. Either way pin an
   exact version — never the `stable`/`latest` channel. Note the lab is
   also 4 patches behind on its own line (`v1.36.8+k3s1` exists); a
   1.36.8 patch hop first is optional, not required by skew policy.
3. **Go / no-go + window for the 1.37 stage** (Dec 19 plan, Stages 0–7):
   binary replacement, server first, cordon-don't-drain, kube3 canary,
   kube2 last, F@H autoscaler paused, SQLite+token rollback set. Hands-on
   estimate 1.5–2.5 h including soaks — an estimate, not a commitment.
4. **Optional TrueNAS snapshot** of the kubebase VM before Stage 1
   (strongest rollback; needs TN2 UI + disk headroom).
5. **kubebase disk:** if staging needs room, prune pg_dump retention or
   stage artifacts elsewhere — Mike's call, don't silently delete backups.
6. **Physical gaps that remain (not upgrade blockers):** BIOS
   AC-power-recovery on kubeprox/kube2/kube3 (Mike on site, earliest
   2026-12-26) and hardening wave 2 (H3/M3/M4, parked until on site).
   e1000e watchdog rule stands: any kubeprox VM NotReady mid-rollout
   stops the rollout.

## Staged checklist

### Stage A — 1.36.4 → 1.37.x (ready when Mike says go)
- [ ] Mike picks target patch (1.37.3 now vs 1.37.4 after soak) + window.
- [ ] Execute `docs/k3s-upgrade-plan-v1.37-2026-12-19.md` Stages 0–7
      unchanged (air-gap staging + checksums, rollback set, kubebase →
      kube3 → kube1 → kube4/5/6 → kube2, soaks, autoscaler pause/resume).
- [ ] Post-checks: 7/7 Ready on the pinned version, ingress/DNS/metrics/
      Kueue/Prometheus verified, first midnight pg_dump on 1.37 succeeds,
      docs + CHANGELOG updated same day.
- [ ] Soak ≥1 week on 1.37 before Stage B is even scheduled.

### Stage B — 1.37 → 1.38 (blocked until GA + soak)
- [ ] Confirm GA K3s 1.38 release exists and has soaked ≥1 week; pin it.
- [ ] Re-run this audit against the final K3s 1.38 release notes
      (bundled Traefik/CoreDNS/containerd versions, any K3s-specific
      upgrade notices) and re-grep all nodes for removed gates.
- [ ] Repeat the Stage A method: staged binary + matching air-gap
      tarball, stopped-service SQLite+token rollback set, server first,
      one node at a time, cordon-don't-drain, kube2 last.
- [ ] Post-checks as Stage A, plus `kubectl exec`/`port-forward`
      (WebSocket streaming) smoke test from kubebase.

**Never:** skip 1.37, upgrade to an RC, reboot kubebase as part of either
stage, drain local-path-pinned workloads, or stack an upgrade on an
e1000e/network fault.

## Sources

- Kubernetes 1.38 shipped 2026-12-16; removed gates list; no workload API
  removed; cgroupDriver change postponed: https://ankra.ai/blog/kubernetes-1-38
- Kubernetes 1.38 removals (`metrics.k8s.io/v1alpha1`,
  `apidiscovery.k8s.io/v2beta1`, kubectl WebSocket opt-outs):
  https://tecadmin.net/kubernetes-1-38-released/
- Kubernetes 1.37 breaking changes (25 gates removed, scheduling v1alpha2,
  eventRecordQPS, cAdvisor flags): https://radarhq.io/blog/kubernetes-1-37-breaking-changes
- K3s latest GA `v1.37.4+k3s1` (2026-12-16):
  https://github.com/k3s-io/k3s/releases/tag/v1.37.4+k3s1
- K3s 1.38 only as `v1.38.0-rc1+k3s1` pre-release (2026-12-17), and
  `v1.36.8+k3s1` on the 1.36 line: https://whatsnew.fyi/product/k3s
- Lab state: live read-only checks 2026-12-20 (this checklist),
  `docs/k3s-upgrade-plan-v1.37-2026-12-19.md`,
  `docs/kubernetes-1-38-readiness-2026-12-13.md`.
