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

import fleet_review_risk as frr  # same lib directory; the lander's own path rules, never copied

MAX_TEAMS = 7
DEFAULT_CODER = 'coder-oc-qwen'   # founder 2026-12-21: local model for coder; 2026-12-22 founder: Qwen pairs with opencode, Inkling with pi (coder-kilo-free, the free router, is out of quota; coder-kilo-paid costs money)
RELEASE_WAIT_SECONDS = 5 * 60   # founder 2026-12-21: the lead no longer mails stop/hold/wait per release, so a long wait is dead time
RELEASE_MIN_GAP_SECONDS = 1 * 3600   # founder 2026-12-21: release within about an hour of a landing batch (was 2 h)
PLAN_STALE_SECONDS = 6 * 3600
BEAN_RE = re.compile(r'app4-[a-z0-9]{4}')
STOP_RE = re.compile(r'\b(stop|hold|wait|do not release|don\'t release|not now)\b', re.I)
TOPIC_WORDS = ('warehouse', 'bigquery', 'native', 'copilot', 'ads warehouse', 'reports')
SKIP_TAGS = ('founder', 'awaiting-founder', 'not-for-seats')
# The newest status file (by its timestamped name) that HOLDS a deployed sha. A window over the newest N files breaks as soon
# as preflight runs write more than N sha-less files after the last deployment (2026-12-16: conductor raised, board said 85 not live).
PROD_SHA_REMOTE = 'f=$(grep -l DEPLOYED_SHA= ~/release/box-release-*.status 2>/dev/null | sort | tail -1); [ -z "$f" ] || grep -h DEPLOYED_SHA= "$f" | tail -1; true'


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


def has_open_blocker(bean, done, landed):
    """True when the bean is blocked: a 'Status: BLOCKED by <ids>' line in its text (the old convention) OR any id in its real
    `blocked_by` field that is neither completed nor landed. 2026-12-22: the conductor read only the text, so x2p3, 4k52 and mpqd
    (blocked in the field or in other words) were started again and again by the refill."""
    found = re.search(r'Status: BLOCKED by ([^\n]*)', bean.get('body') or '')
    ids = list(BEAN_RE.findall(found.group(1))) if found else []
    ids += [i for i in (bean.get('blockedByIds') or bean.get('blocked_by') or []) if isinstance(i, str)]   # `beans query` names the direct field blockedByIds
    return any(i not in done and i not in landed for i in ids)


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


# --- criticality and admission (app4-qpbi) ----------------------------------------------------------------------

PUBLISH_RECEIPT_RE = re.compile(r'^backend/src/.*(publish|receipt)', re.I)
CONTRACT_RE = re.compile(r'^contracts/')
REVIEWERS = ('opus', 'sol', 'carbon', 'light')


def critical_reasons(paths, title, tags):
    """Sorted reasons the bean is critical; [] means simple. paths=None means the diff could not be read (critical)."""
    reasons = set()
    if paths is None:
        reasons.add('unreadable_diff')
    else:
        reasons.update(frr.classify(paths))
        for path in paths:
            if frr.NON_CODE.search(path):
                continue
            if PUBLISH_RECEIPT_RE.search(path):
                reasons.add('publish_receipt')
            if CONTRACT_RE.search(path):
                reasons.add('cross_service_contract')
    if '[critical]' in (title or '').lower() or any(str(t).lower() == 'critical' for t in (tags or [])):
        reasons.add('title_tag')
    return sorted(reasons)


