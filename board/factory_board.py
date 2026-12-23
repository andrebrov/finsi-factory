#!/usr/bin/env python3
"""Factory board (app4-eepa): epics, beans, seat load and cost as one static page.

Standard library only, no scripts, no server. A source that cannot be read is UNAVAILABLE, never a zero.
Cost is shown only when a collector wrote it; plan seats have quota, not dollars (fleet-usage records no spend).

  factory_board.py --repo /path/to/checkout [--output page.html] [--cap 12] [--cost cost.json] [--json]
"""
import argparse
import shlex
import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PRIORITY_RANK = {'critical': 0, 'high': 1, 'normal': 2, 'medium': 2, 'low': 3, 'deferred': 4}
DONE = {'completed', 'done'}
COLUMNS = (('draft', 'Draft'), ('todo', 'To do'), ('in-progress', 'In progress'))
BEAN = re.compile(r'app4-[a-z0-9]+')
STATUS_ROW = re.compile(r'^(?P<name>\S+)\s+(?P<kind>\S+)\s+(?P<state>\S+)\s+(?P<last>\S+)\s+'
                        r'(?P<hold>HELD \S+|-)\s+(?P<rest>.*)$')
DASH = '\u2014'
STAGE_CLASS = {'ready': 'ok', 'needs you': 'bad', 'coding': 'info', 'review': 'info', 'spec': '', 'starting': ''}
STATE_CLASS = {'working': 'ok', 'idle': 'info', 'blocked': 'warn', 'stuck': 'warn', 'out-of-credits': 'bad',
               'error': 'bad', 'exited': 'bad', 'missing': 'mute', 'unknown': 'mute', 'parked': 'info', 'stood down': 'mute'}


def parse_status(text):
    """Seats from `rex-fleet status`. Anything that is not a seat row is ignored."""
    seats = []
    for line in text.splitlines():
        match = STATUS_ROW.match(line.strip())
        if not match or match['name'] == 'NAME':
            continue
        seats.append({'name': match['name'], 'kind': match['kind'], 'state': match['state'],
                      'last': match['last'], 'hold': match['hold'], 'detail': match['rest'].strip()})
    return seats


def epic_progress(beans):
    """Epics that still have open children: total counts exclude scrapped children."""
    kids = {}
    for b in beans:
        if b.get('parent') and b.get('status') != 'scrapped':
            kids.setdefault(b['parent'], []).append(b)
    rows = []
    for epic in (b for b in beans if b.get('type') == 'epic'):
        children = kids.get(epic['id'], [])
        done = sum(1 for c in children if c['status'] in DONE)
        in_progress = sum(1 for c in children if c['status'] == 'in-progress')
        open_count = len(children) - done
        if children and open_count:
            rows.append({'id': epic['id'], 'title': epic['title'], 'total': len(children), 'done': done,
                         'in_progress': in_progress, 'open': open_count})
    return sorted(rows, key=lambda r: (-r['open'], r['id']))


def board_columns(beans, cap):
    """Cards by status, most urgent then most recently updated first. Epics are shown separately."""
    out = {}
    for key, label in COLUMNS:
        cards = [b for b in beans if b.get('status') == key and b.get('type') != 'epic']
        cards.sort(key=lambda b: b.get('updated_at', ''), reverse=True)
        cards.sort(key=lambda b: PRIORITY_RANK.get(b.get('priority'), 2))
        out[key] = {'label': label, 'cards': cards[:cap], 'shown': min(cap, len(cards)), 'total': len(cards)}
    return out


def _e(value):
    return html.escape(str(value), quote=True)


def _money(value):
    return f'${value:,.2f}'


def host_setting(name, path=None):
    """NAME=value from the host's rex-fleet env file, or '' (no file, or no such line)."""
    path = Path(path or Path.home() / '.config/rex-fleet/env')
    try:
        text = path.read_text()
    except FileNotFoundError:
        return ''
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep and key == name:
            parts = shlex.split(value)
            return parts[0] if parts else ''
    return ''


