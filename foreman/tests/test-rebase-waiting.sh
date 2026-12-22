#!/bin/bash
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/rebase-waiting.sh"; T=$(mktemp -d); fail=0
g(){ git -C "$1" -c user.email=t@t -c user.name=t "${@:2}"; }
git init -q -b main $T/o; echo a > $T/o/a; echo b > $T/o/b; g $T/o add .; g $T/o commit -qm base
for n in pure conflict dirty; do git clone -q $T/o $T/$n; done
echo p > $T/pure/p; g $T/pure add .; g $T/pure commit -qm "own change"
echo mine > $T/conflict/a; g $T/conflict add .; g $T/conflict commit -qm "own a"
echo wip > $T/dirty/wip
echo main2 > $T/o/c; g $T/o add .; g $T/o commit -qm "main moves"; echo changed > $T/o/a; g $T/o add .; g $T/o commit -qm "main edits a"
for n in pure conflict dirty; do g $T/$n fetch -q origin; done
out=$(bash "$S" origin/main $T/pure $T/conflict $T/dirty 2>&1)
echo "$out" | grep -q '^PURE pure' && echo "ok pure rebase proven" || { echo "FAIL pure: $out"; fail=1; }
echo "$out" | grep -q '^CONFLICT conflict' && echo "ok conflict aborted, not left half-rebased" || { echo "FAIL conflict: $out"; fail=1; }
[ -z "$(g $T/conflict status --short)" ] && [ ! -d $T/conflict/.git/rebase-merge ] && echo "ok conflict worktree clean" || { echo "FAIL conflict tree not clean"; fail=1; }
echo "$out" | grep -q '^DIRTY dirty' && echo "ok dirty worktree skipped" || { echo "FAIL dirty: $out"; fail=1; }
exit $fail
