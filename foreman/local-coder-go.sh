#!/usr/bin/env bash
# local-coder-go.sh <bean>...  swap each team's coder seat to the local model IN PLACE (work kept), accept pi's trust dialog, send the task.
set -uo pipefail
F="$(cd "$(dirname "$0")" && pwd)"; R=$HOME/finsi-os
for b in "$@"; do
  T=$HOME/.rex-fleet/teams/app4-$b
  echo "$(date -u +%H:%MZ) $b: swap: $(timeout 280 python3 $F/swap-coder-model.py $b 2>&1 | tail -2 | tr '\n' ' ' | cut -c1-200)"
  python3 - "$b" <<'P'
import json,os,subprocess,pathlib,sys,time
b='app4-'+sys.argv[1]; home=pathlib.Path.home()
rec=json.loads((home/f'.local/state/rex-fleet/teams/{b}.json').read_text())
seat=[m['seat'] for m in rec['members'] if m['role'].startswith('coder-')][0]
env=dict(os.environ,REX_FLEET=rec['roster'],REX_FLEET_SESSION=rec.get('session') or 'factory',FLEET_ROOT=str(home/'finsi-os'),REX_FLEET_SEAT_MODELS=rec['pins'])
rf=str(home/'finsi-os/tools/herdr-fleet/bin/rex-fleet')
time.sleep(25)
scr=subprocess.run([rf,'read',seat,'30'],env=env,capture_output=True,text=True,timeout=60).stdout
if 'Trust project folder' in scr:
    subprocess.run([rf,'keys','--force',seat,'enter'],env=env,capture_output=True,text=True,timeout=60); print('trust dialog accepted'); time.sleep(20)
P
  p=$(ls -t $T/prompt-coder-continue.md $T/prompt-coder-resume.md $T/prompt-coder-*.md 2>/dev/null | head -1)
  if [ -z "$p" ]; then echo "$(date -u +%H:%MZ) $b: no coder prompt file in $T: send one by hand"; continue; fi
  cp "$p" "$T/prompt-coder-local.md"
  printf '\n\nNOTE (foreman, 2026-12-21): you are now the LOCAL coder (coder-pi-qwen). The previous coder (a free-router model) was stopped by a quota limit; its work is still in this worktree (commits and uncommitted files): read git log, git status and git diff first, keep what is right, finish the bean per %s/requirements.md and decisions.md, tests first, build and tests green, commits with hooks, no push, no --no-verify, never rm. Write a progress line to %s/implementation.md every few minutes.\n' "$T" "$T" >> "$T/prompt-coder-local.md"
  echo "$(date -u +%H:%MZ) $b: send: $(timeout 100 $R/tools/herdr-fleet/bin/rex-team send app4-$b coder-kilo-free $T/prompt-coder-local.md 2>&1 | head -1 | cut -c1-120)"
done
echo DONE4
