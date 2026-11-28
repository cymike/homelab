# Folding@home infrastructure — secondary network + kubebase relay

The Folding@home **client is NOT installed yet**. This folder holds the
infrastructure that makes it possible: the secondary inter-node network
(10.11.176.0/24) and the kubebase tinyproxy relay (F@H traffic only).

## Secondary network — 10.11.176.0/24

A second physical network cabled between the nodes through a switch,
totally internal to the nodes. Assigned 2026-11-17 evening. No default
gateway on any secondary interface (this is a link-local inter-node
network; a gateway would break the isolated-net routing).

| Node | Secondary NIC | IP |
|------|--------------|----|
| kube1 VM | eth1 (2nd vNIC on vmbr2) | 10.11.176.1 |
| kube2 (baremetal) | enp1s0f1 (Intel I350) | 10.11.176.2 |
| kube3 (baremetal) | enp1s0f1 (Intel I350) | 10.11.176.3 |
| kube4 VM | eth1 (2nd vNIC on vmbr2) | 10.11.176.4 |
| kube5 VM | eth1 (2nd vNIC on vmbr2) | 10.11.176.5 |
| kube6 VM | eth1 (2nd vNIC on vmbr2) | 10.11.176.6 |
| kubeprox | vmbr2 | 10.11.176.201 |

- **vmbr2 on kubeprox** is backed by nic1 (Broadcom). Both Broadcom ports
  were DOWN at first and needed `ip link set up` + an autoneg kick;
  nic1 was verified on the secondary switch by test IPs + ping to
  kube2/kube3.
- The 4 VMs got a second vNIC hotplugged (no reboots), attached to vmbr2.
- Persistent via netplan `/etc/netplan/60-secondary.yaml` (mode 600) on
  each node — copies in `netplan/`. The VM files match by MAC address
  (the hotplugged NIC comes up as ens19; netplan renames it to eth1).
- Verified: full-mesh ping 0% loss; primary isolated-net IPs (10.11.175.x)
  still work; K3s stayed healthy (all 7 nodes Ready).

## kubebase relay — tinyproxy 1.11.3

kubebase is dual-homed (ens3 LAN 10.0.0.206, ens4 isolated 10.11.175.130)
and its **LAN side reaches the internet** (verified 2026-11-17: `apt
install tinyproxy` worked directly on kubebase). Only the isolated side
and the workers are air-gapped. The relay lets F@H traffic out while the
air gap holds for everything else.

- Listens on **10.11.175.130:8888**, enabled (survives reboot).
- Lockdown: `Allow` only 10.11.175.0/24 and 10.11.176.0/24; `Filter`
  whitelist only `foldingathome.org` with `FilterDefaultDeny Yes`;
  `ConnectPort` 443 + 8080 only.
- AppArmor fix: `/etc/apparmor.d/local/tinyproxy` allows reading
  `/etc/tinyproxy/fah-filter` (copy in this folder).
- Config: `tinyproxy.conf`, filter: `fah-filter`.

End-to-end tests (2026-11-17 evening): assign1/assign2.foldingathome.org
via proxy → HTTP 200; example.com via proxy → blocked (000); google.com
→ 403; direct (no proxy) from kube1 to F@H → HTTP 000 (air gap holds).

**Caveat:** the filter matches `foldingathome.org` hostnames. If a future
F@H work server is addressed by bare IP, the filter will refuse it — the
denial appears in `/var/log/tinyproxy/tinyproxy.log`; whitelist that IP
then.

**F@H client proxy address for the future install:**
`http://10.11.175.130:8888`

## What proved its worth already

During final verification the same evening, kubeprox's nic0 (Intel
I217-LM, e1000e) hit the known "Detected Hardware Unit Hang" — the primary
net died (kubeprox + all 4 VMs NotReady on 10.11.175.x). The secondary
network was the only way in: kube2 could ping kubeprox's vmbr2
(10.11.176.201) and all VM secondary IPs, proving host + VMs were alive
and only the primary net was dead. SSH via
`ssh -J cy@10.11.175.121 root@10.11.176.201` found vmbr0 UP but nic0 hung;
`ip link set nic0 down; sleep 3; ip link set nic0 up` restored it (1000
Mbps full duplex, hang messages stopped). All 7 nodes Ready again. Known
Intel I217-LM driver bug — may recur; the reset is the fix.

## Next step

Install the Folding@home client (anonymous, team 0, smallest
project/dataset first), pointed at the proxy above, as bounded Kueue Jobs
in the `batch` namespace.
