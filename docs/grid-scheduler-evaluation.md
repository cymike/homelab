# Grid Scheduler evaluation — for the air-gapped K3s homelab

Evaluated 2026-11-17. Source for the original ask: https://gridscheduler.sourceforge.net/

## Verdict: SKIP — do not install Grid Scheduler (or its live fork) on this lab

The project Mike linked to is dead, and the thing it would add — a second, host-level batch scheduler — fights the scheduler the cluster already has. The batch work this lab actually needs is already covered by K3s Jobs/CronJobs. If queueing ever becomes a real need, the right answer is Kueue (Kubernetes-native), not a parallel scheduler.

## What Grid Scheduler is

A batch-queuing system for distributed resource management: users submit jobs (`qsub`), the scheduler queues them, and dispatches them to execution hosts according to queues, priorities, and resource requests. It handles job arrays, parallel (MPI) jobs, resource reservations, and fair-share policies across many users — the classic HPC cluster scheduler.

### Lineage

- **Sun Grid Engine (SGE)** — Sun Microsystems, open-sourced 2001.
- **Oracle Grid Engine** — after Oracle bought Sun (2010), Oracle stopped publishing source changes. The community forked.
- **Open Grid Scheduler** — the community fork, hosted at gridscheduler.sourceforge.net. This is the project Mike's link points to.
- **Son of Grid Engine** — another fork; now inactive.
- **Univa Grid Engine** — commercial fork; Univa acquired the Grid Engine IP/trademarks in 2013, then was acquired by Altair in 2020.
- **Open Cluster Scheduler (OCS)** — the current, actively maintained open-source fork, built by the original Grid Engine developers at HPC Gridware. Current release **9.1.0** (March 2026; 9.1.5 out by Aug/Sep 2026). Commercial companion: Gridware Cluster Scheduler (GCS) 9.1.x.

### The key finding: the linked project is dead

- gridscheduler.sourceforge.net lists its **"Current Release" as Grid Engine 2011.11p1** — from 2012. The site's news stops in 2013.
- Open Hub marks **Open Grid Scheduler as Inactive** (analysis 2025-12-28).
- The DRMAA project recommends **Open Cluster Scheduler** as the only Grid Engine implementation still under active development.

Installing the linked project would mean running 14-year-old, unmaintained scheduling software. Any Grid Engine evaluation in 2026 is really an evaluation of **Open Cluster Scheduler 9.1.x**, not of gridscheduler.sourceforge.net.

### What the live fork (OCS 9.1) looks like

- **Architecture:** a `qmaster` daemon on one host (plus an optional shadow master), an `execd` daemon on every compute host, and submit/admin clients. Jobs are host processes (scripts/binaries), not containers.
- **Current features:** topology-aware placement, NVIDIA GPU support (`qgpu`), a Prometheus/Grafana metrics exporter (`qtelemetry`, beta), systemd integration (daemons as systemd services, jobs under systemd/cgroup control), TLS between components, Munge authentication.
- **Install:** an upstream quick-install script (`ocs.sh` from github.com/hpc-gridware/quickinstall) that fetches packages and configures qmaster + execd. It downloads from the internet, so air-gapped use means fetching the packages on a connected machine and transferring them — same download-then-transfer path as the rest of this lab.

## What K3s already provides

| Need | K3s native | Grid Engine / OCS |
|---|---|---|
| Run a command/script to completion | `batch/v1` **Job** (retries, backoff, parallelism, completions) | `qsub` |
| Run it on a schedule | **CronJob** | `qsub` + cron, or Grid Engine's own calendar |
| Cap how much a namespace/user can consume | **ResourceQuota**, **LimitRange** | Queues + resource quotas |
| Hold jobs in a queue until capacity is free | Not natively — a Job just sits `Pending` | Yes — queues are the core feature |
| All-or-nothing (gang) scheduling for multi-pod jobs | Not natively | Yes |
| Fair-share across users/tenants | Not natively | Yes — share tree, functional and override policies |
| Run MPI / multi-node parallel jobs | JobSet / MPI Operator (add-ons) | Yes, natively |

The gap is real but narrow: K3s lacks a **queue**, **gang scheduling**, and **fair-share**. Those are exactly what **Kueue** adds, natively:

- **Kueue** (kubernetes-sigs, GA since Kubernetes 1.30, actively developed in 2026) is a queueing controller that works *alongside* kube-scheduler instead of replacing it. Jobs are created suspended; Kueue admits them when quota/capacity is available. It provides ClusterQueue/LocalQueue/ResourceFlavor, StrictFIFO/BestEffortFIFO, gang scheduling, fair sharing, and topology-aware placement, and it integrates with Job, CronJob, JobSet, MPIJob, RayJob, and TrainJob. Install is a single `manifests.yaml` applied to the cluster. K3s v1.36.4 (this lab) meets its Kubernetes-version requirement.

## Fit for THIS lab

### The use case is thin

What batch/compute work would actually run here?

- **EV business test projects** (axial-flux motor calculator, battery pack sizer, quote estimator) — small scripts, run once or on demand. A K3s Job or a local run is enough.
- **Swapledger data work** (scraping, imports) — small, scripted, mostly manual. A CronJob covers the scheduled part.
- **Local LLM work** (Ollama) — runs on the single GPU gaming PC / the planned TN2 3060, not as a multi-node batch job.
- **n8n workflows, the Discord job bot** — long-running services, not batch jobs.

