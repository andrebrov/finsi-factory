#!/bin/bash
# must-fire and must-stay-quiet cases for lander-alarm.sh (fixtures are the real shapes seen 2026-12-20)
set -euo pipefail
A="$(cd "$(dirname "$0")/.." && pwd)/lander-alarm.sh"; fail=0
chk(){ name=$1; want=$2; out=$(printf '%s' "$3" | "$A"); case "$want" in fire) [ -n "$out" ] || { echo "FAIL $name: expected an alarm"; fail=1; };; quiet) [ -z "$out" ] || { echo "FAIL $name: expected silence, got: $out"; fail=1; };; esac; echo "ok $name"; }
FROZEN=$'READY:\n  app4-2v6z fleet/x@4c2a52b86 [slice-after:{}] bean=app4-2v6z\n  app4-gend fleet/y@aa12d71cf [held:BASELINE_RED: base=6134fe5a82; suites=1] bean=app4-gend\nSTACKING:\nGATING:\nDROPPED:\n'
GATINGNOW=$'READY:\n  app4-gend fleet/y@aa12d71cf [held:BASELINE_RED: base=6134fe5a82; suites=1]\nSTACKING:\nGATING:\n  app4-c9kd 3fed4900df\nDROPPED:\n'
EMPTY=$'READY:\nSTACKING:\nGATING:\nDROPPED:\n'
IDLECAND=$'READY:\n  app4-xq3e fleet/z@ac7d6223e [slice-after:{}] bean=app4-xq3e\nSTACKING:\nGATING:\nDROPPED:\n'
ONLYHELD=$'READY:\n  app4-gend fleet/y@a8c332721 [held:NEEDS_LEAD: gate weakening]\nSTACKING:\nGATING:\nDROPPED:\n'
STACKED=$'READY:\n  app4-gend fleet/y@c45c2ba25 [slice-after:{}]\nSTACKING:\n  app4-gend c45c2ba25577\nGATING:\nDROPPED:\n'
chk frozen-baseline-red fire "$FROZEN"
chk gating-in-progress quiet "$GATINGNOW"
chk nothing-ready quiet "$EMPTY"
chk idle-with-free-candidate fire "$IDLECAND"
chk only-person-holds quiet "$ONLYHELD"
chk stacking-in-progress quiet "$STACKED"
exit $fail
