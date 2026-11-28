# Kueue batch-compute design — for the air-gapped K3s homelab

Designed 2026-11-17. Replaces the Grid Scheduler idea: the Grid Scheduler
evaluation (`homelab/grid-scheduler-evaluation.md`) concluded SKIP — the
linked project is dead (last release 2011) and its live fork (Open Cluster
Scheduler) is a second, host-level scheduler that would fight kube-scheduler
for the same nodes. Kueue is the Kubernetes-native answer: it adds queueing,
fair-share, and gang scheduling while keeping one scheduler and one resource
view. This note designs the Kueue layer, the two batch workloads that fill
it, and the Grafana dashboards that justify having Grafana installed.

## Update — 2026-11-17 (installed and verified)

- **Platform INSTALLED 2026-11-17 evening:** Kueue v0.20.6
  (`kueue-system`, controller 1/1 Running on kube1), kube-state-metrics
  v2.20.0 (`monitoring`, on kube4), Prometheus v3.16.0 (`monitoring`, on
  kube6, 10 Gi local-path PVC Bound, NodePort 30090; retention 15 days +
  8 GB). Queues: ResourceFlavor `cpu-workers` (`batch-eligible=true` on
  kube1/kube3/kube4/kube5/kube6 — kube2 excluded), ClusterQueue `batch`
  34 CPU / 46 Gi, BestEffortFIFO, LocalQueue `batch` in `batch`. At rest:
  0 pending, 0 admitted. Benchmark Job `prime-benchmark-1` admitted in
  ~5 s, Complete 1/1 in 2m5s. Prometheus scraping verified (kueue,
  kube-state-metrics, node-exporter x6, prometheus all up). Manifests in
  the repo under `kueue/`.
- **Deviation from this design:** Prometheus runs in-cluster, not as a
  host service on kubebase — the kubebase host cannot reach ClusterIPs,
  and Kueue's :8443/metrics needs a service-account bearer token.
- **Flannel fix found by the install:** kubebase's flannel public IP was
  10.0.0.206 (LAN side), so the Kueue webhook timed out and no pods could
  be created at all. Fixed with `flannel-iface: ens4` in
  `/etc/rancher/k3s/config.yaml` + k3s restart; flannel IP now
  10.11.175.130.
- **Still to do:** Folding@home (blocked on secondary network IPv4 +
  kubebase jumpbox relay), the 2080 feed (deferred ~1 month), Grafana
  Prometheus datasource + "Batch compute" dashboard (next step).

## Update — 2026-11-17 (Mike's decisions)

- **Kueue comes after the Proxmox rebuild.** The rebuild (kube1 →
  kubeprox, 6 workers) is in progress 2026-11-17 while Mike is on site.
  Do not install Kueue / Prometheus / kube-state-metrics until the
  rebuild is done and the six workers are Ready.
- **Secondary inter-node network (confirmed by hardware scan).** There
  is a second physical network cabled between the nodes through a
  switch, separate from the 10.11.175.0/24 K3s network: kube1 has 2
  ports (Broadcom, enp11s0f0/f1), kube2/kube3 have 3 each (Intel I350,
  enp1s0f1/2/3). All links are UP but **unconfigured** — link-local
  IPv6 only, no IPv4. To use it, assign static IPs (suggested
  10.11.176.0/24). This is the nodes-only fabric for sharing compute
  load. After the rebuild, the kube1 VM + kube4/5/6 VMs attach a second
  vNIC to a `vmbr2` bridge on kubeprox (backed by enp11s0f0/f1) to join
  it. Full scan: `docs/hardware-scan-and-upgrades.md`.
- **Folding@home data path — kubebase as jumpbox.** kubebase (dual-homed,
  has the LAN side) acts as the jumpbox to send and receive Folding@home
  data: it fetches work units and passes them to the nodes over the
  secondary network, and receives completed results back. This replaces
  the "narrow egress exception from the pods" option in the design above
  — the nodes still never touch the internet directly; kubebase relays.
  The exact relay mechanism (a small proxy / file drop / API relay on
  kubebase) is a build-time detail.
