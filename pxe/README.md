# PXE boot — kubebase as the boot server

kubebase acts as the PXE/TFTP/HTTP boot server for the isolated network
(10.11.175.0/24), so baremetal nodes can network-boot an installer without
a USB stick or DVD. Built 2026-11-17 after the Proxmox ISO would not boot
from a Ventoy USB.

> **Status 2026-11-17: PXE install of Proxmox does NOT work on this
> hardware — do not use it for the kubeprox install.** Two verified
> blockers: (1) **UEFI iPXE scripting is broken on the 7810's firmware**
> — `ipxe.efi` loads and fetches `autoexec.ipxe` via TFTP ("ok") but never
> executes it, not even a first-line `echo` (proven with a diagnostic
> script); the embedded script does not run either. Always PXE-boot
> **legacy/BIOS** on this box (`undionly.kpxe` executes scripts fine).
> (2) **The Proxmox VE 9.2 installer initrd has no network drivers**
> (verified by extraction: zero `.ko` files under `drivers/net/` — no
> bnx2, e1000e, igb), so the installer shows only loopback, cannot
> download the ISO via `proxmox-iso-url`, and stops with "no device with
> valid iso found". A Debian 13 netboot test hit the same wall, which
> proves the PXE server itself (ISC DHCP + dnsmasq TFTP + HTTP) is good
> — the installer initrds just cannot bring up a NIC on this hardware.
> **Install Proxmox via USB (dd raw write) or DVD instead.** The PXE
> server stays up as infrastructure; `autoexec.ipxe` currently chains to
> `boot-debian.ipxe` (the Debian test), `boot.ipxe` (Proxmox) still exists.
> Full detail: CHANGELOG.md (Unreleased) and the troubleshooting section
> below.

## Why PXE here

- The Proxmox installer ISO would not boot from a Ventoy USB on kube1.
- PXE is the standard way to install baremetal in a homelab/datacenter —
  it is also a core SRE/DevOps skill (network booting, DHCP, TFTP, HTTP).
- Once it works for Proxmox, the same server can boot other images
  (Ubuntu installer, rescue images, memtest) by adding entries to
  `boot.ipxe`.

## Architecture

```
kube1 (target, PXE/network boot — **legacy/BIOS only** on this box, see below)
  │  DHCPDISCOVER (PXE)
  ├─► 10.11.175.1  (Linksys Smart Wi-Fi — DHCP OFF since 2026-11-18; gateway/DNS only now)
  └─► 10.11.175.130 (kubebase, ISC DHCP + dnsmasq TFTP — ISC hands out the IP + boot file, dnsmasq serves the file over TFTP)
        │
        │  TFTP: undionly.kpxe (BIOS) or ipxe.efi (UEFI)
        ▼
      iPXE starts, fetches autoexec.ipxe via TFTP and runs it:
        dhcp, then chain http://10.11.175.130:8081/boot.ipxe
        (The embedded script does NOT run on this UEFI firmware, and
        UEFI iPXE never executes autoexec.ipxe at all — use legacy BIOS.
        autoexec.ipxe must be pure ASCII and must run dhcp first: iPXE
        starts with no IP.)
        │
        │  HTTP (port 8081 — HAProxy already owns 0.0.0.0:8080)
        ▼
      boot.ipxe loads linux26 + initrd over HTTP, with
      proxmox-iso-url=http://10.11.175.130:8081/pve/proxmox-ve_9.2-1.iso
        │
        ▼
      The installer initramfs downloads the ISO (wget) to /proxmox.iso,
      mounts it, and the interactive Proxmox installer UI appears.
      (Same installer as from USB. Install to sda, management IP
      10.11.175.201/24, hostname kubeprox — see proxmox/kubeprox-install.md.)

> **The last step does NOT work on this hardware (verified 2026-11-17).**
> The Proxmox installer initrd contains no network drivers, so the
> initramfs has no NIC, cannot download the ISO, and stops with "no
> device with valid iso found". See "Known issues" in CHANGELOG.md.
> Install via USB (dd) or DVD instead.
```

