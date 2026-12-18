#!/usr/bin/env python3
"""factory-land refuses and fails loudly: every shell failure is a must-fire case (rule: shell-no-hidden-failures).

The tests build REAL git repositories (a bare origin, a coder worktree cloned from it) and put shims in front of git,
scp, ssh, node and beans: git passes through but logs every call and can be made to fail per subcommand, so a tool
failure and a content refusal are told apart by exit code.

Exit codes (app4-c4uj): 0 started; 10 subject, 11 held migration, 12 pin, 13 replay conflict, 14 merge-tree conflict, 15 stacked-base refusal,
16 READY guard refusal (app4-1fdr) (deterministic refusals: the conductor spends the tip); every other value is transient (2, 3, 4, 20-29).

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_land.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'bin' / 'factory-land'
REAL_LIB = Path(__file__).resolve().parents[1] / 'lib'
REAL_ROOT = Path(__file__).resolve().parents[3]
REAL_GIT = shutil.which('git')
BEAN = 'app4-aaaa'
BRANCH = 'fleet/rex-codex-coder-aaaa'
SNAP_A = 'backend/src/db/templateCatalog.snapshot.json'
SNAP_B = 'backend/src/db/templateSyncBlueprint.snapshot.json'
MANIFEST = {'version': 1, 'groups': [{'id': 'catalog-snapshots', 'outputs': [SNAP_A, SNAP_B], 'cwd': '.',
                                      'commands': [['true']], 'timeout_seconds': 60}]}

sys.path.insert(0, str(REAL_LIB))
import factory_land_policy as flp  # noqa: E402


def shim(directory, name, body):
    path = Path(directory) / name
    path.write_text('#!/bin/bash\n' + body + '\n')
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def git(cwd, *args, check=True):
    done = subprocess.run([REAL_GIT, '-C', str(cwd), '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', *args],
                          capture_output=True, text=True)
    if check and done.returncode != 0:
        raise AssertionError(f'git {args} failed: {done.stderr}{done.stdout}')
    return done.stdout.strip()


class Template:
    """One bare origin built once: main holds the lander's real lib, a generated-artifacts manifest and a few files."""
    root = None

    @classmethod
    def build(cls):
        cls.root = Path(tempfile.mkdtemp(prefix='factory-land-template-'))
        seed = cls.root / 'seed'
        seed.mkdir()
        git(seed, 'init', '-q', '-b', 'main')
        shutil.copytree(REAL_LIB, seed / 'tools/herdr-fleet/lib', ignore=shutil.ignore_patterns('__pycache__'))
        (seed / 'tools/herdr-fleet/generated-artifacts.json').write_text(json.dumps(MANIFEST))
        (seed / 'scripts/git-hooks').mkdir(parents=True)
        for name in ('prepush-bun-contract-layout.json', 'prepush-bun-contract-storage.mjs',
                     'beans-seat-guard.mjs', 'beans-lead-guard.mjs', 'check-warehouse-port-diff.mjs'):
            shutil.copy(REAL_ROOT / 'scripts/git-hooks' / name, seed / 'scripts/git-hooks' / name)
        (seed / 'backend/src/db/migrations').mkdir(parents=True)
        (seed / 'backend/src/db/migrations/001_base.sql').write_text('select 1;\n')
        (seed / SNAP_A).write_text('{"v": 0}\n')
        (seed / SNAP_B).write_text('{"v": 0}\n')
        (seed / 'app.ts').write_text('line one\nline two\nline three\n')
        (seed / '.beans').mkdir()
        (seed / f'.beans/{BEAN}--x.md').write_text('---\nstatus: todo\n---\nbody\n')
        git(seed, 'add', '-A')
        git(seed, 'commit', '-q', '-m', 'chore: base')
        subprocess.run([REAL_GIT, 'clone', '-q', '--bare', str(seed), str(cls.root / 'origin.git')], check=True, capture_output=True)


def setUpModule():
    Template.build()


def tearDownModule():
    shutil.rmtree(Template.root, ignore_errors=True)


class LandBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.root = root
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.log = root / 'calls.log'
        self.scratch_tmp = root / 'tmp'
        self.scratch_tmp.mkdir()
        self.reports = root / 'reports'
        self.reports.mkdir()
        self.worktrees = root / 'worktrees'
        self.worktrees.mkdir()
        self.origin = root / 'origin.git'
        shutil.copytree(Template.root / 'origin.git', self.origin)
        self.wt = self.worktrees / f'{BEAN}-coder-kilo-free'
        subprocess.run([REAL_GIT, 'clone', '-q', str(self.origin), str(self.wt)], check=True, capture_output=True)
        git(self.wt, 'checkout', '-q', '-b', 'work')
        (self.wt / 'node_modules').mkdir()
        self.held = root / 'held.txt'
        self.held.write_text('# held migrations\n')
        # git: log every call, pass through, fail a named subcommand when asked (FAIL_GIT="ls-remote=11 push=9")
        shim(self.bin, 'git', f'''echo "git $*" >> {self.log}
args=("$@"); i=0
while [ "${{args[$i]:-}}" = -C ] || [ "${{args[$i]:-}}" = -c ]; do i=$((i+2)); done
sub="${{args[$i]:-}}"
for spec in ${{FAIL_GIT:-}}; do
  if [ "${{spec%%=*}}" = "$sub" ]; then exit "${{spec##*=}}"; fi
done
if [ "$sub" = "${{MOVE_HEAD_ON:-none}}" ]; then {REAL_GIT} -C "$MOVE_HEAD_WT" -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -q --allow-empty -m "moved after admission"; fi
if [ "$sub" = worktree ] && [ -n "${{FAIL_REPLAY_WORKTREE:-}}" ] && [[ "$*" == *"/replay"* ]]; then exit 128; fi
exec {REAL_GIT} "$@"''')
        shim(self.bin, 'beans', f'echo "beans $*" >> {self.log}\necho \'[{{"title": "Warehouse residual: something"}}]\'')
        shim(self.bin, 'scp', f'echo "scp $*" >> {self.log}\nexit "${{SCP_RC:-0}}"')
        # The lander's ~/.config/rex-fleet/env for the roster read: ssh below RUNS the remote command it is given, with real
        # sed, under this home, so a command that is mis-quoted, split or prints the wrong thing fails here as it would there.
        self.lander_home = root / 'lander-home'
        self.lander_env('FLEET_ROSTER="factory-opus-reviewer:claude factory-sol-reviewer:codex"\n')
        self.roster_argv = root / 'roster-argv.txt'
        shim(self.bin, 'ssh', f'''echo "ssh $*" >> {self.log}
case "$*" in
  *held-migrations*) if [ "${{HELD_RC:-0}}" != 0 ]; then exit "$HELD_RC"; fi; cat {self.held}; exit 0;;
esac
if [[ "$*" == *FLEET_ROSTER* ]]; then
  # ssh's own argument grammar: options -i/-o take one value, then the host, then the words that form the remote command
  for a in "$@"; do printf '%s\\n' "$a" >> {self.roster_argv}; done
  while [ $# -gt 0 ]; do case "$1" in -i|-o) shift 2;; -*) echo "ssh: unknown option $1" >&2; exit 255;; *) break;; esac; done
  [[ "${{1:-}}" =~ ^[a-z]+@[0-9.]+$ ]] || {{ echo "ssh: could not resolve hostname ${{1:-}}" >&2; exit 255; }}
  shift
  if [ "${{ROSTER_RC:-0}}" != 0 ]; then exit "$ROSTER_RC"; fi
  HOME={self.lander_home} exec /bin/bash -c "$*"
fi
exit "${{SSH_RC:-0}}"''')
        # REAL_GUARDS=1 runs the archived guard scripts (*.mjs) with the real node; the pin-check wrapper (-e) stays shimmed.
        # The shim's lead guard prints the line the real one prints on success (factory-land refuses a silent exit 0 from it).
        shim(self.bin, 'node', f'''if [ -n "${{REAL_GUARDS:-}}" ] && [[ "${{1:-}}" == *.mjs ]]; then exec "$REAL_NODE" "$@"; fi
echo "node cwd=$(pwd -P) head=$(git rev-parse HEAD) args=$*" >> {self.log}
if [[ "${{1:-}}" == *beans-lead-guard.mjs ]]; then echo "[bean-lead] checked=0 errors=0"; fi
exit "${{NODE_RC:-0}}"''')
        shim(self.bin, 'python3', f'''echo "python3 $*" >> {self.log}
if [ -n "${{FAIL_PY:-}}" ] && [[ "$*" == *"$FAIL_PY"* ]]; then exit 1; fi
if [ -n "${{CRASH_PY:-}}" ] && [[ "$*" == *"$CRASH_PY"* ]]; then echo policy-stack-boom >&2; exit 1; fi
if [ -n "${{ECHO_PY:-}}" ] && [[ "$*" == *"$ECHO_PY"* ]]; then echo "${{ECHO_PY_OUT:-}}"; exit 0; fi
exec {sys.executable} "$@"''')

    # --- builders ---
    def lander_env(self, text):
        path = self.lander_home / '.config/rex-fleet/env'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, files, message, cwd=None):
        cwd = cwd or self.wt
        for name, text in files.items():
            path = Path(cwd) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        git(cwd, 'add', '-A', '--', *files)
        git(cwd, 'commit', '-q', '-m', message)
        return git(cwd, 'rev-parse', 'HEAD')

    def main_commit(self, files, message='chore: main moves'):
        other = self.root / 'other'
        if not other.exists():
            subprocess.run([REAL_GIT, 'clone', '-q', str(self.origin), str(other)], check=True, capture_output=True)
        git(other, 'pull', '-q', 'origin', 'main')
        sha = self.commit(files, message, cwd=other)
        git(other, 'push', '-q', 'origin', 'HEAD:main')
        return sha

    @property
    def tip(self):
        return git(self.wt, 'rev-parse', 'HEAD')

    def receipt(self, who='opus', tip=None, verdict='APPROVE'):
        (self.reports / f'factory-{who}-reviewer-review-{BEAN}-by-codex-coder.md').write_text(
            f'summary\n\nREVIEWED: {tip or self.tip}\nVERDICT: {verdict}\n')

    def own(self, files=None, message=f'feat({BEAN}): the change'):
        """The bean's one good commit; receipts for it."""
        self.n = getattr(self, 'n', 0) + 1
        self.commit(files or {f'feature{self.n}.ts': f'export const a = {self.n};\n'}, message)
        self.receipt('opus')

    def run_land(self, bean=BEAN, *args, **env_extra):
        cwd = env_extra.pop('cwd', None)
        env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin', FACTORY_REPORTS=str(self.reports),
                   FACTORY_WORKTREES=str(self.worktrees), HOME=self.tmp.name, TMPDIR=str(self.scratch_tmp))
        env.update({k: str(v) for k, v in env_extra.items()})
        return subprocess.run(['bash', str(SCRIPT), bean, *args], capture_output=True, text=True, env=env, cwd=cwd)

    def calls(self):
        return self.log.read_text() if self.log.exists() else ''

    def assertNothingStarted(self, result):
        calls = self.calls()
        self.assertNotIn(' push ', calls, result.stderr)
        self.assertNotIn('scp ', calls)
        self.assertNotIn('foreman-ready', calls)

    def assertScratchGone(self):
        self.assertEqual(list(self.scratch_tmp.iterdir()), [], 'a scratch directory was left behind')
        self.assertEqual(len(git(self.wt, 'worktree', 'list').splitlines()), 1, 'a scratch worktree is still registered')


