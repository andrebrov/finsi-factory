#!/bin/bash
# reg.sh <bean-short-id>: register a reviewed bean on the lander if (and only if) the lander is idle, it composes onto main and both receipts approve its exact tip.
set -uo pipefail
b="$1"; cd ~/finsi-os
case $b in 8328) wt=app4-8328-coder-kilo-paid;; *) wt=app4-$b-coder-agent;; esac
w=$(ls -d ~/.rex-fleet/worktrees/finsi-os/${wt}* 2>/dev/null | head -1); [ -n "$w" ] || { echo "no worktree for $b"; exit 2; }
git fetch -q origin main; tip=$(git -C $w rev-parse HEAD); R=~/.local/share/fleet-reports
for who in opus sol; do l=$(tail -2 $R/factory-$who-reviewer-review-app4-$b-by-codex-coder.md 2>/dev/null | tr '\n' ' '); case "$l" in *"REVIEWED: $tip VERDICT: APPROVE"*) ;; *) echo "REFUSED: $who has no APPROVE at exact tip ${tip:0:10}"; exit 3;; esac; done
par=$(git -C $w rev-parse $tip^); conf=$(git -C $w merge-tree --write-tree --name-only --merge-base=$par origin/main $tip 2>&1 | grep -c CONFLICT); echo "tip=${tip:0:10} behind-main=$(git -C $w rev-list --count $tip..origin/main) replay-conflicts(cherry-pick onto main, as the lander does)=$conf"
[ "$conf" = 0 ] || { echo "REFUSED: conflicts with main: needs a re-cut/merge"; exit 4; }
K=$HOME/.ssh/factory_lander_ed25519
busy=$(ssh -i $K -o IdentitiesOnly=yes -o ConnectTimeout=20 lander@91.99.42.179 'ps -eo cmd | grep "[s]cripts/fleet-land.sh" | wc -l' | tr -d ' ') || { echo "lander unreachable"; exit 5; }
[ "$busy" = 0 ] || { echo "LANDER BUSY ($busy registration running): try again later"; exit 6; }
tools/herdr-fleet/bin/factory-land app4-$b 2>&1 | tail -2 | cut -c1-150; rc=${PIPESTATUS[0]}
[ "$rc" = 0 ] || { echo "factory-land failed rc=$rc"; exit 7; }
python3 - "$b" <<'P'
import fcntl,json,os,sys,time
lock=open(os.path.expanduser('~/.rex-fleet/conductor.lock'),'w'); fcntl.flock(lock,fcntl.LOCK_EX)
p=os.path.expanduser('~/.rex-fleet/conductor-state.json'); s=json.load(open(p)); s.setdefault('registered',{})['app4-'+sys.argv[1]]=int(time.time())
json.dump(s,open(p+'.e','w'),indent=1); os.replace(p+'.e',p); print('state ok')
P