> **DHCP is ISC now, not dnsmasq** (changed 2026-11-18 evening).
> dnsmasq was tried as proxy-DHCP first: it received the PXE requests
> (logged "available DHCP subnet" + the vendor class) but never sent an
> offer — not even with an untagged `dhcp-boot`, `pxe-service`, or
> `dhcp-authoritative` (verified with tcpdump: zero packets from dnsmasq
> on port 67). It was then switched to a full DHCP server and assumed
> fixed — but that was never verified with a real discover, and on
> 2026-11-18 testing proved dnsmasq 2.92 receives DHCPDISCOVERs but never
> sends an offer (real dhclient discover + tcpdump, before and after a
> restart). **DHCP is now ISC DHCP server 4.4.3-P1** on kubebase (ens4
> only, config `/etc/dhcp/dhcpd.conf`, repo copy `pxe/dhcpd.conf`): pool
> 10.11.175.100–.199/24, 24h leases, PXE bootfile matched on vendor class
> (BIOS → `undionly.kpxe`, UEFI → `ipxe.efi`). The Linksys DHCP is OFF
> (Mike, 2026-11-18 evening); ISC is the sole DHCP server on the
> isolated net. All six workers have reservations (kube1 .101, kube2
> .121, kube3 .149, kube4 .141, kube5 .142, kube6 .143). **dnsmasq now
> serves TFTP only** (its DHCP lines are commented out in
> `/etc/dnsmasq-pxe.conf`). kube3 was proven live on ISC (.149 from
> 10.11.175.130). Monitor: `scripts/check-dhcp.sh`, daily cron
> `dhcp-monitor` ~09:47 PT.

## Components (all on kubebase)

| Component | What it does | Notes |
| --- | --- | --- |
| `dnsmasq` (dnsmasq-base 2.92) | TFTP only | Serves the boot files over TFTP. DHCP moved to ISC 2026-11-18 (dnsmasq never sent offers, in proxy or full mode). Listens only on ens4 (isolated). |
| `isc-dhcp-server` 4.4.3-P1 | DHCP server | Serves IPs (pool 10.11.175.100–.199, 24h leases) + the PXE boot file (matched on vendor class). Reservations for all six workers. Config `/etc/dhcp/dhcpd.conf` (repo `pxe/dhcpd.conf`). Listens only on ens4. |
| `pxe-http` (Python http.server) | HTTP file server on 10.11.175.130:8081 | Serves `boot.ipxe`, `boot-debian.ipxe`, `pve/linux26`, `pve/initrd`, `pve/proxmox-ve_9.2-1.iso`, `debian/linux`, `debian/initrd.gz`. Port 8081 because HAProxy owns 0.0.0.0:8080. |
| iPXE (`undionly.kpxe`, `ipxe.efi`) | Bootloader | Built from source (github.com/ipxe/ipxe) with an embedded script that chains to `boot.ipxe`. BIOS gets `undionly.kpxe`, UEFI x86-64 gets `ipxe.efi` (selected by ISC DHCP via the vendor-class match). **Use BIOS only on kube1** — UEFI iPXE never executes scripts on this firmware (see status note at the top). |
| Proxmox VE 9.2 ISO | The installer payload | `proxmox-ve_9.2-1.iso` (~1.71 GB), downloaded from enterprise.proxmox.com/iso. `linux26` + `initrd` are extracted from it; the full ISO is served over HTTP for the installer to fetch. **Note:** the installer initrd has no network drivers, so PXE install does not work on this hardware — the ISO is served for reference/future use. |
| Debian 13 (trixie) netboot | PXE-path test image | `debian/linux` (12,142,528 bytes, kernel 6.12.107) + `debian/initrd.gz` (40,723,557 bytes) from deb.debian.org, served via `boot-debian.ipxe`. Added 2026-11-17 to test the PXE path; it booted but hit the same no-NIC wall as Proxmox, proving the PXE server is good. Not a working install path (needs network to fetch packages; the isolated net has no internet). |

## File layout on kubebase