class CriticalReceipts(LandBase):
    """These classes commit migrations or tools/herdr-fleet files: critical beans, which need Sol beside Opus (app4-qpbi)."""

    def receipt(self, who='opus', tip=None, verdict='APPROVE'):
        super().receipt(who, tip, verdict)
        if who == 'opus':
            super().receipt('sol', tip, verdict)


class Land(LandBase):
    """The original recipe and its failure modes, now with the non-colliding exit codes."""

    def test_a_ready_bean_is_pushed_copied_and_registered(self):
        self.own()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.calls()
        self.assertIn(f'push -q origin {self.tip}:refs/heads/{BRANCH}', calls)
        self.assertIn('scp', calls)
        self.assertIn(f'fleet-land.sh {BEAN} {BRANCH}', calls)
        self.assertNotIn('held-migrations', calls)
        self.assertScratchGone()

    def test_a_new_branch_is_pushed_without_force(self):
        self.own()
        self.assertEqual(self.run_land().returncode, 0)
        self.assertNotIn('force-with-lease', self.calls())

    def test_a_rewritten_branch_is_pushed_with_a_lease_pinned_to_the_remote_sha(self):
        # a re-cut rewrites history: the plain push is rejected, so the push carries a lease on the exact remote sha
        self.own()
        other = self.main_commit({'zzz.txt': 'x\n'}, 'chore: other')
        git(self.root / 'other', 'push', '-q', 'origin', f'{other}:refs/heads/{BRANCH}')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f'--force-with-lease=refs/heads/{BRANCH}:{other}', self.calls())

    def test_a_branch_already_at_the_tip_is_pushed_without_force(self):
        self.own()
        git(self.wt, 'push', '-q', 'origin', f'HEAD:refs/heads/{BRANCH}')
        self.assertEqual(self.run_land().returncode, 0)
        self.assertNotIn('force-with-lease', self.calls())

    def test_no_worktree_is_refused_with_status_2(self):
        r = self.run_land('app4-zzzz')
        self.assertEqual(r.returncode, 2)
        self.assertIn('no coder worktree', r.stderr)

    def test_no_receipt_is_refused_and_nothing_is_pushed(self):
        self.commit({'f.ts': '1\n'}, f'feat({BEAN}): x')
        r = self.run_land()
        self.assertEqual(r.returncode, 3)
        self.assertNothingStarted(r)

    def test_a_receipt_for_another_tip_is_refused_and_nothing_is_pushed(self):
        self.own()
        self.receipt('opus', tip='d' * 40)
        r = self.run_land()
        self.assertEqual(r.returncode, 3)
        self.assertIn('restamp', r.stderr)
        self.assertNothingStarted(r)

    def test_a_changes_receipt_is_refused(self):
        self.own()
        self.receipt('sol', verdict='CHANGES')
        self.assertEqual(self.run_land().returncode, 3)

    def test_an_unreadable_bean_title_is_28_and_nothing_is_pushed(self):
        self.own()
        shim(self.bin, 'beans', 'exit 11')
        r = self.run_land()
        self.assertEqual(r.returncode, 28, r.stderr)
        self.assertNothingStarted(r)

    def test_no_stray_scratch_directory_after_success(self):
        self.own()
        self.assertEqual(self.run_land().returncode, 0)
        self.assertScratchGone()


class TransientExitCodes(LandBase):
    """Every external tool failure maps to 20-28: its own exit status is never returned (a status 11 must not read as 'held migration')."""

    def check(self, expected, **env):
        self.own()
        r = self.run_land(**env)
        self.assertEqual(r.returncode, expected, r.stderr)
        self.assertNotIn(r.returncode, (10, 11, 12, 13, 14, 15) if expected >= 20 else ())
        return r

    def test_a_failing_fetch_is_20(self):
        self.check(20, FAIL_GIT='fetch=2')

    def test_a_failing_ls_remote_is_24_whatever_its_own_status(self):
        for rc in (6, 11):
            with self.subTest(rc=rc):
                self.log.unlink(missing_ok=True)
                r = self.check(24, FAIL_GIT=f'ls-remote={rc}')
                self.assertNothingStarted(r)

    def test_a_failing_push_is_25_and_stops_before_anything_is_copied(self):
        for rc in (9, 11):
            with self.subTest(rc=rc):
                self.log.unlink(missing_ok=True)
                self.check(25, FAIL_GIT=f'push={rc}')
                self.assertNotIn('scp', self.calls())

    def test_a_failing_scp_is_26_and_the_lander_is_never_started(self):
        for rc in (7, 11):
            with self.subTest(rc=rc):
                self.log.unlink(missing_ok=True)
                self.check(26, SCP_RC=rc)
                self.assertNotIn('fleet-land.sh', self.calls())

    def test_a_failing_ssh_is_27(self):
        for rc in (255, 11):
            with self.subTest(rc=rc):
                self.check(27, SSH_RC=rc)

    def test_a_remote_worktree_not_at_the_tip_stays_4(self):
        self.check(4, SSH_RC=4)

    def test_a_helper_crash_is_28(self):
        self.check(28, FAIL_PY='fleet_batch_atoms.py')

    def test_a_failing_merge_base_or_old_git_merge_tree_is_not_a_refusal(self):
        self.check(23, FAIL_GIT='merge-tree=129')

    def test_a_failing_archive_of_the_lander_helpers_is_23(self):
        self.check(23, FAIL_GIT='archive=128')