None of these need a multi-node queue with fair-share, and none involve multiple users competing for the cluster. There is no backlog of jobs waiting for capacity — the cluster is mostly idle. A queue solves a contention problem this lab does not have.

### Two schedulers, one set of nodes

This is the decisive problem. OCS schedules **host processes** via `execd` on each node; K3s schedules **containers** via kubelet on the same nodes. The two schedulers do not coordinate and do not share a view of resources. On 3–6 small nodes you would have to either:

- **Partition the nodes** (e.g. some nodes for K3s, some for Grid Engine) — wasteful at this scale, and it shrinks the K3s cluster; or
- **Let them share nodes** — both schedulers will over-commit the same CPU/RAM, because neither knows what the other has placed. Jobs get OOM-killed or starved, and neither scheduler's accounting is trustworthy.

K3s Jobs + Kueue keep one scheduler and one resource view. That is the correct shape for a cluster this size.

### Air-gap install and operating effort

- OCS: transfer packages to kubebase, install qmaster (+ shadow master for HA) and execd on **every** worker host as systemd services, configure cell/spool (historically Berkeley DB or a shared directory), define queues/hosts/users, open the scheduler ports between hosts on the isolated network, and then operate a second, separate system (its own users, queues, logs, and failure modes) alongside K3s. Real work, for a second scheduler.
- Kueue (if ever needed): transfer one container image, apply one manifest to the cluster, define a ClusterQueue + LocalQueue in YAML. It is managed like everything else in the cluster.

### Skill / portfolio angle

Mike is moving sysadmin → SRE/DevOps/Platform. The 2026 Kubernetes-native batch stack (Job, JobSet, Kueue) is what platform roles ask for. Grid Engine is legacy HPC — still used in bioinformatics and some HPC shops, but the specific fork Mike linked is dead, and the skill does not transfer to the SRE roles he is targeting. If the goal were learning a batch scheduler for its own sake, Slurm is the dominant HPC scheduler (and NVIDIA acquired SchedMD, its company, in Dec 2025) — but Slurm has the same two-scheduler problem on this cluster.

## Recommendation: SKIP

- **Do not install Open Grid Scheduler** (the linked project). It is unmaintained since 2012.
- **Do not install Open Cluster Scheduler on this lab either.** It is alive and well-maintained, but it is the wrong shape for a 3–6 node K3s cluster: it adds a second, uncoordinated scheduler for a contention problem the lab does not have, and it costs real install/operating effort in an air-gapped setup.
- **Use instead:** K3s **Jobs** for one-off work and **CronJobs** for scheduled work — both already available, no install needed. Example: the EV test projects and Swapledger imports run as Jobs; anything periodic runs as a CronJob.
- **If queueing/fair-share ever becomes a real need** (e.g. multiple people or many concurrent training jobs competing for the GPUs), add **Kueue** — it is the Kubernetes-native answer, it keeps one scheduler, and it installs as a single manifest. Revisit then; do not pre-build it now.
- **Revisit Grid Engine/OCS only if** a dedicated, non-K3s compute pool appears — e.g. a separate set of bare-metal hosts (not K3s nodes) running long, parallel, multi-node jobs for multiple users. That is not this lab.

## If Mike still wants to try OCS (minimal path, for reference only)

1. On a connected machine, fetch the OCS 9.1.x packages (or the `ocs.sh` quick-install script from github.com/hpc-gridware/quickinstall) and transfer them to kubebase.
2. On kubebase, install the **qmaster** (master) service; on each worker, install the **execd** service. Both run as systemd units (`ocs<port>-qmaster.service`, `ocs<port>-execd.service`).
3. Configure the cell, add the hosts, define at least one queue, and add a submit user.
4. Submit a test job with `qsub` and confirm it runs on a worker (`qstat`, `qhost`).
5. Expect to also decide: which nodes (if any) are Grid Engine-only vs shared with K3s, and how to keep the two schedulers from over-committing the same hosts. There is no clean answer to that on 3–6 nodes — which is why the recommendation is to skip.

## Sources (checked 2026-11-17)

- gridscheduler.sourceforge.net — "Current Release: Grid Engine 2011.11p1"; news ends 2013.
- Open Hub (openhub.net) — Open Grid Scheduler listed as Inactive.
- Wikipedia, "Oracle Grid Engine" — lineage: Sun → Oracle → Open Grid Scheduler / Son of Grid Engine / Univa; 2023, former Grid Engine developers began Gridware Cluster Scheduler from Open Cluster Scheduler.
- gridengine.eu / drmaa2.org / HPCwire — Open Cluster Scheduler 9.1.0 and Gridware Cluster Scheduler 9.1.0 released March 2026; 9.1.5 (Qontrol multi-cluster) Aug 2026; OCS is the actively developed fork.
- hpc-gridware.com — OCS systemd integration; qmaster/execd as systemd services; `ocs.sh` quick-install.
- drmaa.org — DRMAA implementations: "Our recommended option is Open Cluster Scheduler, which is still under active development."
- kueue.sigs.k8s.io / pkg.go.dev/sigs.k8s.io/kueue — Kueue: Kubernetes-native queueing, gang scheduling, fair sharing, integrations (Job, CronJob, JobSet, MPIJob, RayJob, TrainJob); GA since K8s 1.30.
