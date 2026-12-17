#!/usr/bin/env python3
"""factory-land refuses and fails loudly: every shell failure is a must-fire case (rule: shell-no-hidden-failures).

The tests build REAL git repositories (a bare origin, a coder worktree cloned from it) and put shims in front of git,
scp, ssh, node and beans: git passes through but logs every call and can be made to fail per subcommand, so a tool
failure and a content refusal are told apart by exit code.

Exit codes (app4-c4uj): 0 started; 10 subject, 11 held migration, 12 pin, 13 replay conflict, 14 merge-tree conflict
(deterministic refusals: the conductor spends the tip); every other value is transient (2, 3, 4, 20-28).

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
        for name in ('prepush-bun-contract-layout.json', 'prepush-bun-contract-storage.mjs'):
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
        shim(self.bin, 'beans', 'echo \'[{"title": "Warehouse residual: something"}]\'')
        shim(self.bin, 'scp', f'echo "scp $*" >> {self.log}\nexit "${{SCP_RC:-0}}"')
        shim(self.bin, 'ssh', f'''echo "ssh $*" >> {self.log}
case "$*" in
  *held-migrations*) if [ "${{HELD_RC:-0}}" != 0 ]; then exit "$HELD_RC"; fi; cat {self.held}; exit 0;;
esac
exit "${{SSH_RC:-0}}"''')
        shim(self.bin, 'node', f'echo "node cwd=$(pwd -P) head=$(git rev-parse HEAD) args=$*" >> {self.log}\nexit "${{NODE_RC:-0}}"')
        shim(self.bin, 'python3', f'''echo "python3 $*" >> {self.log}
if [ -n "${{FAIL_PY:-}}" ] && [[ "$*" == *"$FAIL_PY"* ]]; then exit 1; fi
exec {sys.executable} "$@"''')

    # --- builders ---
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
        env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin', FACTORY_REPORTS=str(self.reports),
                   FACTORY_WORKTREES=str(self.worktrees), HOME=self.tmp.name, TMPDIR=str(self.scratch_tmp))
        env.update({k: str(v) for k, v in env_extra.items()})
        return subprocess.run(['bash', str(SCRIPT), bean, *args], capture_output=True, text=True, env=env)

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
        self.assertNotIn(r.returncode, (10, 11, 12, 13, 14) if expected >= 20 else ())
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
        for tool, expected in (('tail', 28), ('cat', 28), ('mktemp', 28), ('grep', 28), ('tar', 23)):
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
        self.assertNotIn('ssh', self.calls())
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


class HeldMigrations(LandBase):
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


class MigrationInventory(LandBase):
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


if __name__ == '__main__':
    unittest.main()
