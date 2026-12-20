#!/bin/bash
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/send-reviewer.sh"; T=$(mktemp -d); fail=0
export SEND_CMD="echo DELIVERED"
run(){ name=$1 want=$2 readout=$3; export READ_CMD="printf '%s' \"$readout\""; export NUDGE_CMD="touch $T/nudged.$name; echo"; set +e; out=$(bash "$S" seat prompt 0 2>&1); rc=$?; set -e
  [ "$rc" = "$want" ] && echo "ok $name (rc $rc)" || { echo "FAIL $name: rc $rc want $want: $out"; fail=1; }; }
run working-no-nudge 0 "• Working (45s • esc to interrupt)"; [ ! -e $T/nudged.working-no-nudge ] && echo "ok no nudge sent to a working seat" || { echo "FAIL nudged a working seat"; fail=1; }
run idle-forever 2 "› Ask Codex to do anything"; [ -e $T/nudged.idle-forever ] && echo "ok idle seat got exactly the nudge" || { echo "FAIL idle seat not nudged"; fail=1; }
exit $fail
