# Hardware scan + upgrade notes — the K3s nodes

Scanned live 2026-11-17 (before the kube1 Proxmox rebuild), via kubebase
SSH to each node. This is the baseline for the rebuild and for any later
GPU / NIC / RAM upgrades.

## The three nodes, as scanned

### kube1 — 10.11.175.101 (Dell Precision Tower 7810)
- CPU: 2× Intel Xeon E5-2630 v4 @ 2.20 GHz — 20 cores / **40 threads**
- RAM: **60 GB** (59 GB available)
- Disks: sda 466 GB (WDC WD5000BPKT, OS/boot, root /dev/sda2 457 GB,
  18 GB used); sdb 3.6 TB (WDC WD40EZRZ, data); sr0 DVD drive
- **GPU: NVIDIA Quadro K620** (GM107, Maxwell, 2 GB DDR3, 384 CUDA
  cores, 45W TDP, no PCIe power connector). **No NVIDIA driver
  installed** (`nvidia-smi` not found), so it is idle today. It is a
  real, working GPU — just unused.
- NICs:
  - `enp0s25` — Intel I217-LM (onboard). **10.11.175.101/24, the
    isolated K3s network.** Default route via 10.11.175.1 (does not
    route to the LAN by design).
  - `enp11s0f0`, `enp11s0f1` — Broadcom NetXtreme II BCM5709
    (dual-port PCIe). Cabled to the **secondary inter-node switch**.
    Both UP, **no IPv4 address** — link-local IPv6 (fe80::/64) only.
- OS: Ubuntu 26.04.1 LTS
- Role: being rebuilt as **kubeprox** (Proxmox host) 2026-11-17; the
  kube1 VM + kube4/5/6 VMs will run on it.

### kube2 — 10.11.175.121
- CPU: **4 threads** (small box — likely a mini-PC / SFF)
- RAM: **3 GB** total
- Disk: sda 238.5 GB (SK hynix SC311 SSD); sr0 DVD drive
- GPU: Intel HD Graphics 630 (integrated, Kaby Lake) only — **no
  discrete GPU**
- NICs:
  - `enp0s31f6` — Intel I219-LM (onboard). **10.11.175.121/24, the
    isolated K3s network.**
  - `enp1s0f0` — Intel I350, **DOWN** (4th port, unused)
  - `enp1s0f1`, `enp1s0f2`, `enp1s0f3` — Intel I350, UP, cabled to the
    **secondary inter-node switch**. All **no IPv4** — link-local
    IPv6 only.
- Runs: n8n + Postgres (moved here 2026-11-16), Node Exporter

### kube3 — 10.11.175.149
- CPU: **4 threads**
- RAM: **3 GB** total
- Disk: sda 238.5 GB (TOSHIBA THNSNK25 SSD); sr0 DVD drive
- GPU: Intel HD Graphics 630 (integrated) only — **no discrete GPU**
- NICs: same layout as kube2 — `enp0s31f6` on the isolated network
  (10.11.175.149/24), `enp1s0f0` DOWN, `enp1s0f1/2/3` UP on the
  secondary switch (link-local only).
- Runs: Node Exporter

## The secondary inter-node network (what it is, what it is not)

- There is a **second physical network** cabled between the nodes
  through a switch, separate from the 10.11.175.0/24 isolated K3s
  network. kube1 contributes 2 ports, kube2 and kube3 contribute 3
  ports each (8 links total into the switch).
- **It is cabled and the links are UP, but it is unconfigured:** every
  secondary port has only a link-local IPv6 address (fe80::/64). No
  IPv4 address is assigned on any of them, so no IP traffic can use it
  today.
- **To use it:** assign static IPv4 addresses to the secondary
  interfaces, on a subnet of their own (suggested: **10.11.176.0/24**,
  e.g. kube1 .101, kube2 .121, kube3 .149, kubeprox VMs as needed).
  No gateway, no DNS — it is a nodes-only fabric for compute traffic
  (the Folding@home / batch-compute data path).
- **Folding@home data path (Mike, 2026-11-17):** kubebase acts as the
  jumpbox to send and receive Folding@home data (it has the LAN side),
  and the nodes share compute over the secondary network. Start with
  the smallest project/dataset possible (limited resources). The 2080
  box is a maybe — it has its own workloads. No Folding@home account
  yet. Kueue comes after the Proxmox rebuild.
- After the rebuild, the kube1 VM and kube4/5/6 VMs can attach a second
  vNIC to a `vmbr2` bridge on kubeprox (backed by enp11s0f0/f1) to join
  this secondary network.

## GPU situation + low-power upgrade options

