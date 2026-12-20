#!/bin/bash
# dissolve-landed.sh [--apply]   founder 2026-12-20: "dissolve teams as soon as the bean landed".
# For every factory team worktree ~/.rex-fleet/worktrees/finsi-os/app4-<bean>-coder-*: the team is LANDED when every commit its coder
# branch has on top of origin/main carries a patch-id that is also the patch-id of a commit already on origin/main (the lander
# cherry-picks and rebases, so shas differ and `not on origin/main` is a false alarm). Dry run by default; --apply runs
# `rex-team dissolve` and, only for a team proven landed, retries with --abandon when dissolve refuses over leftovers.
# A team with ANY commit whose patch-id is not on main is never touched.
set -euo pipefail
REPO=${DISSOLVE_REPO:-$HOME/finsi-os}; WT=${DISSOLVE_WORKTREES:-$HOME/.rex-fleet/worktrees/finsi-os}; BASE=${DISSOLVE_BASE:-origin/main}
apply=0; [ "${1:-}" = "--apply" ] && apply=1
landed(){ # landed <worktree> -> prints LANDED / NOT_LANDED:<sha> / EMPTY
  local w=$1 c id n=0
  if [ -z "${MAIN_IDS:-}" ]; then   # computed once per run: patch-ids of every non-merge commit on main in the last 14 days
    MAIN_IDS=$(git -C "$REPO" log "$BASE" --since='14 days ago' --no-merges --format=%H | while read -r h; do git -C "$REPO" show "$h" | git patch-id --stable | cut -d' ' -f1; done)
  fi
  for c in $(git -C "$w" rev-list --reverse "$BASE..HEAD"); do
    n=$((n+1)); id=$(git -C "$w" show "$c" | git patch-id --stable | cut -d' ' -f1)
    printf '%s\n' "$MAIN_IDS" | grep -qx "$id" || { echo "NOT_LANDED:${c:0:10}"; return 0; }
  done
  [ "$n" -gt 0 ] && echo LANDED || echo EMPTY
}
[ -n "${DISSOLVE_NO_FETCH:-}" ] || git -C "$REPO" fetch -q origin main
seen=""
for w in "$WT"/app4-*-coder-*; do
  [ -d "$w" ] || continue; b=$(basename "$w" | sed -E 's/^app4-([a-z0-9]+)-coder-.*/\1/')
  case " $seen " in *" $b "*) continue;; esac; seen="$seen $b"
  v=$(landed "$w")
  case "$v" in
    LANDED) echo "LANDED app4-$b"; if [ "$apply" = 1 ]; then
        out=$(timeout 240 "$REPO/tools/herdr-fleet/bin/rex-team" dissolve "app4-$b" 2>&1 | tail -2 | tr '\n' ' ') || out="$out (dissolve returned non-zero)"
        case "$out" in *"not dissolved"*) out=$(timeout 240 "$REPO/tools/herdr-fleet/bin/rex-team" dissolve "app4-$b" --abandon 2>&1 | tail -2 | tr '\n' ' ');; esac
        echo "  -> $out"; fi;;
    EMPTY) echo "NOTHING-AHEAD app4-$b (branch has no commit above main: dissolve is safe but leave it to the conductor)";;
    NOT_LANDED:*) echo "KEEP app4-$b (commit ${v#NOT_LANDED:} is not on main)";;
  esac
done
