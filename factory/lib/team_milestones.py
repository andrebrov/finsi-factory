"""app4-eepa: notice the next milestone file in any bean team's directory (ready, needs-you, stage done, review verdicts).

`rex-team-watch [seconds]` prints the first NEW or CHANGED milestone and exits 0; it exits 0 with a note when the window
ends. The baseline is whatever exists when it starts, so old files never re-fire. Python 3.9 compatible.
"""
import glob
import os
import sys
import time

NAMES = ('ready.md', 'needs-you.md', 'stage3.done', 'stage3-fix1.done', 'stage3-fix2.done',
         'review-code-opus.md', 'review-code-sol.md', 'review-code-opus-r2.md', 'review-code-sol-r2.md')


def snapshot(root):
    out = {}
    for team in glob.glob(os.path.join(root, 'app4-*')):
        for name in NAMES:
            path = os.path.join(team, name)
            if os.path.exists(path):
                out[path] = os.path.getmtime(path)
    return out


def changed(base, current):
    """Paths that are new since `base` or were rewritten after it."""
    return sorted(p for p, m in current.items() if p not in base or m > base[p] + 1)


def describe(path):
    try:
        first = open(path, errors='replace').readline().strip()[:140]
    except OSError:
        first = ''
    return f"{os.path.basename(os.path.dirname(path))} {os.path.basename(path)}: {first}"


def watch(root, seconds, poll=20, clock=time.time, sleep=time.sleep, out=print):
    base = snapshot(root)
    deadline = clock() + seconds
    while clock() < deadline:
        sleep(poll)
        new = changed(base, snapshot(root))
        if new:
            for path in new:
                out(describe(path))
            return True
    out('no new milestone in the window')
    return False


def main(argv):
    root = os.path.expanduser(os.environ.get('REX_TEAM_HOME') or '~/.rex-fleet/teams')
    watch(root, int(argv[0]) if argv else 1700)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