- **Start small.** Try Folding@home with the **smallest project and
  dataset possible** — limited resources (kube2/kube3 are 4 CPU / 3 GB
  RAM; kube1 is the workhorse). Do not start with a large work unit.
- **No Folding@home account yet.** Mike has none. Run anonymous (team 0)
  for the first test, or create an account + passkey later — do not
  invent one.
- **The 2080 box is a maybe** for Folding@home — it will have its own
  engineering-test workloads to run. Do not plan on it for F@H.
- **Terraform + AWS start next week** (2026-11-17 note) — the cloud/IaC
  gap for the job goal. Not part of this design.

## What Kueue is, and why it fits

Kueue (kubernetes-sigs, CNCF Incubating) is a set of APIs + a controller
that decides **when** a Job is admitted to start and **when** it stops.
Jobs are created suspended; Kueue holds them in a queue until quota and
capacity are available, then admits them and kube-scheduler places the
pods. It provides ClusterQueue / LocalQueue / ResourceFlavor, StrictFIFO
and BestEffortFIFO queueing, quotas with cohort borrowing, preemption,
gang scheduling, and fair sharing — and it integrates with Job, CronJob,
JobSet, and MPIJob. Core APIs are `v1beta2` (stable, follows the
Kubernetes deprecation policy). It is actively maintained: current
release **v0.20.6** (Nov 2026), minor releases about every two months.

- **Install is one manifest** (server-side apply), no second scheduler
  binary, no host daemons. Requires Kubernetes 1.29+; this lab runs
  K3s v1.36.4, so it qualifies.
- **Metrics are built in.** The controller exposes a Prometheus endpoint
  (`kueue-controller-manager-metrics-service:8443/metrics`, TLS) with
  queue depth, admitted/pending workloads, admission wait time, and
  quota usage. That is exactly what the Grafana dashboards below consume.
- **Contrast with Grid Scheduler/OCS:** OCS schedules host processes
  via `execd` on each node; K3s schedules containers via kubelet on the
  same nodes. The two schedulers do not coordinate and do not share a
  resource view, so on 3–6 nodes they would over-commit the same CPU/RAM.
  Kueue does not replace kube-scheduler — it gates admission *before*
  kube-scheduler places pods — so there is still one scheduler and one
  resource view. That is the correct shape for a cluster this size.

## Architecture

### Namespace and queues

- **Namespace `batch`** — all batch work lives here (Folding@home Jobs,
  engineering-test Jobs, benchmark Jobs). The long-running services
  (n8n, Postgres) stay in their own namespaces, untouched.
- **ResourceFlavor `cpu-workers`** — the baremetal workers. All three
  are CPU-only (no GPUs), so a single flavor covers them for now. After
  the Proxmox rebuild (6 workers), the same flavor covers all six; a
  second flavor is only needed if a GPU node ever joins.
- **ClusterQueue `batch`** — the single cluster-wide queue. Nominal
  quota = the workers' allocatable CPU/memory **minus a reserve for the
  long-running services** (n8n + Postgres on kube2). Set the quota from
  the workers' actual allocatable resources at install time — do not
  guess it here, and do not let batch work starve n8n/Postgres on kube2.
  Queueing strategy: `BestEffortFIFO` (good default for a single-user
  lab; `StrictFIFO` if strict ordering ever matters).
- **LocalQueue `batch`** (in namespace `batch`) — points at the
  `batch` ClusterQueue. Jobs are submitted with
  `kueue.x-k8s.io/queue-name: batch` and Kueue creates a Workload for
  each one.

### Job flow

```
submit Job (suspended, queue-name: batch)
  → Kueue creates a Workload, holds it in the LocalQueue
  → quota + capacity available → Kueue admits it (sets QuotaReserved)
  → kube-scheduler places the pod(s) on a worker
  → Job runs to completion (or fails / is preempted)
  → Workload finishes; Kueue admits the next queued Job
```

