"""app4-eepa: the factory's board.json, in the shape the App4 Landing Board page reads.

The page (web/landing-board.html) is the founder's own board design. It reads one JSON document; this module builds that
document from beans, team records and the files each team leaves in its directory, so the factory shows up on the same page.
"""
import json
import re
import sys
import time
from pathlib import Path

from factory_board import team_stage

# Both boards use the same live lander collector and status parser.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'board'))
from collect import box_state, status_section

PRIORITY_RANK = {'critical': 0, 'high': 1, 'normal': 2, 'medium': 2, 'low': 3, 'deferred': 4}
LIMITS = {'building': 19, 'review': 9, 'ready': 8, 'held': 2, 'landed': 8}
VERDICT = re.compile(r'^\s*VERDICT:\s*(APPROVE|CHANGES|BLOCK)', re.M | re.I)
STRONG = ('opus', 'sol')
REVIEW_FILE = re.compile(r'^review-code-(?P<who>[a-z]+)(?:-r(?P<round>\d+))?\.md$')


def stage_of(directory):
    return team_stage(directory)


def _card(bean, record, extra=None):
    members = record.get('members') or []
    coder = next((m for m in members if '-coder-' in m), members[0] if members else '')
    card = {'id': bean['id'] if bean else record['bean'], 'title': (bean or {}).get('title', ''),
            'priority': (bean or {}).get('priority') or 'normal', 'fleet': 'rex', 'seat': coder,
            'created_at': (bean or {}).get('created_at', '')}
    card.update(extra or {})
    return card


def reviews(directory):
    """The newest verdict of each reviewer in a team directory, plus when the newest file was written."""
    latest, newest = {}, 0
    for path in Path(directory).glob('review-code-*.md'):
        found = REVIEW_FILE.match(path.name)
        if not found:
            continue
        match = VERDICT.search(path.read_text(errors='replace'))
        if not match:
            continue
        rank = int(found.group('round') or 1)
        who = found.group('who')
        if who not in latest or rank >= latest[who][0]:
            latest[who] = (rank, match.group(1).upper())
        newest = max(newest, int(path.stat().st_mtime))
    return {who: verdict for who, (_, verdict) in latest.items()}, newest


def verdict_of(by_reviewer):
    """Two strong approvals approve; any strong CHANGES or BLOCK sends it back; Carbon alone never approves."""
    strong = [by_reviewer[w] for w in STRONG if w in by_reviewer]
    if any(v in ('CHANGES', 'BLOCK') for v in strong):
        return 'CHANGES'
    if len(strong) == len(STRONG) and all(v == 'APPROVE' for v in strong):
        return 'APPROVE'
    return ''


def _source(status, now, error=None, limit=60):
    return {'status': status, 'sampled_at': now, 'age_seconds': 0.0, 'duration_seconds': 0.0, 'limit_seconds': limit,
            'error': error}


def _reason(directory, filename='needs-you.md'):
    path = Path(directory) / filename
    try:
        for line in path.read_text(errors='replace').splitlines():
            if line.strip():
                return line.lstrip('# ').strip()
    except OSError:
        pass
    return 'needs you'


def _local_ready_reason(directory, record):
    tip = record.get('tip')
    if record.get('registering'):
        return 'Native registration running at current tip'
    if record.get('admission_seen'):
        return 'Conductor previously identified current tip; registration pending'
    if tip:
        try:
            marker = (directory / 'ready.md').read_text(errors='replace')
        except OSError:
            return 'Local READY marker could not be read'
        if not any(tip.startswith(sha) for sha in re.findall(r'\b[0-9a-f]{7,40}\b', marker)):
            return 'Current tip differs from READY marker; verify exact-tip review'
    return 'Local READY marker; lander admission unconfirmed'


