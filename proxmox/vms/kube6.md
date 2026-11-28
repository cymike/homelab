# kube6 VM (on kubeprox)

A new K3s worker, the third of the three additional nodes that grow the
cluster from 3 workers to 6.

- **Name:** kube6
- **IP:** 10.11.175.143 (isolated network, bridge vmbr0) — confirm free first
- **OS:** Ubuntu (same release the workers run today)
- **vCPU:** 8 (of the host's 40 threads)
- **RAM:** 12 GB (of the host's 60 GB)
- **Disk:** 80 GB, thin-provisioned, on sdb (3.6 TB)
- **Role:** K3s agent, joins kubebase (10.11.175.130:6443)

## After creation

1. Install Ubuntu, set the hostname to `kube6`, static IP 10.11.175.143.
2. Join the K3s cluster as an agent.
3. Run the Node Exporter playbook (`ansible/`) against 10.11.175.143 so
   its disk metrics are tracked (add it to the `k3s_agent` group in
   `ansible/hosts.ini` and to the n8n workflow's poll list if the
   workflow is extended).

## Resource check (host: 40 threads, 60 GB RAM)

| VM | vCPU | RAM | Disk |
| --- | --- | --- | --- |
| kube1 | 8 | 16 GB | 100 GB |
| kube4 | 8 | 12 GB | 80 GB |
| kube5 | 8 | 12 GB | 80 GB |
| kube6 | 8 | 12 GB | 80 GB |
| **Total** | **32** | **52 GB** | **340 GB** |
| Host reserve (Proxmox) | ~2 | ~4 GB | — |
| **Headroom** | ~6 threads | ~4 GB | 3.6 TB disk has room to spare |

Adjust the split if Mike wants a different balance — this is a starting
point that fits comfortably on the host.
