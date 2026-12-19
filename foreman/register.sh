#!/bin/bash
# register.sh <bean> <coder-worktree>
# Registers a reviewed bean with the lander and reports the TRUE outcome (L25/L44: never print "started" before the lander said so).
# Refuses unless: the tip is 0 conflicts against origin/main, the receipts the lander's criticality rule needs are APPROVE at the exact tip,
# and no other registration is running on the lander (waits up to 30 min). Verifies "started app4-<bean> at <tip>" in the output.
set -euo pipefail
b="$1"; W="$2"; cd ~/finsi-os
K=~/.ssh/factory_lander_ed25519; R=~/.local/share/fleet-reports
git fetch -q origin main
tip=$(git -C "$W" rev-parse HEAD)
crit=$(python3 -B tools/herdr-fleet/lib/factory_land_policy.py criticality "$W" "$tip" "app4-$b" ~/finsi-os 2>&1 | tail -1) || { echo "REFUSED: criticality check failed: $crit" >&2; exit 2; }
need="opus"; case "$crit" in "VERDICT critical"*) need="opus sol";; esac
for who in $need; do
  rf="$R/factory-$who-reviewer-review-app4-$b-by-codex-coder.md"
  [ -f "$rf" ] || { echo "REFUSED: no $who receipt file for app4-$b ($crit)" >&2; exit 3; }
  l=$(tail -2 "$rf" | tr '\n' ' ')
  case "$l" in *"REVIEWED: $tip VERDICT: APPROVE"*) ;; *) echo "REFUSED: $who has no APPROVE at exact tip ${tip:0:10} ($crit)" >&2; exit 3;; esac
done
conf=$(git merge-tree --write-tree --name-only origin/main "$tip" 2>&1 | grep -c CONFLICT || true)
[ "$conf" = 0 ] || { echo "REFUSED: $conf conflicts with origin/main" >&2; exit 4; }
for d in "" backend frontend; do [ -d ~/finsi-os/$d/node_modules ] && [ ! -e "$W/$d/node_modules" ] && ln -sfn ~/finsi-os/$d/node_modules "$W/$d/node_modules"; done
ln -sfn "$W" /tmp/claude-501/fw/app4-$b-coder-agent
for i in $(seq 1 90); do
  busy=$(ssh -i $K -o IdentitiesOnly=yes -o ConnectTimeout=20 lander@91.99.42.179 'ps -eo cmd | grep "[s]cripts/fleet-land.sh" | wc -l' | tr -d ' ')
  [ "$busy" = 0 ] && break
  [ "$i" = 90 ] && { echo "REFUSED: lander stayed busy for 30 min" >&2; exit 5; }
  sleep 20
done
out=$(FACTORY_WORKTREES=/tmp/claude-501/fw tools/herdr-fleet/bin/factory-land "app4-$b" 2>&1) || true
case "$out" in *"started app4-$b at $tip"*) echo "STARTED app4-$b at $tip ($crit)";; *) echo "NOT STARTED: $(echo "$out" | tail -2)" >&2; exit 6;; esac
bash "$(dirname "$0")/record-reg.sh" "app4-$b" >/dev/null 2>&1 || echo "WARNING: conductor state not recorded (run record-reg.sh app4-$b)" >&2