def admission(receipts, tip, critical, carbon_rostered):
    """(needed, copy) for one decision shared by the conductor and factory-land.

    receipts: {reviewer: receipt text or None} for opus, sol, carbon, light. needed: the approvers that satisfy the rule,
    [] when it is not satisfied. copy: every reviewer with an APPROVE at tip, without 'light' when the bean is critical.
    critical() and carbon_rostered() are callables, each called at most once and only when the answer depends on it.

    The rule (main's lander gate is a fact: Sol shares the author's harness and never counts alone; agy is not strong):
      any CHANGES at the tip refuses; critical bean = Opus AND (Sol or Carbon); simple bean = Opus, or the light seat,
      or Carbon when the lander's roster lists it. Sol alone never counts.
    """
    verdicts = {who: receipt_verdict(receipts.get(who) or '', tip) for who in REVIEWERS}
    if 'CHANGES' in verdicts.values():
        return [], []
    approvers = [who for who in REVIEWERS if verdicts[who] == 'APPROVE']
    memo = {}

    def is_critical():
        if 'critical' not in memo:
            memo['critical'] = bool(critical())
        return memo['critical']

    opus, sol, carbon, light = (who in approvers for who in REVIEWERS)
    needed = []
    if opus and (sol or carbon):
        needed = ['opus'] + [who for who in ('sol', 'carbon') if who in approvers]   # enough for either kind of bean
    elif opus:
        needed = [] if is_critical() else ['opus']
    elif light:
        needed = [] if is_critical() else ['light']
    elif carbon:
        needed = ['carbon'] if (not is_critical() and carbon_rostered()) else []
    if not needed:
        return [], []
    copy = [who for who in approvers if who != 'light' or not is_critical()]
    return needed, copy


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


def land_action(bean, tip, receipts, needed, on_main, registered, lander_busy, spent=()):
    """'dissolve' once on main; 'register' when ready and idle; otherwise None.

    A tip the lander already dropped or refused (spent) is never registered again; only a new tip is."""
    if on_main:
        return 'dissolve'
    if registered or lander_busy or tip in spent:
        return None
    return 'register' if ready_to_land(receipts, tip, needed) else None


def registration_load_ok(load1, cpus):
    """True when the host can give the pre-push gate a verdict. The gate refuses 'OVERLOAD, not a test failure' above load1 == cpu count
    and the attempt costs 10-15 minutes (62 of 65 registration starts failed on 2026-12-22, most at load 44-61 on 18 cpus), so a
    registration is not started above that line. Returns (ok, why)."""
    if cpus and load1 > cpus:
        return False, f'host load {load1:.1f} is above {cpus} cpus: the pre-push gate would refuse an overloaded run'
    return True, ''


# --- detached registrations, one at a time, in receipt order (app4-6ybm) ---------------------------------------------

LAUNCH_TIMEOUT_SECONDS = 660    # the LOCAL launcher (ssh, git push, remote start): the old blocking run() bound of 600 s plus margin.
                                # bin/factory-land's `timeout 3200` bounds the remote fleet-land.sh only; lander_busy covers that.
RETRY_BACKOFF_SECONDS = 600     # a bean whose launch failed transiently goes behind the other ready beans for this long


def order_registrations(candidates, now=0):
    """The ready beans in the order they are tried. Each candidate is {'bean', 'tip', 'ready_at'} (epoch seconds of the
    newest receipt that counts), optionally 'retry_at'. Beans in a retry backoff come after every other bean; then the
    oldest receipt first, ties by bean id. A bean that is not ready is never a candidate, so it cannot hold up the rest."""
    # then the bean whose last failure is OLDEST (retry_at is that failure's backoff end; never failed = 0), so one bean that keeps
    # failing (p5kr, 2026-12-22: every attempt for 3 h) cannot take every turn once its short backoff has expired
    return sorted(candidates, key=lambda c: (c.get('retry_at', 0) > now, c.get('retry_at', 0), c['ready_at'], c['bean']))


def pick_registration(candidates, now=0):
    """(bean, tip) of the first candidate in order, or None."""
    ordered = order_registrations(candidates, now)
    return (ordered[0]['bean'], ordered[0]['tip']) if ordered else None