def union_roster(base, state_dir):
    """The standing roster plus every live bean team's seats (teams/<bean>.roster, written by rex-team)."""
    out = base
    folder = Path(state_dir) / 'teams'
    if folder.is_dir():
        for path in sorted(folder.glob('*.roster')):
            out += ' ' + path.read_text().strip()
    return out


def read_teams(state_dir):
    """{bean: [member seat names]} from the team roster files."""
    folder = Path(state_dir) / 'teams'
    if not folder.is_dir():
        return {}
    return {p.stem: [t.partition(':')[0] for t in p.read_text().split()] for p in sorted(folder.glob('*.roster'))}


def pill(text, kind):
    return f'<span class="pill {kind}">{_e(text)}</span>'


def read_team_records(state_dir):
    """{bean: {'session', 'parked', 'roster', 'members': [seat names]}} from the team records (every team, parked or not).
    A record that cannot be read is listed with error='unreadable' rather than dropped or fatal."""
    folder = Path(state_dir) / 'teams'
    out = {}
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob('*.json')):
        try:
            record = json.loads(path.read_text())
            out[path.stem] = {'session': record.get('session'), 'parked': bool(record.get('parked')),
                              'roster': record.get('roster', ''),
                              'members': [m['seat'] for m in record.get('members', [])]}
        except (OSError, ValueError, KeyError, TypeError):
            out[path.stem] = {'session': None, 'parked': False, 'roster': '', 'members': [], 'error': 'unreadable'}
    return out


def sessions_to_poll(records):
    """(session, roster) for each running team that lives in its own Rex session; parked teams have no seats."""
    return [(r['session'], r['roster']) for r in records.values() if r.get('session') and not r.get('parked') and r.get('roster')]


def _team_panel(teams, seats):
    if teams is None:
        return f'<div class="panel"><h2>Teams</h2><p>{pill("UNAVAILABLE", "bad")} team records unreadable</p></div>'
    if not teams:
        return '<div class="panel"><h2>Teams</h2><p class="mute">No teams are live.</p></div>'
    by_name = {s['name']: s for s in seats or []}
    rows = ''
    for bean_id, team in teams.items():
        if isinstance(team, list):  # an older snapshot: just the member names
            team = {'session': None, 'parked': False, 'members': team}
        cells = ''
        for name in team['members']:
            seat = by_name.get(name)
            state = 'parked' if team.get('parked') else (seat['state'] if seat else 'missing')
            # terra and agy are stopped on purpose once the spec is closed; that is not an error
            if state in ('exited', 'missing') and team.get('stage') in ('coding', 'review', 'ready') and \
                    ('-spec-terra' in name or '-spec-agy' in name):
                state = 'stood down'
            role = name[len(bean_id) + 1:] if name.startswith(bean_id + '-') else name
            cells += f'<span class="member">{_e(role)} <span class="st {STATE_CLASS.get(state, "mute")}">{_e(state)}</span></span>'
        label = team.get('session') or bean_id
        sub = f' <span class="mute">{_e(bean_id)}</span>' if team.get('session') else ''
        stage = team.get('stage') or ('ready' if team.get('parked') else '')
        chip = f'<span class="stage {STAGE_CLASS.get(stage, "")}">{_e(stage)}</span>' if stage else ''
        rows += f'<tr><td><b>{_e(label)}</b>{sub}</td><td>{chip}</td><td>{cells}</td></tr>'
    return ('<div class="panel"><h2>Teams</h2><div class="scroll"><table><thead><tr><th>Task</th><th>Stage</th><th>Members</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></div>')


