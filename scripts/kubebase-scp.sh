#!/bin/bash
# scp to kubebase (TrueNAS SCALE VM) over the Tailscale tunnel proxy.
# Usage: kubebase-scp.sh <local-file> <remote-path>
# Mirrors the proxy setup in kubebase-ssh.sh.
set -e
: "${KUBEBASE_TAILSCALE_IP:?Set KUBEBASE_TAILSCALE_IP to the kubebase Tailscale IP}"
tunnel_proxy="${HTTPS_PROXY%:*}:3130"
proxy_host="${tunnel_proxy#*://}"; proxy_host="${proxy_host#*@}"; proxy_host="${proxy_host%%:*}"
auth="${tunnel_proxy#*://}"; auth="${auth%%@*}"
exec scp -o BatchMode=yes -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 \
  -o StrictHostKeyChecking=accept-new -o ConnectTimeout=60 \
  -o ProxyCommand="socat - PROXY:$proxy_host:$KUBEBASE_TAILSCALE_IP:22,proxyport=3130,proxyauth=$auth" \
  "$@"