def reap_decision(entry, now, rc_text, alive):
    """What a state['registering'] entry means this tick: ('exit', code) | ('transient', why) | ('overdue', why) | ('wait', None).

    rc_text is the content of the entry's exit file or None when it does not exist (the file is published atomically, so
    present means complete). A live launcher past LAUNCH_TIMEOUT_SECONDS is 'overdue': the caller alerts and keeps waiting; this
    tooling never kills a launcher (founder decision, option B), so the entry stays and nothing starts beside it."""
    if rc_text is not None:
        found = re.fullmatch(r'\s*(\d{1,3})\s*', rc_text)
        return ('exit', int(found.group(1))) if found else ('transient', 'the launcher left an unreadable exit file')
    if not alive:
        return ('transient', 'the launcher died without an exit file')
    if now - entry['at'] > LAUNCH_TIMEOUT_SECONDS:
        return ('overdue', f'the launcher ran longer than {LAUNCH_TIMEOUT_SECONDS} s')
    return ('wait', None)


# --- registration state, keyed by (bean, tip) ---------------------------------------------------------------------

REGISTRATION_STALL_SECONDS = 15 * 60
REFUSAL_EXIT_CODES = (10, 11, 12, 13, 14, 15, 16)
_REFUSAL_MARKERS = ('REFUSED READY', 'READY refused', '[pre-push] push refused', 'returned non-zero exit status')
ALERT_REPEAT_THRESHOLD = 10
_FAILURE_PRUNE_SECONDS = 7 * 86400
_SECTIONS = ('READY:', 'STACKING:', 'GATING:', 'DROPPED:', 'LANDED:', 'LANDED SLICES:')


def normalize_registered(raw):
    """{bean: {'tip': str|None, 'at': int}}; the old {bean: int} shape loads with a None tip."""
    out = {}
    for bean, value in (raw or {}).items():
        if isinstance(value, dict):
            out[bean] = {'tip': value.get('tip'), 'at': int(value.get('at') or 0)}
        else:
            out[bean] = {'tip': None, 'at': int(value or 0)}
    return out


def is_refusal_exit(code):
    """factory-land exit codes 10-16 are deterministic content refusals (they spend the tip); everything else is transient."""
    return code in REFUSAL_EXIT_CODES


def apply_outcome(state, bean, tip, outcome):
    """Apply a registration_outcome to the state: a clear unregisters the bean and spends its tip (never a None tip)."""
    if outcome[0] != 'clear':
        return
    state.setdefault('registered', {}).pop(bean, None)
    spent = state.setdefault('spent', {})
    if tip is not None:
        tips = spent.setdefault(bean, [])
        if tip not in tips:
            tips.append(tip)


def _sections(status_text):
    section = None
    for line in status_text.splitlines():
        if line.strip() in _SECTIONS and not line.startswith(' '):
            section = line.strip()
            continue
        yield section, line


def _tips_match(registered, printed):
    if not registered or len(printed) < 7 or len(registered) < 7:
        return False
    return registered.startswith(printed) or printed.startswith(registered)


def registration_verdict(log_tail, bean):
    """('refused', line) | ('ready', line) | ('pending', '') from a log tail.

    refused when a line contains any refusal marker or 'do not name <bean>'.
    ready only for a line matching \bREADY\b with no refusal text; else pending.
    """
    lines = [l.strip() for l in (log_tail or '').splitlines() if l.strip()]
    for line in lines:
        if any(m in line for m in _REFUSAL_MARKERS) or f'do not name {bean}' in line:
            return 'refused', line
    for line in lines:
        if re.search(r'\bREADY\b', line):
            return 'ready', line
    return 'pending', ''


def split_log(text):
    """(mtime|None, tail): parse the MTIME header that log_tail_command prints.

    No header (legacy tests, missing log) -> (None, text); mtime None counts as fresh.
    """
    lines = text.split('\n')
    if lines and lines[0].startswith('MTIME '):
        if not re.fullmatch(r'MTIME [0-9]+', lines[0].strip()):
            raise ValueError(f'malformed log header: {lines[0][:40]!r}')  # a present file with a bad header is an error, never "fresh"
        return int(lines[0].split()[1]), '\n'.join(lines[1:])
    return None, text


def log_is_fresh(mtime, registered_at, skew=120):
    """True when the log was written no earlier than skew seconds before the registration.

    mtime is None (no header / missing log) counts as fresh so legacy behaviour is unchanged.
    """
    if mtime is None:
        return True
    return mtime >= registered_at - skew


