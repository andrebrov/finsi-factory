#!/usr/bin/env python3
"""app4-eepa: the milestone watcher fires on genuinely new files only.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_team_milestones.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import team_milestones as tm  # noqa: E402


class Milestones(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def put(self, bean, name, text='x', mtime=None):
        d = self.root / f'app4-{bean}'
        d.mkdir(exist_ok=True)
        p = d / name
        p.write_text(text)
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def test_files_that_exist_at_the_start_are_not_news(self):
        self.put('aaaa', 'ready.md')
        base = tm.snapshot(str(self.root))
        self.assertEqual(tm.changed(base, tm.snapshot(str(self.root))), [])

    def test_a_new_milestone_is_reported(self):
        base = tm.snapshot(str(self.root))
        p = self.put('aaaa', 'stage3.done')
        self.assertEqual(tm.changed(base, tm.snapshot(str(self.root))), [str(p)])

    def test_a_rewritten_milestone_is_reported_again(self):
        p = self.put('aaaa', 'needs-you.md', mtime=1000)
        base = tm.snapshot(str(self.root))
        self.put('aaaa', 'needs-you.md', 'changed', mtime=2000)
        self.assertEqual(tm.changed(base, tm.snapshot(str(self.root))), [str(p)])

    def test_other_files_in_a_team_directory_are_ignored(self):
        base = tm.snapshot(str(self.root))
        self.put('aaaa', 'notes.md')
        self.put('aaaa', 'decisions.md')
        self.assertEqual(tm.changed(base, tm.snapshot(str(self.root))), [])

    def test_the_description_names_the_team_and_the_first_line(self):
        p = self.put('aaaa', 'review-code-sol.md', 'VERDICT: APPROVE\nmore')
        self.assertEqual(tm.describe(str(p)), 'app4-aaaa review-code-sol.md: VERDICT: APPROVE')

    def test_watch_returns_true_and_prints_when_a_milestone_appears(self):
        printed, ticks = [], iter(range(0, 1000))
        def sleep(_):
            self.put('bbbb', 'ready.md', 'READY')
        found = tm.watch(str(self.root), 100, poll=1, clock=lambda: next(ticks), sleep=sleep, out=printed.append)
        self.assertTrue(found)
        self.assertEqual(printed, ['app4-bbbb ready.md: READY'])

    def test_watch_gives_up_at_the_end_of_the_window(self):
        printed, ticks = [], iter(range(0, 1000, 10))
        found = tm.watch(str(self.root), 30, poll=1, clock=lambda: next(ticks), sleep=lambda _: None, out=printed.append)
        self.assertFalse(found)
        self.assertEqual(printed, ['no new milestone in the window'])


if __name__ == '__main__':
    unittest.main()