def team_stage(directory):
    """What a team is doing, from the files it leaves in its directory: spec, coding, review, ready, needs you."""
    d = Path(directory)
    if not d.is_dir():
        return 'starting'
    request = d / 'needs-you.md'
    decision = d / 'decisions.md'
    if request.exists() and (not decision.exists() or request.stat().st_mtime > decision.stat().st_mtime):
        return 'needs you'
    ready = d / 'ready.md'
    if ready.exists():
        return 'coding' if 'ADMISSION_RESULT_PLACEHOLDER' in ready.read_text(errors='replace') else 'ready'
    stage3 = d / 'stage3.done'
    if stage3.exists():
        # a fix prompt newer than the last "done" means the coder is working again
        fixes = [p for p in d.glob('prompt-coder-fix*.md')] + [p for p in d.glob('06-fix-r*.md')]
        done = [stage3] + list(d.glob('stage3-fix*.done'))
        if fixes and max(p.stat().st_mtime for p in fixes) > max(p.stat().st_mtime for p in done):
            return 'coding'
        return 'review'
    if any(d.glob('prompt-coder*.md')) or any(d.glob('03-coder*.md')):
        return 'coding'
    if (d / 'requirements.md').exists() or any(d.glob('prompt-spec-*')):
        return 'spec'
    return 'starting'


def refine_stage(stage, bean_id, members, seats):
    """A team whose coder has commits or is working is coding, whatever its files are called. Later stages are kept."""
    if stage not in ('spec', 'starting') or not seats:
        return stage
    coders = {m for m in members if '-coder-' in m}
    for seat in seats:
        if seat['name'] in coders and (seat.get('state') == 'working' or (seat.get('unlanded') or 0) > 0):
            return 'coding'
    return stage


def team_counts(teams):
    """Teams running, ready to land and needing the founder, for the summary row; None when the records are unreadable."""
    if teams is None:
        return {'running': None, 'ready': None, 'needs_you': None}
    running = ready = needs = 0
    for team in teams.values():
        stage = team.get('stage') if isinstance(team, dict) else None
        if stage == 'needs you':
            needs += 1
        elif isinstance(team, dict) and (team.get('parked') or stage == 'ready'):
            ready += 1
        else:
            running += 1
    return {'running': running, 'ready': ready, 'needs_you': needs}