def clear_alert_kind(reason):
    """Alert kind for a cleared registration, from the outcome text registration_outcome selected."""
    return 'lander_dropped' if reason.startswith(('dropped by the lander:', 'stalled:')) else 'lander_refused'


def lander_tip_state(status_text, bean, tip):
    """'same' when a live section lists the bean at this tip, 'other' when it lists the bean at a different tip, else 'absent'.

    Registrations are keyed by (bean, tip): a live record for an older tip must never be adopted as the newer local tip."""
    seen = False
    for section, line in _sections(status_text):
        if section not in ('READY:', 'STACKING:', 'GATING:'):
            continue
        parts = line.split()
        if len(parts) < 2 or not parts[0].startswith(f'{bean}--'):
            continue
        seen = True
        # the tip field by section format: READY `<record> <branch>@<tip> [flags] bean=<id>`; STACKING/GATING `<record> <tip>`.
        # Sha-looking text in flags, hold reasons and dependencies is never the record's tip.
        field = parts[1].rsplit('@', 1)[1] if section == 'READY:' and '@' in parts[1] else (parts[1] if section != 'READY:' else '')
        if re.fullmatch(r'[0-9a-f]{7,40}', field) and _tips_match(tip, field):
            return 'same'
    return 'other' if seen else 'absent'


def log_tail_command(path):
    """Remote command: the tail of a registration log with an MTIME header.

    A MISSING log (not even a symlink there) is an empty read (exit 0).
    A present file whose stat or tail fails, or whose stat is not an integer, is an error (non-zero): the caller
    raises instead of reading a failed read as 'no READY line' (a stall) or as a fresh log.
    stat is portable: stat -c %Y (Linux) else stat -f %m (BSD/macOS); stat and tail run separately.
    """
    return (f'if [ -e {path} ] || [ -L {path} ]; then '
            f'm=$(stat -c %Y {path} 2>/dev/null || stat -f %m {path} 2>/dev/null) || exit 1; '
            f'case "$m" in ""|*[!0-9]*) exit 1;; esac; '
            f'body=$(tail -n 30 {path}) || exit 1; '
            f'echo "MTIME $m"; printf "%s\\n" "$body"; fi')


def registration_outcome(status_text, log_tail, bean, tip, age_seconds, process_alive, stall_seconds=REGISTRATION_STALL_SECONDS, log_fresh=True):
    """('keep', notice) or ('clear', reason) for one registered bean, from what the lander shows now.

    process_alive: True, False, or None (unknown: the ssh read failed). Rules in order, first match wins:
    (1) DROPPED for this exact tip; (2) a live section (READY/STACKING/GATING); (3) NEW: if log_fresh and the
    log verdict is refused -> clear; (4) age < 15 min keep; (5) process unknown keep; (6) stalled clear, else keep.
    When log_fresh is False the log tail is treated as empty everywhere (refusal and stall rule).
    """
    for section, line in _sections(status_text):
        if section == 'DROPPED:' and f'{bean}--' in line:
            found = re.search(r'@([0-9a-f]{7,40})', line)
            if found and _tips_match(tip, found.group(1)):
                return 'clear', f'dropped by the lander: {line.strip()}'
    if bean_in_flight(status_text, bean):
        for section, line in _sections(status_text):
            held = re.search(r'\[held:([^\]]*)\]', line)
            if section == 'READY:' and f'{bean}--' in line and held:
                return 'keep', f'held: {held.group(1)}'
        return 'keep', ''
    if log_fresh:
        verdict, line = registration_verdict(log_tail, bean)
        if verdict == 'refused':
            return 'clear', line
    if age_seconds < stall_seconds:
        return 'keep', ''
    if process_alive is None:
        return 'keep', ''
    lines = [l.strip() for l in (log_tail or '').splitlines() if l.strip()] if log_fresh else []  # a stale log is empty for the stall rule too
    if process_alive is False and not any(re.search(r'\bREADY\b', l) for l in lines):
        return 'clear', 'stalled: registration process ended with no READY or refusal'
    return 'keep', ''


# --- start gate: bean status on origin/main -------------------------------------------------------------------------

