#!/usr/bin/env python3
"""swap-pi-to-opencode.py <bean> [--dry-run]   founder 2026-12-22: the local Qwen runs under opencode, not pi.
Same shape as swap-coder-model.py: keeps the team, worktree, branch, commits and uncommitted work; changes only the coder seat's kind
pi -> opencode and its model to the coder-oc-qwen pin, then `rex-fleet restart --fresh <seat>`. The role name in the record stays
(addresses the same seat). Refuses a coder that is not pi."""
import json, os, subprocess, sys, pathlib
bean = sys.argv[1]; bean = bean if bean.startswith('app4-') else 'app4-' + bean; dry = '--dry-run' in sys.argv
home = pathlib.Path.home(); state = home / '.local/state/rex-fleet/teams' / f'{bean}.json'; env_file = home / '.config/rex-fleet/env'
def env_value(name):
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line.startswith(name + '=') or line.startswith('export ' + name + '='):
            return line.split('=', 1)[1].strip().strip('"\'')
    return ''
models = dict(t.split('=', 1) for t in env_value('FLEET_ROLE_MODELS').split() if '=' in t)
oc_model = models.get('coder-oc-qwen')
if not oc_model: sys.exit('swap-pi-to-opencode: FLEET_ROLE_MODELS has no coder-oc-qwen')
rec = json.loads(state.read_text()); coders = [m for m in rec['members'] if m['role'].startswith('coder')]
if len(coders) != 1: sys.exit(f'{bean}: expected exactly one coder member, found {len(coders)}')
c = coders[0]
if c['kind'] != 'pi': sys.exit(f"{bean}: coder kind {c['kind']!r} is not pi: nothing to do")
before = (c['kind'], c['model']); c['kind'] = 'opencode'; c['model'] = oc_model
rec['roster'] = ' '.join(f"{m['seat']}:{m['kind']}" for m in rec['members'])
rec['pins'] = ' '.join(f"{m['seat']}={m['model']}" for m in rec['members'] if m['model'])
print(f"{bean}: coder seat {c['seat']}: {before} -> {(c['kind'], c['model'])}")
if dry: print('dry run: record not written'); sys.exit(0)
state.with_suffix('.json.before-oc').write_text(state.read_text()); state.write_text(json.dumps(rec, indent=2) + '\n')
if not (rec.get('parked') or rec.get('session')): state.with_suffix('.roster').write_text(rec['roster'] + '\n')
root = env_value('FLEET_ROOT') or str(home / 'finsi-os')
run_env = dict(os.environ, REX_FLEET=rec['roster'], REX_FLEET_SESSION=rec.get('session') or env_value('FLEET_REX_SESSION') or 'factory',
               FLEET_ROOT=root, REX_FLEET_SEAT_MODELS=rec['pins'], REX_FLEET_WATCH_BASE=env_value('FLEET_ROSTER'))
if rec.get('session'): run_env['REX_FLEET_WATCH_ONLY'] = '1'
prefix = env_value('FLEET_PATH_PREFIX')
if prefix: run_env['PATH'] = prefix + ':' + run_env.get('PATH', '')
r = subprocess.run([str(home / 'finsi-os/tools/herdr-fleet/bin/rex-fleet'), 'restart', '--fresh', c['seat']], env=run_env, capture_output=True, text=True, timeout=240)
print('restart rc=%d %s' % (r.returncode, (r.stdout + r.stderr).strip()[-200:].replace('\n', ' ')))
sys.exit(r.returncode)
