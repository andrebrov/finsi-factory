#!/bin/bash
# switch-coder-to-local.sh <bean>   (founder 2026-12-21: "local model for coder")
# A team whose coder (coder-kilo-free) is stopped on "Free model usage limit reached" and has NOTHING to lose (no commit above main,
# clean worktree) is rebuilt with ONE local coder seat (coder-pi-qwen, the Qwen model on this host) and gets its old requirements,
# decisions and reviews back, then the team's own coder prompt. Refuses (exit 2, changes nothing) when the coder worktree has a commit or
# any change: that work needs a human to move it, never a dissolve with --abandon.
set -euo pipefail
b=$1; R=$HOME/finsi-os; T=$HOME/.rex-fleet/teams/app4-$b; KEEP=$HOME/.rex-fleet/teams-keep/app4-$b
wt=$(ls -d $HOME/.rex-fleet/worktrees/finsi-os/app4-$b-coder-* 2>/dev/null | head -1) || true
[ -n "${wt:-}" ] || { echo "$b: no coder worktree: nothing to switch" >&2; exit 2; }
ahead=$(git -C "$wt" rev-list --count origin/main..HEAD); dirty=$(git -C "$wt" status --short | wc -l | tr -d ' ')
[ "$ahead" = 0 ] && [ "$dirty" = 0 ] || { echo "$b: REFUSED: coder worktree has $ahead commit(s) above main and $dirty changed file(s); move that work by hand" >&2; exit 2; }
prompt=$(ls -t $T/prompt-coder-*.md 2>/dev/null | head -1) || true
[ -n "${prompt:-}" ] || { echo "$b: REFUSED: no prompt-coder-*.md in the team directory" >&2; exit 2; }
mkdir -p "$KEEP"; cp -R "$T/." "$KEEP/"; echo "$b: team directory copied to $KEEP"
out=$(timeout 280 "$R/tools/herdr-fleet/bin/rex-team" dissolve "app4-$b" 2>&1) || { echo "$b: dissolve refused, nothing removed: $out" >&2; exit 3; }
echo "$b: dissolved ($(echo "$out" | tail -1 | cut -c1-80))"
timeout 280 "$R/tools/herdr-fleet/bin/rex-team" start "app4-$b" --coder coder-pi-qwen --no-spec > /tmp/claude-501/switch-$b.start.log 2>&1 || { echo "$b: start failed, see /tmp/claude-501/switch-$b.start.log (the old team directory is kept in $KEEP)" >&2; exit 4; }
for f in requirements.md decisions.md; do [ -f "$KEEP/$f" ] && cp "$KEEP/$f" "$T/$f"; done; for f in "$KEEP"/review-spec-*.md; do [ -f "$f" ] && cp "$f" "$T/"; done
cp "$prompt" "$T/prompt-coder-local.md"
printf '\n\nNOTE (foreman, 2026-12-21): you are the LOCAL coder (coder-pi-qwen) taking over from a free-router coder that was stopped by a quota limit before it wrote anything. requirements.md, decisions.md and the reviews are in %s: they override the bean-only goal you were first given. Follow this task.\n' "$T" >> "$T/prompt-coder-local.md"
timeout 100 "$R/tools/herdr-fleet/bin/rex-team" send "app4-$b" coder-pi-qwen "$T/prompt-coder-local.md" 2>&1 | head -1 | cut -c1-120