def bean_status_on_main(file_text):
    """The `status:` value in the front matter of a bean file, or None."""
    lines = file_text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    for line in lines[1:]:
        if line.strip() == '---':
            return None
        found = re.match(r'status:\s*(\S+)\s*$', line)
        if found:
            return found.group(1)
    return None


def startable(status, has_team):
    """A bean may start when it is todo, or in-progress with a team record."""
    return status == 'todo' or (status == 'in-progress' and bool(has_team))


def start_gate(main_status, local_status, has_team):
    """(start?, reason). origin/main's status is the truth; a bean absent from main falls back to a startable local status."""
    if main_status is not None:
        ok = startable(main_status, has_team)
        return ok, f'{main_status} on origin/main'
    ok = startable(local_status, has_team)
    return ok, f'absent on origin/main; local status {local_status}'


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
    if now - plan.get('notice_at', plan['at']) < RELEASE_WAIT_SECONDS:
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


# --- dissolve a landed team (app4-2gpr) ---------------------------------------------------------------------------

DISSOLVE_BACKOFF_SECONDS = 30 * 60
DISSOLVE_ALERT_FAILURES = 3
MAIN_PATCH_DAYS = 14


def parse_patch_ids(text):
    """{commit: patch-id} from `git patch-id --stable` output ('<patch-id> <commit>' per line)."""
    ids = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            ids[parts[1]] = parts[0]
    return ids


def landed_verdict(commits, branch_ids, main_ids):
    """'landed' when the branch has commits and every one has a patch-id that is on main; 'empty' when it has none above main;
    'unlanded' for anything else, including a commit that has no patch-id at all (an empty commit): fail closed."""
    if not commits:
        return 'empty'
    main = set(main_ids)
    for commit in commits:
        pid = branch_ids.get(commit)
        if pid is None or pid not in main:
            return 'unlanded'
    return 'landed'


def dissolve_backed_off(state, bean, now):
    return now < (state.get('dissolve_fail') or {}).get(bean, {}).get('until', 0)


def note_dissolve_failure(state, bean, now, line):
    """Back the bean off for 30 minutes; the third failure queues one alert (the outbox key is per bean, so later ones are no-ops)."""
    entry = state.setdefault('dissolve_fail', {}).setdefault(bean, {'count': 0})
    entry['count'] += 1
    entry['until'] = now + DISSOLVE_BACKOFF_SECONDS
    if entry['count'] >= DISSOLVE_ALERT_FAILURES:
        enqueue_alert(state, f'dissolve-landed:{bean}', bean, 'dissolve_failed', f'{line} (failed {entry["count"]} times)')
    return entry['count']


# --- repeat-failure alarm -----------------------------------------------------------------------------------------

def failure_key(step, bean, message):
    """f'{step}:{bean or "-}:{normalised}' where normalised lower-cases, strips ISO-8601 and HH:MM:SS timestamps,
    collapses hex runs of 7-40 chars (with at least one digit) to <sha>, digit runs of 3+ digits to <n>
    (2-digit exit codes stay), collapses whitespace, and cuts to 120 characters (cap on normalised only)."""
    msg = message.lower()
    msg = re.sub(r'\d{4}-\d{2}-\d{2}t\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:z|[+-]\d{2}:?\d{2})?', '', msg)
    msg = re.sub(r'\d{2}:\d{2}:\d{2}', '', msg)
    msg = re.sub(r'\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b', '<sha>', msg)
    msg = re.sub(r'\d{3,}', '<n>', msg)
    msg = re.sub(r'\s+', ' ', msg).strip()
    normalised = msg[:120]
    return f'{step}:{bean or "-"}:{normalised}'