`kueuectl` (the CLI, `kubectl krew install kueue`) lists queues and
workloads (`kueuectl list workload -A`, `kueuectl list clusterqueue`).
KueueViz is an optional web UI for the same state; it is a nice-to-have,
not required for the dashboards.

## Workload 1 — Folding@home (idle CPU)

The idle-compute workload: donate the workers' spare CPU to
Folding@home (protein-folding simulations for disease research). Mike's
call — SETI@home is defunct; Folding@home is the current volunteer
compute project.

### How it runs

- **Image:** the official Folding@home containers
  (`foldingathome/fah-gpu`, `fah-gpu-amd`) are **GPU-only**. The workers
  have no GPUs, so CPU folding uses the community-maintained
  **`linuxserver/foldingathome`** image (`lscr.io/linuxserver/foldingathome`,
  x86-64 + arm64, CPU-capable), which runs the fah-client v8. Pin a
  version tag at build time; do not use `latest` in production.
- **CPU-only:** run with GPU disabled and SMP (multi-core) enabled
  (`--gpu=false --smp=true`, power `full`). Each worker gets one F@H
  Job; the client uses the pod's allocated CPU cores.
- **State:** the F@H client keeps work-unit state and `config.xml` in
  `/fah`. Each Job pod mounts a persistent volume at `/fah` (local-path
  PVC, one per worker — never share a `/fah` directory between pods, or
  work units are lost). Preload a tuned `config.xml` before first run.
  Run as a non-root uid:gid with read-write access to `/fah`.
- **Job shape — bounded, not endless.** F@H is inherently continuous
  (the client folds work unit after work unit). A Kueue Job must be
  finite, so each F@H Job is **bounded**: run the client for a fixed
  window (e.g. 6 hours) or a fixed number of work units, then send the
  client's finish/stop command and let the container exit so the Job
  completes and Kueue admits the next one. A small wrapper script in the
  Job handles the stop (start client → wait → send finish → wait for
  exit). The exact v8 stop command is a build-time detail — confirm it
  against the fah-client v8 docs when the Job is written; do not assume
  the v7 `FAHClient --send-command finish` syntax carries over unchanged.
  (Fallback: run F@H as a plain Deployment outside Kueue and let Kueue
  manage only the finite Jobs. That loses the queue/admit/complete
  cycle for F@H, so the bounded-Job pattern is preferred.)

### The air-gap problem — stated plainly

**Folding@home fundamentally needs the internet.** The client downloads
work units from F@H assignment servers and uploads completed results
back. There is no offline mode. The workers are air-gapped (no route to
the internet), so F@H **cannot run in the cluster as-is**. The options,
in order of preference:

1. **Narrow, F@H-only egress exception (recommended if F@H is wanted
   in the cluster).** Allow the F@H pods — and only them — to reach the
   F@H assignment/result servers through a controlled path on kubebase
   (an egress proxy or a NAT rule scoped to the F@H domains/IPs). This
   is a deliberate, scoped hole in the air gap. It is Mike's call, and
   it must be explicit — it changes the lab's security posture, even
   though it is narrow.
