#!/bin/bash
# must-fire: a second watch2.sh stops the first one and owns the lock; must-stay-quiet: an unrelated live pid in the lock is NOT killed.
set -euo pipefail
W="$(cd "$(dirname "$0")/.." && pwd)/watch2.sh"; T=$(mktemp -d); export WATCH2_LOCK=$T/watch2.pid WATCH2_LOCK_ONLY=1; fail=0
printf '#!/bin/bash\nsleep 300\n' > $T/watch2-stub.sh
bash $T/watch2-stub.sh >/dev/null 2>&1 & old=$!; echo $old > $WATCH2_LOCK; sleep 1
printf '#!/bin/bash\nsleep 300\n' > $T/other.sh
bash $T/other.sh >/dev/null 2>&1 & other=$!
# case 1: the lock names a live watch2 -> it must die and the lock must change
bash "$W" >$T/out.txt 2>&1 || echo "watch2 exited non-zero (see $T/out.txt)"
if kill -0 $old 2>/dev/null; then echo "FAIL takeover: previous watcher still alive"; fail=1; kill $old; else echo "ok takeover: previous watcher stopped"; fi
[ "$(cat $WATCH2_LOCK)" != "$old" ] && echo "ok lock owner changed" || { echo "FAIL lock still names the old watcher"; fail=1; }
# case 2: the lock names an unrelated live process -> it must survive
echo $other > $WATCH2_LOCK
bash "$W" >$T/out.txt 2>&1 || echo "watch2 exited non-zero (see $T/out.txt)"
if kill -0 $other 2>/dev/null; then echo "ok unrelated process left alone"; kill $other; else echo "FAIL killed an unrelated process"; fail=1; fi
exit $fail
