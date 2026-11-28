# Kueue batch-compute platform

Installed 2026-11-17 evening, verified live. See `docs/kueue-batch-compute-design.md`
for the design (and the "Update — 2026-11-17 (installed)" section for what
changed at install time), and `CHANGELOG.md` (Unreleased) for the full record.

## What runs

- **Kueue v0.20.6** — namespace `kueue-system`, controller pod 1/1 Running on
  kube1. Single manifest from the GitHub release (`kueue-manifests.yaml`),
  with `imagePullPolicy` changed Always → IfNotPresent (air gap).
- **kube-state-metrics v2.20.0** — namespace `monitoring`, pod 1/1 Running on
  kube4 (`ksm-*.yaml`).
- **Prometheus v3.16.0** — namespace `monitoring`, pod 1/1 Running on kube6,
  10 Gi local-path PVC Bound, NodePort **30090** (Grafana on the kubebase
  host can reach it at any worker IP:30090). Retention 15 days + 8 GB size
  cap (`prometheus-*.yaml`).
- **Queues** (`queues.yaml`) — ResourceFlavor `cpu-workers` (nodeLabels
  `batch-eligible=true` on kube1/kube3/kube4/kube5/kube6; kube2 deliberately
  excluded so batch work can never starve n8n + Postgres), ClusterQueue
  `batch` quota 34 CPU / 46 Gi, queueing BestEffortFIFO, LocalQueue `batch`
  in namespace `batch`. At rest: 0 pending, 0 admitted.

## Verification

Benchmark Job `prime-benchmark-1` (`benchmark-job.yaml`, python:3.13-alpine,
~2 min prime-sieve CPU burn, 2 CPU / 512 Mi): admitted ~5 s after submission,
Complete 1/1 in 2m5s. Prometheus scraping verified: kueue, kube-state-metrics,
node-exporter x6, and prometheus targets all up. Check script: `prom-check.py`.

## Notes

- **Prometheus runs in-cluster, not as a host service on kubebase**
  (deviation from the design doc): the kubebase host cannot reach ClusterIPs,
  and Kueue's :8443/metrics needs a service-account bearer token — both are
  trivial in-cluster and awkward on the host.
- **Flannel fix found by this install:** kubebase's flannel public IP was
  10.0.0.206 (LAN side), so the Kueue webhook timed out and no pods could be
  created at all. Fixed with `flannel-iface: ens4` in
  `/etc/rancher/k3s/config.yaml` on kubebase + k3s restart; flannel IP is now
  10.11.175.130.
- **Not done:** Folding@home (blocked on the secondary inter-node network —
  no IPv4 yet — plus the kubebase jumpbox relay), the 2080 feed (deferred
  ~1 month), Grafana Prometheus datasource + "Batch compute" dashboard
  (next step).
- The image tarballs used for the air-gapped install (kueue, prometheus,
  kube-state-metrics, python:3.13-alpine) are **not** in the repo — only the
  manifests. Working copies live in `/home/cy/kueue/` on kubebase and
  `~/workspace/kueue/` on the build VM.
