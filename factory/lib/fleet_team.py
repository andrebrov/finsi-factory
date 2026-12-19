"""app4-eepa add-ephemeral-bean-teams: plan a bean's team, decide whether it may dissolve, prove nothing is left.

Pure decisions only; bin/rex-team runs them against rex-fleet and git. Python 3.9 compatible.
"""
import json
import re
import unicodedata
from pathlib import Path

import fleet_slots  # noqa: E402

BEAN_RE = re.compile(r'app4-[a-z0-9]{4}')
FREE_ROUTER_CODER = 'coder-kilo-free'
BUSY = {'working', 'blocked'}
class TeamError(RuntimeError):
    pass


def _tokens(env, key):
    raw = env.get(key, '').split()
    if not raw:
        raise TeamError(f'{key} is not declared in the host env file (~/.config/rex-fleet/env)')
    out = {}
    for token in raw:
        role, _, kind = token.partition(':')
        if not role or not kind:
            raise TeamError(f'{key}: bad token {token!r}; expected role:harness')
        out[role] = kind
    return out


def _models(env):
    out = {}
    for pair in env.get('FLEET_ROLE_MODELS', '').split():
        role, _, model = pair.partition('=')
        if role and model:
            out[role] = model
    return out


def plan_spawn(bean, coder, env, existing, taken=None, title=None, sessions=None, pi_counts=None):
    """Return {'bean', 'members', 'roster', 'pins'} or raise TeamError. Touches nothing."""
    if not BEAN_RE.fullmatch(bean or ''):
        raise TeamError(f'{bean!r} is not a bean id (app4-xxxx)')
    if bean in existing or bean in (taken or []):
        raise TeamError(f'{bean} already has a team; dissolve it first')
    cap = int(env.get('FLEET_MAX_TEAMS', '3') or 3)
    if len(existing) >= cap:
        raise TeamError(f'{len(existing)} teams are live, the FLEET_MAX_TEAMS cap; dissolve one first')
    roles = _tokens(env, 'FLEET_TEAM_ROLES')
    coders = _tokens(env, 'FLEET_TEAM_CODERS')
    coder = coder or 'coder-kilo-paid'
    if coder in ('pi', 'coder-pi'):
        coder = choose_pi(coders, pi_counts or {})
    # Founder 2026-12-15: the Kilo free-models router is the default coder model for every bean (learning from it is fine).
    # It runs the coder-kilo-free role; the earlier "never an app4 bean" refusal is retired.
    if coder not in coders:
        raise TeamError(f'unknown coder {coder!r}; choose one of {" ".join(sorted(coders))}')
    models = _models(env)
    members = [{'role': r, 'seat': f'{bean}-{r}', 'kind': k, 'model': models.get(r, '')}
               for r, k in list(roles.items()) + [(coder, coders[coder])]]
    plan = {
        'bean': bean,
        'members': members,
        'roster': ' '.join(f"{m['seat']}:{m['kind']}" for m in members),
        'pins': ' '.join(f"{m['seat']}={m['model']}" for m in members if m['model']),
    }
    if title is not None:
        plan['session'] = session_name(title, sessions or [])
    return plan


STOP_WORDS = frozenset('a an and are as at be by for from in into is it its must not of on or the to with without'.split())
SESSION_MAX = 40


def session_name(title, taken):
    """A plain-words Rex session name from a bean title: lowercase words joined by hyphens, at most 40 characters, with
    stop words and any bean id removed. A name already taken gets -2, -3 ... so it is never an opaque id."""
    ascii_title = unicodedata.normalize('NFKD', title or '').encode('ascii', 'ignore').decode().lower()
    ascii_title = re.sub(r'\bapp4-[a-z0-9]{4}\b', ' ', ascii_title)  # a bean id is not a readable name
    words = [w for w in re.findall(r'[a-z0-9]+', ascii_title) if w not in STOP_WORDS]
    name = ''
    for word in words:
        candidate = f'{name}-{word}' if name else word
        if len(candidate) > SESSION_MAX:
            break
        name = candidate
    name = name or 'team'
    if name not in taken:
        return name
    counter = 2
    while f'{name}-{counter}' in taken:
        counter += 1
    return f'{name}-{counter}'


PI_ROLES = ('coder-pi-qwen', 'coder-pi-inkling')


def choose_pi(coders, counts):
    """Half the pi seats run qwen and half run inkling: take whichever has fewer live seats (a tie goes to qwen)."""
    declared = [r for r in PI_ROLES if r in coders]
    if not declared:
        return 'coder-pi'  # no pi role declared: the caller's "unknown coder" refusal names it
    return min(declared, key=lambda role: (counts.get(role, 0), PI_ROLES.index(role)))


def pi_counts(state_dir):
    """Live pi coder seats per role, from the team records (a parked team has no running seat)."""
    counts = {}
    for bean in live_beans(state_dir):
        for member in read_record(state_dir, bean)['members']:
            if member['role'] in PI_ROLES:
                counts[member['role']] = counts.get(member['role'], 0) + 1
    return counts


def dissolve_blockers(status, abandon):
    """One line per reason a team may not dissolve. `status` rows: seat, dirty, ahead, state (None = could not measure)."""
    out = []
    for row in status:
        seat = row['seat']
        if row.get('state') in BUSY:
            out.append(f"{seat} is {row['state']}; let it finish or stop it first")
        if abandon:
            continue
        if row.get('dirty') is None or row.get('ahead') is None:
            out.append(f'{seat}: could not measure its worktree; refusing rather than guessing')
            continue
        if row['dirty']:
            out.append(f"{seat} has {row['dirty']} uncommitted file(s)")
        if row['ahead']:
            out.append(f"{seat} has {row['ahead']} commit(s) not on origin/main")
    return out


