#!/bin/bash
# retro-numbers.sh [YYYY-MM-DD ...]  : the retro's pinned definitions (so day-over-day numbers compare).
#  commits: non-merge commits on origin/main by committer UTC day, subject NOT starting chore(beans) / release / chore(batch)
#  idle slot-hours: for conductor ticks "started nothing: team_ceiling", sum (7 - working) x 2 min / 60
#  receipts: reviewer receipt files present
set -euo pipefail
cd ~/finsi-os; git fetch -q origin main
days=("$@"); [ ${#days[@]} -gt 0 ] || days=($(date -u +%Y-%m-%d))
for day in "${days[@]}"; do
  n=$(TZ=UTC git log origin/main --no-merges --since="$day 00:00:00" --until="$day 23:59:59" --format='%s' | grep -v -E '^(chore\(beans\)|release|chore\(batch\))' | wc -l | tr -d ' ')
  idle=$(awk -v d="$day" '$1 ~ "^"d && /started nothing: team_ceiling/ { w=0; for(i=1;i<=NF;i++) if($i ~ /^working=/){split($i,a,"=");w=a[2]} x=7-w; if(x<0)x=0; t++; s+=x } END { printf "%d ticks, %.1f idle slot-hours", t, s*2/60 }' ~/.rex-fleet/conductor.log)
  echo "$day: $n non-batch commits; ceiling: $idle"
done
echo "reviewer receipts present: $(/bin/ls ~/.local/share/fleet-reports | grep -c 'by-codex-coder.md$')"
