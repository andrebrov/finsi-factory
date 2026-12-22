#!/bin/bash
# rebase-waiting.sh <base-ref> <worktree>...   after a GATE fix lands on main, each waiting branch must be rebased: the pre-push gate runs the
# tests of the tree it pushes (2026-12-22: app4-bwu0 landed, seven approved beans still failed until rebased by hand).
# Per worktree prints one line: PURE <old>-><new> | NOT_PURE <why> | CONFLICT (rebase aborted) | DIRTY (skipped). Never force-removes a lock
# that has a holder; a zero-byte index.lock nobody has open is moved aside, never deleted.
set -uo pipefail
base=$1; shift
here="$(cd "$(dirname "$0")" && pwd)"
for w in "$@"; do
  name=$(basename "$w")
  [ -z "$(git -C "$w" status --short)" ] || { echo "DIRTY $name (skipped)"; continue; }
  gd=$(git -C "$w" rev-parse --git-dir); lock="$gd/index.lock"
  if [ -e "$lock" ] && [ ! -s "$lock" ] && ! lsof "$lock" >/dev/null 2>&1; then mv "$lock" "$lock.stale.$$" && echo "  $name: stale zero-byte index.lock moved aside"; fi
  old=$(git -C "$w" rev-parse HEAD)
  if git -C "$w" rebase -q "$base" >/dev/null 2>&1; then
    new=$(git -C "$w" rev-parse HEAD); proof=$(REBASE_BASE=$base bash "$here/rebase-proof.sh" "$w" "$old" "$new" 2>&1 | head -1 | cut -c1-90)
    echo "${proof%%:*} $name ${old:0:10}->${new:0:10}${proof#*:}" | sed 's/ PURE:/ PURE/'
  else
    git -C "$w" rebase --abort >/dev/null 2>&1; echo "CONFLICT $name (rebase aborted)"
  fi
done
