#!/bin/bash
# record-reg.sh <bean-id>: record a lander registration in conductor-state under the conductor lock (waits for the lock)
python3 - "$1" <<'P'
import fcntl,json,os,sys,time
lock=open(os.path.expanduser('~/.rex-fleet/conductor.lock'),'w'); fcntl.flock(lock,fcntl.LOCK_EX)
p=os.path.expanduser('~/.rex-fleet/conductor-state.json'); s=json.load(open(p)); s.setdefault('registered',{})[sys.argv[1]]=int(time.time())
json.dump(s,open(p+'.e','w'),indent=1); os.replace(p+'.e',p); print('state ok',sys.argv[1])
P
