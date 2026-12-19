#!/bin/bash
# overnight watcher: prints one line per NEW event; dedupes by key files under /tmp/claude-501/overnight/seen
set -uo pipefail
cd ~/finsi-os
R=~/.local/share/fleet-reports; S=/tmp/claude-501/overnight/seen; mkdir -p $S
BEANS="8328:app4-8328-coder-kilo-paid cax6:app4-cax6-coder-agent ng9a:app4-ng9a-coder-agent iood:app4-iood-coder-agent i36z:app4-i36z-coder-agent 56xq:app4-56xq-coder-agent ic5i:app4-ic5i-coder-agent"
emit(){ k=$(printf '%s' "$1" | md5 -q); [ -e $S/$k ] || { touch $S/$k; echo "$1"; }; }
while true; do
  git fetch -q origin main 2>/dev/null
  for pair in $BEANS; do
    b=${pair%%:*}; wt=${pair##*:}
    w=$(ls -d ~/.rex-fleet/worktrees/finsi-os/${wt}* 2>/dev/null | head -1); [ -n "$w" ] || continue
    tip=$(git -C $w rev-parse HEAD 2>/dev/null) || continue
    ok=0; ch=""
    for who in opus sol; do
      f=$R/factory-$who-reviewer-review-app4-$b-by-codex-coder.md; [ -f $f ] || continue
      l=$(tail -2 $f | tr '\n' ' ')
      case "$l" in *"REVIEWED: $tip VERDICT: APPROVE"*) ok=$((ok+1));; *"REVIEWED: $tip VERDICT: CHANGES"*) ch="$ch $who";; esac
    done
    [ "$ok" = 2 ] && emit "BOTH APPROVE: $b at ${tip:0:10}: verify composes onto main, then register with factory-land (one at a time) and mail Sulu the tip"
    [ -n "$ch" ] && emit "CHANGES ($b ${tip:0:10}) from:$ch : if this bean had a round-1 CHANGES before, THIS is a restamp and goes to the founder; otherwise it is round 1: send the findings to the implementer"
    c=$(git log origin/main --format='%h %s' -100 | grep -E "app4-$b" | head -1); [ -n "$c" ] && emit "LANDED ON MAIN: $b: $c"
  done
  for t in ~/.rex-fleet/teams/app4-*/needs-you.md; do [ -f $t ] || continue; d=$(dirname $t); b=$(basename $d); if [ ! -f $d/decisions.md ] || [ $t -nt $d/decisions.md ]; then emit "TEAM WAITING ON FOREMAN: $b $(stat -f %m $t)"; fi; done
  for ev in ~/.rex-fleet/teams/app4-*/events.log; do [ -f $ev ] || continue; d=$(dirname $ev); b=$(basename $d)
    last=$(tail -n 1 $ev); case "$last" in *self_task*) age=$(( $(date +%s) - $(stat -f %m $ev) )); [ "$age" -gt 900 ] && [ ! -f $d/stage1r2.done ] && emit "LEAD STALLED AT self_task (over 15 min, nobody ran the prompt): $b: deliver with rex-team send $b spec-sonnet <its latest prompt-spec-sonnet-*.md>";; esac
  done
  M=andreis-macbook-pro-2-rex.tailb9f30f.ts.net
  blk=$(rex -S $M run --focus=false -- sh -c 'ls -t /Users/andreirebrov/.herdr/lead-mail/to-foreman | head -1; sleep 5' 2>/dev/null | grep -o 'block:[0-9a-f-]*' | head -1); sleep 2
  [ -n "$blk" ] && { f=$(rex -S $M capture -b $blk 2>/dev/null | head -1); [ -n "$f" ] && emit "NEWEST LEAD MAIL: $f"; }
  p=$(curl -s --max-time 20 https://os.finsi.ai/api/version | python3 -c "import sys,json;d=json.load(sys.stdin);print((d.get('build',{}).get('sha') or d.get('sha'))[:10])" 2>/dev/null); [ -n "$p" ] && emit "PRODUCTION SHA: $p"
  sleep 180
done
