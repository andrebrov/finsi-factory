#!/usr/bin/env python3
"""The conductor's decisions, as pure functions.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_conductor.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import factory_conductor as fc  # noqa: E402

TIP = 'a' * 40
OLD = 'b' * 40


def receipt(tip, verdict):
    return f'summary\n\nREVIEWED: {tip}\nVERDICT: {verdict}\n'


class KeepFull(unittest.TestCase):
    def test_parked_teams_do_not_count_as_live(self):
        self.assertEqual(fc.live_team_count([{'parked': True}, {'parked': False}, {}]), 2)

    def test_a_free_slot_starts_the_first_queued_bean(self):
        self.assertEqual(fc.next_to_start(4, ['app4-aaaa', 'app4-bbbb'], lambda b: False), 'app4-aaaa')

    def test_a_full_fleet_starts_nothing(self):
        self.assertIsNone(fc.next_to_start(7, ['app4-aaaa'], lambda b: False))

    def test_a_bean_that_already_has_a_team_is_skipped_not_restarted(self):
        self.assertEqual(fc.next_to_start(3, ['app4-aaaa', 'app4-bbbb'], lambda b: b == 'app4-aaaa'), 'app4-bbbb')

    def test_an_empty_queue_starts_nothing(self):
        self.assertIsNone(fc.next_to_start(1, [], lambda b: False))

    def test_refill_takes_unblocked_bigquery_beans_high_priority_first(self):
        beans = [
            {'id': 'app4-n001', 'title': 'Warehouse residual: x', 'priority': 'normal'},
            {'id': 'app4-h001', 'title': 'Ads warehouse: guard y', 'priority': 'high'},
            {'id': 'app4-f001', 'title': 'FOUNDER: native writer account', 'priority': 'high'},
            {'id': 'app4-t001', 'title': 'Native warehouse z', 'priority': 'high', 'tags': ['awaiting-founder']},
            {'id': 'app4-o001', 'title': 'Unrelated page redesign', 'priority': 'high'},
            {'id': 'app4-k001', 'title': 'Warehouse blocked one', 'priority': 'high'},
            {'id': 'app4-l001', 'title': 'Warehouse already landed', 'priority': 'high'},
            {'id': 'app4-g001', 'title': 'Warehouse has a team', 'priority': 'high'},
        ]
        got = fc.refill_candidates(beans, taken={'app4-g001'}, landed={'app4-l001'},
                                   blocked_by_open=lambda b: b['id'] == 'app4-k001')
        self.assertEqual(got, ['app4-h001', 'app4-n001'])


class Land(unittest.TestCase):
    def test_a_receipt_names_its_exact_tip(self):
        self.assertEqual(fc.receipt_verdict(receipt(TIP, 'APPROVE'), TIP), 'APPROVE')
        self.assertEqual(fc.receipt_verdict(receipt(TIP, 'CHANGES'), TIP), 'CHANGES')

    def test_a_receipt_for_another_tip_counts_for_nothing(self):
        self.assertIsNone(fc.receipt_verdict(receipt(OLD, 'APPROVE'), TIP))

    def test_a_malformed_receipt_counts_for_nothing(self):
        self.assertIsNone(fc.receipt_verdict('VERDICT: APPROVE\n', TIP))
        self.assertIsNone(fc.receipt_verdict(f'REVIEWED: {TIP}\nVERDICT: MAYBE\n', TIP))
        self.assertIsNone(fc.receipt_verdict('', TIP))

    def test_both_needed_reviewers_must_approve_at_the_tip(self):
        r = {'opus': receipt(TIP, 'APPROVE'), 'sol': receipt(TIP, 'APPROVE')}
        self.assertTrue(fc.ready_to_land(r, TIP, ['opus', 'sol']))

    def test_one_stale_receipt_blocks_a_two_reviewer_bean(self):
        r = {'opus': receipt(TIP, 'APPROVE'), 'sol': receipt(OLD, 'APPROVE')}
        self.assertFalse(fc.ready_to_land(r, TIP, ['opus', 'sol']))

    def test_a_missing_receipt_blocks(self):
        self.assertFalse(fc.ready_to_land({'opus': receipt(TIP, 'APPROVE'), 'sol': None}, TIP, ['opus', 'sol']))

    def test_a_simple_bean_needs_only_the_one_named_reviewer(self):
        self.assertTrue(fc.ready_to_land({'opus': receipt(TIP, 'APPROVE')}, TIP, ['opus']))

    def test_a_changes_receipt_at_the_tip_blocks_even_an_unneeded_reviewer(self):
        r = {'opus': receipt(TIP, 'APPROVE'), 'sol': receipt(TIP, 'CHANGES')}
        self.assertFalse(fc.ready_to_land(r, TIP, ['opus']))

    def test_no_needed_reviewer_never_lands(self):
        self.assertFalse(fc.ready_to_land({'opus': receipt(TIP, 'APPROVE')}, TIP, []))

    def test_land_registers_a_ready_bean_once_the_lander_is_idle(self):
        r = {'opus': receipt(TIP, 'APPROVE')}
        self.assertEqual(fc.land_action('app4-aaaa', TIP, r, ['opus'], on_main=False, registered=False, lander_busy=False), 'register')

    def test_land_waits_while_the_lander_is_busy_or_already_holds_the_bean(self):
        r = {'opus': receipt(TIP, 'APPROVE')}
        self.assertIsNone(fc.land_action('app4-aaaa', TIP, r, ['opus'], False, False, True))
        self.assertIsNone(fc.land_action('app4-aaaa', TIP, r, ['opus'], False, True, False))

    def test_land_dissolves_a_bean_that_reached_main(self):
        self.assertEqual(fc.land_action('app4-aaaa', TIP, {}, ['opus'], True, True, False), 'dissolve')


class Release(unittest.TestCase):
    T = 1_000_000

    def act(self, **over):
        args = dict(now=self.T, prod='p', main='m', undeployed=['c1'], pending_migrations=[], state={}, stop_mails=[])
        args.update(over)
        return fc.release_action(**args)

    def test_nothing_to_ship_is_idle(self):
        self.assertEqual(self.act(undeployed=[]), 'idle')
        self.assertEqual(self.act(prod='m'), 'idle')

    def test_an_unapplied_migration_holds_the_release(self):
        self.assertEqual(self.act(pending_migrations=[1302, 1301]), 'hold:migrations 1301,1302')

    def test_with_no_plan_the_first_step_is_to_plan(self):
        self.assertEqual(self.act(), 'plan')

    def test_a_fresh_plan_waits(self):
        self.assertEqual(self.act(state={'plan': {'sha': 'm', 'at': self.T - 60}}), 'wait')

    def test_a_plan_past_the_wait_with_no_stop_releases(self):
        self.assertEqual(self.act(state={'plan': {'sha': 'm', 'at': self.T - fc.RELEASE_WAIT_SECONDS - 1}}), 'release')

    def test_a_stop_mail_from_the_lead_holds_it(self):
        state = {'plan': {'sha': 'm', 'at': self.T - fc.RELEASE_WAIT_SECONDS - 1}}
        self.assertEqual(self.act(state=state, stop_mails=['please wait, I am releasing myself']),
                         'hold:the lead asked to wait')

    def test_an_unrelated_mail_does_not_hold(self):
        state = {'plan': {'sha': 'm', 'at': self.T - fc.RELEASE_WAIT_SECONDS - 1}}
        self.assertEqual(self.act(state=state, stop_mails=['2pns landed, thanks']), 'release')

    def test_a_stale_plan_is_replanned(self):
        self.assertEqual(self.act(state={'plan': {'sha': 'm', 'at': self.T - fc.PLAN_STALE_SECONDS - 1}}), 'plan')

    def test_a_release_in_the_last_two_hours_does_not_plan_again(self):
        self.assertEqual(self.act(state={'last_release_at': self.T - 60}), 'idle')

    def test_migrations_hold_even_with_a_ripe_plan(self):
        state = {'plan': {'sha': 'm', 'at': self.T - fc.RELEASE_WAIT_SECONDS - 1}}
        self.assertTrue(self.act(state=state, pending_migrations=[1301]).startswith('hold:migrations'))


STATUS = '''READY:
  app4-2zr5--1132 fleet/codex-coder-app4-2zr5-s2@00e0068 bean=app4-2zr5
  app4-7y1z--1b9d fleet/rex-codex-coder-7y1z@1709dec8f [slice-after:{}] bean=app4-7y1z
STACKING:
GATING:
  app4-5mze--aaaa 0123abcd
DROPPED:
  app4-8328--6379 fleet/rex-codex-coder-8328@271091967 cannot compose on frozen main
'''


class InFlight(unittest.TestCase):
    def test_a_ready_bean_is_in_flight(self):
        self.assertTrue(fc.bean_in_flight(STATUS, 'app4-7y1z'))

    def test_a_gating_bean_is_in_flight(self):
        self.assertTrue(fc.bean_in_flight(STATUS, 'app4-5mze'))

    def test_a_dropped_bean_is_not_in_flight_and_may_be_registered_again(self):
        self.assertFalse(fc.bean_in_flight(STATUS, 'app4-8328'))

    def test_an_unknown_bean_is_not_in_flight(self):
        self.assertFalse(fc.bean_in_flight(STATUS, 'app4-zzzz'))

    def test_an_empty_status_has_nothing_in_flight(self):
        self.assertFalse(fc.bean_in_flight('', 'app4-7y1z'))


class ReleaseProgress(unittest.TestCase):
    def test_production_running_the_released_sha_confirms_it(self):
        self.assertEqual(fc.release_progress('51b4403c74' + '0' * 30, {'sha': '51b4403c74', 'at': 0}, 10), 'confirmed')

    def test_a_started_release_that_has_not_moved_production_is_still_waiting(self):
        self.assertEqual(fc.release_progress('cca2792886', {'sha': '51b4403c74', 'at': 100}, 200), 'waiting')

    def test_a_release_that_never_reaches_production_fails_after_an_hour(self):
        self.assertEqual(fc.release_progress('cca2792886', {'sha': '51b4403c74', 'at': 0}, 3601), 'failed')


T1 = 'a1b2c3d4e5f6a7b8c9d0a1b2c3d4e5f6a7b8c9d0'
T2 = 'f' * 40
BEAN = 'app4-7y1z'
OLD_AGE = 3600
YOUNG = 60


def status_with(ready='', gating='', dropped=''):
    return f'READY:\n{ready}STACKING:\nGATING:\n{gating}DROPPED:\n{dropped}LANDED:\n'


DROP_LINE = f'  {BEAN}--1b9d fleet/rex-codex-coder-7y1z@{T1[:9]} cannot compose on frozen main\n'
READY_LINE = f'  {BEAN}--1b9d fleet/rex-codex-coder-7y1z@{T1[:9]} bean={BEAN}\n'
HELD_LINE = f'  {BEAN}--1b9d fleet/rex-codex-coder-7y1z@{T1[:9]} [held:needs migration 1301] bean={BEAN}\n'
REFUSAL = f'REFUSED READY: production migration status unavailable for 1303_x.sql'


def outcome(status='', log='', tip=T1, age=OLD_AGE, alive=False, bean=BEAN):
    return fc.registration_outcome(status, log, bean, tip, age, alive)


class RegistrationKey(unittest.TestCase):
    def test_a_spent_tip_is_never_registered(self):
        r = {'opus': receipt(TIP, 'APPROVE')}
        self.assertIsNone(fc.land_action('app4-aaaa', TIP, r, ['opus'], False, False, False, spent=[TIP]))

    def test_a_new_tip_is_registered_after_the_old_one_was_spent(self):
        r = {'opus': receipt(OLD, 'APPROVE')}
        self.assertEqual(fc.land_action('app4-aaaa', OLD, r, ['opus'], False, False, False, spent=[TIP]), 'register')

    def test_old_integer_state_loads_as_a_none_tip_entry(self):
        got = fc.normalize_registered({'app4-aaaa': 1234, 'app4-bbbb': {'tip': TIP, 'at': 99}})
        self.assertEqual(got, {'app4-aaaa': {'tip': None, 'at': 1234}, 'app4-bbbb': {'tip': TIP, 'at': 99}})

    def test_apply_outcome_with_a_none_tip_spends_nothing(self):
        state = {'registered': {'app4-aaaa': {'tip': None, 'at': 5}}, 'spent': {}}
        fc.apply_outcome(state, 'app4-aaaa', None, ('clear', 'dropped'))
        self.assertEqual(state['registered'], {})
        self.assertEqual(state['spent'], {})

    def test_apply_outcome_clear_spends_the_tip_once(self):
        state = {'registered': {'app4-aaaa': {'tip': TIP, 'at': 5}}, 'spent': {}}
        fc.apply_outcome(state, 'app4-aaaa', TIP, ('clear', 'dropped'))
        fc.apply_outcome(state, 'app4-aaaa', TIP, ('clear', 'dropped'))
        self.assertEqual(state['spent'], {'app4-aaaa': [TIP]})

    def test_apply_outcome_keep_changes_nothing(self):
        state = {'registered': {'app4-aaaa': {'tip': TIP, 'at': 5}}, 'spent': {}}
        fc.apply_outcome(state, 'app4-aaaa', TIP, ('keep', 'held: x'))
        self.assertEqual(state['registered'], {'app4-aaaa': {'tip': TIP, 'at': 5}})
        self.assertEqual(state['spent'], {})


class RegistrationOutcome(unittest.TestCase):
    def test_a_drop_of_the_registered_tip_clears(self):
        kind, reason = outcome(status_with(dropped=DROP_LINE))
        self.assertEqual(kind, 'clear')
        self.assertIn('dropped by the lander', reason)
        self.assertIn('cannot compose', reason)

    def test_a_drop_of_an_old_tip_does_not_clear_a_new_registration(self):
        # must-not-fire: the lander keeps the stale DROPPED line until the new enqueue unlinks it
        self.assertEqual(outcome(status_with(dropped=DROP_LINE), tip=T2, age=YOUNG)[0], 'keep')
        self.assertEqual(outcome(status_with(dropped=DROP_LINE), tip=T2, alive=True)[0], 'keep')

    def test_a_legacy_none_tip_is_never_cleared_by_a_drop(self):
        self.assertEqual(outcome(status_with(dropped=DROP_LINE), tip=None, age=YOUNG)[0], 'keep')

    def test_each_refusal_marker_clears_an_old_registration_with_the_line(self):
        for line in (REFUSAL, f'fleet-batch-land: {BEAN} READY refused: x', f'branch carries commit(s) that do not name {BEAN} - not READY'):
            kind, reason = outcome(log=f'noise\n{line}\n', alive=True)
            self.assertEqual(kind, 'clear', line)
            self.assertIn(line.strip(), reason)

    def test_a_live_section_keeps_whatever_the_log_says_and_however_old(self):
        for sections in (dict(ready=READY_LINE), dict(gating=READY_LINE)):
            self.assertEqual(outcome(status_with(**sections), log=REFUSAL, age=7200)[0], 'keep')
        status = f'READY:\nSTACKING:\n  {BEAN}--1b9d xyz\nGATING:\nDROPPED:\n'
        self.assertEqual(outcome(status, log=REFUSAL, age=7200)[0], 'keep')

    def test_a_two_hour_old_gating_bean_is_kept(self):
        self.assertEqual(outcome(status_with(gating=f'  {BEAN}--1b9d 0123abcd\n'), alive=False, age=2 * 3600)[0], 'keep')

    def test_a_held_ready_entry_keeps_with_a_notice(self):
        kind, text = outcome(status_with(ready=HELD_LINE), log=REFUSAL)
        self.assertEqual(kind, 'keep')
        self.assertIn('held: needs migration 1301', text)

    def test_a_young_registration_with_a_refusal_line_is_kept(self):
        self.assertEqual(outcome(log=REFUSAL, age=YOUNG)[0], 'keep')

    def test_a_young_registration_whose_process_ended_without_ready_is_kept(self):
        self.assertEqual(outcome(age=YOUNG, alive=False)[0], 'keep')

    def test_an_old_ended_registration_with_no_ready_or_refusal_is_stalled(self):
        kind, reason = outcome(log='building\n', alive=False)
        self.assertEqual(kind, 'clear')
        self.assertIn('stalled', reason)

    def test_an_old_ended_registration_with_a_ready_line_and_no_section_is_kept(self):
        # no "vanished" rule (decision 3 exactly): the lander owns the decision once it printed READY
        self.assertEqual(outcome(log=f'READY {BEAN}\n', alive=False)[0], 'keep')

    def test_an_old_alive_registration_is_never_cleared_by_age(self):
        self.assertEqual(outcome(log='building\n', alive=True, age=10 * 3600)[0], 'keep')

    def test_an_unknown_process_is_kept_even_with_a_refusal_line(self):
        self.assertEqual(outcome(log=REFUSAL, alive=None)[0], 'keep')

    def test_the_stall_age_is_fifteen_minutes(self):
        self.assertEqual(fc.REGISTRATION_STALL_SECONDS, 15 * 60)
        self.assertEqual(outcome(log='x\n', alive=False, age=15 * 60 - 1)[0], 'keep')
        self.assertEqual(outcome(log='x\n', alive=False, age=15 * 60)[0], 'clear')

    def test_a_drop_wins_over_a_live_section_for_the_same_tip(self):
        self.assertEqual(outcome(status_with(ready=READY_LINE, dropped=DROP_LINE))[0], 'clear')


class LiveTip(unittest.TestCase):
    def test_a_live_record_for_the_same_tip_is_adopted(self):
        status = status_with(ready=READY_LINE)
        self.assertEqual(fc.lander_tip_state(status, BEAN, T1), 'same')

    def test_a_live_record_for_another_tip_is_not_ours(self):
        self.assertEqual(fc.lander_tip_state(status_with(ready=READY_LINE), BEAN, T2), 'other')

    def test_a_gating_record_matches_by_its_tip_token(self):
        status = status_with(gating=f'  {BEAN}--1b9d {T1[:9]}\n')
        self.assertEqual(fc.lander_tip_state(status, BEAN, T1), 'same')
        self.assertEqual(fc.lander_tip_state(status, BEAN, T2), 'other')

    def test_a_sha_in_the_hold_text_or_dependency_is_not_the_records_tip(self):
        # the older READY record's hold explanation mentions the newer local sha: it must not be adopted
        held = (f'  {BEAN}--1b9d fleet/rex-codex-coder-7y1z@{T1[:9]} [held:waiting for {T2[:12]} to finish] '
                f'[depends:{T2[:9]}] [slice-after:{{{T2}}}] bean={BEAN}\n')
        self.assertEqual(fc.lander_tip_state(status_with(ready=held), BEAN, T2), 'other')
        self.assertEqual(fc.lander_tip_state(status_with(ready=held), BEAN, T1), 'same')

    def test_a_record_id_that_merely_contains_the_bean_is_not_the_bean(self):
        line = f'  app4-zzzz--{BEAN} fleet/x@{T1[:9]} bean=app4-zzzz\n'
        self.assertEqual(fc.lander_tip_state(status_with(ready=line), BEAN, T1), 'absent')

    def test_no_live_record_is_absent(self):
        self.assertEqual(fc.lander_tip_state(status_with(dropped=DROP_LINE), BEAN, T1), 'absent')


class LogTailCommand(unittest.TestCase):
    """The remote read must tell a missing log (empty) from a failed read (an error), or a read failure looks like a stall."""

    def run_cmd(self, path):
        import subprocess
        return subprocess.run(['bash', '-c', fc.log_tail_command(str(path))], capture_output=True, text=True)

    def test_a_missing_log_reads_empty_and_succeeds(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_cmd(Path(d) / 'nope.log')
        self.assertEqual((r.returncode, r.stdout), (0, ''))

    def test_an_existing_log_is_tailed(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'a.log').write_text('one\nREADY x\n')
            r = self.run_cmd(Path(d) / 'a.log')
        self.assertEqual((r.returncode, r.stdout), (0, 'one\nREADY x\n'))

    def test_a_self_referential_symlink_is_an_error_not_an_empty_log(self):
        with tempfile.TemporaryDirectory() as d:
            link = Path(d) / 'loop.log'
            link.symlink_to(link.name)
            r = self.run_cmd(link)
        self.assertNotEqual(r.returncode, 0)

    def test_a_read_failure_is_an_error_not_an_empty_log(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'a.log'
            log.write_text('x\n')
            log.chmod(0)  # the log exists but cannot be read
            r = self.run_cmd(log)
            log.chmod(0o600)
        self.assertNotEqual(r.returncode, 0)


class LandExit(unittest.TestCase):
    def test_only_ten_to_fourteen_are_deterministic_refusals(self):
        for rc in (10, 11, 12, 13, 14):
            self.assertTrue(fc.is_refusal_exit(rc), rc)
        for rc in (0, 1, 2, 3, 4, 6, 7, 9, 15, 20, 21, 22, 23, 24, 25, 26, 27, 28, 255):
            self.assertFalse(fc.is_refusal_exit(rc), rc)


class StartGate(unittest.TestCase):
    TEXT = '---\n# app4-aaaa\ntitle: x\nstatus: completed\ntype: task\n---\nbody status: todo\n'

    def test_status_is_read_from_the_front_matter_only(self):
        self.assertEqual(fc.bean_status_on_main(self.TEXT), 'completed')
        self.assertIsNone(fc.bean_status_on_main('no front matter\nstatus: todo\n'))

    def test_only_todo_is_startable_and_in_progress_needs_a_team(self):
        self.assertTrue(fc.startable('todo', False))
        self.assertFalse(fc.startable('in-progress', False))
        self.assertTrue(fc.startable('in-progress', True))
        for status in ('completed', 'scrapped', 'draft', None):
            self.assertFalse(fc.startable(status, True))

    def test_the_gate_uses_main_when_present_and_a_startable_local_status_otherwise(self):
        self.assertFalse(fc.start_gate('completed', 'todo', False)[0])
        self.assertTrue(fc.start_gate('todo', 'todo', False)[0])
        self.assertTrue(fc.start_gate(None, 'todo', False)[0])
        self.assertFalse(fc.start_gate(None, 'completed', False)[0])
        self.assertFalse(fc.start_gate(None, None, False)[0])


# --- wiring: bin/factory-conductor with every outside call replaced by a fake ----------------------------------------

import copy  # noqa: E402
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import types  # noqa: E402

CONDUCTOR = Path(__file__).resolve().parents[1] / 'bin' / 'factory-conductor'


def load_conductor():
    loader = importlib.machinery.SourceFileLoader('factory_conductor_bin', str(CONDUCTOR))
    spec = importlib.util.spec_from_loader('factory_conductor_bin', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def done(rc=0, out='', err=''):
    return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)


class ConductorCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.m = load_conductor()
        m = self.m
        m.STATE = root / 'state.json'
        m.LOG = root / 'conductor.log'
        m.QUEUE = root / 'queue.txt'
        m.TEAMS = root / 'teams'
        m.REPORTS = root / 'reports'
        m.WORKTREES = root / 'worktrees'
        m.REPO = root / 'repo'
        for d in (m.TEAMS, m.REPORTS, m.WORKTREES, m.REPO / '.beans'):
            d.mkdir(parents=True)
        self.calls = []
        self.status = ''
        self.ps = ''
        self.logs = {}
        self.raise_on_log_for = None
        self.raise_on_status = False
        self.land_rc = 0
        self.land_err = ''
        self.tip = T1
        self.beans = []
        m.run = self.fake_run
        m.ssh = self.fake_ssh
        m.records = lambda: [{'bean': b} for b in self.team_beans]
        m.lander_busy = lambda: False
        m.running = lambda pattern: False
        m.background = lambda argv, name: self.calls.append(('background', argv))
        m.start_team = lambda bean, ceiling_env, state: self.calls.append(('background', ['rex-team', 'start', bean]))
        m.beans_json = lambda status: [b for b in self.beans if b.get('status', 'todo') == status]
        self.team_beans = []
        self.main_files = {}      # bean -> status text on origin/main (absent = not on main)
        self.main_read_fails = False

    def add_team(self, bean, approve_tip=None):
        self.team_beans.append(bean)
        (self.m.WORKTREES / f'{bean}-coder-x').mkdir()
        for who in ('opus',):
            (self.m.REPORTS / f'factory-{who}-reviewer-review-{bean}-by-codex-coder.md').write_text(
                f'x\n\nREVIEWED: {approve_tip or self.tip}\nVERDICT: APPROVE\n')

    def fake_run(self, argv, timeout=120, check=True, cwd=None):
        self.calls.append(('run', list(argv)))
        if os.path.basename(argv[0]) == 'factory-land':
            return done(self.land_rc, 'started', self.land_err)
        if argv[:2] == ['git', '-C'] and 'rev-parse' in argv:
            return done(0, self.tip + '\n')
        if argv[0] == 'git' and 'ls-tree' in argv:
            if self.main_read_fails:
                raise RuntimeError('git ls-tree exited 128')
            return done(0, ''.join(f'.beans/{b}--x.md\n' for b in self.main_files))
        if argv[0] == 'git' and 'show' in argv:
            bean = argv[-1].split('/')[-1].split('--')[0]
            return done(0, self.main_files[bean])
        return done(0, '')

    def fake_ssh(self, command, timeout=60):
        self.calls.append(('ssh', command))
        if 'fleet-batch-land status' in command:
            if self.raise_on_status:
                raise RuntimeError('ssh exited 255')
            return done(0, self.status)
        if command.startswith('ps -eo'):
            return done(0, self.ps)
        if 'tail -n' in command:
            for bean, text in self.logs.items():
                if bean in command:
                    if bean == self.raise_on_log_for:
                        raise RuntimeError('ssh exited 255')
                    return done(0, text)
            if self.raise_on_log_for and self.raise_on_log_for in command:
                raise RuntimeError('ssh exited 255')
            return done(0, '')
        return done(0, '')

    def factory_land_calls(self):
        return [c for c in self.calls if c[0] == 'run' and os.path.basename(c[1][0]) == 'factory-land']

    def state(self):
        return json.loads(self.m.STATE.read_text()) if self.m.STATE.exists() else {}

    def step(self, state=None, lines=()):
        """What tick() does around land(): run it, log a failure, and save the state either way."""
        if state is None:
            state = self.m.fc.load_state(self.m.STATE)
        try:
            result = self.m.land(list(lines), state)
        except Exception as err:  # noqa: BLE001
            self.m.log(f'land failed: {err}')
            result = f'failed: {err}'
        self.m.fc.save_state(self.m.STATE, state)
        return result

    def seed(self, registered, spent=None):
        self.m.fc.save_state(self.m.STATE, {'registered': registered, 'spent': spent or {}})


class LandWiring(ConductorCase):
    BEAN = 'app4-aaaa'

    def registered(self, tip=T1, age=OLD_AGE):
        return {self.BEAN: {'tip': tip, 'at': self.m.fc.now() - age}}

    def test_a_dropped_registered_tip_is_spent_reported_and_never_retried(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        self.status = status_with(dropped=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} cannot compose on frozen main\n')
        self.step()
        state = self.state()
        self.assertEqual(state['spent'], {self.BEAN: [T1]})
        self.assertNotIn(self.BEAN, state['registered'])
        report = (self.m.TEAMS / self.BEAN / 'lander-refusal.md').read_text()
        self.assertIn('dropped by the lander', report)
        self.assertIn(T1, report)
        self.step()
        self.assertEqual(self.factory_land_calls(), [])

    def test_a_new_tip_with_fresh_receipts_is_registered_once(self):
        self.tip = T2
        self.add_team(self.BEAN)
        self.seed({}, {self.BEAN: [T1]})
        self.step()
        self.assertEqual(len(self.factory_land_calls()), 1)
        entry = self.state()['registered'][self.BEAN]
        self.assertEqual(entry['tip'], T2)
        self.step()
        self.assertEqual(len(self.factory_land_calls()), 1)

    def test_a_failing_status_read_changes_nothing(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        before = self.m.STATE.read_bytes()
        self.raise_on_status = True
        self.step()
        self.assertEqual(self.m.STATE.read_bytes(), before)
        self.assertFalse((self.m.TEAMS / self.BEAN / 'lander-refusal.md').exists())
        self.assertIn('land failed', self.m.LOG.read_text())

    def test_a_log_read_failing_on_the_second_bean_persists_nothing_for_the_first(self):
        for bean in ('app4-aaaa', 'app4-bbbb'):
            self.add_team(bean)
        self.seed({'app4-aaaa': {'tip': T1, 'at': self.m.fc.now() - OLD_AGE},
                   'app4-bbbb': {'tip': T1, 'at': self.m.fc.now() - OLD_AGE}})
        self.status = status_with(dropped=f'  app4-aaaa--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} cannot compose\n')
        self.raise_on_log_for = 'app4-bbbb'
        before = self.m.STATE.read_bytes()
        self.step()
        self.assertEqual(self.m.STATE.read_bytes(), before)
        self.assertFalse((self.m.TEAMS / 'app4-aaaa' / 'lander-refusal.md').exists())

    def test_a_deterministic_refusal_spends_the_tip_and_writes_the_report(self):
        self.add_team(self.BEAN)
        self.seed({})
        self.land_rc = 11
        self.land_err = 'factory-land: held list lacks 1303_x.sql'
        self.step()
        self.assertEqual(self.state()['spent'], {self.BEAN: [T1]})
        self.assertIn('held list lacks', (self.m.TEAMS / self.BEAN / 'lander-refusal.md').read_text())
        self.step()
        self.assertEqual(len(self.factory_land_calls()), 1)

    def test_every_other_exit_code_is_retried_and_never_spent(self):
        for rc in (2, 3, 4, 20, 21, 22, 23, 24, 25, 26, 27, 28, 99, 255):
            with self.subTest(rc=rc):
                self.calls.clear()
                self.add_team(self.BEAN) if self.BEAN not in self.team_beans else None
                self.seed({})
                self.land_rc = rc
                self.step()
                self.assertEqual(self.state().get('spent', {}), {})
                self.assertFalse((self.m.TEAMS / self.BEAN / 'lander-refusal.md').exists())
                self.step()
                self.assertEqual(len(self.factory_land_calls()), 2)

    def test_an_old_integer_registered_state_runs_a_tick_without_error(self):
        self.add_team(self.BEAN)
        self.seed({self.BEAN: self.m.fc.now() - 60})
        self.status = status_with(ready=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} bean={self.BEAN}\n')
        result = self.step()
        self.assertEqual(result, 'nothing to land')
        self.assertEqual(self.state()['registered'][self.BEAN]['tip'], None)

    def test_a_registered_bean_that_reached_main_is_dissolved_even_with_a_stale_refusal_log(self):
        # on_main sits outside registration_outcome: the caller dissolves, never clears or spends
        self.add_team(self.BEAN)
        at = self.m.fc.now() - OLD_AGE
        self.seed({self.BEAN: {'tip': T1, 'at': at}})
        self.logs[self.BEAN] = REFUSAL
        main_line = f'{"c" * 40} {at + 5} feat({self.BEAN}): the change'
        self.step(lines=[main_line])
        state = self.state()
        self.assertNotIn(self.BEAN, state['registered'])
        self.assertEqual(state.get('spent', {}), {})
        self.assertFalse((self.m.TEAMS / self.BEAN / 'lander-refusal.md').exists())
        self.assertTrue(any(c[0] == 'background' and c[1][1] == 'dissolve' for c in self.calls))

    def test_a_failed_read_leaves_a_legacy_integer_state_file_byte_identical(self):
        self.add_team(self.BEAN)
        self.seed({self.BEAN: self.m.fc.now() - OLD_AGE})
        before = self.m.STATE.read_bytes()
        self.raise_on_status = True
        self.step()
        self.assertEqual(self.m.STATE.read_bytes(), before)

    def test_an_entry_with_no_timestamp_is_never_taken_for_on_main(self):
        self.add_team(self.BEAN)
        self.seed({self.BEAN: 0})
        self.status = status_with(ready=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} bean={self.BEAN}\n')
        self.step(lines=[f'{"c" * 40} 1700000000 feat({self.BEAN}): an old commit naming the bean'])
        self.assertFalse(any(c[0] == 'background' and c[1][1] == 'dissolve' for c in self.calls))

    def test_a_stuck_bean_does_not_block_the_bean_behind_it(self):
        for bean in ('app4-aaaa', 'app4-bbbb'):
            self.add_team(bean)
        self.seed({})
        self.land_rc = 22
        self.land_err = 'factory-land: node_modules is missing'
        self.step()
        called = [c[1][1] for c in self.factory_land_calls()]
        self.assertEqual(called, ['app4-aaaa', 'app4-bbbb'])
        self.assertIn('node_modules', (self.m.TEAMS / 'app4-aaaa' / 'lander-notice.md').read_text())

    def test_a_timed_out_registration_does_not_block_the_next_bean_and_keeps_its_tip(self):
        import subprocess
        for bean in ('app4-aaaa', 'app4-bbbb'):
            self.add_team(bean)
        self.seed({})
        real = self.m.run

        def run(argv, timeout=120, check=True, cwd=None):
            if os.path.basename(argv[0]) == 'factory-land' and argv[1] == 'app4-aaaa':
                self.calls.append(('run', list(argv)))
                raise subprocess.TimeoutExpired(argv, timeout)
            return real(argv, timeout, check, cwd)
        self.m.run = run
        self.step()
        called = [c[1][1] for c in self.factory_land_calls()]
        self.assertEqual(called, ['app4-aaaa', 'app4-bbbb'])
        state = self.state()
        self.assertEqual(state.get('spent', {}), {})
        self.assertIn('app4-bbbb', state['registered'])
        self.assertNotIn('app4-aaaa', state['registered'])
        self.assertIn('timed out', (self.m.TEAMS / 'app4-aaaa' / 'lander-notice.md').read_text())

    def test_a_success_still_stops_after_one_registration(self):
        for bean in ('app4-aaaa', 'app4-bbbb'):
            self.add_team(bean)
        self.seed({})
        self.step()
        self.assertEqual(len(self.factory_land_calls()), 1)

    def test_factory_land_is_given_the_exact_tip_the_conductor_decided_on(self):
        self.add_team(self.BEAN)
        self.seed({})
        self.step()
        self.assertEqual(self.factory_land_calls()[0][1][1:], [self.BEAN, T1])

    def test_an_older_live_record_is_not_adopted_as_the_newer_local_tip(self):
        # the lander shows READY at T1, the coder's approved tip is T2: nothing may be recorded or spent for T2
        self.tip = T2
        self.add_team(self.BEAN)
        self.seed({})
        self.status = status_with(ready=READY_LINE.replace('app4-7y1z', self.BEAN))
        self.step()
        self.assertEqual(self.state()['registered'], {})
        self.assertEqual(self.factory_land_calls(), [])
        self.step()
        self.assertEqual(self.state().get('spent', {}), {})

    def test_a_live_record_for_the_same_tip_is_adopted(self):
        self.add_team(self.BEAN)
        self.seed({})
        self.status = status_with(ready=READY_LINE.replace('app4-7y1z', self.BEAN))
        self.step()
        self.assertEqual(self.state()['registered'][self.BEAN]['tip'], T1)
        self.assertEqual(self.factory_land_calls(), [])

    def test_the_log_tail_read_is_the_missing_file_safe_command(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        self.step()
        tails = [c[1] for c in self.calls if c[0] == 'ssh' and 'tail' in c[1]]
        self.assertEqual(tails, [self.m.fc.log_tail_command(f'/tmp/ready-{self.BEAN}.log')])
        self.assertNotIn('; true', tails[0])

    def test_a_held_ready_bean_stays_registered_with_a_notice_file(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        self.status = status_with(ready=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} [held:needs 1301] bean={self.BEAN}\n')
        self.step()
        self.assertIn(self.BEAN, self.state()['registered'])
        self.assertIn('needs 1301', (self.m.TEAMS / self.BEAN / 'lander-notice.md').read_text())


class StartGateWiring(ConductorCase):
    def write_local(self, bean, status):
        (self.m.REPO / '.beans' / f'{bean}--x.md').write_text(f'---\n# {bean}\nstatus: {status}\n---\n')

    def start(self, queue):
        self.m.QUEUE.write_text('\n'.join(queue) + '\n')
        return self.m.keepfull([])

    def started(self):
        return [c[1][2] for c in self.calls if c[0] == 'background' and c[1][1] == 'start']

    def test_a_queued_bean_completed_on_main_is_skipped_and_dropped_from_the_queue(self):
        self.write_local('app4-aaaa', 'todo')
        self.write_local('app4-bbbb', 'todo')
        self.main_files = {'app4-aaaa': '---\nstatus: completed\n---\n', 'app4-bbbb': '---\nstatus: todo\n---\n'}
        self.start(['app4-aaaa', 'app4-bbbb'])
        self.assertEqual(self.started(), ['app4-bbbb'])
        self.assertNotIn('app4-aaaa', self.m.QUEUE.read_text())
        self.assertIn('skipping app4-aaaa: completed on origin/main', self.m.LOG.read_text())

    def test_todo_on_both_is_started(self):
        self.write_local('app4-aaaa', 'todo')
        self.main_files = {'app4-aaaa': '---\nstatus: todo\n---\n'}
        self.start(['app4-aaaa'])
        self.assertEqual(self.started(), ['app4-aaaa'])

    def test_absent_on_main_starts_from_a_todo_local_copy_with_a_log_line(self):
        self.write_local('app4-aaaa', 'todo')
        self.start(['app4-aaaa'])
        self.assertEqual(self.started(), ['app4-aaaa'])
        self.assertIn('absent on origin/main', self.m.LOG.read_text())

    def test_absent_on_main_and_not_todo_locally_is_not_started(self):
        self.write_local('app4-aaaa', 'completed')
        self.start(['app4-aaaa'])
        self.assertEqual(self.started(), [])

    def test_an_unreadable_main_starts_nothing_and_leaves_the_queue_untouched(self):
        self.write_local('app4-aaaa', 'todo')
        self.main_read_fails = True
        self.m.QUEUE.write_text('app4-aaaa\napp4-bbbb\n')
        before = self.m.QUEUE.read_bytes()
        result = self.m.keepfull([])
        self.assertEqual(self.started(), [])
        self.assertEqual(self.m.QUEUE.read_bytes(), before)
        self.assertIn('main status unavailable', result)
        self.assertIn('main status unavailable', self.m.LOG.read_text())

    def test_the_refill_drops_a_bean_completed_on_main_though_local_says_todo(self):
        self.write_local('app4-aaaa', 'todo')
        self.write_local('app4-bbbb', 'todo')
        self.beans = [{'id': 'app4-aaaa', 'title': 'Warehouse a', 'priority': 'high', 'status': 'todo'},
                      {'id': 'app4-bbbb', 'title': 'Warehouse b', 'priority': 'normal', 'status': 'todo'}]
        self.main_files = {'app4-aaaa': '---\nstatus: completed\n---\n'}
        self.m.QUEUE.write_text('')
        self.m.keepfull([])
        self.assertEqual(self.started(), ['app4-bbbb'])


class ProdShaCommand(unittest.TestCase):
    """Retro 2026-12-16: the newest 12 status files held no DEPLOYED_SHA (preflight runs write files without one), so the
    conductor raised and the board showed 85 landings as 'not live'. The command must read the newest file that HAS one."""

    def run_command(self, files):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            release = Path(home) / 'release'
            release.mkdir()
            for name, body in files.items():
                (release / name).write_text(body)
            done = subprocess.run(['bash', '-c', fc.PROD_SHA_REMOTE], env={'HOME': home, 'PATH': '/usr/bin:/bin'},
                                  capture_output=True, text=True)
            return done.stdout

    def test_the_newest_file_that_holds_a_deployed_sha_wins_over_newer_files_without_one(self):
        files = {'box-release-20261216T120806Z-1.status': f'DEPLOYED_SHA={"a" * 40}\n'}
        for n in range(20):  # more than the old 12-file window of newer, sha-less status files
            files[f'box-release-20261216T15{n:02d}00Z-{n}.status'] = 'preflight ok\n'
        self.assertIn('a' * 40, self.run_command(files))

    def test_two_deployments_pick_the_later_one_by_name(self):
        files = {'box-release-20261216T080000Z-1.status': f'DEPLOYED_SHA={"a" * 40}\n',
                 'box-release-20261216T120000Z-2.status': f'DEPLOYED_SHA={"b" * 40}\n'}
        self.assertIn('b' * 40, self.run_command(files))

    def test_no_deployed_sha_anywhere_reads_empty_not_a_stale_guess(self):
        self.assertEqual(self.run_command({'box-release-20261216T120000Z-2.status': 'preflight ok\n'}).strip(), '')


if __name__ == '__main__':
    unittest.main()
