# Kubernetes 1.38 readiness — K3s lab check, 2026-12-13

Ideas card 211 ("I can check your lab against Kubernetes 1.38", marked do_it 2026-12-08).
Checked live 2026-12-13 ~10:45 PT via kubebase SSH (`kubectl get nodes`), read-only.

## The 1.38 rule

Kubernetes v1.38 is due 2026-12-16. The node breaking change: the kubelet gets its
cgroup driver from the container runtime via the CRI `RuntimeConfig` call and
rejects a hand-set `cgroupDriver` in kubelet config (unless the temporary
`LegacyCgroupDriverFallback` gate is on). Runtimes that cannot report the driver —
containerd 1.x and older — can leave the kubelet exiting before the node registers.
Practical floor: **containerd 2.0+** (or CRI-O 1.28+). Sources: Kubernetes 1.38
sneak peek summaries (tecadmin.net/kubernetes-1-38-release-date-features,
certdirectory.io/blog/kubernetes-cgroup-v2-what-to-check-before-1-38). Pre-release:
confirm against the final 1.38 release notes before upgrading.

## Per-node verdicts (all READY on the runtime rule)

| Node | Kubelet | Runtime | OS | Kernel | Verdict |
|---|---|---|---|---|---|
| kubebase | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 26.04.1 | 7.0.0-31 | Ready — runtime ≥2.0 |
| kube1 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 24.04.5 | 6.8.0-147 | Ready |
| kube2 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 26.04.1 | 7.0.0-30 | Ready |
| kube3 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 26.04.1 | 7.0.0-30 | Ready |
| kube4 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 24.04.5 | 6.8.0-147 | Ready |
| kube5 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 24.04.5 | 6.8.0-147 | Ready |
| kube6 | v1.36.4+k3s1 | containerd 2.3.4-k3s1.36 | Ubuntu 24.04.5 | 6.8.0-147 | Ready |

All 7 nodes Ready at check time. K3s bundles its containerd, so the runtime moves
with the K3s release — no separate containerd upgrade needed. No hand-set
`cgroupDriver` found in kubebase's K3s/containerd config, and there is no
`/var/lib/kubelet/config.yaml` to reject (K3s manages kubelet config itself).
Caveat: per-node kubelet config files on kube1–kube6 were not individually read;
the uniform K3s install makes a stray hand-set value unlikely, but verify on each
node during its upgrade step.

## Staged upgrade order (when Mike says go — not run here)

1. **Do not skip a minor.** Lab is on 1.36; go 1.36 → 1.37 → 1.38, letting each
   step settle. Wait for a K3s release on 1.38 rather than upstream kubeadm paths.
2. Snapshot/backup first (etcd snapshot on kubebase; the daily midnight backup
   already runs — confirm the latest succeeded before starting).
3. kubebase (control plane) first, verify API + all nodes still Ready.
4. Workers one at a time, least-loaded first; drain each before upgrading so
   Folding@home jobs reschedule instead of dying. At check time 5 F@H jobs were
   Running (kube6 ×2, kube1, kube5, kube4), 0 Pending — drain order kube2/kube3
   (no F@H at check) before the folding nodes.
5. After each node: confirm Ready, runtime version, and that F@H autoscaler
   tops the fleet back up.
6. Watch the e1000e history: kube1/kube4/kube5/kube6 recovered 2026-12-11 after
   the hang; if a node drops NotReady during upgrade, stop and diagnose before
   continuing — do not stack an upgrade on a network fault.

## Also checked (card 198, standing)

No folding job is stuck on a dead node: 0 Pending pods cluster-wide, 5 F@H jobs
Running. Nothing to clear; card stays pending as a standing check.
