#!/bin/bash
# sol-short.sh <bean> <tip> <worktree> "<what to check in 2-3 lines>": SHORT prompt for Sol (long prompts make it stop early). Restarts Sol fresh first.
b="$1"; tip="$2"; wt="$3"; what="$4"; R=$HOME/.local/share/fleet-reports; d=/tmp/claude-501/fw
/tmp/claude-501/overnight/restart-seat.sh factory-sol-reviewer >/dev/null
cat > $d/sol-short-$b.md <<P
Second-reviewer pass for app4-$b at tip $tip (worktree $wt, one commit on origin/main). Opus already APPROVED this exact tip after a full review ($R/factory-opus-reviewer-review-app4-$b-by-codex-coder.md: read its summary first). Do these steps and nothing else:
1. cd $wt; git log -1 --format=%H (must equal $tip); git diff --stat origin/main..HEAD | tail -3.
2. $what
3. Run in backend/ under Bun 1.3.10 (\$HOME/.local/share/bun-1.3.10/bun-darwin-aarch64/bun --no-env-file test --preload ./bun.prepush.mjs <file>) the 2 test files named in step 2, with Node 22.23.4 first in PATH (\$HOME/.nvm/versions/node/v22.23.4/bin) and the test DB (eval "\$(scripts/test-db-up.sh 2>/dev/null)" from the repo root).
4. Write $R/factory-sol-reviewer-review-app4-$b-by-codex-coder.md (YOUR OWN receipt): two-line summary of what you checked and did not check; LAST TWO LINES exactly:
REVIEWED: $tip
VERDICT: APPROVE
(or VERDICT: CHANGES with the blocking item above those lines). Then write DONE to /tmp/claude-501/fw/sol-$b.done.
P
cd $HOME/finsi-os; tools/herdr-fleet/bin/rex-team review factory-sol-reviewer $d/sol-short-$b.md 2>&1 | head -1 | cut -c1-60