```
/srv/pxe/
  tftp/                  # dnsmasq tftp-root
    undionly.kpxe        # iPXE, BIOS (use this on kube1)
    ipxe.efi             # iPXE, UEFI x86-64 (scripting broken on this firmware — do not use)
    autoexec.ipxe        # iPXE script fetched via TFTP; runs dhcp, then chains to boot-debian.ipxe (currently the Debian test). Pure ASCII only.
  http/                  # pxe-http server root (port 8081)
    boot.ipxe            # main iPXE boot script (Proxmox)
    boot-debian.ipxe     # iPXE boot script for the Debian 13 netboot test
    pve/
      linux26            # Proxmox kernel (extracted from the ISO)
      initrd             # Proxmox initrd (extracted from the ISO — has no network drivers)
      proxmox-ve_9.2-1.iso
    debian/
      linux              # Debian 13 netboot kernel (6.12.107)
      initrd.gz          # Debian 13 netboot installer initrd
/etc/
  dnsmasq-pxe.conf       # dnsmasq TFTP-only config (DHCP moved to ISC 2026-11-18; was full DHCP, before that proxy-DHCP; see Architecture)
/etc/systemd/system/
  dnsmasq-pxe.service    # runs dnsmasq with the PXE config
  pxe-http.service       # runs the Python HTTP server
```

Source for all of these (configs, units, scripts) lives in this repo under
`pxe/` (the working copies are in `~/workspace/pxe/` on the build machine;
the canonical copies are here).

## How it was built (air-gap flow)

kubebase has no internet, so everything was downloaded on a machine with
internet, then transferred to kubebase with `scripts/kubebase-scp.sh`
(~1.3 MB/s). Steps:

1. Download the Proxmox VE 9.2 ISO (`proxmox-ve_9.2-1.iso`,
   https://enterprise.proxmox.com/iso/) and verify it with `sha256sum`
   against the checksum on the downloads page.
2. Extract `linux26` + `initrd` from the ISO (they are in the ISO's
   `/boot` directory). Mount the ISO loopback and copy them out.
3. Build iPXE from source with the embedded script:
   `git clone --depth 1 https://github.com/ipxe/ipxe.git`, then in
   `ipxe/src`: `make -j$(nproc) bin/undionly.kpxe bin-x86_64-efi/ipxe.efi
   EMBED=/path/to/embed.ipxe`. (The prebuilt binaries at boot.ipxe.org
   do not include a UEFI `ipxe.efi` at a stable URL, so building from
   source is the reliable path for both BIOS and UEFI.)
4. Download dnsmasq for kubebase's Ubuntu release (26.04, codename
   `resolute`): `dnsmasq-base_2.92-1_amd64.deb` from
   archive.ubuntu.com (its dependencies — libdbus, libidn2,
   libnetfilter-conntrack, libnettle — are already installed on kubebase).
   Transfer the .deb and install with `dpkg -i`. Only `dnsmasq-base` is
   needed (it has the binary); the `dnsmasq` metapackage is not required
   because the service unit is written by hand (see below).
5. Transfer the ISO, `linux26`, `initrd`, iPXE binaries, configs, and
   units to kubebase; lay them out under `/srv/pxe/` and `/etc/`;
   `systemctl daemon-reload && systemctl enable --now dnsmasq-pxe
   pxe-http`.
6. Test: `curl http://10.11.175.130:8081/boot.ipxe` from kubebase, and
   watch `journalctl -u dnsmasq-pxe -f` while PXE-booting the target.

## Booting a node from PXE

1. On the target (kube1), enter the BIOS/UEFI setup (F2 on the Dell) and
   enable network/PXE boot. **Use Legacy (BIOS) boot mode — UEFI iPXE
   scripting is broken on this firmware** (it fetches `autoexec.ipxe` but
   never executes it; see status note at the top). Make sure PXE boot is
   in the boot order (or use F12 for a one-time boot and pick the network
   device — choose the **legacy** NIC entry, not the UEFI one).
2. Reboot. The firmware PXE-boots: it gets an IP + the boot file from
   kubebase (ISC DHCP), downloads iPXE over TFTP, iPXE fetches
   `autoexec.ipxe` over TFTP and runs it (dhcp, then chain to the boot
   script over HTTP), and the installer starts. (The Linksys DHCP is off
   since 2026-11-18; ISC is the only DHCP server now.)
