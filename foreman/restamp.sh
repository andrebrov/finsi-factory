#!/bin/bash
# restamp.sh <bean> <old-approved-tip> <new-tip> "<what changed in one paragraph>": move the factory worktree to the new tip and send Opus and Sol a TREE-EQUIVALENCE restamp request (no new findings; CHANGES goes to the founder)
set -uo pipefail
b="$1"; old="$2"; new=$(git -C ~/finsi-os rev-parse "$3"); note="$4"; cd ~/finsi-os
W=$(ls -d ~/.rex-fleet/worktrees/finsi-os/app4-$b-coder-* 2>/dev/null | head -1); [ -n "$W" ] || { echo "restamp: no coder worktree for $b" >&2; exit 2; }; git -C $W reset -q --hard $new || exit 2
git fetch -q origin main; echo "$b tip=${new:0:10} behind-main=$(git -C $W rev-list --count HEAD..origin/main) conflicts-vs-main=$(git -C $W merge-tree --write-tree --name-only origin/main $new 2>&1 | grep -c CONFLICT)"
R=~/.local/share/fleet-reports; d=~/.rex-fleet/teams/app4-$b; mkdir -p $d
for who in opus sol; do
  f=$R/factory-$who-reviewer-review-app4-$b-by-codex-coder.md; [ -f $f ] && mv $f $f.pre-restack-$(date +%H%M)
  cat > $d/prompt-restamp-stack-$who.md <<P
FAST TREE-EQUIVALENCE RESTAMP for app4-$b (not a review round; no new findings; a CHANGES goes to the founder; speed matters because main moves hourly). You APPROVED $old. $note New tip $new. Confirm ONLY: (1) the net change of the bean is the SAME as the one you approved: compare the file list and the added/removed lines of 'git diff <the base the new tip is stacked on> $new' with 'git diff <the old merge-base> $old'; they must be identical except conflict resolutions and Bun pins (re-recorded with record/apply/bun, never hand-merged: check each differing pin keeps every case); (2) no other production code differs; (3) the suites that conflicted (name them from the diff) replay green under Bun 1.3.10 (~/.local/share/bun-1.3.10/bun-darwin-aarch64/bun --no-env-file test --preload ./bun.prepush.mjs <suite> from backend/, Node 22.23.4, local test DB: eval "\$(scripts/test-db-up.sh 2>/dev/null)") and the pin check exits 0 (FLEET_BUN_BIN pinned Bun). Write $R/factory-$who-reviewer-review-app4-$b-by-codex-coder.md with a two-line summary and as its LAST TWO LINES in this format, with the verdict YOUR checks support (APPROVE only if you verified it yourself; otherwise CHANGES and list the blocking items above those lines):
REVIEWED: $new
VERDICT: <APPROVE or CHANGES>
Then write DONE to $d/restamp-stack-$who.done.
P
  tools/herdr-fleet/bin/rex-team review factory-$who-reviewer $d/prompt-restamp-stack-$who.md 2>&1 | tail -1 | cut -c1-55
done
