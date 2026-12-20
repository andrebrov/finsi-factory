#!/bin/bash
# rebase-proof.sh <worktree> <old-tip> <new-tip>   -> prints "PURE ..." (exit 0) or "NOT_PURE: <why>" (exit 1)
# Founder 2026-12-20 (item 4, L47): an approval may carry over a pure rebase. PURE means the bean's own change is byte-identical:
# the same number of commits above each tip's merge-base with the base ref, the same patch-id per commit, the same commit message,
# the same file list. It says NOTHING about how the change interacts with the new base (the lander gate still runs for that);
# it only removes the need to re-review an unchanged diff. Any conflict resolution that altered a hunk makes the patch-id differ,
# so a semantic merge (gend over n7o2's RulesEngine.ts, 2026-12-20) is NOT_PURE and goes back to a reviewer.
set -euo pipefail
w=$1; old=$2; new=$3; base=${REBASE_BASE:-origin/main}
mb(){ git -C "$w" merge-base "$1" "$base"; }
commits(){ git -C "$w" rev-list --reverse "$(mb "$1")..$1"; }
oc=$(commits "$old"); nc=$(commits "$new")
[ "$(printf '%s\n' "$oc" | grep -c .)" = "$(printf '%s\n' "$nc" | grep -c .)" ] || { echo "NOT_PURE: commit count differs"; exit 1; }
paste -d' ' <(printf '%s\n' "$oc") <(printf '%s\n' "$nc") | while read -r a b; do
  [ -n "$a" ] || continue
  pa=$(git -C "$w" show "$a" | git patch-id --stable | cut -d' ' -f1); pb=$(git -C "$w" show "$b" | git patch-id --stable | cut -d' ' -f1)
  [ "$pa" = "$pb" ] || { echo "NOT_PURE: patch of ${b:0:10} differs from ${a:0:10} (a hunk changed)"; exit 1; }
  [ "$(git -C "$w" log -1 --format=%B "$a")" = "$(git -C "$w" log -1 --format=%B "$b")" ] || { echo "NOT_PURE: message of ${b:0:10} differs"; exit 1; }
  [ "$(git -C "$w" diff --name-only "$a^" "$a" | sort)" = "$(git -C "$w" diff --name-only "$b^" "$b" | sort)" ] || { echo "NOT_PURE: file list of ${b:0:10} differs"; exit 1; }
done || exit 1
echo "PURE: $(printf '%s\n' "$nc" | grep -c .) commit(s), patch-ids, messages and file lists identical; base moved $(git -C "$w" rev-list --count "$(mb "$old")..$(mb "$new")") commit(s). The lander gate still checks the composition."