class RawStatusNeverEscapes(LandBase):
    """No tool's own exit status may reach the caller: a tail/tr/cat/sed that exits 11 must not read as a held-migration refusal,
    and a verdict only counts when the helper says so explicitly."""

    def test_a_failing_tool_maps_to_its_family_code_never_its_own_status(self):
        for tool, expected in (('cat', 28), ('mktemp', 28), ('grep', 28), ('tar', 23)):
            with self.subTest(tool=tool):
                self.log.unlink(missing_ok=True)
                self.own()
                shim(self.bin, tool, 'exit 11')
                try:
                    r = self.run_land()
                finally:
                    (self.bin / tool).unlink()
                self.assertEqual(r.returncode, expected, f'{tool}: {r.stderr}')
                self.assertNothingStarted(r)

    def test_a_node_exit_3_without_the_explicit_verdict_is_22_not_a_pin_refusal(self):
        self.own()
        r = self.run_land(NODE_RC=3)
        self.assertEqual(r.returncode, 22, r.stderr)

    def test_the_sentinel_text_in_a_diagnostic_is_not_a_pin_verdict(self):
        self.own()
        shim(self.bin, 'node', 'echo "note: FACTORY_LAND_PIN_REFUSED is the word the wrapper prints" >&2\n'
                               'echo "FACTORY_LAND_PIN_REFUSED appears in a longer stdout line"\nexit 3')
        r = self.run_land()
        self.assertEqual(r.returncode, 22, r.stderr)
        self.assertNothingStarted(r)

    def test_a_failing_classify_helper_is_23_not_a_merge_tree_refusal(self):
        self.main_commit({'app.ts': 'line one MAIN\nline two\nline three\n'})
        self.commit({'app.ts': 'line one BRANCH\nline two\nline three\n'}, f'feat({BEAN}): edit app')
        self.receipt()
        r = self.run_land(FAIL_PY='factory_land_policy.py classify')
        self.assertEqual(r.returncode, 23, r.stderr)

    def test_a_failing_eligible_helper_is_23_not_a_replay_refusal(self):
        self.commit({SNAP_A: '{"v": 2}\n'}, f'feat({BEAN}): snapshot one')
        self.main_commit({SNAP_A: '{"v": 1}\n'})
        git(self.wt, 'fetch', '-q', 'origin', 'main')
        git(self.wt, 'merge', '-q', 'origin/main', check=False)
        (self.wt / SNAP_A).write_text('{"v": 2}\n')
        git(self.wt, 'add', '-A')
        git(self.wt, 'commit', '-q', '-m', 'Merge origin/main, resolved')
        self.receipt()
        r = self.run_land(FAIL_PY='factory_land_policy.py eligible')
        self.assertEqual(r.returncode, 23, r.stderr)

    def test_a_merge_tree_exit_1_without_a_tree_id_is_not_a_conflict_verdict(self):
        self.own()
        r = self.run_land(FAIL_GIT='merge-tree=1')
        self.assertEqual(r.returncode, 23, r.stderr)



