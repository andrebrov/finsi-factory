#!/bin/bash
set -euo pipefail
G="$(cd "$(dirname "$0")/.." && pwd)/git-config-guard.sh"; T=$(mktemp -d); fail=0
git init -q -b main $T/r
out=$(bash "$G" $T/r); [ -z "$out" ] && echo "ok quiet on a clean config" || { echo "FAIL fired on a clean config: $out"; fail=1; }
git -C $T/r config --file $T/r/.git/config core.worktree /tmp/elsewhere
out=$(bash "$G" $T/r); case "$out" in *"core.worktree IS SET to /tmp/elsewhere"*) echo "ok fires when core.worktree is set";; *) echo "FAIL did not fire: $out"; fail=1;; esac
exit $fail
