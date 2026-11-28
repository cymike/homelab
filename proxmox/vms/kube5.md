# kube5 VM (on kubeprox)

A new K3s worker, the second of the three additional nodes that grow the
cluster from 3 workers to 6.

- **Name:** kube5
- **IP:** 10.11.175.142 (isolated network, bridge vmbr0) — confirm free first
- **OS:** Ubuntu (same release the workers run today)
- **vCPU:** 8 (of the host's 40 threads)
- **RAM:** 12 GB (of the host's 60 GB)
- **Disk:** 80 GB, thin-provisioned, on sdb (3.6 TB)
- **Role:** K3s agent, joins kubebase (10.11.175.130:6443)

## After creation

1. Install Ubuntu, set the hostname to `kube5`, static IP 10.11.175.142.
2. Join the K3s cluster as an agent.
3. Run the Node Exporter playbook (`ansible/`) against 10.11.175.142 so
   its disk metrics are tracked (add it to the `k3s_agent` group in
   `ansible/hosts.ini` and to the n8n workflow's poll list if the
   workflow is extended).