class ReviewerTable(LandBase):
    """Which receipts admit a tip (app4-qpbi): the scratch-run table of main's lander gate, one test per row, end to end.
    The roster read goes through an ssh fake that RUNS the remote command with real sed against a lander env file."""
    ORDINARY = {'feature.ts': 'export const a = 1;\n'}
    CRITICAL = {'backend/src/middleware/auth.ts': 'export const auth = 1;\n'}   # auth_or_tenant: a path the lander calls risky
    CARBON_ROSTERED = 'export FLEET_ROSTER="factory-opus-reviewer:claude factory-sol-reviewer:codex factory-carbon-reviewer:agy"\n'

    def setup_row(self, critical, approvals, rostered):
        self.commit(self.CRITICAL if critical else self.ORDINARY, f'feat({BEAN}): the change')
        for who in approvals:
            self.receipt(who)
        if rostered:
            self.lander_env(self.CARBON_ROSTERED)

    def roster_reads(self):
        return [l for l in self.calls().splitlines() if l.startswith('ssh ') and 'FLEET_ROSTER' in l]

    def copied(self):
        lines = [l for l in self.calls().splitlines() if l.startswith('scp ')]
        return lines[0] if lines else ''

    def assertAdmitted(self, r, receipts=(), not_copied=()):
        self.assertEqual(r.returncode, 0, r.stderr)
        scp = self.copied()
        for who in receipts:
            self.assertIn(f'factory-{who}-reviewer-review-{BEAN}-by-codex-coder.md', scp)
        for who in not_copied:
            self.assertNotIn(f'factory-{who}-reviewer-review-{BEAN}-by-codex-coder.md', scp)

    def assertRefused(self, r):
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertNothingStarted(r)

    def test_row_1_ordinary_opus_carbon_rostered_admit(self):
        self.setup_row(False, ['opus'], True)
        self.assertAdmitted(self.run_land(), ['opus'])

    def test_row_2_ordinary_carbon_carbon_rostered_admit(self):
        self.setup_row(False, ['carbon'], True)
        self.assertAdmitted(self.run_land(), ['carbon'])
        self.assertEqual(len(self.roster_reads()), 1)

    def test_row_3_ordinary_sol_refuse(self):
        self.setup_row(False, ['sol'], True)
        self.assertRefused(self.run_land())

    def test_row_4_critical_opus_sol_admit(self):
        self.setup_row(True, ['opus', 'sol'], True)
        self.assertAdmitted(self.run_land(), ['opus', 'sol'])

    def test_row_5_critical_opus_carbon_admit(self):
        self.setup_row(True, ['opus', 'carbon'], True)
        self.assertAdmitted(self.run_land(), ['opus', 'carbon'])

    def test_row_6_critical_sol_carbon_refuse(self):
        self.setup_row(True, ['sol', 'carbon'], True)
        self.assertRefused(self.run_land())

    def test_row_7_critical_carbon_refuse(self):
        self.setup_row(True, ['carbon'], True)
        self.assertRefused(self.run_land())

    def test_row_8_critical_sol_refuse(self):
        self.setup_row(True, ['sol'], True)
        self.assertRefused(self.run_land())

    def test_row_9_ordinary_carbon_not_rostered_refuse(self):
        self.setup_row(False, ['carbon'], False)
        r = self.run_land()
        self.assertRefused(r)
        self.assertEqual(len(self.roster_reads()), 1)

    def test_row_10_critical_opus_carbon_not_rostered_admit(self):
        self.setup_row(True, ['opus', 'carbon'], False)
        self.assertAdmitted(self.run_land(), ['opus', 'carbon'])

    def test_row_11_critical_sol_carbon_not_rostered_refuse(self):
        self.setup_row(True, ['sol', 'carbon'], False)
        self.assertRefused(self.run_land())

    def test_a_migration_is_critical_end_to_end_too(self):
        self.commit({'backend/src/db/migrations/950_widget.sql': 'select 2;\n'}, f'feat({BEAN}): add the widget table')
        self.held.write_text('950_widget.sql\n')
        self.receipt('opus')
        self.assertRefused(self.run_land())
        self.receipt('sol')
        self.assertAdmitted(self.run_land(), ['opus', 'sol'])

    # --- the light seat ---
    def test_a_light_only_simple_bean_is_admitted_and_its_receipt_is_copied(self):
        self.setup_row(False, ['light'], False)
        self.assertAdmitted(self.run_land(), ['light'])
        self.assertEqual(self.roster_reads(), [])

    def test_a_light_only_critical_bean_is_refused_and_nothing_starts(self):
        self.setup_row(True, ['light'], False)
        r = self.run_land()
        self.assertRefused(r)
        self.assertIn('critical bean (auth_or_tenant)', r.stderr)

    def test_the_light_receipt_is_not_copied_beside_opus_and_sol_on_a_critical_bean(self):
        self.setup_row(True, ['opus', 'sol', 'light'], False)
        self.assertAdmitted(self.run_land(), ['opus', 'sol'], not_copied=['light'])

    def test_a_stale_sol_receipt_beside_opus_on_a_simple_bean_counts_for_nothing_and_is_not_copied(self):
        self.setup_row(False, ['opus'], False)
        self.receipt('sol', tip='d' * 40)
        self.assertAdmitted(self.run_land(), ['opus'], not_copied=['sol'])

    def test_a_light_changes_beside_opus_refuses_and_names_the_reviewer(self):
        self.setup_row(False, ['opus'], False)
        self.receipt('light', verdict='CHANGES')
        r = self.run_land()
        self.assertRefused(r)
        self.assertIn('light', r.stderr)
        self.assertIn('CHANGES', r.stderr)

    def test_a_stale_only_receipt_says_restamp(self):
        self.setup_row(False, [], False)
        self.receipt('opus', tip='d' * 40)
        r = self.run_land()
        self.assertRefused(r)
        self.assertIn('restamp', r.stderr)

    def test_a_footer_followed_by_blank_lines_is_accepted(self):
        self.setup_row(False, [], False)
        (self.reports / f'factory-opus-reviewer-review-{BEAN}-by-codex-coder.md').write_text(
            f'summary\n\nREVIEWED: {self.tip}\nVERDICT: APPROVE\n\n\n')
        self.assertAdmitted(self.run_land(), ['opus'])

    def test_an_empty_receipt_is_a_refusal_not_a_tool_failure(self):
        self.setup_row(False, [], False)
        (self.reports / f'factory-opus-reviewer-review-{BEAN}-by-codex-coder.md').write_text('')
        self.assertRefused(self.run_land())

    # --- failures: transient (28), never a refusal that spends a tip, never a push ---
    def test_a_failing_admission_helper_is_28_and_nothing_is_pushed(self):
        self.setup_row(False, ['opus'], False)
        r = self.run_land(FAIL_PY='factory_land_policy.py admit')
        self.assertEqual(r.returncode, 28, r.stderr)
        self.assertNothingStarted(r)

    def test_an_unreadable_roster_is_28_and_nothing_is_pushed(self):
        self.setup_row(False, ['carbon'], True)
        r = self.run_land(ROSTER_RC=7)
        self.assertEqual(r.returncode, 28, r.stderr)
        self.assertNothingStarted(r)

    def test_a_missing_roster_file_is_28_not_no(self):
        self.setup_row(False, ['carbon'], False)
        (self.lander_home / '.config/rex-fleet/env').unlink()
        r = self.run_land()
        self.assertEqual(r.returncode, 28, r.stderr)
        self.assertNothingStarted(r)

    def test_an_unreadable_bean_that_blocks_admission_is_28_not_a_refusal(self):
        self.setup_row(False, ['opus'], False)
        shim(self.bin, 'beans', 'exit 11')
        r = self.run_land()
        self.assertEqual(r.returncode, 28, r.stderr)
        self.assertNothingStarted(r)

    def test_an_unreadable_bean_does_not_block_a_bean_that_opus_and_sol_already_admit(self):
        self.setup_row(True, ['opus', 'sol'], False)
        shim(self.bin, 'beans', 'exit 11')
        r = self.run_land()
        self.assertEqual(r.returncode, 28, r.stderr)   # admitted, then the author report's own bean read fails before any push
        self.assertNothingStarted(r)
        self.assertNotIn('no sufficient', r.stderr)

    def test_admission_runs_once_and_before_the_subject_check_and_the_archive(self):
        self.setup_row(False, ['opus'], False)
        self.assertEqual(self.run_land().returncode, 0)
        calls = self.calls()
        self.assertEqual(calls.count('factory_land_policy.py admit'), 1)
        self.assertNotIn('factory_land_policy.py criticality', calls)   # the decision's own single criticality call
        self.assertLess(calls.index('factory_land_policy.py admit'), calls.index('archive origin/main'))

    def test_a_refused_tip_runs_no_later_check_and_spends_no_exit_code_from_10_to_15(self):
        self.commit({'a.ts': '1\n'}, 'fix: unrelated work')
        r = self.run_land()
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertNotIn('archive origin/main', self.calls())

    # --- the roster command ---
    def test_the_roster_command_reaches_ssh_as_one_remote_command_string(self):
        self.setup_row(False, ['carbon'], True)
        self.assertEqual(self.run_land().returncode, 0)
        words = self.roster_argv.read_text().splitlines()
        self.assertEqual(words[-1], flp.ROSTER_REMOTE_COMMAND)
        self.assertEqual(words[-2], 'lander@91.99.42.179')
        self.assertNotIn('"', ''.join(words[:-1]))   # no literal quote characters ride along in an option

    def test_the_script_carries_the_same_roster_command_as_the_python_constant(self):
        self.assertIn(f'"{flp.ROSTER_REMOTE_COMMAND}"', SCRIPT.read_text())

    def test_the_roster_command_prints_the_line_it_matches_and_the_parser_reads_that(self):
        self.lander_env('# FLEET_ROSTER="factory-carbon-reviewer:agy" a comment\nFLEET_ROSTER="factory-opus-reviewer:claude"\nOTHER=1\n')
        done = subprocess.run(['/bin/bash', '-c', flp.ROSTER_REMOTE_COMMAND], capture_output=True, text=True, env={'HOME': str(self.lander_home), 'PATH': '/usr/bin:/bin'})
        self.assertEqual(done.stdout, 'FLEET_ROSTER="factory-opus-reviewer:claude"\n')
        self.assertFalse(flp.carbon_rostered_from(done.stdout))
        self.lander_env('export FLEET_ROSTER="factory-opus-reviewer:claude factory-carbon-reviewer:agy"\n')
        done = subprocess.run(['/bin/bash', '-c', flp.ROSTER_REMOTE_COMMAND], capture_output=True, text=True, env={'HOME': str(self.lander_home), 'PATH': '/usr/bin:/bin'})
        self.assertTrue(flp.carbon_rostered_from(done.stdout))

    def test_a_seat_that_only_contains_the_name_is_not_rostered(self):
        self.assertFalse(flp.carbon_rostered_from('FLEET_ROSTER="factory-carbon-reviewer-x:agy"\n'))
        self.assertFalse(flp.carbon_rostered_from(''))
        with self.assertRaises(ValueError):
            flp.carbon_rostered_from('FLEET_ROSTER="factory-carbon-reviewer:agy\n')

    def test_the_admit_cli_prints_admit_and_receipt_lines_or_one_refuse_line(self):
        self.setup_row(False, ['opus', 'light'], False)
        argv = [sys.executable, '-B', str(REAL_LIB / 'factory_land_policy.py'), 'admit', str(self.reports), str(self.wt), self.tip, BEAN, str(REAL_ROOT), '--', 'false']
        env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin')
        done = subprocess.run(argv, capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(lines[0], 'ADMIT')
        self.assertEqual(sorted(lines[1:]), sorted(f'RECEIPT {self.reports}/factory-{w}-reviewer-review-{BEAN}-by-codex-coder.md' for w in ('opus', 'light')))
        (self.reports / f'factory-opus-reviewer-review-{BEAN}-by-codex-coder.md').unlink()
        (self.reports / f'factory-light-reviewer-review-{BEAN}-by-codex-coder.md').unlink()
        done = subprocess.run(argv, capture_output=True, text=True, env=env)
        self.assertEqual((done.returncode, len(done.stdout.splitlines())), (0, 1))
        self.assertTrue(done.stdout.startswith('REFUSE '))

class PushesTheAdmittedSha(LandBase):
    def test_a_head_that_moves_after_admission_is_never_published(self):
        self.own()
        admitted = self.tip
        r = self.run_land(MOVE_HEAD_ON='ls-remote', MOVE_HEAD_WT=str(self.wt))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(self.tip, admitted)  # the shim did move HEAD
        remote = git(self.origin, 'rev-parse', f'refs/heads/{BRANCH}')
        self.assertEqual(remote, admitted)

    def test_the_lease_branch_pushes_the_admitted_sha_too(self):
        self.own()
        admitted = self.tip
        other = self.main_commit({'zzz.txt': 'x\n'}, 'chore: other')
        git(self.root / 'other', 'push', '-q', 'origin', f'{other}:refs/heads/{BRANCH}')
        r = self.run_land(MOVE_HEAD_ON='ls-remote', MOVE_HEAD_WT=str(self.wt))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.origin, 'rev-parse', f'refs/heads/{BRANCH}'), admitted)

    def test_a_tip_argument_that_is_not_the_worktree_head_is_refused_with_3(self):
        self.own()
        r = self.run_land(BEAN, 'd' * 40)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertNothingStarted(r)

    def test_a_matching_tip_argument_is_accepted(self):
        self.own()
        self.assertEqual(self.run_land(BEAN, self.tip).returncode, 0)