3. **Note:** as of 2026-11-17, `autoexec.ipxe` chains to
   `boot-debian.ipxe` (the Debian test), and neither the Proxmox nor the
   Debian installer can bring up a NIC in its initramfs, so PXE install
   does not complete on this box. **For the actual kubeprox install, use
   USB (dd raw write) or DVD.** After the install, the node boots from
   its disk (not PXE) — PXE is only used when the firmware is told to
   network-boot.

## Troubleshooting

- **The node does not PXE boot / "No boot device"**: check that PXE/network
  boot is enabled in the BIOS and in the boot order (F12 → pick the network
  device). Check `journalctl -u dnsmasq-pxe -f` on kubebase — if there is no
  DHCP/TFTP hit at all, the firmware never sent a PXE request (BIOS setting
  or wrong NIC).
- **The node gets an IP but no boot file**: ISC DHCP is not answering
  with a bootfile. Check `systemctl status isc-dhcp-server` and the
  `filename` lines in `/etc/dhcp/dhcpd.conf` (set by the vendor-class
  match — BIOS vs UEFI). Check the dhcpd log for the offer.
  **History:** dnsmasq would not send offers at all, in proxy-DHCP mode
  or as a full DHCP server (verified with a real dhclient discover +
  tcpdump, 2026-11-18). DHCP is now ISC; dnsmasq serves TFTP only. If
  this regresses, check dhcpd is running and the vendor-class match in
  `dhcpd.conf`, not the old dnsmasq config.
- **iPXE starts but cannot fetch boot.ipxe**: the HTTP server is down or
  the URL is wrong. Check `systemctl status pxe-http` and
  `curl http://10.11.175.130:8081/boot.ipxe` from kubebase. Remember the
  HTTP server is on port **8081**, not 8080 (HAProxy owns 8080).
- **UEFI iPXE shows "autoexec.ipxe... ok" and then just a cursor, no
  prompt, nothing runs**: this is the known UEFI scripting failure on
  the 7810 (verified 2026-11-17 with a diagnostic script whose first
  line was `echo AUTOEXEC START` — nothing printed). The embedded script
  does not run either. **Use legacy/BIOS NIC boot instead** (F12 → the
  legacy network entry). Do not debug the UEFI path further — it is a
  firmware/iPXE interaction, not a config error.
- **The installer starts but `ip a` shows only loopback / "no device with
  valid iso found"**: the installer initramfs has no NIC driver, so it
  cannot download the ISO. Root cause (verified 2026-11-17 by extracting
  the initrd): the Proxmox VE 9.2 `INITRD.IMG` contains zero `.ko` files
  under `drivers/net/` (no bnx2, e1000e, igb); `modprobe` fails "fatal".
  A Debian 13 netboot test hit the same wall, proving the PXE server is
  good and the initrds are the problem. **This is not fixable from the
  PXE server side — install via USB (dd raw write) or DVD.**
  (The ISO being present and returning HTTP 200 does not help if the
  initramfs has no network to fetch it.)
- **Secure Boot blocks iPXE**: the prebuilt/built iPXE binaries are not
  signed for Secure Boot. Disable Secure Boot in the BIOS for PXE boot,
  or sign the iPXE binary. (The 7810's Secure Boot setting is in the BIOS
  setup under Secure Boot.)
- **Ventoy/USB also failed**: the PXE path was built to replace the USB
  after a Ventoy USB would not boot the ISO — but PXE install turned out
  to be blocked too (no network drivers in the installer initrd, above).
  The working install path is a **USB stick written with `dd`** (raw
  byte-for-byte copy, not Rufus ISO mode or Ventoy) or a **burned DVD**
  (kube1 has a DVD drive). If PXE also fails at the same point, suspect
  the ISO itself (re-download and re-verify the SHA256) or a BIOS setting
  (Secure Boot, boot mode).

## Automated install (later, optional)

The interactive installer is the default (Mike types the root password
into the installer UI — no password in any file). For a hands-off install,
Proxmox 9.2 supports an automated installer: write an `answer.toml`
(disk, network, root password, hostname), prepare the ISO with
`proxmox-auto-install-assistant prepare-iso --pxe`, and add
`proxmox-start-auto-installer` to the kernel line in `boot.ipxe` (the
answer file can be fetched over HTTP so the ISO carries no password).
That is a later step — not needed for the first kubeprox install.
