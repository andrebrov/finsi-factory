#!/bin/bash
# send-reviewer.sh <seat> <prompt-file> [wait-seconds]   (seat: factory-opus-reviewer | factory-sol-reviewer | ...)
# Delivers a reviewer prompt, then CHECKS that the seat started working. A Codex/Sol seat given "Read and follow <file>" read the file
# and stopped within 5 seconds twice on 2026-12-20 (58 minutes lost waiting for a receipt that could not come). If the seat is idle
# after the wait, send ONE plain nudge; if it is still idle after another wait, exit 2 so the caller escalates instead of waiting.
# Test hooks: SEND_CMD, READ_CMD, NUDGE_CMD replace the real commands.
set -euo pipefail
seat=$1; prompt=$2; wait_s=${3:-120}
REPO=${REPO:-$HOME/finsi-os}
export REX_FLEET_SESSION=${REX_FLEET_SESSION:-factory}
SEND_CMD=${SEND_CMD:-"$REPO/tools/herdr-fleet/bin/rex-team review $seat $prompt"}
READ_CMD=${READ_CMD:-"$REPO/tools/herdr-fleet/bin/rex-fleet read $seat 40"}
NUDGE_CMD=${NUDGE_CMD:-"$REPO/tools/herdr-fleet/bin/rex-fleet send $seat"}
working(){ s=$(eval "$READ_CMD" 2>&1) || { echo "send-reviewer: cannot read $seat: $s" >&2; return 2; }; printf '%s\n' "$s" | grep -qE 'Working \(|esc to interrupt \(|Thinking|Thought for [0-9]+s \(.*\)$' && return 0 || return 1; }
out=$(eval "$SEND_CMD" 2>&1) || { echo "send-reviewer: send failed: $out" >&2; exit 3; }
echo "sent: $(printf '%s\n' "$out" | sed -n 1p | cut -c1-100)"
sleep "$wait_s"
rc=0; working || rc=$?
[ "$rc" = 2 ] && exit 3
[ "$rc" = 0 ] && { echo "working"; exit 0; }
echo "seat idle after $wait_s s: sending one nudge"
msg="Begin step 1 now: run the commands in the prompt file one at a time and write the receipt when done. Do not stop after reading it; if something blocks you, say exactly what."
eval "$NUDGE_CMD \"\$msg\"" >/dev/null
sleep "$wait_s"
rc=0; working || rc=$?
[ "$rc" = 0 ] && { echo "working after nudge"; exit 0; }
echo "seat STILL idle after the nudge: escalate (restart the seat or use another reviewer)" >&2; exit 2