class Subject(LandBase):
    def test_a_commit_that_does_not_name_the_bean_is_refused_with_10_and_listed(self):
        self.commit({'a.ts': '1\n'}, f'feat({BEAN}): fine')
        bad = self.commit({'b.ts': '2\n'}, 'fix: unrelated work')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertIn(f'{bad[:9]} fix: unrelated work', r.stderr)
        self.assertNothingStarted(r)
        self.assertNotIn('\nssh ', '\n' + self.calls())   # no ssh COMMAND ran (the policy line names the roster command)
        self.assertScratchGone()

    def test_a_body_trailer_does_not_count_second_gbx7_refusal(self):
        self.commit({'a.ts': '1\n'}, f'feat: no bean in the subject\n\nBean: {BEAN}')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertNothingStarted(r)

    def test_a_commit_with_thousands_of_files_is_still_judged_by_its_subject(self):
        # a failed pipe write (grep exits early on a long list) must not read as "only this bean's file"
        files = {f'generated/output/with/a/deliberately/long/directory/path/file-number-{n:05d}.txt': 'x\n' for n in range(3000)}
        self.commit(files, 'chore: generated files without the bean id')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertNothingStarted(r)

    def test_a_commit_touching_only_the_bean_file_is_admitted(self):
        self.commit({f'.beans/{BEAN}--x.md': '---\nstatus: in-progress\n---\nnotes\n'}, 'chore(beans): tick the checklist')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_commit_touching_the_bean_file_and_code_is_not_exempt(self):
        self.commit({f'.beans/{BEAN}--x.md': '---\nstatus: in-progress\n---\nmore\n', 'code.ts': '1\n'}, 'chore: mixed')
        self.receipt()
        self.assertEqual(self.run_land().returncode, 10)

    def test_a_merge_commit_need_not_name_the_bean(self):
        base = self.tip
        self.commit({'side.ts': '1\n'}, f'feat({BEAN}): side work')
        side = self.tip
        git(self.wt, 'checkout', '-q', '-b', 'second', base)
        self.commit({'other.ts': '1\n'}, f'feat({BEAN}): other work')
        git(self.wt, 'checkout', '-q', 'work')
        git(self.wt, 'merge', '-q', '--no-ff', '-m', 'Merge second', 'second')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_commit_already_on_main_is_not_checked(self):
        # the same change landed on main under another subject: the lander's unlanded set leaves it out
        self.main_commit({'dup.ts': 'same\n'}, 'chore: landed elsewhere')
        self.commit({'dup.ts': 'same\n'}, 'chore: landed elsewhere')
        self.commit({'mine.ts': '1\n'}, f'feat({BEAN}): mine')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)


class HeldMigrations(CriticalReceipts):
    MIG = 'backend/src/db/migrations/950_widget.sql'

    def own_migration(self):
        self.commit({self.MIG: 'select 2;\n'}, f'feat({BEAN}): add the widget table')
        self.receipt()

    def test_an_unlisted_new_migration_is_refused_with_11_and_the_line_to_add(self):
        self.own_migration()
        self.held.write_text('# held\n951_other.sql\n')
        r = self.run_land()
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertIn('950_widget.sql', r.stderr)
        self.assertIn('held-migrations.txt', r.stderr)
        self.assertNothingStarted(r)

    def test_a_listed_migration_is_admitted_comments_and_blanks_ignored(self):
        self.own_migration()
        self.held.write_text('# held migrations\n\n  950_widget.sql   # reserved\n')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('held-migrations', self.calls())

    def test_an_unreadable_held_list_is_21_never_read_as_all_held_or_none_held(self):
        self.own_migration()
        r = self.run_land(HELD_RC=255)
        self.assertEqual(r.returncode, 21, r.stderr)
        self.assertIn('could not read', r.stderr)
        self.assertNothingStarted(r)

    def test_a_migration_already_on_main_never_reads_the_held_list(self):
        self.main_commit({self.MIG: 'select 3;\n'}, 'chore: migration landed')
        self.commit({self.MIG: 'select 2;\n'}, f'feat({BEAN}): reuse the number')
        self.receipt()
        self.run_land()
        self.assertNotIn('held-migrations', self.calls())


class MigrationInventory(CriticalReceipts):
    """D2 uses the lander's own inventory(tip) - inventory(origin/main): top-level NNN_name.sql files only, judged on the tip's tree."""

    def test_a_test_file_under_migrations_is_not_a_migration(self):
        self.commit({'backend/src/db/migrations/__tests__/900_a.test.ts': 'x\n'}, f'feat({BEAN}): a migration test')
        self.receipt()
        r = self.run_land(HELD_RC=255)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('held-migrations', self.calls())

    def test_a_migration_renamed_within_the_branch_is_judged_by_its_final_name(self):
        self.commit({'backend/src/db/migrations/900_a.sql': 'select 1;\n'}, f'feat({BEAN}): add 900')
        git(self.wt, 'mv', 'backend/src/db/migrations/900_a.sql', 'backend/src/db/migrations/901_a.sql')
        git(self.wt, 'commit', '-q', '-m', f'feat({BEAN}): renumber to 901')
        self.receipt()
        self.held.write_text('901_a.sql\n')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_migration_name_with_spaces_stays_one_filename(self):
        name = '900_example with space.sql'
        self.commit({f'backend/src/db/migrations/{name}': 'select 1;\n'}, f'feat({BEAN}): a spaced migration')
        self.receipt()
        self.held.write_text(f'{name}\n')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.held.write_text('other.sql\n')
        r = self.run_land()
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertIn(name, r.stderr)

    def test_a_long_held_list_does_not_read_a_listed_migration_as_missing(self):
        self.commit({'backend/src/db/migrations/950_widget.sql': 'select 2;\n'}, f'feat({BEAN}): widget')
        self.receipt()
        self.held.write_text('950_widget.sql\n' + ''.join(f'{n:05d}_filler_migration_name.sql\n' for n in range(200000)))
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)


