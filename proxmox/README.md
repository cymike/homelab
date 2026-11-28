# Proxmox — the kubeprox rebuild

Plan (Mike, 2026-11-16): wipe baremetal kube1 and reinstall it as a
Proxmox host named **kubeprox**, running a kube1 VM plus kube4/5/6 VMs.
The cluster grows from 3 workers to 6.

## Why this needs Mike in person

kube1 is a **Dell Precision Tower 7810 workstation** — it has NO
IPMI/iDRAC and no out-of-band management. There is no remote way to boot
it from an ISO, change the BIOS boot order, or reinstall the OS. The
install needs someone physically at the machine with a Proxmox USB stick
(or DVD — the box has a DVD drive). Do NOT attempt a remote reinstall
(kexec, or installing Proxmox packages on top of Ubuntu): if it fails
there is no remote recovery path, and the node would be bricked until
someone is on site.

What Lytria can do without Mike: everything in this folder (the ISO is
staged, the install steps are written, the VM specs are ready). What
needs Mike: booting the installer and running through it once.

## Host hardware (verified live 2026-11-17, before the wipe)

- Dell Precision Tower 7810, 2× Intel Xeon E5-2630 v4 @ 2.20GHz
  (20 cores / 40 threads total)
- 60 GB RAM (59 GB available)
- sda 466 GB (WDC WD5000BPKT) — current OS/boot disk, root is /dev/sda2
  (457 GB, only 18 GB used)
- sdb 3.6 TB (WDC WD40EZRZ) — data disk
- **GPU: NVIDIA Quadro K620** (GM107, Maxwell, 2 GB DDR3, 384 CUDA
  cores, 45W, no PCIe power connector). No NVIDIA driver installed, so
  it is idle today. See `docs/hardware-scan-and-upgrades.md` for the
  upgrade note.
- **NICs (three physical, mapped 2026-11-17):**
  - `enp0s25` — Intel I217-LM (onboard). Carries 10.11.175.101/24, the
    **isolated K3s network**. This is the NIC Proxmox management
    (10.11.175.201) and the `vmbr0` bridge attach to. **kube1 has no LAN
    NIC** — it cannot reach 10.0.0.0/24 directly.
  - `enp11s0f0`, `enp11s0f1` — Broadcom NetXtreme II BCM5709 (dual-port
    PCIe). Cabled to the **secondary inter-node switch** (the
    nodes-only network). Both UP, but **no IPv4 address** — link-local
    IPv6 only. The switch is live; the network is unconfigured. To use
    it, assign static IPs (e.g. 10.11.176.0/24).
- **kube2 / kube3 (for reference):** 4 CPU / 3 GB RAM each, 238 GB SSD,
  Intel HD Graphics 630 only (no discrete GPU). Each has 4× Intel I350
  ports: `enp1s0f0` DOWN, `enp1s0f1/2/3` UP on the secondary switch
  (link-local only), plus `enp0s31f6` (Intel I219-LM) on the isolated
  network (10.11.175.121 / .149).

## Pre-rebuild checklist (do these first)

1. **Backups are current.** n8n + Postgres already run on kube2
   (moved 2026-11-16), so the wipe does not take them down. Fresh
   pg_dump taken 2026-11-17 before the wipe: 9.4 MB, 132 tables, valid
   (`n8n_prod_backup_20261117_210744.sql.gz` in `/home/cy/k3s-backups/`).
   **Fixed the same day:** the backup script (`/home/cy/k3s-airgap/
   postgres_backup.sh`) still targeted kube1 (10.11.175.101) even though
   Postgres moved to kube2 — that is why the Nov 15/16 nightly backups
   were empty 20-byte files. The script now targets kube2
   (10.11.175.121), root's automation key is authorized on kube2, and a
   fresh run produced a real 9.4 MB backup. The nightly cron works again.
2. **kube1 is cordoned** (SchedulingDisabled) — it already is, and has
   been since 2026-11-16. Confirm with `kubectl get nodes` before the wipe.
3. **Node Exporter on kube1 will die with the wipe.** It is a host service
   on baremetal kube1. After the kube1 VM is up, re-run the Ansible
   playbook (`ansible/`) against the new kube1 VM IP so its disk metrics
   come back.
4. **Note the isolated-network IPs.** kube1 VM takes 10.11.175.101 (the
   baremetal kube1 address). kube4/5/6 need new addresses in 10.11.175.0/24
   — see `vms/` for the proposed ones (confirm they are free first).

## Files

- `kubeprox-install.md` — step-by-step Proxmox install (physical access).
- `vms/kube1.md`, `vms/kube4.md`, `vms/kube5.md`, `vms/kube6.md` — VM specs.