2. **Run F@H outside the air-gapped cluster.** Put the F@H client on a
   machine that already has internet (for example the 2080 box, whose
   RTX 2080 GPU would fold far faster than the workers' CPUs anyway)
   and report its stats into Grafana (see "Metrics" below). The cluster
   still gets its queue story from the engineering-test and benchmark
   Jobs. This keeps the air gap intact.
3. **Skip F@H; use a local CPU benchmark as the batch workload.** A
   prime-number / matrix-multiply benchmark Job needs no internet, no
   account, and still produces a real queue, real throughput, and real
   CPU graphs. It is less interesting as a story than F@H, but it is
   fully air-gapped and works today.

Do not hand-wave this: if Mike wants F@H *in the cluster*, option 1 is
required. There is no way to fold real F@H work units without the
client reaching F@H's servers.

### F@H identity — Mike must supply

- A Folding@home account (register at https://app.foldingathome.org)
  and its **account token** (v8 uses a token; the client is controlled
  from the web app). A **passkey** earns bonus points after 10 work
  units completed on time. A **team number** is optional (0 = no team).
- **Do not invent these.** No account, token, passkey, or team number
  is recorded here. Mike supplies them (or says to run anonymous, team 0)
  before the first F@H Job is built.

### Metrics F@H produces

- Work units completed (total + per hour), points earned (total + PPD,
  points per day), current work-unit progress %, job duration, and
  client errors (e.g. "no WUs available for this configuration").
- **How they reach Grafana:** the F@H client exposes its state via its
  local command/API interface and its logs. The practical path is a
  small exporter/sidecar (or a CronJob) that reads the client's state
  and exposes Prometheus metrics (`fah_work_units_completed_total`,
  `fah_points_total`, `fah_current_wu_progress`, `fah_ppd`), which
  Prometheus scrapes. Alternative: the client logs progress lines and
  Alloy ships them to Loki, graphed with LogQL. The exporter is
  cleaner for numeric time-series; the log path reuses the existing
  Alloy→Loki pipeline. Pick one at build time — do not build both.

## Workload 2 — the 2080 engineering tests

Mike's idle gaming PC (i9-9900K, 64 GB RAM, RTX 2080, driver 560.94 /
CUDA 12.6) will run three EV-business test projects:

1. **Axial-flux motor parameter calculator** — computes motor
   parameters (torque, back-EMF, inductance) from geometry/inputs.
2. **Battery pack sizer** — sizes a pack for the Ranger/Civic donor
   vehicles (capacity, voltage, cell count, layout).
3. **EV conversion quote estimator** — produces a cost estimate for a
   conversion (parts + labour) from a donor + spec.

### How they run, and how results reach Grafana

**The 2080 box is a separate Windows machine, NOT a K3s node.** It
does not join the cluster, and its jobs are not Kueue-managed. It is
an **external data source** whose results are fed into the lab's
monitoring. The integration reuses the pipeline that already works:

- Each test run on the 2080 box, on completion, **POSTs a structured
  JSON result to the kubebase :9001 listener**
  (`http://10.0.0.206:9001/` — the same endpoint the n8n storage
  workflow already posts alerts to). The 2080 box is on the LAN side,
  so it can reach 10.0.0.206:9001 directly. The listener appends one
  clean JSON line per result to a log file; Alloy tails it and ships it
  to Loki; Grafana graphs it with LogQL. (Use a separate log file from
  the disk-alert log, e.g. `/var/log/engineering_results.log`, with its
  own Alloy file-match stanza and Loki job label, so the two streams do
  not mix.)
- Result JSON per run: test name, run start/finish timestamps,
  duration seconds, pass/fail, and the key computed outputs (e.g. motor
  torque/back-EMF, pack kWh/cell count, quote total). Keep the schema
  stable across the three tests (same field names for the common
  fields) so one Grafana panel set covers all three.
- This gives Grafana a real "engineering work" story — run history,
  durations, and the computed values over time — without pretending the
  Windows box is a cluster node. If a test later becomes a container
  image, it can also run as a Kueue Job on the cluster; that is a
  future step, not the starting point.

## Grafana dashboards and panels

Two dashboards. The existing **"Cluster disk alerts"** dashboard stays
as-is. Add a new **"Batch compute"** dashboard. The panels below name
the metric/query and the datasource that feeds each one. Grafana is on
the **Tron theme** (Mike switched it 2026-11-17) — build the new panels
to match that dark, cool-colour look, consistent with the public demo
page (also dark / Tron-inspired).

### New: "Batch compute" dashboard

| Panel | What it shows | Metric / query | Datasource |
| --- | --- | --- | --- |
| Kueue queue depth over time | Backlog — how many workloads are waiting, per queue | `sum by (cluster_queue) (kueue_pending_workloads)` | Prometheus (Kueue :8443/metrics) |
| Jobs admitted vs completed / hour | Throughput — the queue actually moving work | `rate(kueue_admitted_workloads_total[1h])` and `rate(kube_job_status_succeeded[1h])` | Prometheus (Kueue + kube-state-metrics) |
| Admission wait time (p50 / p95) | How long jobs sit in the queue before starting | `histogram_quantile(0.5, rate(kueue_admission_wait_time_seconds_bucket[1h]))`, same at 0.95 | Prometheus (Kueue) |
| F@H work units completed | Folding throughput, cumulative + per hour | `fah_work_units_completed_total` (exporter) and `rate(...[1h])` | Prometheus (F@H exporter) |
| F@H points / PPD | The contribution score, and points per day | `fah_points_total` and `rate(fah_points_total[24h]) * 86400` | Prometheus (F@H exporter) |
| Job duration (p50 / p95) | How long batch jobs take end to end | `kube_job_status_completion_time - kube_job_status_start_time`, histogram_quantile p50/p95 | Prometheus (kube-state-metrics) |
| Worker CPU utilisation during batch runs | The "idle CPU now busy" story — proof the workers are doing work | `100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m])) by (instance))` | Prometheus (Node Exporter :9100) |
| Worker memory utilisation | Memory pressure while jobs run | `100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)` | Prometheus (Node Exporter :9100) |
| 2080 engineering test runs | Run history + duration per test, and the computed outputs (motor torque, pack kWh, quote total) over time | LogQL on `{job="engineering_results"} \| json \| unwrap <field>` (duration, output value), grouped by test name | Loki (Alloy → :9001 log) |
| Disk alerts (existing panels, linked) | Keep the disk story next to the compute story | The existing "Cluster disk alerts" panels | Loki (existing) |

The queue-depth, admission-wait, and worker-CPU panels are the ones
that most directly justify Grafana: they turn an idle cluster into a
visible, moving system. The F@H and 2080 panels are the workload story
on top.

### What is needed to feed these panels

The lab currently has **Loki, not Prometheus**. Kueue, Node Exporter,
kube-state-metrics, and the F@H exporter all speak Prometheus format,
so Grafana needs a Prometheus-compatible datasource. The honest
additions are:

- **Prometheus** — new component. Install as a host systemd service on
  kubebase (same pattern as Loki/Grafana: download on a machine with
  internet, transfer, install to `/usr/local/bin/prometheus`, config in
  `/etc/prometheus/`, data in `/var/lib/prometheus`). It scrapes Kueue
  `:8443/metrics`, Node Exporter `:9100` (kube1–3), kube-state-metrics,
  and the F@H exporter. Grafana adds it as a second datasource
  ("Prometheus (batch)"). This is the standard, most capable path.
- **kube-state-metrics** — new component, in-cluster. A small
  Deployment (standard image from its repo; pin the current release at
  build time) that exposes Job/pod/node state as Prometheus metrics
  (`kube_job_status_succeeded`, `kube_job_status_completion_time`,
  …). Needed for the jobs-completed and job-duration panels.
- **F@H exporter** — small, build-at-install-time. A sidecar or CronJob
  that reads the F@H client's local state and exposes the `fah_*`
  metrics above. (Or the Loki log-line alternative — pick one, not both.)
- **Alloy stanza for the engineering-results log** — a small addition
  to the existing `/etc/alloy/config.alloy` (new `local.file_match` +
  `loki.source.file` for `/var/log/engineering_results.log`,
  job label `engineering_results`). No new component, just config.

Without Prometheus, the Kueue/Node Exporter metrics cannot be graphed
in Grafana (Grafana cannot scrape Prometheus endpoints directly). The
Loki-only alternative — a job that scrapes Kueue's metrics and writes
the key numbers as JSON log lines — works but is a hack; Prometheus is
the right tool and the recommended path.

## Install / rollout steps (in order)

Air-gap rule throughout: download on a machine with internet, transfer
to kubebase with `scripts/kubebase-scp.sh`, then install. The K3s
cluster images go in via the `ctr` inject path (same as the other
images).

1. **Prometheus (kubebase host service).** Download the Prometheus
   tarball (pin the current release at build time), transfer, install
   to `/usr/local/bin/prometheus`, write
   `/etc/prometheus/prometheus.yml` with scrape jobs for Kueue
   (`kueue-controller-manager-metrics-service.kueue-system:8443`),
   Node Exporter (kube1–3 `:9100`), kube-state-metrics, and the F@H
   exporter (when it exists). Add a systemd unit, enable, start.
   Add Prometheus as a Grafana datasource.
2. **kube-state-metrics (in-cluster).** Download its image, inject via
   `ctr`, apply its manifests. Confirm `kube_job_status_succeeded`
   appears in Prometheus.
3. **Kueue (in-cluster).** Download `manifests.yaml` for **v0.20.6**
   (`https://github.com/kubernetes-sigs/kueue/releases/download/v0.20.6/manifests.yaml`)
   and the controller image it references
   (`registry.k8s.io/kueue/kueue:v0.20.6` — confirm from the manifest).
   Inject the image, then `kubectl apply --server-side -f manifests.yaml`.
   Confirm the `kueue-system` namespace and controller are Running and
   the CRDs (`clusterqueues.kueue.x-k8s.io`, `localqueues…`,
   `workloads…`) exist.
4. **Queues.** Apply the `ResourceFlavor cpu-workers`, `ClusterQueue
   batch` (quota from actual allocatable resources minus the n8n/Postgres
   reserve), and `LocalQueue batch` in namespace `batch`. Confirm with
   `kueuectl list clusterqueue` / `kubectl get clusterqueue`.
5. **First test Job (benchmark, no dependencies).** A CPU benchmark Job
   (prime-number / matrix-multiply, fixed work, completes in minutes)
   submitted to the `batch` LocalQueue. Confirm it queues, is admitted,
   runs, and completes — and that the queue-depth, admitted/completed,
   and worker-CPU panels move in Grafana. This validates the whole
   pipeline with zero external dependencies.
6. **2080 results feed.** Add the Alloy stanza for
   `/var/log/engineering_results.log`, add the `:9001` POST to the
   2080 test scripts (one JSON line per run), and build the 2080 panels
   in the "Batch compute" dashboard. This is independent of the cluster
   and can start as soon as a test run exists.
7. **Folding@home (only after the egress + identity decisions).**
   Build the `linuxserver/foldingathome` image into the cluster
   (inject), create the `/fah` PVCs, preload `config.xml` (with Mike's
   account token/passkey/team), and submit the first bounded F@H Job.
   Build the F@H exporter (or the log path) and the F@H panels.
   Confirm a work unit completes and the points/WU panels move.
8. **Dashboard polish.** Build the "Batch compute" dashboard with the
   panels above. Keep the existing "Cluster disk alerts" dashboard
   alongside; link the two.

## Open decisions for Mike

1. **Folding@home egress — the big one.** F@H needs to reach F@H's
   servers to download work units and upload results. Is a narrow,
   F@H-only egress exception (proxy/NAT on kubebase, scoped to the F@H
   domains) acceptable, or should F@H run outside the air-gapped
   cluster (e.g. on the 2080 box), or be skipped in favour of a local
   benchmark workload? No F@H in the cluster without this decision.
2. **Folding@home identity.** Do you have a Folding@home account (and
   passkey / team), or should one be created, or run anonymous (team 0)?
   Supply the account token + passkey + team number — or say anonymous
   — before the first F@H Job is built. Nothing is recorded here.
3. **Kueue now, or after the Proxmox rebuild?** Kueue + Prometheus +
   kube-state-metrics install cleanly on the current 3 workers and the
   queue config carries over to 6. But a F@H Job on kube1 would die
   with the kube1 wipe (its `/fah` volume lives on kube1's disk), so
   either pin early F@H Jobs to kube2/kube3 only, or wait until after
   the rebuild to start F@H. The benchmark Job and the 2080 feed are
   unaffected either way.
4. **Which workload goes first?** The benchmark Job (proves the queue
   immediately, no dependencies), the 2080 results feed (the EV-business
   story, independent of the cluster), or F@H (the most interesting
   story, but gated on decisions 1–2)? The recommendation below picks
   an order; say if you want a different one.
5. **Prometheus retention / disk.** Prometheus stores time-series on
   kubebase's disk. A modest retention (e.g. 15 days) is plenty for
   this lab; confirm the disk headroom on kubebase before enabling it,
   or set retention explicitly in the Prometheus flags.

## Recommendation — sequencing

1. **Build the platform first:** Prometheus + kube-state-metrics +
   Kueue, then the benchmark Job. This is the foundation, it gives
   Grafana real moving charts immediately (queue depth, admission,
   worker CPU), and it has zero external dependencies — nothing waits
   on Mike.
2. **Then the 2080 results feed** (POST to :9001 → Loki → Grafana).
   It is independent, it is the EV-business story, and it can start as
   soon as a test run exists.
3. **Defer Folding@home** until decisions 1–2 are made (egress +
   identity), and preferably until after the Proxmox rebuild so kube1's
   wipe does not kill in-progress work units. When it lands, use the
   bounded-Job pattern (fixed window / WU count, then complete).
4. **Defer:** JobSet (only if multi-pod jobs are needed later),
   KueueViz (optional UI), and any GPU flavour (only if a GPU node
   ever joins the cluster).

## Public demo note

The public demo (demolab.adhdsystems.com) **must not link the Forgejo
URL** — Mike does not want a potential employer seeing the self-hosted
Forgejo install URL right away. The repo is mentioned on the page, but
with no link. When the Kueue work is shown publicly (demo page, Grafana
screenshots, write-ups), link the **GitHub/GitLab mirror** of the
`homelab` repo instead — that mirror is planned but not yet done, so
until it exists, do not put any repo URL on the public demo. This design
note is an internal working doc, not a public page, so it may reference
the Forgejo repo; the public-facing artefacts must not.

- github.com/kubernetes-sigs/kueue/releases — latest **v0.20.6**
  (changes since v0.20.5); install
  `kubectl apply --server-side -f …/releases/download/v0.20.6/manifests.yaml`.
- pkg.go.dev/sigs.k8s.io/kueue — Kueue requires Kubernetes 1.29+;
  KueueViz dashboard; core APIs v1beta2.
- kueue.sigs.k8s.io (via Giant Swarm / Cast AI docs) — ClusterQueue /
  LocalQueue / ResourceFlavor, StrictFIFO / BestEffortFIFO, metrics
  `kueue_pending_workloads`, `kueue_admitted_workloads_total`,
  `kueue_cluster_queue_resource_usage`,
  `kueue_admission_wait_time_seconds`; metrics endpoint
  `kueue-controller-manager-metrics-service:8443/metrics` (TLS).
- github.com/foldingathome/containers — official containers are GPU
  only (`fah-gpu`, `fah-gpu-amd`); design rules: mount persistent
  storage at `/fah`, preload a tuned `config.xml`, run as uid:gid (not
  root), monitor via logs, control with files; tags are CalVer.
- hub.docker.com/r/linuxserver/foldingathome — community image, CPU
  capable (x86-64 + arm64), fah-client v8, account token from
  https://app.foldingathome.org, controlled from the web app.
- Folding@home client behaviour (Percona / F@H docs) — the client
  downloads work units from F@H servers over the internet and uploads
  results when complete; a work unit takes hours to days depending on
  hardware.