def build_board(beans, records, dirs, stages, seats, main, now=None, prod='', took=0.0, landed=None, box=None):
    now = time.time() if now is None else now
    teams = set(records)
    landed = landed or {}  # every bean whose commit reached main in the window, whichever fleet landed it
    board = {'backlog': [], 'draft': [], 'building': [], 'review': [], 'ready': [], 'held': [], 'landed': [],
             'local_ready': [], 'local_waiting': []}
    by_id = {b['id']: b for b in (beans or [])}
    box = box or {}
    box_ok = bool(box.get('ok'))
    gating = {record_id.split('--', 1)[0] for record_id in status_section(box.get('status', []), 'GATING')} if box_ok else set()
    registered = set()
    for record_id, row in (box.get('ready', {}) if box_ok else {}).items():
        bean_id = row.get('bean') or record_id.split('--', 1)[0]
        tip = row.get('tip', '')
        registered.add(bean_id)
        item = _card(by_id.get(bean_id), records.get(bean_id, {'bean': bean_id}), {
            'fleet': row.get('fleet') or 'herdr', 'seat': row.get('agent', ''), 'branch_name': row.get('branch', ''),
            'tip': tip[:9], 'gating': bean_id in gating,
            'priority_mark': bool(tip and tip in (row.get('priority_tip'), row.get('baseline_fix_tip')))})
        if tip and row.get('held_tip') == tip:
            board['held'].append(dict(item, why=row.get('held_reason') or 'Held by lander'))
        else:
            board['ready'].append(item)
    board['ready'].sort(key=lambda row: (not row['gating'], not row['priority_mark'], PRIORITY_RANK.get(row['priority'], 2)))
    for bean_id, record in sorted(records.items()):
        bean = by_id.get(bean_id)
        stage = stages.get(bean_id, 'starting')
        if bean_id in registered or bean_id in landed:
            continue  # Remote queue and main receipts take precedence over local markers.
        directory = Path(dirs[bean_id])
        founder_hold = next(iter(sorted(directory.glob('FOUNDER-PENDING*.md'))), None)
        if founder_hold:
            board['local_waiting'].append(_card(bean, record, {'why': _reason(directory, founder_hold.name)}))
        elif record.get('parked') and (directory / 'rework-needed.md').exists():
            board['local_waiting'].append(_card(bean, record, {'why': _reason(directory, 'rework-needed.md')}))
        elif stage == 'needs you' or (record.get('parked') and stage != 'ready' and (directory / 'needs-you.md').exists()):
            board['local_waiting'].append(_card(bean, record, {'why': _reason(directory)}))
        elif stage in ('starting', 'spec', 'coding'):
            board['building'].append(_card(bean, record))
        elif stage == 'review':
            by_reviewer, at = reviews(dirs[bean_id])
            board['review'].append(_card(bean, record, {
                'reviewer': ', '.join(sorted(by_reviewer)) or 'opus, sol', 'verdict': verdict_of(by_reviewer),
                'at': at or int(now), 'state': 'current', 'tip': '', 'reviewed': '', 'check_age_seconds': 0.0}))
        elif stage == 'ready':
            board['local_ready'].append(_card(bean, record, {'why': _local_ready_reason(directory, record),
                                                             'tip': record.get('tip', '')[:9]}))
    for bean_id, info in sorted(landed.items(), key=lambda kv: -(kv[1].get('at') or 0)):
        bean = by_id.get(bean_id)
        board['landed'].append(_card(bean, records.get(bean_id) or {'bean': bean_id},
                                     {'sha': info.get('sha', ''), 'at': info.get('at') or int(now), 'deployed': bool(info.get('deployed')),
                                      'release': False}))
    open_beans = [b for b in (beans or []) if b['id'] not in teams and b.get('type') != 'epic']
    key = lambda b: (PRIORITY_RANK.get(b.get('priority') or 'normal', 2), b.get('created_at') or '')  # noqa: E731
    for bean in sorted(open_beans, key=key):
        target = 'backlog' if bean.get('status') == 'todo' else 'draft' if bean.get('status') == 'draft' else None
        if target:
            board[target].append({'id': bean['id'], 'title': bean.get('title', ''), 'priority': bean.get('priority') or 'normal',
                                  'fleet': 'rex', 'created_at': bean.get('created_at', '')})
    board['seats'] = [{'name': s['name'], 'harness': s.get('kind', ''), 'status': s.get('state', ''),
                       'bean': s.get('bean', ''), 'branch': ''} for s in (seats or [])]
    sources = {'beans': _source('fresh' if beans is not None else 'unavailable', now,
                                None if beans is not None else 'beans did not answer'),
               'seats': _source('fresh' if seats is not None else 'unavailable', now,
                                None if seats is not None else 'seats did not answer'),
               'lander': _source('fresh' if box_ok else 'unavailable', now,
                                 None if box_ok else box.get('error') or 'lander did not answer')}
    stale = any(s['status'] != 'fresh' for s in sources.values())
    board.update({'generated': now, 'box_ok': box_ok, 'main': main, 'prod': prod, 'prev_prod': '', 'main_ahead': 0,
                  'lander': {'state': box.get('svc') or 'unavailable', 'run': box.get('run', ''), 'run_beans': sorted(gating)},
                  'counts': {'landed_log': 0, 'diag_log': 0}, 'limits': dict(LIMITS), 'sources': sources, 'took': took,
                  'error': None, 'age_seconds': 0.0, 'stale': stale, 'live': not stale, 'collecting': False,
                  'attempt_started_at': now, 'attempt_finished_at': now, 'refresh_interval_seconds': 60})
    return board


PAGE = Path(__file__).resolve().parent.parent / 'web' / 'landing-board.html'


def write_site(snap, site, team_home, main='', now=None, landed=None, prod='', box=None):
    """Write index.html plus board.json, usage.json and asks.json: everything the page fetches, as static files."""
    now = time.time() if now is None else now
    records = {bean_id: dict(record, bean=bean_id) for bean_id, record in (snap.get('teams') or {}).items()}
    stages = {bean_id: record.get('stage') or 'starting' for bean_id, record in records.items()}
    dirs = {bean_id: Path(team_home) / bean_id for bean_id in records}
    board = build_board(snap.get('beans'), records, dirs, stages, snap.get('seats'), main, now=now, prod=prod, landed=landed, box=box)
    usage = {'generated': now, 'window_days': 7, 'tasks': [], 'codex_limit': None, 'load': {}, 'limits': [], 'titles': {},
             'error': None, 'titles_sampled_at': now, 'age_seconds': 0.0, 'stale': False, 'live': True}
    asks = {'updated': time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(now)), 'asks': [], 'needsFounder': [], 'order': []}
    site = Path(site)
    site.mkdir(parents=True, exist_ok=True)
    for name, text in (('index.html', PAGE.read_text()), ('board.json', json.dumps(board)),
                       ('usage.json', json.dumps(usage)), ('asks.json', json.dumps(asks))):
        temporary = site / (name + '.tmp')
        temporary.write_text(text)
        temporary.replace(site / name)
    return board
