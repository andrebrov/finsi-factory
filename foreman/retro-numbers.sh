#!/bin/bash
# retro-numbers.sh [YYYY-MM-DD ...]  : the retro's pinned definitions (so day-over-day numbers compare).
#  commits: non-merge commits on origin/main by committer UTC day, subject NOT starting chore(beans) / release / chore(batch)
#  idle slot-hours: for conductor ticks "started nothing: team_ceiling", sum (limit - working) x 2 min / 60, limit read from each tick (fallback 7)
#  receipts: reviewer receipt files present
set -euo pipefail
cd ~/finsi-os; git fetch -q origin main
days=("$@"); [ ${#days[@]} -gt 0 ] || days=($(date -u +%Y-%m-%d))
for day in "${days[@]}"; do
  n=$(TZ=UTC git log origin/main --no-merges --since="$day 00:00:00" --until="$day 23:59:59" --format='%s' | grep -v -E '^(chore\(beans\)|release|chore\(batch\))' | wc -l | tr -d ' ')
  # idle slot-hours use the conductor's own limit= on each tick line (the ceiling was 7, is 10 since 2026-12-20; a fixed 7 under-counted by half)
  idle=$(awk -v d="$day" '$1 ~ "^"d && /started nothing: team_ceiling/ { w=0; l=7; for(i=1;i<=NF;i++){ if($i ~ /^working=/){split($i,a,"=");w=a[2]} if($i ~ /^limit=/){split($i,b,"=");l=b[2]} } x=l-w; if(x<0)x=0; t++; s+=x } END { printf "%d ticks, %.1f idle slot-hours", t, s*2/60 }' ~/.rex-fleet/conductor.log)
  held=$(awk -v d="$day" '$1 ~ "^"d && /started nothing: team_ceiling/ { n=split($0,p,"held_by="); if(n>1){ m=split(p[2],q,","); for(j=1;j<=m;j++){ k=split(q[j],r,":"); c[r[k]]++ } } } END { for(x in c) printf "%s=%d ", x, c[x] }' ~/.rex-fleet/conductor.log)
  echo "$day: $n non-batch commits; ceiling: $idle; slot-holding reasons (team-ticks): ${held:-none}"
done
echo "reviewer receipts present: $(/bin/ls ~/.local/share/fleet-reports | grep -c 'by-codex-coder.md$')"
