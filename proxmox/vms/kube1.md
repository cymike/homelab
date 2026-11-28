# kube1 VM (on kubeprox)

The replacement for baremetal kube1. Takes over the same identity and
IP so the cluster and the monitoring see it as the same node.

- **Name:** kube1
- **IP:** 10.11.175.101 (isolated network, bridge vmbr0)
- **OS:** Ubuntu (same release the workers run today)
- **vCPU:** 8 (of the host's 40 threads)
- **RAM:** 16 GB (of the host's 60 GB)
- **Disk:** 100 GB, thin-provisioned, on sdb (3.6 TB)
- **Role:** K3s agent, joins kubebase (10.11.175.130:6443)

## After creation

1. Install Ubuntu, set the hostname to `kube1`, static IP 10.11.175.101.
2. Join the K3s cluster as an agent (same join flow as the baremetal workers).
3. Re-run the Node Exporter playbook (`ansible/`) against 10.11.175.101.
4. `kubectl uncordon kube1` once it is Ready and reporting metrics.
5. Confirm the n8n storage workflow polls kube1 again (alert log / Grafana).