def render(snap):
    beans, seats, cost = snap.get('beans'), snap.get('seats'), snap.get('cost')
    cap = snap.get('cap', 12)
    parts = []
    bad = [s for s in snap['sources'] if not s['ok']]

    working = sum(1 for s in seats or [] if s['state'] == 'working')
    counts = team_counts(snap.get('teams')) if 'teams' in snap else {'running': None, 'ready': None, 'needs_you': None}
    dash = lambda n: '\u2014' if n is None else str(n)
    kpi = [('Seats working', f'{working} / {len(seats)}' if seats is not None else '\u2014'),
           ('Teams running', dash(counts['running'])),
           ('Ready to land', dash(counts['ready'])),
           ('Needs you', dash(counts['needs_you'])),
           ('Beans in progress', str(sum(1 for b in beans if b['status'] == 'in-progress')) if beans is not None else '\u2014'),
           ('Beans ready to do', str(sum(1 for b in beans if b['status'] == 'todo' and b.get('type') != 'epic'))
            if beans is not None else '\u2014')]
    parts.append('<div class="kpis">' + ''.join(
        f'<div class="kpi"><div class="l">{_e(k)}</div><div class="v{" attn" if k == "Needs you" and v not in ("0", DASH) else ""}">{_e(v)}</div></div>'
        for k, v in kpi) + '</div>')

    if bad:
        parts.append('<div class="panel warn-panel"><h2>Sources</h2>' + ''.join(
            f'<p>{pill("UNAVAILABLE", "bad")} <b>{_e(s["name"])}</b> {_e(s["error"])}</p>' for s in bad) + '</div>')

    if 'teams' in snap:
        parts.append(_team_panel(snap['teams'], seats))

    # Agent load
    if seats is None:
        parts.append(f'<div class="panel"><h2>Agent load</h2><p>{pill("UNAVAILABLE", "bad")} seat status unreadable</p></div>')
    else:
        rows = ''
        for s in seats:
            spend = '—' if not cost or s['name'] not in cost else _money(cost[s['name']])
            rows += (f'<tr><td>{_e(s["name"])}</td><td class="m">{_e(s["kind"])}</td><td class="m">{_e(s.get("model") or DASH)}</td>'
                     f'<td><span class="st {STATE_CLASS.get(s["state"], "mute")}">{_e(s["state"])}</span>'
                     f'{" " + pill(s["hold"], "warn") if s["hold"] != "-" else ""}</td>'
                     f'<td class="m">{_e(s.get("bean") or DASH)}</td><td class="n">{_e(DASH if s.get("unlanded") is None else s["unlanded"])}</td>'
                     f'<td class="n m">{_e(s["last"])}</td><td class="n m">{_e(spend)}</td></tr>')
        parts.append('<div class="panel"><h2>Agent load</h2><div class="scroll"><table><thead><tr>'
                     '<th>Seat</th><th>Harness</th><th>Model</th><th>State</th><th>Bean</th>'
                     '<th class="n">Unlanded</th><th class="n">Last</th><th class="n">Spend</th></tr></thead>'
                     f'<tbody>{rows}</tbody></table></div></div>')

    # Cost: every recorded entry is listed, including seats no longer in the roster, so spend never disappears.
    if cost is not None:
        rows = ''.join(f'<tr><td>{_e(name)}</td><td class="n">{_e(_money(value))}</td></tr>'
                       for name, value in sorted(cost.items(), key=lambda item: (-item[1], item[0])))
        parts.append('<div class="panel"><h2>Cost</h2><div class="scroll"><table style="min-width:0"><thead><tr><th>Seat</th>'
                     '<th class="n">Spend</th></tr></thead><tbody>' + rows +
                     f'<tr><td><b>Total</b></td><td class="n"><b>{_e(_money(sum(cost.values())))}</b></td></tr>'
                     '</tbody></table></div></div>')
    if cost is None:
        parts.append('<div class="panel"><h2>Cost</h2><p>Per-bean cost is <b>not collected</b>. '
                     'fleet-usage records quota percentages per harness, not dollars. Local pi seats run on this '
                     'machine and cost nothing per token. Plan seats show quota on the host that runs fleet-usage.</p></div>')

    # Epics and board
    if beans is None:
        parts.append(f'<div class="panel"><h2>Epics and beans</h2><p>{pill("UNAVAILABLE", "bad")} beans unreadable</p></div>')
    else:
        epics = epic_progress(beans)
        items = ''
        for e in epics[:12]:
            pct = int(100 * e['done'] / e['total'])
            items += (f'<div class="epic"><div class="et"><b>{_e(e["id"])}</b> {_e(e["title"])}</div>'
                      f'<div class="bar" role="img" aria-label="{pct}% done"><i style="width:{pct}%"></i></div>'
                      f'<div class="em">{e["done"]} done · {e["in_progress"]} in progress · {e["open"]} open of {e["total"]}</div></div>')
        parts.append(f'<div class="panel"><h2>Epics</h2><p class="note">Showing {min(12, len(epics))} of {len(epics)} '
                     f'epics with open work, most open first.</p>{items}</div>')
        cols = ''
        for key, col in board_columns(beans, cap).items():
            cards = ''.join(
                f'<div class="card"><span class="pr {_e(c.get("priority", "normal"))}"></span>'
                f'<div><b>{_e(c["id"])}</b> {_e(c["title"])}</div></div>' for c in col['cards'])
            note = f'showing {col["shown"]} of {col["total"]}' if col['total'] > col['shown'] else f'{col["total"]} cards'
            cols += f'<div class="col"><h3>{_e(col["label"])} <span class="cnt">{_e(note)}</span></h3>{cards}</div>'
        parts.append(f'<div class="panel"><h2>Board</h2><div class="cols">{cols}</div></div>')

    sources = ' · '.join(f'{_e(s["name"])} {"ok" if s["ok"] else "UNAVAILABLE"}' for s in snap['sources'])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="refresh" content="30"><title>Factory board</title><style>' + CSS + '</style></head><body>'
            f'<header><h1>Factory board</h1><p>{_e(snap["generated"])} · {sources}</p></header>'
            + ''.join(parts) + '</body></html>')


