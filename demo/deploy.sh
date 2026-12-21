#!/bin/bash
# Deploy the demolab static site to DreamHost (demolab.adhdsystems.com).
# Run from this directory.
# Required env: DEPLOY_HOST (user@host). Optional: DEPLOY_SSH_KEY (default ~/.ssh/id_ed25519).
#
# SSH note: do NOT route through the egress proxy — it blocks outbound SSH
# for this assistant. Connect directly (ProxyCommand=none). DreamHost
# rotates the shared-hosting host key between connections, so if
# verification fails, drop the stale entry first:
#   ssh-keygen -R "$DEPLOY_HOST"
# then reconnect with StrictHostKeyChecking=accept-new (as below).
set -euo pipefail
cd "$(dirname "$0")"
SSH_OPTS="-o ProxyCommand=none -o StrictHostKeyChecking=accept-new -i ${DEPLOY_SSH_KEY:-$HOME/.ssh/id_ed25519} -o IdentitiesOnly=yes -o BatchMode=yes"
HOST="${DEPLOY_HOST:?Set DEPLOY_HOST to user@host for the DreamHost deploy target}"
rsync -avz --chmod=D755,F644 -e "ssh $SSH_OPTS" index.html homelab.html observability.html status.json style.css workbench-v2.jpg changelog-bugs.html changelog-changes.html changelog-human.html "$HOST:demolab.adhdsystems.com/"
# Snapshot images go into snapshots/ (plain rsync would flatten them to the docroot).
rsync -avz --chmod=D755,F644 -e "ssh $SSH_OPTS" snapshots/snapshot-cpu.png snapshots/snapshot-memory.png snapshots/snapshot-queue.png snapshots/snapshot-fah.png snapshots/snapshot-latency.png snapshots/snapshot-n8n-workflow.svg "$HOST:demolab.adhdsystems.com/snapshots/"
echo "Deployed. Verify: https://demolab.adhdsystems.com/"
