#!/bin/bash
# e1000e-watchdog.sh — detect the Intel I217-LM (e1000e) "Detected
# Hardware Unit Hang" on nic0 and reset the link (the proven fix:
# ip link set nic0 down; sleep 3; ip link set nic0 up).
# Run every minute by e1000e-watchdog.timer.
#
# Detection uses two triggers (either one fires a reset, subject to a
# 300s cooldown):
#   1. The count of "Detected Hardware Unit Hang" lines in dmesg
#      increased since the last check.
#   2. A hang line with a newer kernel timestamp than the newest one
#      seen at the last check.
# Trigger 2 exists because during an ongoing hang the dmesg ring
# buffer saturates with hang messages (observed 2026-11-19: count
# pinned at 1074 while messages printed every ~2s), so the count
# alone never increases. A count DECREASE means the ring buffer
# wrapped/flushed — just re-baseline, no reset.
#
# State: /var/lib/e1000e-watchdog/state holds "count last_ts
# last_reset_epoch" (last_ts = kernel timestamp of the newest hang
# line, or "none"). First run only records the baseline.
# Resets are logged to /var/log/e1000e-watchdog.log.
# Set FORCE_RESET=1 to force a reset (testing).

set -u

IFACE="nic0"
STATE_DIR="/var/lib/e1000e-watchdog"
STATE_FILE="$STATE_DIR/state"
LOG_FILE="/var/log/e1000e-watchdog.log"
COOLDOWN=300

mkdir -p "$STATE_DIR"

now_epoch=$(date +%s)
now_str=$(date '+%Y-%m-%d %H:%M:%S %Z')

hang_count() {
    dmesg 2>/dev/null | grep -c "Detected Hardware Unit Hang" || true
}

hang_last_ts() {
    local ts
    ts=$(dmesg 2>/dev/null | grep "Detected Hardware Unit Hang" | tail -1 \
        | sed -n 's/^\[\s*\([0-9.]*\)\].*/\1/p')
    [ -z "$ts" ] && ts="none"
    echo "$ts"
}

do_reset() {
    local reason="$1" old_count="$2" new_count="$3"
    ip link set "$IFACE" down
    sleep 3
    ip link set "$IFACE" up
    echo "$now_str $reason old_count=$old_count new_count=$new_count iface=$IFACE" >> "$LOG_FILE"
}

save_state() {
    echo "$1 $2 $3" > "$STATE_FILE"
}

count=$(hang_count)
last_ts=$(hang_last_ts)

# Forced reset (testing): reset now, refresh baseline, done.
if [ "${FORCE_RESET:-0}" = "1" ]; then
    old_count="forced"
    if [ -f "$STATE_FILE" ]; then
        read -r old_count _ _ < "$STATE_FILE" || true
    fi
    do_reset "FORCED RESET" "$old_count" "$count"
    save_state "$(hang_count)" "$(hang_last_ts)" "$now_epoch"
    exit 0
fi

# First run: record baseline, never reset.
if [ ! -f "$STATE_FILE" ]; then
    save_state "$count" "$last_ts" 0
    exit 0
fi

read -r prev_count prev_ts prev_reset < "$STATE_FILE" || true
prev_count=${prev_count:-0}
prev_ts=${prev_ts:-none}
prev_reset=${prev_reset:-0}

trigger=0
# Trigger 1: count increased.
if [ "$count" -gt "$prev_count" ]; then
    trigger=1
fi
# Trigger 2: newer hang message than last seen.
if [ "$last_ts" != "none" ]; then
    if [ "$prev_ts" = "none" ]; then
        trigger=1
    elif awk -v a="$last_ts" -v b="$prev_ts" 'BEGIN{exit !(a>b)}'; then
        trigger=1
    fi
fi

if [ "$trigger" = "1" ] && [ $((now_epoch - prev_reset)) -ge "$COOLDOWN" ]; then
    do_reset "RESET" "$prev_count" "$count"
    # Refresh evidence post-reset so the next run baselines cleanly.
    save_state "$(hang_count)" "$(hang_last_ts)" "$now_epoch"
else
    # No reset: store current evidence, keep last-reset time.
    save_state "$count" "$last_ts" "$prev_reset"
fi

exit 0
