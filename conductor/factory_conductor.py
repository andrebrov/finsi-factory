#!/usr/bin/env python3
"""The factory conductor: three deterministic loops that used to depend on the foreman remembering them.

  keepfull  keep FLEET_MAX_TEAMS teams live: start the next queued bean when a slot is free
  land      register a bean READY when every reviewer receipt at its exact tip says APPROVE, dissolve it once it is on main
  release   plan, wait, then release main, with explicit hold conditions

The decisions are pure functions of plain values (tested in tests/test_factory_conductor.py). `tick` gathers the
values, calls them and performs the one action each returns. Founder decisions behind the rules: 2026-12-15
(keep the fleet engaged; keep landing and deploying; two review rounds; one finish round; free Kilo router).
"""
import json
import re
import time

MAX_TEAMS = 7
RELEASE_WAIT_SECONDS = 20 * 60
RELEASE_MIN_GAP_SECONDS = 2 * 3600
PLAN_STALE_SECONDS = 6 * 3600
BEAN_RE = re.compile(r'app4-[a-z0-9]{4}')
STOP_RE = re.compile(r'\b(stop|hold|wait|do not release|don\'t release|not now)\b', re.I)
TOPIC_WORDS = ('warehouse', 'bigquery', 'native', 'copilot', 'ads warehouse', 'reports')
SKIP_TAGS = ('founder', 'awaiting-founder', 'not-for-seats')


# --- keepfull ---------------------------------------------------------------------------------------------------

def live_team_count(records):
    """Teams whose seats run: every record except the parked ones (the same rule rex-team's cap uses)."""
    return sum(1 for r in records if not r.get('parked'))


def next_to_start(live, queue, has_team, max_teams=MAX_TEAMS):
    """The queued bean to start now, or None. Skips a queued bean that already has a team; never exceeds the cap."""
    if live >= max_teams:
        return None
    for bean in queue:
        if not has_team(bean):
            return bean
    return None


def refill_candidates(beans, taken, landed, blocked_by_open):
    """Unstarted BigQuery-related todo beans, high priority first, never a founder-owned or blocked one."""
    order = {'critical': 0, 'high': 1, 'normal': 2, 'low': 3}
    picked = []
    for b in beans:
        bean_id = b['id']
        title = (b.get('title') or '').lower()
        tags = [t.lower() for t in (b.get('tags') or [])]
        if bean_id in taken or bean_id in landed or blocked_by_open(b):
            continue
        if any(t in SKIP_TAGS for t in tags) or 'founder' in title:
            continue
        if not any(word in title for word in TOPIC_WORDS):
            continue
        picked.append(b)
    picked.sort(key=lambda b: (order.get(b.get('priority') or 'normal', 2), b['id']))
    return [b['id'] for b in picked]


# --- land -------------------------------------------------------------------------------------------------------

def receipt_verdict(text, tip):
    """'APPROVE' / 'CHANGES' when the receipt's last two lines name this exact tip, else None (stale or malformed)."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if len(lines) < 2:
        return None
    reviewed, verdict = lines[-2], lines[-1]
    if reviewed != f'REVIEWED: {tip}':
        return None
    found = re.fullmatch(r'VERDICT: (APPROVE|CHANGES)', verdict)
    return found.group(1) if found else None


def ready_to_land(receipts, tip, needed):
    """True when every needed reviewer has an APPROVE receipt at the exact tip and nobody has CHANGES there.

    receipts: {reviewer: receipt text or None}. needed: the reviewers whose approval the bean requires (opus and sol
    for a complex bean, opus alone for a simple one)."""
    verdicts = {who: receipt_verdict(text or '', tip) for who, text in receipts.items()}
    if any(v == 'CHANGES' for v in verdicts.values()):
        return False
    return bool(needed) and all(verdicts.get(who) == 'APPROVE' for who in needed)


def land_action(bean, tip, receipts, needed, on_main, registered, lander_busy):
    """'dissolve' once on main; 'register' when ready and idle; otherwise None."""
    if on_main:
        return 'dissolve'
    if registered or lander_busy:
        return None
    return 'register' if ready_to_land(receipts, tip, needed) else None


# --- release ----------------------------------------------------------------------------------------------------

def release_action(now, prod, main, undeployed, pending_migrations, state, stop_mails):
    """One of: 'idle', 'hold:<why>', 'plan', 'wait', 'release'.

    undeployed: non-batch commits between production and main. pending_migrations: migration numbers added since
    production that production has not applied. state: {'plan': {'sha', 'at'}, 'last_release_at'} from the last tick.
    stop_mails: texts of lead mails received after the plan mail."""
    if not undeployed or prod == main:
        return 'idle'
    if pending_migrations:
        return 'hold:migrations ' + ','.join(str(n) for n in sorted(pending_migrations))
    plan = state.get('plan') or {}
    if now - state.get('last_release_at', 0) < RELEASE_MIN_GAP_SECONDS and not plan:
        return 'idle'
    if not plan or now - plan.get('at', 0) > PLAN_STALE_SECONDS:
        return 'plan'
    if any(STOP_RE.search(text or '') for text in stop_mails):
        return 'hold:the lead asked to wait'
    if now - plan['at'] < RELEASE_WAIT_SECONDS:
        return 'wait'
    return 'release'


def release_progress(prod, releasing, now):
    """'confirmed' once production runs the released sha, 'failed' when an hour passes without it, else 'waiting'."""
    if prod == releasing['sha'] or prod.startswith(releasing['sha'][:10]) or releasing['sha'].startswith(prod[:10]):
        return 'confirmed'
    return 'failed' if now - releasing['at'] > 3600 else 'waiting'


def bean_in_flight(status_text, bean):
    """True when the lander's `fleet-batch-land status` lists the bean in a live section (READY, STACKING, GATING).

    A bean in DROPPED or a later section, or only in LANDED history, is not in flight and must be registered again."""
    live = []
    for line in status_text.splitlines():
        header = line.strip()
        if header in ('DROPPED:', 'LANDED:', 'HELD:', 'REFUSED:'):
            break
        live.append(line)
    return any(f'{bean}--' in line for line in live)


def load_state(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    tmp = f'{path}.tmp'
    with open(tmp, 'w') as handle:
        json.dump(state, handle, indent=1)
    import os
    os.replace(tmp, path)


def now():
    return int(time.time())