class PinCheck(LandBase):
    def test_the_pin_check_runs_in_a_scratch_tree_of_the_exact_tip_not_the_dirty_worktree(self):
        self.commit({'PIN_STALE': 'x\n', 'f.ts': '1\n'}, f'feat({BEAN}): adds a stale pin')
        tip = self.tip
        self.receipt()
        (self.wt / 'PIN_STALE').unlink()          # the coder's working tree is repaired but uncommitted
        shim(self.bin, 'node', f'echo "node cwd=$(pwd -P) head=$(git rev-parse HEAD)" >> {self.log}\n'
                               'if [ -f PIN_STALE ]; then echo "READY refused: stale Bun pin" >&2; echo FACTORY_LAND_PIN_REFUSED; exit 3; fi\nexit 0')
        r = self.run_land()
        self.assertEqual(r.returncode, 12, r.stderr)
        self.assertIn('stale Bun pin', r.stderr)
        line = [l for l in self.calls().splitlines() if l.startswith('node cwd=')][0]
        cwd = line.split()[1].split('=', 1)[1]
        self.assertNotEqual(os.path.realpath(cwd), os.path.realpath(self.wt))
        self.assertIn(f'head={tip}', line)
        self.assertNothingStarted(r)
        self.assertScratchGone()

    def test_a_missing_node_fails_closed_with_22(self):
        self.own()
        (self.bin / 'node').unlink()
        r = self.run_land()
        self.assertEqual(r.returncode, 22, r.stderr)
        self.assertNothingStarted(r)

    def test_missing_node_modules_fails_closed_with_22(self):
        self.own()
        shutil.rmtree(self.wt / 'node_modules')
        r = self.run_land()
        self.assertEqual(r.returncode, 22, r.stderr)
        self.assertNothingStarted(r)

    def test_a_node_runtime_failure_is_22_not_a_refusal_and_not_admitted(self):
        self.own()
        r = self.run_land(NODE_RC=1)
        self.assertEqual(r.returncode, 22, r.stderr)
        self.assertNothingStarted(r)

    def test_the_wrapper_calls_only_the_static_exports(self):
        self.own()
        self.assertEqual(self.run_land().returncode, 0)
        node_line = [l for l in self.calls().splitlines() if l.startswith('node cwd=')][0]
        self.assertIn('--input-type=module', node_line)


class ReadyGuards(CriticalReceipts):
    """D5 (app4-1fdr): the lander's READY guards, from origin/main, before anything is pushed."""
    CRASH = 'node:internal/modules/cjs/loader:1228\n  throw err;\n  ^\nError: Cannot find module\n    at Module._resolveFilename (node:internal/x:1:1)\nNode.js v22.23.4'

    def guard_node(self, seat=(0, ''), lead=(0, '[bean-lead] checked=1 errors=0'), port=(0, '')):
        def arm(pattern, spec):
            rc, out = spec
            return f'  {pattern}) printf "%b\\n" {json.dumps(out)}; exit {rc};;\n' if out else f'  {pattern}) exit {rc};;\n'
        shim(self.bin, 'node', f'echo "node cwd=$(pwd -P) args=$*" >> {self.log}\ncase "${{1:-}}" in\n'
             + arm('*beans-seat-guard.mjs', seat) + arm('*beans-lead-guard.mjs', lead) + arm('*check-warehouse-port-diff.mjs', port)
             + 'esac\nexit "${NODE_RC:-0}"')

    def real(self, **kw):
        return self.run_land(REAL_GUARDS=1, REAL_NODE=shutil.which('node'), **kw)

    def refused(self, **guards):
        self.own()
        self.guard_node(**guards)
        r = self.run_land()
        self.assertNothingStarted(r)
        return r

    SEAT_NO = (1, '[pre-push] bean guard: a seat may not delete an unmerged bean\n[pre-push] push refused')
    LEAD_NO = (1, '[bean-lead] .beans/x.md:3: lead_without_production_action: open LEAD item\n[bean-lead] checked=1 errors=1')
    PORT_NO = (1, '[pre-push] warehouse adoption allowlist grew against abc')

    def test_the_seat_guard_refusal_is_16_and_names_the_guard(self):
        r = self.refused(seat=self.SEAT_NO)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('beans-seat-guard', r.stderr)
        self.assertIn('a seat may not delete an unmerged bean', r.stderr)

    def test_the_lead_guard_refusal_is_16(self):
        r = self.refused(lead=self.LEAD_NO)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('beans-lead-guard', r.stderr)

    def test_the_port_diff_refusal_exit_1_is_16(self):
        r = self.refused(port=self.PORT_NO)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('check-warehouse-port-diff', r.stderr)

    def test_two_refusing_guards_are_both_listed_at_once(self):
        r = self.refused(seat=self.SEAT_NO, port=self.PORT_NO)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('beans-seat-guard', r.stderr)
        self.assertIn('check-warehouse-port-diff', r.stderr)

    def test_a_guard_exit_2_or_127_is_29_never_a_refusal(self):
        for rc in (2, 127):
            with self.subTest(rc=rc):
                self.log.unlink(missing_ok=True)
                r = self.refused(lead=(rc, '[bean-lead] usage'))
                self.assertEqual(r.returncode, 29, r.stderr)

    def test_a_node_crash_with_exit_1_is_29_by_its_diagnostic(self):
        r = self.refused(seat=(1, self.CRASH))
        self.assertEqual(r.returncode, 29, r.stderr)

    def test_exit_1_with_the_marker_but_a_node_crash_signature_is_29(self):
        # a stack trace that happens to carry the marker text (a path or message) is still a crash, not a refusal
        r = self.refused(seat=(1, '[pre-push] while loading\n' + self.CRASH))
        self.assertEqual(r.returncode, 29, r.stderr)

    def test_exit_1_without_the_guards_own_marker_is_29(self):
        r = self.refused(port=(1, 'something unrelated failed'))
        self.assertEqual(r.returncode, 29, r.stderr)

    def test_a_silent_exit_0_from_the_lead_guard_is_29(self):
        r = self.refused(lead=(0, ''))
        self.assertEqual(r.returncode, 29, r.stderr)

    def test_a_refusal_beside_a_crash_is_29_and_still_prints_the_refusal(self):
        r = self.refused(seat=self.SEAT_NO, port=(1, self.CRASH))
        self.assertEqual(r.returncode, 29, r.stderr)
        self.assertIn('a seat may not delete an unmerged bean', r.stderr)

    def test_a_refusal_beside_passing_guards_is_16(self):
        r = self.refused(seat=self.SEAT_NO)
        self.assertEqual(r.returncode, 16, r.stderr)

    def test_the_seat_guard_runs_once_per_unlanded_commit(self):
        self.own()
        self.own()
        self.guard_node()
        self.assertEqual(self.run_land().returncode, 0)
        self.assertEqual(sum('beans-seat-guard.mjs' in l for l in self.calls().splitlines()), 2)

    def test_a_missing_guard_script_is_29(self):
        self.own()
        other = self.root / 'other'
        subprocess.run([REAL_GIT, 'clone', '-q', str(self.origin), str(other)], check=True, capture_output=True)
        git(other, 'rm', '-q', 'scripts/git-hooks/beans-lead-guard.mjs')
        git(other, 'commit', '-q', '-m', 'chore: drop guard')
        git(other, 'push', '-q', 'origin', 'HEAD:main')
        r = self.run_land()
        self.assertEqual(r.returncode, 29, r.stderr)
        self.assertIn('beans-lead-guard.mjs', r.stderr)
        self.assertNothingStarted(r)

    def test_a_missing_git_hooks_directory_is_29_with_its_own_message_not_the_helper_archive_23(self):
        self.own()
        other = self.root / 'other'
        subprocess.run([REAL_GIT, 'clone', '-q', str(self.origin), str(other)], check=True, capture_output=True)
        git(other, 'rm', '-rq', 'scripts/git-hooks')
        git(other, 'commit', '-q', '-m', 'chore: drop hooks')
        git(other, 'push', '-q', 'origin', 'HEAD:main')
        r = self.run_land()
        self.assertEqual(r.returncode, 29, r.stderr)
        self.assertIn('scripts/git-hooks', r.stderr)
        self.assertNothingStarted(r)

    def test_a_missing_node_still_exits_22_before_the_guards(self):
        self.own()
        (self.bin / 'node').unlink()
        self.assertEqual(self.run_land().returncode, 22)

    def test_a_clean_tip_passes_the_guards_and_starts(self):
        self.own()
        self.guard_node()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('fleet-land.sh', self.calls())

    def test_the_guards_run_after_the_pin_check_and_before_the_push(self):
        self.own()
        self.guard_node()
        self.assertEqual(self.run_land().returncode, 0)
        lines = self.calls().splitlines()
        pin = next(i for i, l in enumerate(lines) if '--input-type=module' in l)
        guard = next(i for i, l in enumerate(lines) if 'beans-seat-guard.mjs' in l)
        push = next(i for i, l in enumerate(lines) if ' push ' in l)
        self.assertLess(pin, guard)
        self.assertLess(guard, push)

    # --- the REAL archived guard scripts, real node ---
    def delete_bean(self):
        git(self.wt, 'rm', '-q', f'.beans/{BEAN}--x.md')
        git(self.wt, 'commit', '-q', '-m', f'feat({BEAN}): drop the bean')
        self.receipt('opus')

    def test_real_seat_guard_refuses_a_bean_deletion_under_a_symlinked_scratch_dir(self):
        # macOS /var -> /private/var: the guard's own entry-point gate compares argv[1] with the real path
        self.delete_bean()
        link = self.root / 'tmplink'
        link.symlink_to(self.scratch_tmp, target_is_directory=True)
        r = self.real(TMPDIR=link)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('a seat may not delete an unmerged bean', r.stderr)
        self.assertNothingStarted(r)

    def test_a_branch_that_neuters_its_own_seat_guard_is_still_refused_by_mains_copy(self):
        self.commit({'scripts/git-hooks/beans-seat-guard.mjs': 'process.exit(0);\n'}, f'feat({BEAN}): neuter')
        self.delete_bean()
        r = self.real()
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('a seat may not delete an unmerged bean', r.stderr)

    def test_real_lead_guard_refuses_an_open_lead_item_naming_no_production_action(self):
        # the qi8p refusal
        self.commit({f'.beans/{BEAN}--x.md': '---\nstatus: in-progress\n---\n- [ ] LEAD: have a look at the thing\n'}, f'feat({BEAN}): lead item')
        self.receipt('opus')
        r = self.real()
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('lead_without_production_action', r.stderr)
        self.assertIn('beans-lead-guard', r.stderr)
        self.assertNothingStarted(r)

    def test_real_lead_guard_passes_an_open_lead_item_that_names_a_production_action(self):
        self.commit({f'.beans/{BEAN}--x.md': '---\nstatus: in-progress\n---\n- [ ] LEAD: deploy the thing to production\n'}, f'feat({BEAN}): lead item')
        self.receipt('opus')
        r = self.real()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_real_guards_refuse_a_bean_carrying_anothers_stale_completed_file(self):
        # the c4uj/j19o refusal: a stale checkout reopens a completed bean the branch is not about
        self.main_commit({'.beans/app4-bbbb--y.md': '---\nstatus: completed\n---\ndone\n'})
        git(self.wt, 'pull', '-q', '--no-rebase', 'origin', 'main')
        self.commit({'.beans/app4-bbbb--y.md': '---\nstatus: todo\n---\ndone\n'}, f'feat({BEAN}): stale copy')
        self.receipt('opus')
        r = self.real()
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('beans-seat-guard', r.stderr)
        self.assertIn('beans-lead-guard', r.stderr)
        self.assertNothingStarted(r)

    def test_real_port_diff_refuses_an_allowlist_growth_from_outside_a_git_repository(self):
        elsewhere = self.root / 'elsewhere'
        elsewhere.mkdir()
        self.own({'backend/src/db/warehouse/adoption-allowlist/x.json': '{}\n'})
        r = self.real(cwd=elsewhere)
        self.assertEqual(r.returncode, 16, r.stderr)
        self.assertIn('warehouse adoption allowlist grew', r.stderr)
        self.assertNothingStarted(r)

    def test_a_clean_tip_passes_the_real_guards_from_outside_a_git_repository(self):
        elsewhere = self.root / 'elsewhere'
        elsewhere.mkdir()
        self.own()
        r = self.real(cwd=elsewhere)
        self.assertEqual(r.returncode, 0, r.stderr)


