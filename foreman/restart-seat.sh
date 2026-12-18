#!/bin/bash
# restart-seat.sh <seat>: fresh session on the pinned model for a standing reviewer (rex-fleet restart --fresh with the roster and pins from the host env)
python3 - "$1" <<'P'
import os,re,subprocess,sys
env={}
for l in open(os.path.expanduser('~/.config/rex-fleet/env')):
    m=re.match(r'\s*(?:export\s+)?([A-Z_]+)=(.*)',l.strip())
    if m: env[m.group(1)]=m.group(2).strip().strip('"\'')
roster=' '.join(env.get('FLEET_ROSTER','').split()); pins=env.get('FLEET_REVIEWER_MODELS','')
e=dict(os.environ,REX_FLEET=roster,REX_FLEET_SESSION=env.get('FLEET_REX_SESSION','factory'),FLEET_ROOT=env.get('FLEET_ROOT',''),REX_FLEET_SEAT_MODELS=pins,REX_FLEET_WATCH_BASE=env.get('FLEET_ROSTER',''))
if env.get('FLEET_PATH_PREFIX'): e['PATH']=env['FLEET_PATH_PREFIX']+':'+e['PATH']
r=subprocess.run([os.path.expanduser('~/finsi-os/tools/herdr-fleet/bin/rex-fleet'),'restart','--fresh',sys.argv[1]],env=e,capture_output=True,text=True)
print(r.returncode,(r.stdout+r.stderr)[-120:])
P
