#!/bin/bash
# refresh-snapshots.sh — daily demolab snapshot refresh (driver).
#
#  1. Copy demo/ to a staging dir.
#  2. Run refresh-snapshots.py --staging <dir> (fetches live data, redraws
#     the charts, rewrites the snapshot sections + status.json, validates).
#  3. Only if that succeeds: swap staging back into demo/ and deploy with
#     deploy.sh (which rsyncs with --delay-updates, so a failed transfer
#     leaves the old files live instead of a mix).
#  4. Verify the live page (200, today's snapshot date present, fresh
#     status.json, a chart URL 200). On verification failure, roll back
#     demo/ from the pre-run backup and redeploy.
#
# Failure policy: any failure before the swap means nothing is deployed
# and the exit code is 1. A live-verification failure after deploy rolls
# back and also exits 1. Exit 0 means the live page shows today's data.
# Warnings (a section kept stale because its data source failed) are
# recorded in the log but do not fail the run — the section keeps its old
# "as of" date, so the page stays honest.
#
# Run from cron daily; it needs no input. Log: refresh-snapshots.log
# (same directory; excluded from the swap so runs append to one file).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$DEMO_DIR/refresh-snapshots.log"
STAGE="$(mktemp -d /tmp/demolab-refresh.XXXXXX)"
BACKUP="$(mktemp -d /tmp/demolab-backup.XXXXXX)"
trap 'rm -rf "$STAGE" "$BACKUP"' EXIT

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] $*" | tee -a "$LOG"; }
fail() { log "ERROR: $*"; exit 1; }

log "=== refresh run started ==="
cp -a "$DEMO_DIR/." "$STAGE/"
cp -a "$DEMO_DIR/." "$BACKUP/"

if ! python3 "$DEMO_DIR/refresh-snapshots.py" --staging "$STAGE" >>"$LOG" 2>&1; then
  fail "refresh step failed — nothing deployed"
fi
log "staging built and validated"

# Swap staging back into demo/ (log file stays live-only; state comes along).
rsync -a --delete --exclude='refresh-snapshots.log' "$STAGE/" "$DEMO_DIR/"
log "staged files swapped into demo/"

if ! "$DEMO_DIR/deploy.sh" >>"$LOG" 2>&1; then
  fail "deploy failed — live page untouched (rsync --delay-updates)"
fi
log "deployed"

# ---- live verification ----
TODAY="$(TZ=America/Los_Angeles date '+%Y-%m-%d')"
rollback() {
  log "WARNING: live verification failed ($1) — rolling back"
  rsync -a --delete --exclude='refresh-snapshots.log' "$BACKUP/" "$DEMO_DIR/"
  "$DEMO_DIR/deploy.sh" >>"$LOG" 2>&1 || true
  fail "live verification failed ($1); rolled back to previous version"
}

PAGE_CODE="$(curl -s -o /tmp/demolab-page.html -w '%{http_code}' -m 30 https://demolab.adhdsystems.com/homelab.html)"
[ "$PAGE_CODE" = "200" ] || rollback "page HTTP $PAGE_CODE"
grep -q "$TODAY" /tmp/demolab-page.html || rollback "today's date not in live page"
STATUS="$(curl -s -m 30 https://demolab.adhdsystems.com/status.json)"
echo "$STATUS" | grep -q "\"snapshotLabel\":\"$TODAY" || rollback "status.json not fresh"
PNG_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 30 https://demolab.adhdsystems.com/snapshots/snapshot-cpu.png)"
[ "$PNG_CODE" = "200" ] || rollback "snapshot-cpu.png HTTP $PNG_CODE"
for PAGE in "" observability.html; do
  CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 30 "https://demolab.adhdsystems.com/$PAGE")"
  [ "$CODE" = "200" ] || rollback "page /$PAGE HTTP $CODE"
done

log "live verification passed (page 200, snapshot $TODAY, status.json fresh, chart 200)"
log "=== refresh run finished OK ==="
exit 0
