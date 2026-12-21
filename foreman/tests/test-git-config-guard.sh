#!/bin/bash
set -euo pipefail
export GUARD_HK_PATTERN="guardtest-hk-run"; export GUARD_HK_PATTERN="guardtest-hk-run"; G="$(cd "$(dirname "$0")/.." && pwd)/git-config-guard.sh"; T=$(mktemp -d); fail=0
git init -q -b main $T/r
out=$(bash "$G" $T/r); [ -z "$out" ] && echo "ok quiet on a clean config" || { echo "FAIL fired on a clean config: $out"; fail=1; }
git -C $T/r config --file $T/r/.git/config core.worktree /tmp/elsewhere
out=$(bash "$G" $T/r); case "$out" in *"core.worktree IS SET to /tmp/elsewhere"*) echo "ok fires when core.worktree is set";; *) echo "FAIL did not fire: $out"; fail=1;; esac
# while an hk pre-push is running the value is legitimate: stay quiet (a stub process named like the real one)
printf '#!/bin/bash\nsleep 30\n' > $T/hk; chmod +x $T/hk; (exec -a 'guardtest-hk-run' sleep 30 &) 2>/dev/null; sleep 1
out=$(bash "$G" $T/r); [ -z "$out" ] && echo "ok quiet while an hk pre-push runs" || { echo "FAIL fired while hk runs: $out"; fail=1; }
pkill -f 'guardtest-hk-run' 2>/dev/null || true
# must-fire: a broken git (not a git repo) must fail loudly, not read as a clean config
if bash "$G" $T/not-a-repo >/dev/null 2>&1; then echo "FAIL a missing repo read as clean"; fail=1; else echo "ok a failing git config fails the guard"; fi
exit $fail
