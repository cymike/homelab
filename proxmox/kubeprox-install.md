# kubeprox install — step by step

Physical access required. kube1 has no IPMI/iDRAC, so this is a
hands-on install: boot from USB (or DVD) and run the Proxmox installer.

## 0. Before you start

- Confirm the pre-rebuild checklist in `proxmox/README.md` (backups
  current, kube1 cordoned, note the IPs).
- Have the Proxmox VE ISO ready. Download the latest Proxmox VE ISO from
  https://www.proxmox.com/en/downloads (the `proxmox-ve_*.iso`).
  Write it to a USB stick (e.g. with Balena Etcher, Rufus, or `dd`), or
  burn it to a DVD — kube1 has a DVD drive (sr0).
- Have a keyboard + monitor on kube1 (or a crash cart).

## 1. Boot the installer

- Insert the USB stick (or DVD), power on kube1, press F12 (Dell boot
  menu) and select the USB/DVD device. If F12 does not come up, press F2
  for BIOS setup and set the boot order there.
- At the Proxmox installer menu, choose "Install Proxmox VE (Graphical)".

## 2. Install

- Accept the EULA. Select the install target disk: **sda** (466 GB).
  (sdb 3.6 TB stays for VM disks — do not install Proxmox onto sdb.)
- Set the timezone (America/Los_Angeles), a root password, and an admin
  email.
- **Management network — corrected 2026-11-17:** kube1 has **no LAN
  NIC** (its three NICs are the isolated-net NIC + two secondary-switch
  NICs; see the hardware scan in `proxmox/README.md`). So the Proxmox
  management IP goes on the **isolated network (10.11.175.0/24)**, on the
  Intel I217-LM interface (currently `enp0s25`, the one carrying
  10.11.175.101). Set: **IP 10.11.175.201/24**, gateway 10.11.175.1,
  DNS 10.0.0.206, hostname **kubeprox**. (The earlier draft of this guide
  said 10.0.0.207 — that was wrong; kube1 cannot reach the LAN directly.)
  Proxmox will be reachable from kubebase (10.11.175.130) and from the
  LAN via kubebase's routing. The VMs themselves also use the isolated
  network (10.11.175.0/24) — see step 4.
- Let the installer finish and reboot. Remove the USB/DVD when prompted.

## 3. First login + updates

- Open https://10.11.175.201:8006/ in a browser (reachable via
  kubebase; from the LAN it routes through kubebase at 10.0.0.206).
  Log in as root.
- The free (no-subscription) Proxmox install shows a nag on login; that
  is expected and harmless.
- **No internet on this host:** kubeprox sits on the isolated network,
  which has no route to the internet — so `apt update` / Proxmox updates
  will fail until a package source is arranged. That is the same air-gap
  constraint as the rest of the lab and is NOT a blocker for the install
  or the VMs. Defer updates; when they are wanted, download the .debs
  elsewhere and transfer them in (same flow as the K3s images), or route
  a temporary proxy through kubebase. Do not re-cable a NIC to the LAN
  just for updates — that would break the air gap.

## 4. Networking for the VMs (isolated network)

The VMs must join the K3s cluster on the isolated network
(10.11.175.0/24). In the Proxmox web UI, create a Linux bridge (e.g.
`vmbr0`) attached to the physical NIC that is cabled to the isolated
network, with **no IP address on the bridge itself** (the VMs get their
own 10.11.175.x addresses). The management bridge (`vmbr0`, on the
isolated NIC) stays as it is for Proxmox itself.

Which physical NIC is on the isolated network: **enp0s25 (Intel
I217-LM, the onboard NIC)** — confirmed 2026-11-17, it is the one
carrying 10.11.175.101 on baremetal kube1. Attach `vmbr0` to `enp0s25`.

The other two NICs (enp11s0f0, enp11s0f1 — Broadcom BCM5709) are cabled
to the **secondary inter-node switch** (see the hardware scan in
`proxmox/README.md`). They carry no IPv4 today (link-local only). Do
not attach them to a bridge yet — a second bridge (`vmbr2`) for the
inter-node secondary network is a later step, once that network gets
static IPs (e.g. 10.11.176.0/24).

## 5. Create the VMs

See `vms/kube1.md`, `vms/kube4.md`, `vms/kube5.md`, `vms/kube6.md` for
the specs. Create them in the Proxmox web UI (or with `qm create`).
Install Ubuntu on each (the same Ubuntu the workers run today), then
join them to the K3s cluster as agents pointing at kubebase
(10.11.175.130:6443) — the same join flow the baremetal workers used.

## 6. Bring kube1's services back

- Re-run the Node Exporter playbook (`ansible/`) against the new kube1
  VM (10.11.175.101) so its disk metrics return.
- Uncordon the new kube1 node (`kubectl uncordon kube1`) once it is
  Ready and reporting metrics.
- Confirm `kubectl get nodes` shows all six workers Ready, and the n8n
  storage workflow is polling kube1 again (check the alert log / Grafana).
