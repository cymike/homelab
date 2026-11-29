#!/bin/sh
# Load generator for local runs: hammers /checkout so the dashboard,
# SLO burn-rate alerts, and traces have something to chew on.
# Usage: ./loadgen.sh [base-url] [seconds]   (defaults: localhost:8080, 60)
set -eu
BASE="${1:-http://localhost:8080}"
SECS="${2:-60}"
END=$(( $(date +%s) + SECS ))
echo "hitting $BASE for ${SECS}s (Ctrl-C to stop early)…"
while [ "$(date +%s)" -lt "$END" ]; do
  curl -s -o /dev/null "$BASE/checkout" &
  curl -s -o /dev/null "$BASE/" &
  wait
  sleep 0.2
done
echo "done."