def record_failure(failures, key, now):
    """Record a failure under key; return the threshold just crossed, or None.

    Entry {count, first, last, next_alert} with next_alert starting at 10; count += 1; when count >= next_alert
    return next_alert and set next_alert *= 2 (10, 20, 40, 80). Entries whose last is older than 7 days are pruned.
    """
    for k in list(failures.keys()):
        if now - failures[k].get('last', 0) >= _FAILURE_PRUNE_SECONDS:
            del failures[k]
    entry = failures.get(key)
    if entry is None:
        entry = {'count': 0, 'first': now, 'last': now, 'next_alert': ALERT_REPEAT_THRESHOLD}
        failures[key] = entry
    entry['count'] += 1
    entry['last'] = now
    if entry['count'] >= entry['next_alert']:
        threshold = entry['next_alert']
        entry['next_alert'] *= 2
        return threshold
    return None


def record_success(failures, step, bean):
    """Remove failure keys starting f'{step}:{bean or "-"}:` (a success resets that step/bean's count)."""
    prefix = f'{step}:{bean or "-"}:'
    for k in list(failures.keys()):
        if k.startswith(prefix):
            del failures[k]


def note_failure(state, step, bean, message):
    """Record a failure and queue a repeat alert when the threshold is crossed."""
    failures = state.setdefault('failures', {})
    key = failure_key(step, bean, message)
    threshold = record_failure(failures, key, now())
    if threshold is not None:
        entry = failures[key]
        alert_key = f'repeat:{key}:{entry["first"]}:{threshold}'
        enqueue_alert(state, alert_key, bean, 'repeat_failure', f'{key} x{threshold}')


def note_success(state, step, bean):
    """Reset the failure count for a step/bean."""
    failures = state.setdefault('failures', {})
    record_success(failures, step, bean)


def run_step(state, name, step):
    """Run one tick step; count successes and failures. Re-raises exceptions for the caller to log."""
    try:
        result = step()
    except Exception as err:
        note_failure(state, name, None, str(err))
        raise
    note_success(state, name, None)
    return result


def enqueue_alert(state, key, bean, kind, line):
    """Queue an alert entry; no-op if key is already in alert_sent or alert_outbox.

    alert_sent: list of strings, newest last, capped at 500. alert_outbox: list of {key, bean, kind, line}.
    """
    sent = state.setdefault('alert_sent', [])
    outbox = state.setdefault('alert_outbox', [])
    if key in sent:
        return
    for entry in outbox:
        if entry.get('key') == key:
            return
    outbox.append({'key': key, 'bean': bean, 'kind': kind, 'line': line})


def drain_outbox(state, write):
    """Drain the alert outbox: call write(entry) for each; on success move its key to alert_sent and remove it;
    on OSError leave it queued and continue. Returns the delivered entries."""
    delivered = []
    outbox = state.get('alert_outbox', [])
    sent = state.setdefault('alert_sent', [])
    remaining = []
    for entry in outbox:
        try:
            write(entry)
            delivered.append(entry)
            key = entry['key']
            if key not in sent:
                sent.append(key)
            if len(sent) > 500:
                sent = sent[-500:]
        except OSError:
            remaining.append(entry)
    state['alert_outbox'] = remaining
    state['alert_sent'] = sent
    return delivered


def idle_slot_minutes(log_text, day, tick_seconds=120):
    """Calculate idle slot minutes for a given UTC day from conductor log.

    For every log line dated `day` (UTC, YYYY-MM-DD) containing
    'keepfull: started nothing: team_ceiling' and 'working=N' with N<7,
    add (7-N) * tick_seconds / 60 minutes.

    Args:
        log_text: The full log text (one line per tick)
        day: UTC date string 'YYYY-MM-DD'
        tick_seconds: Tick interval in seconds (default 120 per D5)

    Returns:
        Total idle slot minutes as float.
    """
    import re
    total = 0.0
    # Match lines like: 2026-12-18T06:17:55Z keepfull: started nothing: team_ceiling working=5 non_parked=10 limit=10 ...
    pattern = re.compile(rf'^{re.escape(day)}T\d{{2}}:\d{{2}}:\d{{2}}Z keepfull: started nothing: team_ceiling .*?working=(\d+)')
    for line in log_text.splitlines():
        m = pattern.match(line)
        if m:
            working = int(m.group(1))
            if working < 7:
                total += (7 - working) * tick_seconds / 60.0
    return total


# --- state load/save ----------------------------------------------------------------------------------------------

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