class MergeTree(LandBase):
    def test_a_conflict_in_app_code_is_14_and_listed(self):
        self.main_commit({'app.ts': 'line one MAIN\nline two\nline three\n'})
        self.commit({'app.ts': 'line one BRANCH\nline two\nline three\n'}, f'feat({BEAN}): edit app')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 14, r.stderr)
        self.assertIn('app.ts', r.stderr)
        self.assertNothingStarted(r)
        self.assertScratchGone()

    def test_a_conflict_only_in_the_generated_snapshots_is_admitted_with_a_note(self):
        self.main_commit({SNAP_A: '{"v": 1}\n', SNAP_B: '{"v": 1}\n'})
        self.commit({SNAP_A: '{"v": 2}\n', SNAP_B: '{"v": 2}\n'}, f'feat({BEAN}): regenerate snapshots')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SNAP_A, r.stderr)
        self.assertScratchGone()

    def test_a_conflict_only_in_the_bean_file_is_admitted_and_replayed_with_the_landers_bean_resolution(self):
        bean_file = f'.beans/{BEAN}--x.md'
        self.main_commit({bean_file: '---\nstatus: todo\n---\nbody from main\n'})
        self.commit({bean_file: '---\nstatus: todo\n---\nbody from the coder\n'}, f'chore(beans): {BEAN} checklist')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(bean_file, r.stderr)
        self.assertIn('resolve-beans', self.calls())
        self.assertScratchGone()

    def test_a_snapshot_conflict_plus_app_code_conflict_is_still_14(self):
        self.main_commit({SNAP_A: '{"v": 1}\n', 'app.ts': 'line one MAIN\nline two\nline three\n'})
        self.commit({SNAP_A: '{"v": 2}\n', 'app.ts': 'line one BRANCH\nline two\nline three\n'}, f'feat({BEAN}): both')
        self.receipt()
        self.assertEqual(self.run_land().returncode, 14)


class Replay(LandBase):
    def resolved_merge_branch(self, conflicting):
        """A branch whose commits conflict one by one with main but whose tip already contains main (a resolved merge):
        merge-tree sees no conflict, the lander's replay of each commit alone does."""
        for name, sha in conflicting:
            pass

    def test_two_commits_that_apply_cleanly_are_admitted(self):
        self.main_commit({'other.ts': 'x\n'})
        self.commit({'a.ts': '1\n'}, f'feat({BEAN}): one')
        self.commit({'b.ts': '2\n'}, f'feat({BEAN}): two')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertScratchGone()

    def test_a_resolved_merge_commit_does_not_satisfy_the_replay(self):
        first = self.commit({'app.ts': 'line one BRANCH\nline two\nline three\n'}, f'feat({BEAN}): edit line one')
        self.main_commit({'app.ts': 'line one MAIN\nline two\nline three\n'})
        git(self.wt, 'fetch', '-q', 'origin', 'main')
        git(self.wt, 'merge', '-q', 'origin/main', check=False)
        (self.wt / 'app.ts').write_text('line one BOTH\nline two\nline three\n')
        git(self.wt, 'add', 'app.ts')
        git(self.wt, 'commit', '-q', '-m', 'Merge origin/main, conflict resolved')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 13, r.stderr)
        self.assertIn(first[:9], r.stderr)
        self.assertIn('does not apply onto origin/main', r.stderr)
        self.assertIn('app.ts', r.stderr)
        self.assertNothingStarted(r)
        self.assertScratchGone()

    def test_generated_only_conflicts_continue_the_replay_and_an_app_conflict_after_them_is_named(self):
        c1 = self.commit({SNAP_A: '{"v": 2}\n'}, f'feat({BEAN}): snapshot one')
        c2 = self.commit({SNAP_B: '{"v": 3}\n'}, f'feat({BEAN}): snapshot two')
        c3 = self.commit({'app.ts': 'line one BRANCH\nline two\nline three\n'}, f'feat({BEAN}): app edit')
        self.main_commit({SNAP_A: '{"v": 1}\n', SNAP_B: '{"v": 1}\n', 'app.ts': 'line one MAIN\nline two\nline three\n'})
        git(self.wt, 'fetch', '-q', 'origin', 'main')
        git(self.wt, 'merge', '-q', 'origin/main', check=False)
        for name, text in ((SNAP_A, '{"v": 2}\n'), (SNAP_B, '{"v": 3}\n'), ('app.ts', 'line one BOTH\nline two\nline three\n')):
            (self.wt / name).write_text(text)
        git(self.wt, 'add', '-A')
        git(self.wt, 'commit', '-q', '-m', 'Merge origin/main, resolved')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 13, r.stderr)
        self.assertIn(c3[:9], r.stderr)
        self.assertNotIn(c1[:9], r.stderr)
        self.assertNotIn(c2[:9], r.stderr)
        self.assertScratchGone()

    def test_a_single_generated_only_replay_conflict_is_admitted(self):
        c1 = self.commit({SNAP_A: '{"v": 2}\n'}, f'feat({BEAN}): snapshot one')
        self.main_commit({SNAP_A: '{"v": 1}\n'})
        git(self.wt, 'fetch', '-q', 'origin', 'main')
        git(self.wt, 'merge', '-q', 'origin/main', check=False)
        (self.wt / SNAP_A).write_text('{"v": 2}\n')
        git(self.wt, 'add', '-A')
        git(self.wt, 'commit', '-q', '-m', 'Merge origin/main, resolved')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_failing_scratch_worktree_is_23_and_nothing_is_pushed(self):
        self.own()
        r = self.run_land(FAIL_REPLAY_WORKTREE=1)
        self.assertEqual(r.returncode, 23, r.stderr)
        self.assertNothingStarted(r)
        self.assertScratchGone()

    def test_the_selection_is_the_landers_own_unlanded_helper_from_origin_main(self):
        self.own()
        self.assertEqual(self.run_land().returncode, 0)
        calls = self.calls()
        self.assertIn('archive origin/main tools/herdr-fleet/lib', calls)
        unlanded = [l for l in calls.splitlines() if l.startswith('python3 ') and 'fleet_batch_atoms.py unlanded' in l]
        self.assertEqual(len(unlanded), 1, calls)
        # the helper is the scratch copy taken from origin/main, never this repository's (stale) factory-branch copy
        self.assertNotIn(str(REAL_LIB), unlanded[0])
        self.assertNotIn(str(self.wt / 'tools'), unlanded[0])
        self.assertIn('/main/tools/herdr-fleet/lib/fleet_batch_atoms.py', unlanded[0])


