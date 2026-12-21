#!/bin/bash
# overnight watcher: prints one line per NEW event; dedupes by key files under /tmp/claude-501/overnight/seen
set -uo pipefail
cd ~/finsi-os
# singleton: a new watcher takes over from the previous one (2026-12-20: re-arming after each 5-minute expiry left up to 7 copies running)
LOCK=${WATCH2_LOCK:-/tmp/claude-501/overnight/watch2.pid}
old=$(cat "$LOCK" 2>/dev/null) || old=""
if [ -n "$old" ] && [ "$old" != "$$" ] && ps -p "$old" -o command= 2>/dev/null | grep -q 'watch2'; then
  kill "$old" || echo "watch2: could not stop previous watcher $old (already gone?)" >&2
fi
echo $$ > "$LOCK"
[ -z "${WATCH2_LOCK_ONLY:-}" ] || exit 0   # test hook: stop after taking the lock
GUARD="$(dirname "$0")/main-guard.sh"; [ -x "$GUARD" ] || GUARD=/tmp/claude-501/overnight/main-guard.sh
ALARM="$(dirname "$0")/lander-alarm.sh"; [ -x "$ALARM" ] || ALARM=/tmp/claude-501/overnight/lander-alarm.sh
R=~/.local/share/fleet-reports; S=/tmp/claude-501/overnight/seen; mkdir -p $S
BEANS=""   # 2026-12-21: the 2026-12-16 list (8328 cax6 ng9a iood i36z 56xq ic5i) re-fired "BOTH APPROVE" for beans already landed; the conductor registers at both-approve now, so this loop is retired
emit(){ k=$(printf '%s' "$1" | md5 -q); [ -e $S/$k ] || { touch $S/$k; echo "$1"; }; }
while true; do
  [ "$(cat "$LOCK" 2>/dev/null)" = "$$" ] || exit 0   # a newer watcher took over
  git fetch -q origin main 2>/dev/null
  # a seat that sets core.worktree in the shared git config redirects EVERY worktree (2026-12-21 09:59Z)
  gcg=$(GUARD_FIX=1 "$(dirname "$0")/git-config-guard.sh" 2>/dev/null) || gcg=""; [ -z "$gcg" ] || emit "$gcg $(date -u +%Y%m%dT%H)"
  # the landing host's free inodes: only a manual look noticed the fall to 297K on 2026-12-21 (zero at 06:08Z stopped the release)
  lig=$("$(dirname "$0")/lander-inode-guard.sh" 2>&1) || lig="LANDER INODE GUARD CRASHED: $lig"; [ -z "$lig" ] || emit "$lig $(date -u +%Y%m%dT%H)"
  # a commit on main that the lander did not make skipped every gate (2026-12-20: bwvy, ~6 h lost); alarm the moment it appears
  cur=$(git rev-parse origin/main 2>/dev/null) || cur=""
  last=$(cat "$S/main.last" 2>/dev/null) || last=""
  if [ -n "$cur" ] && [ -n "$last" ] && [ "$last" != "$cur" ] && [ -x "$GUARD" ]; then
    g=$("$GUARD" "$last" 2>&1) || g="main-guard failed: $g"
    [ -z "$g" ] || while IFS= read -r line; do emit "$line"; done <<< "$g"
  fi
  [ -z "$cur" ] || printf '%s' "$cur" > "$S/main.last"
  st=$(ssh -i ~/.ssh/factory_lander_ed25519 -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=20 lander@91.99.42.179 'export PATH=$PATH:$HOME/.local/bin:$HOME/app4/tools/herdr-fleet/bin; fleet-batch-land status 2>&1' 2>/dev/null) || st=""
  if [ -n "$st" ] && [ -x "$ALARM" ]; then
    a=$(printf '%s' "$st" | "$ALARM") || a=""
    # a candidate that has just appeared is not idle yet: alarm only on the 2nd consecutive poll that shows the same alarm
    if [ -z "$a" ]; then : > "$S/alarm.prev"; else
      if [ "$(cat "$S/alarm.prev" 2>/dev/null)" = "$a" ]; then emit "$a $(date -u +%Y%m%dT%H)"; fi
      printf '%s' "$a" > "$S/alarm.prev"; fi
  fi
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