CSS = '''
/* Control-room board: neutral graphite ramp, one accent, 4px grid, weights 400 and 500. Signature: a status dot per seat. */
:root{--bg:#f3f4f5;--surface:#fff;--raised:#f7f8f9;--ink:#1c1f22;--ink2:#5b6168;--ink3:#7d848b;--line:#e1e4e6;
--accent:#1f6f8b;--ok:#2f7d57;--warn:#946200;--bad:#a23d33;
--mono:ui-monospace,SFMono-Regular,Menlo,monospace;--sans:system-ui,-apple-system,"Segoe UI",sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0f1113;--surface:#171a1d;--raised:#1d2125;--ink:#e7e9eb;
--ink2:#a3a9af;--ink3:#7d848b;--line:#272c31;--accent:#6cb6d1;--ok:#6fbf94;--warn:#d9ab57;--bad:#e5897f}}
*{box-sizing:border-box}
body{margin:0;padding:32px max(24px,env(safe-area-inset-left));background:var(--bg);color:var(--ink);font:400 14px/20px var(--sans);
display:grid;gap:24px;max-width:1440px;margin-inline:auto}
header h1{margin:0;font-size:20px;line-height:28px;font-weight:500}
header p{margin:4px 0 0;color:var(--ink3);font:400 12px/16px var(--mono)}
h2{margin:0 0 12px;font-size:14px;line-height:20px;font-weight:500}
h3{margin:0 0 8px;font-size:13px;line-height:20px;font-weight:500}
.cnt{color:var(--ink3);font:400 12px var(--mono);margin-left:4px}
p{margin:4px 0}.note{color:var(--ink2);font-size:12px;line-height:16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:16px 20px;display:grid;gap:4px}
.kpi .l{color:var(--ink2);font-size:12px;line-height:16px}
.kpi .v{font-size:28px;line-height:32px;font-weight:500;font-variant-numeric:tabular-nums}
.kpi .v.attn{color:var(--bad)}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:20px 24px}
.warn-panel{border-color:var(--bad)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:720px}
th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:middle}
tbody tr:last-child td{border-bottom:0}
th{font:400 12px/16px var(--sans);color:var(--ink3);padding-top:4px}
td b{font-weight:500;white-space:nowrap}
td.m,td .mono{font:400 12px/16px var(--mono);color:var(--ink2)}
.n{text-align:right;font-variant-numeric:tabular-nums}
.pill{display:inline-block;padding:0 8px;border-radius:6px;font:400 12px/20px var(--mono);color:var(--ink2);background:var(--raised)}
.ok{color:var(--ok)}.info{color:var(--accent)}.warn{color:var(--warn)}.bad{color:var(--bad)}.mute{color:var(--ink3)}
.st{display:inline-flex;align-items:center;gap:8px;font:400 12px/20px var(--mono)}
.st:before{content:"";width:8px;height:8px;border-radius:50%;background:var(--ink3);flex:none}
.st.ok:before{background:var(--ok)}.st.info:before{background:var(--accent)}.st.warn:before{background:var(--warn)}
.st.bad:before{background:var(--bad)}.st.mute:before{background:var(--ink3);opacity:.5}
.stage{display:inline-block;padding:0 8px;border-radius:6px;font:400 12px/20px var(--mono);background:var(--raised);color:var(--ink2)}
.stage.ok{color:var(--ok)}.stage.info{color:var(--accent)}.stage.bad{color:var(--bad)}
.member{display:inline-flex;align-items:center;gap:8px;margin:0 24px 0 0;font-size:12px;line-height:20px;color:var(--ink2)}
.epic{padding:12px 0;border-bottom:1px solid var(--line)}.epic:last-child{border-bottom:0}.et{font-size:13px;line-height:20px}
.et b{font:400 12px var(--mono);color:var(--ink3);margin-right:8px}.em{color:var(--ink3);font:400 12px/16px var(--mono)}
.bar{height:4px;background:var(--line);border-radius:2px;margin:8px 0;overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
.col{background:var(--raised);border-radius:8px;padding:12px;display:grid;gap:8px;align-content:start}
.card{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:8px 12px;display:flex;gap:8px;font-size:13px;line-height:20px}
.card b{font:400 12px var(--mono);color:var(--ink3);margin-right:4px}
.pr{flex:none;width:4px;border-radius:2px;background:var(--line)}.pr.critical{background:var(--bad)}
.pr.high{background:var(--warn)}.pr.normal{background:var(--ink3);opacity:.4}
@media (max-width:640px){body{padding:16px max(16px,env(safe-area-inset-left));gap:16px}.panel{padding:16px}.kpi .v{font-size:24px}}
'''