class StackedBase(CriticalReceipts):
    """Unit D: factory-land refuses exit 15 when an unlanded tooling commit names a different bean."""

    def make_entries(self, commits):
        """Build (sha, subject, [paths]) entries from commit SHAs in the worktree."""
        entries = []
        for c in commits:
            subject = git(self.wt, 'log', '-1', '--format=%s', c)
            paths = git(self.wt, 'show', '--name-only', '--format=', c).splitlines()
            entries.append((c, subject, paths))
        return entries

    def test_stacked_commits_refuses_foreign_bean_tooling_commit(self):
        sha = self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): unrelated bean')
        entries = self.make_entries([sha])
        verdict, offenders = flp.stacked_commits('app4-aaaa', entries)
        self.assertEqual(verdict, 'refused')
        self.assertEqual(len(offenders), 1)

    def test_stacked_commits_admits_own_bean_tooling_commit(self):
        sha = self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, f'feat({BEAN}): our change')
        entries = self.make_entries([sha])
        verdict, offenders = flp.stacked_commits(BEAN, entries)
        self.assertEqual(verdict, 'admitted')
        self.assertEqual(offenders, [])

    def test_stacked_commits_admits_own_bean_mentioning_another_bean(self):
        sha = self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, f'fix({BEAN}): follow up on app4-j19o')
        entries = self.make_entries([sha])
        verdict, offenders = flp.stacked_commits(BEAN, entries)
        self.assertEqual(verdict, 'admitted')
        self.assertEqual(offenders, [])

    def test_stacked_commits_admits_non_tooling_foreign_bean_commit(self):
        sha = self.commit({'app.ts': '1\n'}, 'fix(app4-zzzz): unrelated bean')
        entries = self.make_entries([sha])
        verdict, offenders = flp.stacked_commits(BEAN, entries)
        self.assertEqual(verdict, 'admitted')
        self.assertEqual(offenders, [])

    def test_stacked_commits_empty_is_admitted(self):
        verdict, offenders = flp.stacked_commits(BEAN, [])
        self.assertEqual(verdict, 'admitted')
        self.assertEqual(offenders, [])

    def test_stack_policy_subcommand_admitted(self):
        sha = self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, f'feat({BEAN}): ours')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_stack_policy_subcommand_refused(self):
        sha = self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): foreign')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 15, r.stderr)
        self.assertIn('stacked on unlanded factory commit(s)', r.stderr)
        self.assertNothingStarted(r)

    def test_stack_policy_with_zero_commit_args_prints_admitted(self):
        r = subprocess.run([sys.executable, str(REAL_LIB / 'factory_land_policy.py'), 'stack', BEAN, str(self.wt)],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, 'VERDICT admitted\n'))

    def test_a_bean_named_tooling_commit_that_mentions_another_bean_is_admitted_by_land(self):
        self.own({'tools/herdr-fleet/lib/x.py': '1\n'}, f'fix({BEAN}): follow up on app4-j19o')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_policy_crash_prints_the_policy_diagnostic(self):
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): foreign')
        self.receipt()
        r = self.run_land(CRASH_PY='factory_land_policy.py stack')
        self.assertEqual(r.returncode, 23, r.stderr)
        self.assertIn('policy-stack-boom', r.stderr)

    def test_a_policy_verdict_over_the_pipe_buffer_is_still_read(self):
        # more than 64 KiB of output after the verdict line must not trip pipefail (exit 28)
        self.own({'tools/herdr-fleet/lib/x.py': '1\n'})
        r = self.run_land(ECHO_PY='factory_land_policy.py stack', ECHO_PY_OUT='VERDICT admitted\n' + 'x' * 200000)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_unexpected_policy_output_is_exit_23_not_15_and_not_admitted(self):
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): foreign')
        self.receipt()
        r = self.run_land(ECHO_PY='factory_land_policy.py stack', ECHO_PY_OUT='something else')
        self.assertEqual(r.returncode, 23, r.stderr)
        self.assertNothingStarted(r)

    def test_a_foreign_commit_already_on_main_is_not_refused_15(self):
        # the same patch is already on origin/main under another sha (git cherry '-'): it is not in the unlanded set,
        # so D0 never judges it. Without the main commit the identical wt commit is refused 15 (the must-fire test).
        self.main_commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): landed elsewhere')
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): landed under another sha')
        self.commit({'mine.ts': '1\n'}, f'feat({BEAN}): mine')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('stacked on unlanded', r.stderr)

    def test_a_foreign_commit_outside_tools_herdr_fleet_is_not_15(self):
        # foreign commit NOT under tools/herdr-fleet/: D0 skips it, D1 sees own bean subject and exits 10
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, f'feat({BEAN}): our tooling')
        self.commit({'backend/src/app.ts': '1\n'}, 'fix(app4-zzzz): foreign product change')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertNotIn('stacked on unlanded', r.stderr)

    def test_a_merge_commit_is_ignored(self):
        # merge brings in own-bean tooling content on a side branch; D0 admits it, no foreign bean offender
        base = self.tip
        branch = git(self.wt, 'rev-parse', '--abbrev-ref', 'HEAD')
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, f'feat({BEAN}): side')
        git(self.wt, 'checkout', '-q', '-b', 'second', base)
        self.commit({'tools/herdr-fleet/lib/y.py': '1\n'}, f'feat({BEAN}): other side')
        git(self.wt, 'checkout', '-q', branch)
        git(self.wt, 'merge', '-q', '--no-ff', '-m', 'Merge app4-zzzz into the work branch', 'second')
        self.receipt()
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('stacked on unlanded', r.stderr)

    def test_a_policy_helper_crash_is_exit_23_not_15(self):
        self.commit({'tools/herdr-fleet/lib/x.py': '1\n'}, 'fix(app4-zzzz): foreign')
        self.receipt()
        r = self.run_land(FAIL_PY='factory_land_policy.py stack')
        self.assertEqual(r.returncode, 23, r.stderr)
        self.assertNotEqual(r.returncode, 15)


if __name__ == '__main__':
    unittest.main()