### Today
- Only kube1 has a discrete GPU: the **Quadro K620**. It is a low-end
  Maxwell card (2014-era, 2 GB DDR3, 384 CUDA cores, 45W). It is fine
  for a display output and very light CUDA / Folding@home GPU work,
  but it is slow by modern standards and has only 2 GB of VRAM. It
  needs the NVIDIA driver installed before it does anything
  (`nvidia-smi` is not present).
- kube2/kube3 have **no discrete GPU** — Intel integrated graphics
  only. They can only do CPU compute.

### What specs matter for a low-power GPU upgrade
- **TDP (power draw):** the constraint Mike named is *low power*. The
  K620 is 45W and draws all its power from the PCIe slot (no extra
  connector). A good low-power upgrade stays in that class: **≤ 75W**
  (the PCIe slot limit, no auxiliary power cable needed). Anything
  above 75W needs a 6/8-pin PCIe power cable and a PSU that has one.
- **VRAM:** the K620's 2 GB is the real limit for modern work (LLM
  inference, larger Folding@home work units, CUDA). A meaningful
  upgrade wants **8 GB or more**.
- **Architecture / CUDA:** the K620 is Maxwell (CUDA compute 5.0).
  Modern CUDA toolkits and frameworks have dropped Maxwell. An upgrade
  to Turing (compute 7.5) or newer keeps current-driver and current-
  CUDA support.
- **Form factor:** kube1 is a full tower (fits full-height, dual-slot
  cards). kube2/kube3 are small boxes — check their PCIe slot and
  physical clearance before buying anything for them; they may only
  take low-profile single-slot cards, if they have a free slot at all.

### Candidate low-power upgrades (for kube1, the tower — the only node
with room and a proven GPU slot)
- **NVIDIA Tesla T4** — 70W (slot-powered, no cable), 16 GB GDDR6,
  Turing, 2,560 CUDA cores + Tensor cores. The standard low-power
  datacenter GPU. Single-slot, low-profile-capable. Strong for
  inference and Folding@home. Used market is the realistic source.
- **NVIDIA RTX A2000** — 70W, 6 GB (or 12 GB) GDDR6, Ampere, 3,328
  CUDA cores + Tensor / RT cores. Faster than a T4 for most work, but
  less VRAM in the 6 GB version. Also slot-powered.
- **NVIDIA Quadro P2000 / P2200** — 75W, 5 GB GDDR5X, Pascal. Older,
  cheaper, still current-driver supported. A modest step up from the
  K620, not a big one.
- **GTX 1650 / RTX 3050 6 GB (Mike, 2026-11-18)** — both slot-powered
  (≤75W, no aux cable), which sidesteps the open question of whether
  the 7810's PSU has a PCIe power cord available. 1650: Turing, 4 GB,
  cheapest; 3050 6 GB: Ampere, 6 GB, 70W, current-driver / CUDA 12,
  NVENC, Folding@home-capable — the better of the two if the price is
  close. A future consideration in a number of weeks, not a buy now.
- **Keep the K620** for now if the goal is just to *have* a GPU in the
  lab (display + light CUDA). It costs nothing and is already installed.
  Install the driver and it works. Upgrade only when a workload
  (Folding@home GPU, LLM inference, CUDA) actually hits the 2 GB wall.
- **Not recommended for this lab:** anything over 75W (RTX 3060,
  RTX 4060, etc.) — they need auxiliary power the nodes may not have,
  and they draw far more power/heat than a 24/7 homelab wants. The
  RTX 2080 already lives in the separate 2080 box for that class of work.

### Before buying anything
- Confirm the PCIe slot is free and the card physically fits (kube1's
  tower is fine; kube2/kube3 need a physical check).
- Confirm the PSU has the headroom (kube1's is a workstation PSU;
  a 70W slot-powered card is safe). Open question (2026-11-18):
  whether the 7810 PSU has a PCIe power cord available at all — a
  slot-powered card (1650 / 3050 6 GB / T4 / A2000) makes it moot.
- Install the NVIDIA driver on kube1 first and confirm the K620 works
  (`nvidia-smi`) — that validates the driver path before spending on
  a better card.
- The 2080 box (i9-9900K, RTX 2080) remains the heavy-GPU machine;
  the nodes' GPUs are for light / always-on work, not for replacing it.

## RAM / CPU notes
- kube2 and kube3 are the tight ones: **3 GB RAM each**. That is very
  little for a K3s worker running n8n + Postgres + Node Exporter
  (kube2) — it works today, but there is no headroom for batch jobs.
  If the nodes get a RAM upgrade, kube2/kube3 are the priority (even
  8 GB each would change the picture). Check whether their RAM is
  soldered or socketed before planning.
- kube1 (40 threads / 60 GB) is the compute workhorse and the Proxmox
  host — its resources are what the six VMs share after the rebuild.