def split_reviewers(states):
    """(reviewers that may be cleared now, reviewers that are mid-task)."""
    busy = sorted(s for s, state in states.items() if state in BUSY)
    return [s for s in states if s not in busy], busy


def state_files(state_dir, seat):
    """Every file under the state dir that rex-fleet or its hooks keep for this seat. A fixed list missed the hook's
    `rex-<seat>.status` on the first real run, so this matches `<seat>.*` and `rex-<seat>.*`: the dot ends the seat's name,
    so a neighbour whose name merely starts the same way is never matched."""
    root = Path(state_dir)
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_file() and (p.name.startswith(f'{seat}.') or p.name.startswith(f'rex-{seat}.')))


def _names_bean(name, bean):
    """True for names built from this bean's members, not a longer id that starts the same way."""
    return re.search(rf'(?:^|[^a-z0-9]){re.escape(bean)}-(?:spec|coder)-', name) is not None


def leftovers(bean, state_dir, wt_root, worktrees):
    """Everything that still mentions the bean after a dissolve: state files, worktree directories, git worktrees."""
    found = []
    for root in (Path(state_dir), Path(wt_root)):
        if root.is_dir():
            found += [str(p) for p in sorted(root.iterdir()) if _names_bean(p.name, bean)]
    found += [w for w in worktrees if _names_bean(Path(w).name, bean)]
    return found


def _record_path(state_dir, bean):
    return Path(state_dir) / 'teams' / f'{bean}.json'


def write_record(state_dir, plan):
    path = _record_path(state_dir, plan['bean'])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + '\n')
    # The standing watch reads this each tick, so a live team shows up in it and a dissolved one drops out.
    # A parked team has no seats running, so the watch must not list them as missing.
    # A team with its own Rex session is watched there, so the standing watch must not list its seats either.
    if plan.get('parked') or plan.get('session'):
        path.with_suffix('.roster').unlink(missing_ok=True)
    else:
        path.with_suffix('.roster').write_text(plan['roster'] + '\n')


def read_record(state_dir, bean):
    path = _record_path(state_dir, bean)
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise TeamError(f'{bean} has no team record')
    except ValueError as err:
        raise TeamError(f'{path} is not valid JSON ({err}); fix or remove it by hand') from err


def remove_record(state_dir, bean):
    for path in (_record_path(state_dir, bean), _record_path(state_dir, bean).with_suffix('.roster')):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def team_beans(state_dir):
    folder = Path(state_dir) / 'teams'
    return sorted(p.stem for p in folder.glob('*.json')) if folder.is_dir() else []


PROMPTS = Path(__file__).resolve().parents[1] / 'prompts' / 'factory'


def render_prompt(name, **variables):
    """Fill a stage template from tools/herdr-fleet/prompts/factory. A placeholder with no value is an error, not a blank."""
    if not re.fullmatch(r'[0-9a-z-]+', name or ''):
        raise TeamError(f'bad prompt template name {name!r}')
    path = PROMPTS / f'{name}.md'
    try:
        text = path.read_text()
    except FileNotFoundError:
        raise TeamError(f'no prompt template {name!r} in {PROMPTS}')

    def fill(match):
        key = match.group(1)
        if key not in variables:
            raise TeamError(f'prompt {name!r} needs a value for {key}')
        return str(variables[key])

    return re.sub(r'\{([a-z_]+)\}', fill, text)


def settle_pi_trust(capture, send_keys, worktree, tries=15, sleep=None):
    """After a pi seat starts, answer its "Trust project folder?" for this worktree only, with the session-only option.

    Returns 'answered', 'not-asked' (it came up with a composer), or 'unrecognised' (a dialog we will not guess at)."""
    import time
    import fleet_delivery
    nap = sleep or time.sleep
    for attempt in range(tries):
        screen = capture()
        if 'Trust project folder?' in (screen or ''):
            keys = fleet_delivery.pi_trust_keys(screen, worktree)
            if keys is None:
                return 'unrecognised'
            send_keys(keys)
            return 'answered'
        if fleet_delivery.pi_box(fleet_delivery.composer_lines(screen or '')[0]) is not None:
            return 'not-asked'
        if attempt + 1 < tries:
            nap(2)
    return 'not-asked'


def live_beans(state_dir):
    """Beans whose team has seats running: every team except the parked ones. The cap counts only these."""
    return [bean for bean in team_beans(state_dir) if not read_record(state_dir, bean).get('parked')]


class FleetTeamFiles:
    """TeamFilesPort implementation for fleet_team using real team directories."""
    def __init__(self, teams_dir):
        self.teams_dir = Path(teams_dir)

    def for_bean(self, bean):
        return fleet_slots.BeanTeamFiles(self.teams_dir / bean)


def slot_beans(state_dir, registered, teams_dir):
    """Return beans that hold a slot (not parked, not registered, not waiting for foreman, not founder pending).

    Args:
        state_dir: Path to the state directory containing team records
        registered: Dict of registered beans from conductor-state.json (or {} if unavailable)
        teams_dir: Path to the teams directory (~/.rex-fleet/teams)

    Returns:
        List of bean IDs that hold a slot.
    """
    team_files = FleetTeamFiles(teams_dir)
    holding = []
    for bean in team_beans(state_dir):
        record = read_record(state_dir, bean)
        if fleet_slots.holds_slot(bean, record, registered, team_files.for_bean(bean)):
            holding.append(bean)
    return holding
