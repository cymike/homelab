# Ansible — Node Exporter on the workers

Deploys Prometheus Node Exporter 1.12.1 as a host systemd service on
kube1–3, so the n8n storage workflow can read true host disk state.
Runs as a host service (not a K3s pod) deliberately, so disk metrics
survive even if the cluster is unhappy.

## Files

- `hosts.ini` — inventory. Workers are the `k3s_agent` group
  (10.11.175.101/.121/.149/.141/.142/.143). `[k3s_server]` (kubebase) is commented out.
- `node_exporter.yml` — the playbook. Air-gap tar-copy install: the
  tarball is staged at `/home/cy/k3s-airgap/` on kubebase, copied to the
  workers over the isolated link, extracted to `/usr/local/bin/`, and run
  as a systemd service on :9100.

## Run (from kubebase)

```bash
# Stage the tarball on kubebase first (it has the public-side interface):
mkdir -p /home/cy/k3s-airgap && cd /home/cy/k3s-airgap
wget https://github.com/prometheus/node_exporter/releases/download/v1.12.1/node_exporter-1.12.1.linux-amd64.tar.gz

# Then run the playbook:
ANSIBLE_HOST_KEY_CHECKING=False ansible-playbook -i hosts.ini node_exporter.yml --become-method=su -K
```

Privilege escalation is via `su` (root password prompt), not sudo.

## Verify

```bash
curl -s http://10.11.175.101:9100/metrics | grep node_filesystem_avail_bytes
curl -s http://10.11.175.121:9100/metrics | grep node_filesystem_avail_bytes
curl -s http://10.11.175.149:9100/metrics | grep node_filesystem_avail_bytes
```

Last verified deploy: 2026-11-15, clean on all three workers
(ok=11, changed=7, failed=0 each).
