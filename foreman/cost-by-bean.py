#!/usr/bin/env python3
"""cost-by-bean.py [YYYY-MM-DD] [--projects DIR]  token usage per bean / seat group from the Claude Code transcripts.
Cost proxy = tokens (output, cache-written, fresh input, cache-read) by model. It is NOT dollars: prices differ by model and plan;
multiply by your rates. Groups: app4-<bean>-<seat> directories -> <bean>; reviewer seats -> factory-seat; the foreman's own dir -> foreman
(this INCLUDES the sub-agents the foreman spawns, because they log under the same project directory).
Known limit: Codex/Sol seats log elsewhere (~/.codex/sessions) and are not counted here."""
import os, sys, json, glob, re, time, collections, datetime
def main(argv):
    day = next((a for a in argv if re.fullmatch(r'\d{4}-\d{2}-\d{2}', a)), datetime.date.today().isoformat())
    proj = os.path.expanduser(argv[argv.index('--projects') + 1]) if '--projects' in argv else os.path.expanduser('~/.claude/projects')
    y, m, d = map(int, day.split('-')); lo = time.mktime((y, m, d, 0, 0, 0, 0, 0, -1)); hi = lo + 86400
    per = collections.defaultdict(collections.Counter); models = collections.Counter()
    for dpath in glob.glob(os.path.join(proj, '*')):
        base = os.path.basename(dpath)
        mm = re.search(r'app4-([a-z0-9]{4})-(spec-\w+|coder-[\w-]+|lead)', base)
        key = mm.group(1) if mm else ('factory-seat' if 'reviewer' in base else ('foreman' if base.endswith('finsi-os') else 'other'))
        for f in glob.glob(os.path.join(dpath, '**', '*.jsonl'), recursive=True):
            if not (lo <= os.path.getmtime(f) < hi + 86400): continue
            for line in open(f, errors='ignore'):
                if '"usage"' not in line: continue
                try: x = json.loads(line)
                except ValueError: continue
                ts = x.get('timestamp', '')
                if not ts.startswith(day): continue
                msg = x.get('message') if isinstance(x.get('message'), dict) else None
                u = msg.get('usage') if msg else None
                if not u: continue
                c = per[key]
                c['turns'] += 1; c['out'] += u.get('output_tokens', 0); c['in'] += u.get('input_tokens', 0)
                c['cache_write'] += u.get('cache_creation_input_tokens', 0); c['cache_read'] += u.get('cache_read_input_tokens', 0)
                models[msg.get('model', '?')] += 1
    print(f"token usage {day} (UTC timestamps), Claude transcripts only")
    print(f"{'group':14s} {'turns':>6s} {'out(k)':>8s} {'in(k)':>7s} {'cache_w(M)':>11s} {'cache_r(M)':>11s}")
    for k, c in sorted(per.items(), key=lambda kv: -(kv[1]['out'] + kv[1]['in'] + kv[1]['cache_write'])):
        print(f"{k:14s} {c['turns']:6d} {c['out']/1e3:8.0f} {c['in']/1e3:7.0f} {c['cache_write']/1e6:11.1f} {c['cache_read']/1e6:11.0f}")
    print('models by turns:', dict(models.most_common(4)))
if __name__ == '__main__': main(sys.argv[1:])
