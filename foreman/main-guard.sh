#!/bin/bash
# main-guard.sh [since-sha]   Prints one line per commit on origin/main that was NOT committed by the lander identity.
# Founder 2026-12-20 (item 1, "refuse non-lander pushes to main"): GitHub branch protection is unavailable on this plan
# (API 403 "Upgrade to GitHub Pro or make this repository public"), so prevention is not possible here; this is DETECTION.
# Measured: of the last 400 commits on origin/main, 399 have committer "GCP shadow operator" (the lander) and ONE does not:
# 9c18b3b41e (bwvy, a person's direct push, 2026-12-20 01:17Z), the commit that cost about 6 hours. Zero false positives in 400.
# Env: MAIN_GUARD_REPO (default ~/finsi-os), MAIN_GUARD_REF (default origin/main), LANDER_COMMITTER (default "GCP shadow operator").
set -euo pipefail
REPO=${MAIN_GUARD_REPO:-$HOME/finsi-os}; REF=${MAIN_GUARD_REF:-origin/main}; LANDER=${LANDER_COMMITTER:-GCP shadow operator}
since=${1:-}
range="$REF"; [ -z "$since" ] || range="$since..$REF"
git -C "$REPO" log "$range" --no-merges --format='%H%x09%cn%x09%s' | while IFS=$'\t' read -r sha cn subj; do
  [ "$cn" = "$LANDER" ] || echo "DIRECT PUSH TO MAIN: ${sha:0:10} committed by $cn: ${subj:0:80} (not the lander: it skipped every gate; expect stale pins or a red suite; tell Sulu now)"
done