def _run(command, timeout=30, env=None):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:200] or f'exit {result.returncode}')
    return result.stdout


def worktree_parent(repo, environ, home):
    """Where rex-fleet keeps seat worktrees: REX_FLEET_WT, else ~/.rex-fleet/worktrees/<checkout name>."""
    if environ.get('REX_FLEET_WT'):
        return Path(environ['REX_FLEET_WT'])
    return Path(home) / '.rex-fleet/worktrees' / Path(repo).resolve().name


def collect(repo, cap=12, cost_path=None, now=None):
    here = Path(__file__).resolve().parent
    sources, snap = [], {'cap': cap, 'beans': None, 'seats': None, 'cost': None}
    try:
        snap['beans'] = json.loads(_run(['beans', 'list', '--json'], timeout=60))
        sources.append({'name': 'beans', 'ok': True, 'error': ''})
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sources.append({'name': 'beans', 'ok': False, 'error': str(error)})
    try:
        state_dir = Path(os.environ.get('REX_FLEET_STATE') or Path.home() / '.local/state/rex-fleet')
        env = dict(os.environ)
        base = env.get('REX_FLEET_WATCH_BASE') or env.get('REX_FLEET') or host_setting('FLEET_ROSTER')
        if base:
            env['REX_FLEET'] = union_roster(base, state_dir)
        seats = parse_status(_run([str(here.parent / 'bin/rex-fleet'), 'status'], timeout=60, env=env))
        records = read_team_records(state_dir)
        for session, roster in sessions_to_poll(records):
            try:
                team_env = dict(env, REX_FLEET=roster, REX_FLEET_SESSION=session)
                for seat in parse_status(_run([str(here.parent / 'bin/rex-fleet'), 'status'], timeout=60, env=team_env)):
                    seat['session'] = session
                    seats.append(seat)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass  # that team's seats show as missing in its row; the rest of the board still renders
        worktrees = worktree_parent(repo, os.environ, Path.home())
        for seat in seats:
            model = state_dir / f'rex-{seat["name"]}.model'
            seat['model'] = model.read_text().strip() if model.is_file() else ''
            wt = worktrees / seat['name']
            seat['bean'], seat['unlanded'] = '', None
            if wt.is_dir():
                try:
                    branch = _run(['git', '-C', str(wt), 'branch', '--show-current'], timeout=10).strip()
                    found = BEAN.search(branch)
                    seat['bean'] = found.group(0) if found else ''
                    seat['unlanded'] = int(_run(['git', '-C', str(wt), 'rev-list', '--count', 'origin/main..HEAD'], timeout=10))
                except (RuntimeError, ValueError, subprocess.SubprocessError):
                    pass
        snap['seats'] = seats
        try:
            snap['teams'] = read_team_records(state_dir)
            team_home = Path(os.environ.get('REX_TEAM_HOME') or Path.home() / '.rex-fleet/teams')
            try:
                conductor = json.loads((team_home.parent / 'conductor-state.json').read_text())
            except (OSError, ValueError):
                conductor = {}
            for bean_id, record in snap['teams'].items():
                record['stage'] = refine_stage(team_stage(team_home / bean_id), bean_id, record['members'], seats)
                if record['stage'] == 'ready':
                    coder = next((member for member in record['members'] if '-coder-' in member), None)
                    if coder:
                        try:
                            tip = _run(['git', '-C', str(worktrees / coder), 'rev-parse', 'HEAD'], timeout=3).strip()
                        except (OSError, RuntimeError, subprocess.SubprocessError):
                            continue
                        record['tip'] = tip
                        record['registering'] = conductor.get('registering', {}).get(bean_id, {}).get('tip') == tip
                        record['admission_seen'] = conductor.get('ready_logged', {}).get(bean_id) == tip
            for bean_id, legacy in read_teams(state_dir).items():
                snap['teams'].setdefault(bean_id, {'session': None, 'parked': False, 'members': legacy})
        except OSError:
            snap['teams'] = None
        sources.append({'name': 'seats', 'ok': True, 'error': ''})
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sources.append({'name': 'seats', 'ok': False, 'error': str(error)})
    if cost_path and Path(cost_path).is_file():
        try:
            snap['cost'] = {k: float(v) for k, v in json.loads(Path(cost_path).read_text()).items()}
            sources.append({'name': 'cost', 'ok': True, 'error': ''})
        except (OSError, ValueError, TypeError) as error:
            sources.append({'name': 'cost', 'ok': False, 'error': str(error)})
    snap['sources'] = sources
    snap['generated'] = (now or datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M UTC')
    return snap


def landed_on_main(repo):
    """Beans whose commits reached origin/main in the last 48 h: {bean: {sha, at}}, newest commit wins."""
    found = {}
    log = _run(['git', '-C', str(repo), 'log', 'origin/main', '--since=48.hours.ago', '--format=%H\t%ct\t%s'], timeout=20)
    for line in log.splitlines():
        sha, _, rest = line.partition('\t')
        at, _, subject = rest.partition('\t')
        if subject.startswith('chore(batch)'):
            continue
        for bean in set(re.findall(r'app4-[a-z0-9]{4}', subject)):
            if bean not in found and at.isdigit():
                found[bean] = {'sha': sha[:10], 'full': sha, 'at': int(at)}
    return found


def production_sha():
    """The sha production runs, read from the lander's newest release status. Empty when it cannot be read."""
    import factory_conductor  # lazy, like factory_board_data below: one shared command for the conductor and the board
    key = os.environ.get('FLEET_BOX_KEY') or str(Path.home() / '.ssh/factory_lander_ed25519')
    box = os.environ.get('FLEET_BOX', 'lander@91.99.42.179')
    out = _run(['ssh', '-i', key, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', box,
                factory_conductor.PROD_SHA_REMOTE], timeout=20)
    found = re.search(r'DEPLOYED_SHA=([0-9a-f]{40})', out or '')
    return found.group(1) if found else ''


def mark_deployed(repo, landed, prod):
    """Flag each landing already contained in the production sha; leave all undeployed when prod is unknown."""
    if not prod:
        return landed
    behind = set(_run(['git', '-C', str(repo), 'rev-list', f'{prod}..origin/main'], timeout=20).split())
    for info in landed.values():
        info['deployed'] = bool(info.get('full')) and info['full'] not in behind
    return landed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--repo', default='.')
    parser.add_argument('--output', default=str(Path.home() / '.local/share/fleet-reports/factory-board.html'))
    parser.add_argument('--cap', type=int, default=12)
    parser.add_argument('--cost', default=str(Path.home() / '.local/share/fleet-reports/factory-cost.json'))
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--site', help='write the Landing Board page and its JSON files into this directory instead of the single-file board')
    args = parser.parse_args(argv)
    snap = collect(args.repo, args.cap, args.cost)
    if args.site:
        import factory_board_data
        team_home = Path(os.environ.get('REX_TEAM_HOME') or Path.home() / '.rex-fleet/teams')
        _run(['git', '-C', args.repo, 'fetch', '-q', 'origin', 'main'], timeout=40)
        main = _run(['git', '-C', args.repo, 'rev-parse', '--short', 'origin/main'], timeout=10).strip()
        prod = production_sha()
        try:
            box = factory_board_data.box_state(queue_only=True)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            box = {'ok': False, 'error': str(error)}
        factory_board_data.write_site(snap, args.site, team_home, main=main, landed=mark_deployed(args.repo, landed_on_main(args.repo), prod), prod=prod[:10], box=box)
        print(args.site)
        return 0
    if args.json:
        print(json.dumps({k: v for k, v in snap.items() if k != 'beans'}, indent=1))
        return 0
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix('.tmp')
    temporary.write_text(render(snap))
    temporary.replace(out)
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
