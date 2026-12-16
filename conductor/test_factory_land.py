#!/usr/bin/env python3
"""factory-land refuses and fails loudly: every shell failure is a must-fire case (rule: shell-no-hidden-failures).

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_land.py
"""
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'bin' / 'factory-land'
TIP = 'c' * 40
OTHER = 'd' * 40


def shim(directory, name, body):
    path = Path(directory) / name
    path.write_text('#!/bin/bash\n' + body + '\n')
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class Land(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.log = root / 'calls.log'
        self.worktrees = root / 'worktrees'
        self.reports = root / 'reports'
        self.reports.mkdir()
        (self.worktrees / 'app4-aaaa-coder-kilo-free').mkdir(parents=True)
        shim(self.bin, 'git', f'echo "git $*" >> {self.log}\n[ "$3" = rev-parse ] && echo {TIP}\n[ "$3" = ls-remote ] && [ -n "${{REMOTE_SHA:-}}" ] && printf "%s\\trefs/heads/x\\n" "$REMOTE_SHA"\nexit 0')
        shim(self.bin, 'beans', 'echo \'[{"title": "Warehouse residual: something"}]\'')
        shim(self.bin, 'scp', f'echo "scp $*" >> {self.log}')
        shim(self.bin, 'ssh', f'echo "ssh $*" >> {self.log}')

    def receipt(self, who, tip=TIP, verdict='APPROVE'):
        (self.reports / f'factory-{who}-reviewer-review-app4-aaaa-by-codex-coder.md').write_text(
            f'summary\n\nREVIEWED: {tip}\nVERDICT: {verdict}\n')

    def run_land(self, bean='app4-aaaa', remote_sha=''):
        env = dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}', FACTORY_REPORTS=str(self.reports),
                   FACTORY_WORKTREES=str(self.worktrees), HOME=self.tmp.name, REMOTE_SHA=remote_sha)
        return subprocess.run(['bash', str(SCRIPT), bean], capture_output=True, text=True, env=env)

    def calls(self):
        return self.log.read_text() if self.log.exists() else ''

    def test_a_ready_bean_is_pushed_copied_and_registered(self):
        self.receipt('opus')
        self.receipt('sol')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.calls()
        self.assertIn('push -q origin HEAD:refs/heads/fleet/rex-codex-coder-aaaa', calls)
        self.assertIn('scp', calls)
        self.assertIn('fleet-land.sh app4-aaaa fleet/rex-codex-coder-aaaa', calls)

    def test_a_new_branch_is_pushed_without_force(self):
        self.receipt('opus')
        self.assertEqual(self.run_land().returncode, 0)
        self.assertNotIn('force-with-lease', self.calls())

    def test_a_rewritten_branch_is_pushed_with_a_lease_pinned_to_the_remote_sha(self):
        # a re-cut rewrites history: the plain push is rejected, so the push carries a lease on the exact remote sha
        self.receipt('opus')
        r = self.run_land(remote_sha=OTHER)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f'--force-with-lease=refs/heads/fleet/rex-codex-coder-aaaa:{OTHER}', self.calls())

    def test_a_branch_already_at_the_tip_is_pushed_without_force(self):
        self.receipt('opus')
        self.assertEqual(self.run_land(remote_sha=TIP).returncode, 0)
        self.assertNotIn('force-with-lease', self.calls())

    def test_a_failing_ls_remote_stops_the_script(self):
        self.receipt('opus')
        shim(self.bin, 'git', f'[ "$3" = rev-parse ] && echo {TIP} && exit 0\n[ "$3" = ls-remote ] && exit 6\nexit 0')
        self.assertEqual(self.run_land().returncode, 6)

    def test_no_worktree_is_refused_with_status_2(self):
        r = self.run_land('app4-zzzz')
        self.assertEqual(r.returncode, 2)
        self.assertIn('no coder worktree', r.stderr)

    def test_no_receipt_is_refused_and_nothing_is_pushed(self):
        r = self.run_land()
        self.assertEqual(r.returncode, 3)
        self.assertNotIn('push', self.calls())

    def test_a_receipt_for_another_tip_is_refused_and_nothing_is_pushed(self):
        self.receipt('opus', tip=OTHER)
        r = self.run_land()
        self.assertEqual(r.returncode, 3)
        self.assertIn('restamp', r.stderr)
        self.assertNotIn('push', self.calls())

    def test_a_changes_receipt_is_refused(self):
        self.receipt('opus')
        self.receipt('sol', verdict='CHANGES')
        self.assertEqual(self.run_land().returncode, 3)

    def test_a_failing_scp_fails_the_script_instead_of_reading_as_success(self):
        self.receipt('opus')
        shim(self.bin, 'scp', 'exit 7')
        r = self.run_land()
        self.assertEqual(r.returncode, 7)
        self.assertNotIn('fleet-land.sh', self.calls())

    def test_a_failing_ssh_fails_the_script(self):
        self.receipt('opus')
        shim(self.bin, 'ssh', 'exit 255')
        self.assertEqual(self.run_land().returncode, 255)

    def test_a_failing_push_stops_before_anything_is_copied(self):
        self.receipt('opus')
        shim(self.bin, 'git', f'[ "$3" = rev-parse ] && echo {TIP} && exit 0\nexit 9')
        r = self.run_land()
        self.assertEqual(r.returncode, 9)
        self.assertNotIn('scp', self.calls())

    def test_an_unreadable_bean_title_is_a_warning_not_a_silent_blank(self):
        self.receipt('opus')
        shim(self.bin, 'beans', 'exit 3')
        r = self.run_land()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('warning', r.stderr)


if __name__ == '__main__':
    unittest.main()
