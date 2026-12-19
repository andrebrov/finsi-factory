#!/bin/bash
# answer-lead.sh <bean>
# After writing ~/.rex-fleet/teams/app4-<bean>/decisions.md: advance the lead AND deliver the self-task it returns.
# L43: `rex-team run --self` run by the foreman returns outcome self_task to the CALLER; if nobody sends that prompt to the lead pane the
# team sits idle (6 spec teams lost 1-4 h on 2026-12-19). This script sends it and checks the receipt.
set -euo pipefail
b="$1"; cd ~/finsi-os
rc=0
raw=$(timeout 100 tools/herdr-fleet/bin/rex-team run "app4-$b" --self spec-sonnet 2>&1) || rc=$?
# exit 4 is the normal self_task result (not a failure); 0 is a stage outcome; anything else is a real error
case "$rc" in 0|4) ;; *) echo "rex-team run failed rc=$rc: $(printf '%s' "$raw" | tail -2)" >&2; exit 3;; esac
out=$(printf '%s\n' "$raw" | tail -1)
case "$out" in
  *'"outcome": "self_task"'*)
    prompt=$(printf '%s' "$out" | python3 -c 'import sys,json;print(json.load(sys.stdin)["prompt"])')
    r=$(timeout 100 tools/herdr-fleet/bin/rex-team send "app4-$b" spec-sonnet "$prompt" 2>&1 | head -1)
    case "$r" in DELIVERED*) echo "DELIVERED self_task to the lead of app4-$b";; *) echo "NOT DELIVERED: $r" >&2; exit 2;; esac;;
  *) echo "outcome: $out";;
esac
