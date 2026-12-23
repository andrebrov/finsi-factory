#!/usr/bin/env python3
"""app4-eepa: the factory's board.json, in the shape of the MacBook's App4 Landing Board page.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_board_data.py
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import factory_board_data as fd  # noqa: E402


def bean(id, status='todo', type='task', priority='normal', title=None, parent='', updated='2026-12-12T00:00:00Z'):
    return {'id': id, 'title': title or f'Title of {id}', 'status': status, 'type': type, 'priority': priority,
            'parent': parent, 'updated_at': updated}


class Team:
    """A team directory plus its record, in a temp tree."""

    def __init__(self, root, bean_id, files=(), parked=False, roles=('spec-sonnet', 'coder-pi-qwen'), needs='', verdicts=None):
        self.dir = Path(root) / bean_id
        self.dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            (self.dir / name).write_text('x')
        for name, text in (verdicts or {}).items():
            (self.dir / name).write_text(text)
        if needs:
            (self.dir / 'needs-you.md').write_text(needs)
        self.record = {'bean': bean_id, 'parked': parked, 'session': None,
                       'members': [f'{bean_id}-{r}' for r in roles], 'roster': ''}


class Lanes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.beans = [bean('app4-aaaa', priority='high'), bean('app4-bbbb'), bean('app4-cccc'), bean('app4-dddd'), bean('app4-eeee'),
                      bean('app4-ffff', status='draft'), bean('app4-gggg', type='epic'), bean('app4-hhhh', status='completed')]

    def build(self, teams, **over):
        records = {t.record['bean']: t.record for t in teams}
        stages = {t.record['bean']: fd.stage_of(t.dir) for t in teams}
        over.setdefault('box', {'ok': True, 'ready': {}, 'svc': 'inactive', 'status': []})
        return fd.build_board(self.beans, records, {b: self.root / b for b in records}, stages, seats=[], main='abc1234',
                              now=1000.0, **over)

    def test_a_team_in_spec_or_coding_is_building(self):
        board = self.build([Team(self.root, 'app4-aaaa', ['requirements.md']),
                            Team(self.root, 'app4-bbbb', ['requirements.md', 'stage1.done', 'prompt-coder-03.md'])])
        self.assertEqual([c['id'] for c in board['building']], ['app4-aaaa', 'app4-bbbb'])
        self.assertEqual(board['building'][0]['title'], 'Title of app4-aaaa')
        self.assertEqual(board['building'][0]['priority'], 'high')

    def test_a_team_past_the_coder_is_in_review_with_its_verdicts(self):
        t = Team(self.root, 'app4-cccc', ['stage3.done'],
                 verdicts={'review-code-opus.md': 'VERDICT: APPROVE\nok', 'review-code-sol.md': 'VERDICT: CHANGES\nfix'})
        board = self.build([t])
        self.assertEqual(board['review'][0]['id'], 'app4-cccc')
        self.assertEqual(board['review'][0]['verdict'], 'CHANGES')
        self.assertEqual(board['review'][0]['state'], 'current')

    def test_two_approvals_make_an_approve_verdict(self):
        t = Team(self.root, 'app4-cccc', ['stage3.done'],
                 verdicts={'review-code-opus.md': 'VERDICT: APPROVE', 'review-code-sol.md': 'VERDICT: APPROVE'})
        self.assertEqual(self.build([t])['review'][0]['verdict'], 'APPROVE')

    def test_no_verdict_yet_is_an_empty_verdict_so_the_page_says_a_reviewer_must_write_one(self):
        t = Team(self.root, 'app4-cccc', ['stage3.done'])
        self.assertEqual(self.build([t])['review'][0]['verdict'], '')

    def test_a_single_carbon_approve_is_not_an_approve(self):
        t = Team(self.root, 'app4-cccc', ['stage3.done'], verdicts={'review-code-carbon.md': 'VERDICT: APPROVE'})
        self.assertEqual(self.build([t])['review'][0]['verdict'], '')

    def test_the_second_rounds_verdict_replaces_the_first(self):
        t = Team(self.root, 'app4-cccc', ['stage3.done'],
                 verdicts={'review-code-sol.md': 'VERDICT: CHANGES', 'review-code-sol-r2.md': 'VERDICT: APPROVE',
                           'review-code-opus.md': 'VERDICT: APPROVE'})
        self.assertEqual(self.build([t])['review'][0]['verdict'], 'APPROVE')

    def test_local_ready_marker_is_not_a_lander_registration(self):
        t = Team(self.root, 'app4-dddd', ['ready.md'], parked=True)
        board = self.build([t])
        self.assertEqual(board['ready'], [])
        self.assertEqual([c['id'] for c in board['local_ready']], ['app4-dddd'])

    def test_founder_hold_takes_precedence_over_local_ready(self):
        t = Team(self.root, 'app4-dddd', ['ready.md'], parked=True)
        (t.dir / 'FOUNDER-PENDING-lander-gate.md').write_text('Await lead resolution')
        board = self.build([t])
        self.assertEqual(board['local_ready'], [])
        self.assertEqual(board['local_waiting'][0]['why'], 'Await lead resolution')

    def test_local_ready_distinguishes_running_registration_and_stale_marker(self):
        stale = Team(self.root, 'app4-dddd', ['ready.md'], parked=True)
        stale.record['tip'] = 'a' * 40
        running = Team(self.root, 'app4-eeee', ['ready.md'], parked=True)
        running.record.update(tip='b' * 40, registering=True)
        board = self.build([stale, running])
        self.assertIn('differs from READY marker', board['local_ready'][0]['why'])
        self.assertIn('Native registration running', board['local_ready'][1]['why'])

    def test_actual_remote_registrations_override_local_markers_and_include_other_fleets(self):
        t = Team(self.root, 'app4-dddd', ['ready.md'], parked=True)
        box = {'ok': True, 'svc': 'activating', 'status': ['GATING:', '  app4-dddd--record'], 'ready': {
            'app4-dddd--record': {'bean': 'app4-dddd', 'tip': '123456789abc', 'fleet': 'rex'},
            'app4-cccc--record': {'bean': 'app4-cccc', 'tip': 'abcdef012345', 'fleet': 'herdr', 'held_tip': 'abcdef012345', 'held_reason': 'native failure'}}}
        board = self.build([t], box=box)
        self.assertEqual([(c['id'], c['tip'], c['gating']) for c in board['ready']], [('app4-dddd', '123456789', True)])
        self.assertEqual([(c['id'], c['tip'], c['why']) for c in board['held']], [('app4-cccc', 'abcdef012', 'native failure')])
        self.assertEqual(board['local_ready'], [])

    def test_old_hold_does_not_hold_a_new_registered_tip(self):
        box = {'ok': True, 'ready': {'app4-dddd--record': {'tip': 'abcdef012345', 'held_tip': 'old-tip', 'held_reason': 'old failure'}}}
        board = self.build([], box=box)
        self.assertEqual([c['id'] for c in board['ready']], ['app4-dddd'])
        self.assertEqual(board['held'], [])

    def test_unavailable_lander_preserves_local_pending_work(self):
        board = self.build([Team(self.root, 'app4-dddd', ['ready.md'], parked=True)], box=None)
        self.assertFalse(board['box_ok'])
        self.assertTrue(board['stale'])
        self.assertEqual(board['sources']['lander']['status'], 'unavailable')
        self.assertEqual([c['id'] for c in board['local_ready']], ['app4-dddd'])

    def test_a_ready_team_whose_commit_is_on_main_is_landed_not_ready(self):
        t = Team(self.root, 'app4-dddd', ['ready.md'], parked=True)
        board = self.build([t], landed={'app4-dddd': {'sha': 'c48832bc2b', 'at': 900}})
        self.assertEqual(board['ready'], [])
        self.assertEqual([(c['id'], c['sha'], c['at']) for c in board['landed']], [('app4-dddd', 'c48832bc2b', 900)])

    def test_a_landing_by_another_fleet_is_on_the_board_too(self):
        board = self.build([], landed={'app4-bbbb': {'sha': 'abc', 'at': 5}})
        self.assertEqual([c['id'] for c in board['landed']], ['app4-bbbb'])

    def test_a_landed_bean_that_production_already_runs_is_marked_deployed(self):
        board = self.build([], landed={'app4-bbbb': {'sha': 'a', 'at': 5, 'deployed': True},
                                       'app4-cccc': {'sha': 'b', 'at': 6, 'deployed': False}})
        by_id = {c['id']: c for c in board['landed']}
        self.assertTrue(by_id['app4-bbbb']['deployed'])
        self.assertFalse(by_id['app4-cccc']['deployed'])

    def test_a_team_that_needs_the_founder_is_held_with_its_reason(self):
        t = Team(self.root, 'app4-eeee', needs='# app4-eeee needs the founder: sink threading touches 45 files\n\nmore')
        board = self.build([t])
        self.assertEqual(board['held'], [])
        self.assertEqual(board['local_waiting'][0]['id'], 'app4-eeee')
        self.assertIn('sink threading touches 45 files', board['local_waiting'][0]['why'])
        self.assertNotIn('# ', board['local_waiting'][0]['why'])

    def test_a_bean_with_a_team_is_not_also_in_the_backlog(self):
        board = self.build([Team(self.root, 'app4-aaaa', ['requirements.md'])])
        self.assertNotIn('app4-aaaa', [c['id'] for c in board['backlog']])
        self.assertIn('app4-bbbb', [c['id'] for c in board['backlog']])

    def test_backlog_is_todo_work_highest_priority_first_without_epics_or_completed_beans(self):
        board = self.build([])
        ids = [c['id'] for c in board['backlog']]
        self.assertEqual(ids[0], 'app4-aaaa')
        self.assertNotIn('app4-gggg', ids)
        self.assertNotIn('app4-hhhh', ids)
        self.assertNotIn('app4-ffff', ids)

    def test_drafts_are_listed_separately(self):
        self.assertEqual([c['id'] for c in self.build([])['draft']], ['app4-ffff'])

    def test_nothing_has_landed_and_the_page_is_told_so(self):
        board = self.build([])
        self.assertEqual(board['landed'], [])
        self.assertIn('lander', board)
        self.assertTrue(board['lander']['state'])

    def test_the_header_facts_the_page_reads_are_all_present(self):
        board = self.build([])
        for key in ('backlog', 'draft', 'building', 'review', 'ready', 'held', 'landed', 'seats', 'generated', 'box_ok', 'main',
                    'prod', 'main_ahead', 'lander', 'limits', 'sources', 'took', 'error', 'stale', 'live'):
            self.assertIn(key, board)
        self.assertEqual(board['main'], 'abc1234')
        self.assertEqual(board['generated'], 1000.0)
        self.assertTrue(board['live'])
        self.assertFalse(board['stale'])

    def test_cards_carry_the_fields_every_lane_template_reads(self):
        board = self.build([Team(self.root, 'app4-aaaa', ['requirements.md']),
                            Team(self.root, 'app4-cccc', ['stage3.done']), Team(self.root, 'app4-dddd', ['ready.md'], parked=True),
                            Team(self.root, 'app4-eeee', needs='# needs')])
        for lane in ('building', 'review', 'local_ready', 'local_waiting'):
            card = board[lane][0]
            for key in ('id', 'title', 'priority', 'fleet', 'seat'):
                self.assertIn(key, card, f'{lane} card lacks {key}')
        for key in ('reviewer', 'verdict', 'at', 'state', 'tip', 'reviewed', 'check_age_seconds'):
            self.assertIn(key, board['review'][0])
        self.assertIn('why', board['local_ready'][0])
        self.assertIn('why', board['local_waiting'][0])

    def test_an_unreadable_beans_source_is_reported_not_zeroed(self):
        records = {}
        board = fd.build_board(None, records, {}, {}, seats=[], main='abc1234', now=1.0)
        self.assertEqual(board['sources']['beans']['status'], 'unavailable')
        self.assertTrue(board['stale'])

    def test_seats_are_reported_in_the_pages_shape(self):
        seats = [{'name': 'app4-aaaa-coder-pi-qwen', 'kind': 'pi', 'state': 'working', 'bean': 'app4-aaaa'}]
        board = fd.build_board(self.beans, {}, {}, {}, seats=seats, main='m', now=1.0)
        self.assertEqual(board['seats'][0], {'name': 'app4-aaaa-coder-pi-qwen', 'harness': 'pi', 'status': 'working',
                                             'bean': 'app4-aaaa', 'branch': ''})


class Stage(unittest.TestCase):
    def test_stage_of_matches_the_boards_own_stage_logic(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fd.stage_of(Path(tmp)), 'starting')
            (Path(tmp) / 'ready.md').write_text('READY')
            self.assertEqual(fd.stage_of(Path(tmp)), 'ready')

class Site(unittest.TestCase):
    def test_write_site_writes_the_page_and_the_three_json_files_the_page_fetches(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            snap = {'beans': [bean('app4-aaaa')], 'seats': [], 'teams': {'app4-aaaa': {'session': None, 'parked': False,
                    'members': ['app4-aaaa-coder-pi-qwen'], 'stage': 'coding'}}}
            fd.write_site(snap, Path(tmp), Path(tmp) / 'teams', main='abc', now=5.0)
            for name in ('index.html', 'board.json', 'usage.json', 'asks.json'):
                self.assertTrue((Path(tmp) / name).is_file(), name)
            board = json.loads((Path(tmp) / 'board.json').read_text())
            self.assertEqual(board['building'][0]['id'], 'app4-aaaa')
            self.assertIn('App4 Landing Board', (Path(tmp) / 'index.html').read_text())
            self.assertEqual(json.loads((Path(tmp) / 'asks.json').read_text())['asks'], [])
            self.assertEqual(json.loads((Path(tmp) / 'usage.json').read_text())['tasks'], [])


if __name__ == '__main__':
    unittest.main()
