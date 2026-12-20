#!/bin/bash
# lander-alarm.sh < status-text   (the output of `fleet-batch-land status`)
# Prints ONE alarm line when the lander is making no progress while candidates wait, else nothing.
#   FROZEN: READY has an entry held BASELINE_RED and GATING is empty -> only a designated baseline fix is admitted,
#           nothing is designated, every tick admits nothing (2026-12-20: 09:21Z-10:02Z, ~0.7 h, found by chance).
#   IDLE:   GATING and STACKING are empty and READY has an entry with no held: marker (a candidate the lander could take).
# The caller decides how often to repeat; this script only judges the text.
set -euo pipefail
txt=$(cat)
section(){ printf '%s\n' "$txt" | awk -v h="$1:" '$0==h{f=1;next} /^[A-Z]+:$/{f=0} f && /app4-/{print}'; }
ready=$(section READY || true); gating=$(section GATING || true); stacking=$(section STACKING || true)
# `|| true` above only covers "no section lines" (awk exits 0 anyway); a broken awk would have failed set -e on the pipe
[ -n "$ready" ] || exit 0
[ -z "$gating" ] || exit 0
if printf '%s\n' "$ready" | grep -q 'held:BASELINE_RED'; then
  echo "LANDER FROZEN: a READY candidate is held BASELINE_RED and nothing is gating; only a designated baseline-fix candidate is admitted and none is designated. Ask Sulu to designate the fix bean (fleet-batch-land baseline-fix)."
  exit 0
fi
if [ -z "$stacking" ] && printf '%s\n' "$ready" | grep -qv 'held:'; then
  echo "LANDER IDLE: READY has candidates with no hold, and nothing is gating or stacking."
fi
exit 0
