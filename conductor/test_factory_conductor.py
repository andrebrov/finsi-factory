#!/usr/bin/env python3
"""The conductor's decisions, as pure functions.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_conductor.py
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import factory_conductor as fc  # noqa: E402
import factory_land_policy as flp  # noqa: E402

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


class RegistrationLoad(unittest.TestCase):
    def test_registration_waits_for_a_load_the_gate_will_accept(self):
        """2026-12-22: 62 of 65 registration starts failed, most at load 44-61 on 18 cpus (the gate refuses OVERLOAD above the cpu count)."""
        ok, why = fc.registration_load_ok(44.5, 18)
        self.assertFalse(ok)                                              # must fire
        self.assertIn('44.5', why)
        self.assertEqual(fc.registration_load_ok(17.9, 18), (True, ''))   # must stay quiet
        self.assertEqual(fc.registration_load_ok(18.0, 18), (True, ''))   # at the line the gate accepts
        self.assertEqual(fc.registration_load_ok(99.0, 0), (True, ''))    # cpu count unknown: never block on a guess


class OpenBlocker(unittest.TestCase):
    def test_a_blocked_by_field_blocks_until_every_blocker_is_done(self):
        """2026-12-22: the refill started x2p3, 4k52 and mpqd again and again: it read only the text, never the blocked_by field."""
        bean = {'id': 'app4-aaaa', 'body': 'plain text', 'blocked_by': ['app4-bbbb', 'app4-cccc']}
        self.assertTrue(fc.has_open_blocker(bean, {'app4-bbbb'}, set()))                       # must fire: one blocker still open
        self.assertFalse(fc.has_open_blocker(bean, {'app4-bbbb'}, {'app4-cccc'}))              # must stay quiet: done and landed
        self.assertFalse(fc.has_open_blocker({'id': 'x', 'body': ''}, set(), set()))           # no blockers at all
        self.assertTrue(fc.has_open_blocker({'id': 'x', 'body': '', 'blockedByIds': ['app4-eeee']}, set(), set()))   # the name `beans query` returns
        self.assertTrue(fc.has_open_blocker({'id': 'x', 'body': 'Status: BLOCKED by app4-dddd'}, set(), set()))   # the old text form still works


class RegistrationFairness(unittest.TestCase):
    def test_a_bean_that_keeps_failing_does_not_take_every_turn(self):
        """2026-12-22: p5kr was tried first on every tick for 3 h (oldest receipt, backoff expired) while ufgp and 8ztr never got a turn."""
        now = 10_000
        c = [{'bean': 'app4-p5kr', 'tip': 'a', 'ready_at': 100, 'retry_at': 9_000},      # failed most recently, backoff over
             {'bean': 'app4-ufgp', 'tip': 'b', 'ready_at': 300, 'retry_at': 2_000},      # failed long ago
             {'bean': 'app4-ha0e', 'tip': 'c', 'ready_at': 500}]                          # never failed
        self.assertEqual([x['bean'] for x in fc.order_registrations(c, now)], ['app4-ha0e', 'app4-ufgp', 'app4-p5kr'])
        # must stay quiet: with no failures the oldest receipt still goes first
        self.assertEqual([x['bean'] for x in fc.order_registrations([{'bean': 'app4-b', 'tip': 'x', 'ready_at': 2}, {'bean': 'app4-a', 'tip': 'y', 'ready_at': 1}], now)], ['app4-a', 'app4-b'])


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

    def test_a_forwarded_plan_waits_five_minutes_from_current_lead_notice(self):
        state = {'plan': {'sha': 'm', 'at': self.T - fc.RELEASE_WAIT_SECONDS - 1,
                          'notice_at': self.T - 60}}
        self.assertEqual(self.act(state=state), 'wait')
        self.assertEqual(self.act(state=state, stop_mails=['please hold']), 'hold:the lead asked to wait')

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


def outcome(status='', log='', tip=T1, age=OLD_AGE, alive=False, bean=BEAN, log_fresh=True):
    return fc.registration_outcome(status, log, bean, tip, age, alive, log_fresh=log_fresh)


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

    def test_a_young_registration_with_a_refusal_line_is_cleared_when_fresh(self):
        self.assertEqual(outcome(log=REFUSAL, age=YOUNG)[0], 'clear')
        self.assertEqual(outcome(log=REFUSAL, age=YOUNG)[1], REFUSAL)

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

    def test_an_unknown_process_is_cleared_by_a_fresh_refusal_line(self):
        self.assertEqual(outcome(log=REFUSAL, alive=None)[0], 'clear')
        self.assertEqual(outcome(log=REFUSAL, alive=None)[1], REFUSAL)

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


class RegistrationVerdict(unittest.TestCase):
    """registration_verdict(log_tail, bean) -> ('refused', line) | ('ready', line) | ('pending', '')."""

    def test_refused_read_ready_marker(self):
        self.assertEqual(fc.registration_verdict('REFUSED READY: x\n', BEAN)[0], 'refused')

    def test_refused_ready_refused_marker(self):
        self.assertEqual(fc.registration_verdict(f'{BEAN} READY refused: x\n', BEAN)[0], 'refused')

    def test_refused_pre_push_push_refused_marker(self):
        self.assertEqual(fc.registration_verdict('[pre-push] push refused\n', BEAN)[0], 'refused')

    def test_refused_non_zero_exit_status_marker(self):
        self.assertEqual(fc.registration_verdict('returned non-zero exit status 1\n', BEAN)[0], 'refused')

    def test_refused_do_not_name_marker(self):
        self.assertEqual(fc.registration_verdict(f'do not name {BEAN}\n', BEAN)[0], 'refused')

    def test_ready_line_is_ready(self):
        self.assertEqual(fc.registration_verdict(f'READY {BEAN}\n', BEAN)[0], 'ready')

    def test_pending_when_no_refusal_or_ready(self):
        self.assertEqual(fc.registration_verdict('just building\n', BEAN)[0], 'pending')

    def test_beans_seat_guard_mention_is_not_a_refusal(self):
        self.assertEqual(fc.registration_verdict('ran beans-seat-guard\n', BEAN)[0], 'pending')

    def test_gating_log_is_not_a_refusal(self):
        self.assertEqual(fc.registration_verdict('GATING: waiting for CI\n', BEAN)[0], 'pending')

    def test_ready_refused_line_clears_a_young_absent_registration(self):
        kind, reason = outcome(log='READY refused: Command \'[node]\' returned non-zero exit status 1.\n',
                               age=30, alive=True, log_fresh=True)
        self.assertEqual(kind, 'clear')
        self.assertEqual(reason, 'READY refused: Command \'[node]\' returned non-zero exit status 1.')

    def test_pre_push_push_refused_line_clears(self):
        kind, reason = outcome(log='[pre-push] push refused\n', age=30, alive=True, log_fresh=True)
        self.assertEqual(kind, 'clear')

    def test_non_zero_exit_status_line_clears(self):
        kind, reason = outcome(log='returned non-zero exit status 1\n', age=30, alive=True, log_fresh=True)
        self.assertEqual(kind, 'clear')

    def test_do_not_name_line_clears(self):
        kind, reason = outcome(log=f'do not name {BEAN}\n', age=30, alive=True, log_fresh=True)
        self.assertEqual(kind, 'clear')

    def test_refusal_clears_even_when_the_process_state_is_unknown(self):
        kind, reason = outcome(log=REFUSAL, age=30, alive=None, log_fresh=True)
        self.assertEqual(kind, 'clear')

    def test_a_live_section_still_wins_over_a_refusal_line(self):
        for sections in (dict(ready=READY_LINE), dict(gating=READY_LINE)):
            self.assertEqual(outcome(status_with(**sections), log=REFUSAL, age=7200, log_fresh=True)[0], 'keep')

    def test_a_gating_log_is_not_a_refusal(self):
        kind, reason = outcome(log='GATING: waiting for CI\n', age=7200, alive=True, log_fresh=True)
        self.assertEqual(kind, 'keep')

    def test_a_log_that_merely_names_beans_seat_guard_is_not_a_refusal(self):
        kind, reason = outcome(log='ran beans-seat-guard\n', age=7200, alive=True, log_fresh=True)
        self.assertEqual(kind, 'keep')

    def test_a_stale_log_older_than_the_registration_is_ignored(self):
        kind, reason = outcome(log=REFUSAL, age=30, alive=True, log_fresh=False)
        self.assertEqual(kind, 'keep')

    def test_a_stale_log_is_empty_for_the_stall_rule_too(self):
        # process gone, no READY line in a STALE log: the stall rule sees an empty log, so it clears as stalled
        # (a stale READY line must not rescue it)
        kind, reason = outcome(log=f'READY {BEAN}\n', age=7200, alive=False, log_fresh=False)
        self.assertEqual((kind, reason[:8]), ('clear', 'stalled:'))
        self.assertEqual(outcome(log=f'READY {BEAN}\n', age=7200, alive=False, log_fresh=True)[0], 'keep')

    def test_log_is_fresh_boundary(self):
        at = 1000
        self.assertTrue(fc.log_is_fresh(at - 120, at))
        self.assertFalse(fc.log_is_fresh(at - 121, at))
        self.assertTrue(fc.log_is_fresh(None, at))

    def test_split_log_reads_the_mtime_header_and_tail(self):
        mtime, tail = fc.split_log('MTIME 1000\none\nREADY x\n')
        self.assertEqual(mtime, 1000)
        self.assertEqual(tail, 'one\nREADY x\n')
        mtime2, tail2 = fc.split_log('one\nREADY x\n')
        self.assertIsNone(mtime2)
        self.assertEqual(tail2, 'one\nREADY x\n')

    def test_a_malformed_mtime_header_is_an_error_not_fresh(self):
        for text in ('MTIME \nbody\n', 'MTIME abc\nbody\n', 'MTIME 12 34\nbody\n'):
            with self.assertRaises(ValueError, msg=text):
                fc.split_log(text)

    def test_the_alert_kind_follows_the_selected_outcome(self):
        self.assertEqual(fc.clear_alert_kind(outcome(status_with(dropped=f'  {BEAN}--1b9d x@{T1[:9]} boom\n'))[1]), 'lander_dropped')
        self.assertEqual(fc.clear_alert_kind(outcome(log='', alive=False)[1]), 'lander_dropped')
        self.assertEqual(fc.clear_alert_kind(outcome(log=REFUSAL, alive=True, age=30)[1]), 'lander_refused')

    def test_a_ready_line_is_never_cleared(self):
        kind, reason = outcome(log=f'READY {BEAN}\n', age=7200, alive=True, log_fresh=True)
        self.assertEqual(kind, 'keep')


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
        self.assertEqual(r.returncode, 0)
        self.assertRegex(r.stdout, r'\AMTIME [0-9]+\none\nREADY x\n\Z')
        self.assertEqual(fc.split_log(r.stdout)[1], 'one\nREADY x\n')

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
    def test_only_ten_to_sixteen_are_deterministic_refusals(self):
        for rc in (10, 11, 12, 13, 14, 15, 16):
            self.assertTrue(fc.is_refusal_exit(rc), rc)
        for rc in (0, 1, 2, 3, 4, 6, 7, 9, 17, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 255):
            self.assertFalse(fc.is_refusal_exit(rc), rc)


class RepeatFailure(unittest.TestCase):
    """failure_key, record_failure, record_success: pure repeat-failure alarm primitives."""

    def test_the_tenth_identical_failure_queues_an_alert(self):
        failures = {}
        now = 1000
        for i in range(9):
            self.assertIsNone(fc.record_failure(failures, 'release:app4-aaaa:rex timeout', now + i))
        self.assertEqual(fc.record_failure(failures, 'release:app4-aaaa:rex timeout', now + 9), 10)

    def test_the_ninth_failure_does_not(self):
        failures = {}
        now = 1000
        for i in range(9):
            self.assertIsNone(fc.record_failure(failures, 'release:app4-aaaa:rex timeout', now + i))

    def test_alerts_come_at_10_20_40_not_between(self):
        failures = {}
        now = 1000
        key = 'release:app4-aaaa:rex timeout'
        results = [fc.record_failure(failures, key, now + i) for i in range(40)]
        self.assertEqual([r for r in results if r is not None], [10, 20, 40])

    def test_keys_that_differ_only_by_pid_sha_or_timestamp_match(self):
        failures = {}
        now = 1000
        self.assertEqual(fc.failure_key('release', 'app4-aaaa', 'process 12345 failed at sha a1b2c3d4e5f6'),
                         fc.failure_key('release', 'app4-aaaa', 'process 67890 failed at sha deadbee1cafe'))
        self.assertEqual(fc.failure_key('release', 'app4-aaaa', 'at 2026-12-17T20:29:14Z'),
                         fc.failure_key('release', 'app4-aaaa', 'at 2026-12-17T20:31:05Z'))
        self.assertEqual(fc.failure_key('release', 'app4-aaaa', 'at 14:30:00'),
                         fc.failure_key('release', 'app4-aaaa', 'at 14:31:00'))

    def test_different_beans_or_steps_do_not_share_a_count(self):
        failures = {}
        now = 1000
        self.assertEqual(fc.failure_key('release', 'app4-aaaa', 'x'), 'release:app4-aaaa:x')
        self.assertEqual(fc.failure_key('release', 'app4-bbbb', 'x'), 'release:app4-bbbb:x')
        self.assertEqual(fc.failure_key('land', 'app4-aaaa', 'x'), 'land:app4-aaaa:x')
        self.assertEqual(fc.failure_key('register', None, 'x'), 'register:-:x')

    def test_a_success_resets_the_count(self):
        failures = {}
        now = 1000
        key = 'release:app4-aaaa:rex timeout'
        for i in range(9):
            fc.record_failure(failures, key, now + i)
        self.assertEqual(fc.record_failure(failures, key, now + 9), 10)
        fc.record_success(failures, 'release', 'app4-aaaa')
        self.assertNotIn(key, failures)
        self.assertIsNone(fc.record_failure(failures, key, now + 20))

    def test_the_120_char_cap_applies_to_the_message_part(self):
        failures = {}
        now = 1000
        long_msg = 'x' * 200
        key = fc.failure_key('release', 'app4-aaaa', long_msg)
        prefix = 'release:app4-aaaa:'
        self.assertEqual(len(key), len(prefix) + 120)
        self.assertTrue(key.startswith(prefix))

    def test_old_entries_are_pruned(self):
        failures = {}
        old = 1000
        new = 1000 + 8 * 86400  # 8 days later
        fc.record_failure(failures, 'release:app4-aaaa:rex timeout', old)
        self.assertIn('release:app4-aaaa:rex timeout', failures)
        fc.record_failure(failures, 'release:app4-bbbb:rex timeout', new)
        self.assertNotIn('release:app4-aaaa:rex timeout', failures)
        self.assertIn('release:app4-bbbb:rex timeout', failures)

    def test_iso_timestamps_on_different_dates_and_with_z_or_offset_match(self):
        a = fc.failure_key('release', None, 'ssh failed at 2026-12-17T23:59:59Z pid 12345')
        self.assertEqual(a, fc.failure_key('release', None, 'ssh failed at 2026-12-18T00:00:05Z pid 67890'))
        self.assertEqual(a, fc.failure_key('release', None, 'ssh failed at 2026-12-18T00:00:05+01:00 pid 67890'))
        self.assertEqual(a, fc.failure_key('release', None, 'ssh failed at 2026-12-18t00:00:05.123z pid 67890'))

    def test_a_hex_looking_word_without_a_digit_is_not_a_sha(self):
        self.assertIn('deadbeef', fc.failure_key('release', None, 'deadbeef refused'))
        self.assertIn('<sha>', fc.failure_key('release', None, 'at 1a2b3c4d5e6f refused'))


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


class PickRegistration(unittest.TestCase):
    """app4-6ybm U1.2: which ready bean starts next."""
    def cand(self, bean, ready_at, tip=T1, **extra):
        return dict({'bean': bean, 'tip': tip, 'ready_at': ready_at}, **extra)

    def test_pick_registration_takes_the_oldest_ready_receipt(self):
        picked = fc.pick_registration([self.cand('app4-bbbb', 300), self.cand('app4-cccc', 100), self.cand('app4-aaaa', 200)])
        self.assertEqual(picked, ('app4-cccc', T1))

    def test_pick_registration_breaks_ties_by_bean_id(self):
        self.assertEqual(fc.pick_registration([self.cand('app4-bbbb', 100), self.cand('app4-aaaa', 100)])[0], 'app4-aaaa')

    def test_pick_registration_empty_is_none(self):
        self.assertIsNone(fc.pick_registration([]))

    def test_a_transiently_failed_bean_goes_behind_the_others_until_its_backoff_ends(self):
        old_failed = self.cand('app4-aaaa', 100, retry_at=1000)
        newer = self.cand('app4-bbbb', 500)
        self.assertEqual([c['bean'] for c in fc.order_registrations([old_failed, newer], now=500)], ['app4-bbbb', 'app4-aaaa'])
        # 2026-12-22: after its backoff ends a failed bean no longer jumps back ahead of a bean that never failed (it starved the others for 3 h)
        self.assertEqual([c['bean'] for c in fc.order_registrations([old_failed, newer], now=1000)], ['app4-bbbb', 'app4-aaaa'])
        self.assertEqual(fc.pick_registration([old_failed], now=500), ('app4-aaaa', T1))     # alone, it is still retried

    def test_order_registrations_is_the_whole_iteration_order(self):
        order = fc.order_registrations([self.cand('app4-cccc', 300), self.cand('app4-aaaa', 100), self.cand('app4-bbbb', 200)])
        self.assertEqual([c['bean'] for c in order], ['app4-aaaa', 'app4-bbbb', 'app4-cccc'])


class ReapDecision(unittest.TestCase):
    """app4-6ybm U1.5: what a launch entry means this tick."""
    ENTRY = {'tip': T1, 'at': 1000, 'pid': 5}

    def test_an_rc_file_wins_over_everything(self):
        self.assertEqual(fc.reap_decision(self.ENTRY, 1010, '0\n', True), ('exit', 0))
        self.assertEqual(fc.reap_decision(self.ENTRY, 99999, '27\n', True), ('exit', 27))
        self.assertEqual(fc.reap_decision(self.ENTRY, 1010, '11', False), ('exit', 11))

    def test_an_unparseable_rc_is_transient(self):
        for text in ('', 'abc', '1 2', '-'):
            self.assertEqual(fc.reap_decision(self.ENTRY, 1010, text, True)[0], 'transient', text)

    def test_no_rc_and_a_dead_launcher_is_transient(self):
        self.assertEqual(fc.reap_decision(self.ENTRY, 1010, None, False)[0], 'transient')

    def test_no_rc_and_a_live_launcher_waits_until_the_local_bound(self):
        self.assertEqual(fc.reap_decision(self.ENTRY, 1000 + fc.LAUNCH_TIMEOUT_SECONDS, None, True), ('wait', None))
        self.assertEqual(fc.reap_decision(self.ENTRY, 1000 + fc.LAUNCH_TIMEOUT_SECONDS + 1, None, True)[0], 'overdue')

    def test_the_local_bound_is_about_660_seconds_not_the_remote_3200(self):
        self.assertEqual(fc.LAUNCH_TIMEOUT_SECONDS, 660)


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
        m.ALERTS_DIR = root / 'alerts'
        m.ALERTS_LOG = root / 'alerts' / 'seat-alerts.log'
        m.REGISTERING = root / 'registering'
        m.THROUGHPUT_LOG = root / 'throughput.jsonl'
        for d in (m.TEAMS, m.REPORTS, m.WORKTREES, m.REPO / '.beans', m.ALERTS_DIR):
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
        m.launch = self.fake_launch
        m.proc_command = lambda pid: ''
        self.live = []                  # launchers a real `ps` would show: {'pid','age','command'}
        self.real_live_launchers = m.live_launchers
        m.live_launchers = lambda: list(self.live)
        self.land_hangs = False         # True: the launcher never writes its exit file and looks alive
        self.launch_raises = {}         # bean -> exception its launch raises
        m.records = lambda: [{'bean': b} for b in self.team_beans]
        m.lander_busy = lambda: False
        self.load = (0.0, 18)           # (load1, cpus): a quiet host unless a test says otherwise
        m.host_load = lambda: self.load
        m.running = lambda pattern: False
        m.background = lambda argv, name: self.calls.append(('background', argv))
        m.start_team = lambda bean, ceiling_env, state: self.calls.append(('background', ['rex-team', 'start', bean]))
        m.beans_json = lambda status: [b for b in self.beans if b.get('status', 'todo') == status]
        self.team_beans = []
        # the coder worktrees here are not git repos, so the real criticality would say critical: every bean is simple unless a test says so
        self.criticality_reasons = []
        self.criticality_calls = []
        self.roster_text = ''
        self.roster_fails = False
        original = flp.criticality
        flp.criticality = self.fake_criticality
        self.addCleanup(setattr, flp, 'criticality', original)
        self.main_files = {}      # bean -> status text on origin/main (absent = not on main)
        self.main_read_fails = False

    def add_team(self, bean, approve_tip=None):
        self.team_beans.append(bean)
        (self.m.WORKTREES / f'{bean}-coder-x').mkdir()
        for who in ('opus',):
            (self.m.REPORTS / f'factory-{who}-reviewer-review-{bean}-by-codex-coder.md').write_text(
                f'x\n\nREVIEWED: {approve_tip or self.tip}\nVERDICT: APPROVE\n')

    def fake_criticality(self, bean, worktree, tip, checkout):
        self.criticality_calls.append((bean, str(worktree), tip, str(checkout)))
        if isinstance(self.criticality_reasons, Exception):
            raise self.criticality_reasons
        return list(self.criticality_reasons)

    def receipt(self, bean, who, verdict='APPROVE', tip=None):
        (self.m.REPORTS / f'factory-{who}-reviewer-review-{bean}-by-codex-coder.md').write_text(
            f'x\n\nREVIEWED: {tip or self.tip}\nVERDICT: {verdict}\n')

    def fake_launch(self, argv):
        """The detached launcher: it records the factory-land call, then (unless hanging) has already finished."""
        land, bean, tip, log_file, rc_file = argv[4:9]
        if bean in self.launch_raises:
            raise self.launch_raises[bean]
        self.calls.append(('run', [land, bean, tip]))
        self.launches = getattr(self, 'launches', []) + [dict(bean=bean, tip=tip, log=log_file, rc=rc_file, argv=list(argv))]
        if self.land_hangs:
            self.live.append({'pid': str(os.getpid()), 'age': 5, 'command': f'sh -c x factory-land-launch {rc_file}'})
            return os.getpid()
        Path(log_file).write_text(self.land_err)
        Path(rc_file).write_text(f'{self.land_rc}\n')
        return 2 ** 22 + 12345      # no such process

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
        if 'FLEET_ROSTER' in command:
            if self.roster_fails:
                raise RuntimeError('ssh exited 255')
            return done(0, self.roster_text)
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


class ReleaseLeadWiring(ConductorCase):
    def test_current_lead_stop_mail_is_read_alongside_legacy_channel(self):
        self.m.HOME = Path(self.tmp.name)
        inbox = self.m.HOME / '.rex/landroval-inbox'
        inbox.mkdir(parents=True)
        current = inbox / '20261223-herdr-lead-to-foreman.md'
        current.write_text('please hold the release')
        old = inbox / '20261222-herdr-lead-to-foreman.md'
        old.write_text('stale stop')
        os.utime(old, (1, 1))
        commands = []
        self.m.macbook = lambda command: commands.append(command) or 'legacy lead reply'
        self.assertEqual(self.m.stop_mails(2), ['legacy lead reply', 'please hold the release'])
        self.assertIn('*herdr-lead*', commands[0])
        self.assertIn('*sulu*', commands[0])

    def test_release_plan_goes_to_current_lead_outbox(self):
        self.m.HOME = Path(self.tmp.name)
        self.m.write_release_notice(TIP, OLD, 7)
        notices = list((self.m.HOME / '.rex/landroval-outbox').glob('*herdr-lead*release-plan*'))
        self.assertEqual(len(notices), 1)
        self.assertIn(TIP, notices[0].read_text())
        self.assertIn('5 minutes', notices[0].read_text())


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
        self.step()      # the next tick reaps the finished launch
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
        self.step()
        called = [c[1][1] for c in self.factory_land_calls()]
        self.assertEqual(called, ['app4-aaaa', 'app4-bbbb'])
        self.assertIn('node_modules', (self.m.TEAMS / 'app4-aaaa' / 'lander-notice.md').read_text())

    def test_a_launch_that_cannot_start_does_not_block_the_next_bean_and_keeps_its_tip(self):
        for bean in ('app4-aaaa', 'app4-bbbb'):
            self.add_team(bean)
        self.seed({})
        self.launch_raises = {'app4-aaaa': OSError('no fork')}
        self.step()
        called = [c[1][1] for c in self.factory_land_calls()]
        self.assertEqual(called, ['app4-bbbb'])
        state = self.state()
        self.assertEqual(state.get('spent', {}), {})
        self.assertIn('app4-bbbb', state['registering'])
        self.assertNotIn('app4-aaaa', state['registering'])
        self.assertIn('did not start', (self.m.TEAMS / 'app4-aaaa' / 'lander-notice.md').read_text())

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


class RegistrationWiring(ConductorCase):
    """app4-6ybm: detached, one at a time, in receipt order. Stubs only: nothing here touches the live lander."""
    A, B, C = 'app4-aaaa', 'app4-bbbb', 'app4-cccc'

    def events(self):
        path = self.m.THROUGHPUT_LOG
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []

    def kinds(self, kind):
        return [e for e in self.events() if e['kind'] == kind]

    def launched(self):
        return [c[1][1] for c in self.factory_land_calls()]

    def age_receipt(self, bean, seconds_ago):
        path = self.m.REPORTS / f'factory-opus-reviewer-review-{bean}-by-codex-coder.md'
        when = self.m.fc.now() - seconds_ago
        os.utime(path, (when, when))

    def running_entry(self, bean, pid=None, age=10, rc=None):
        rc = rc or str(self.m.REGISTERING / f'{bean}-{T1[:10]}-x.rc')
        return {'tip': T1, 'at': self.m.fc.now() - age, 'pid': pid or os.getpid(), 'attempt': 'x', 'rc_file': rc,
                'log_file': rc[:-3] + '.log'}

    def seed_registering(self, bean, entry, **extra):
        self.m.fc.save_state(self.m.STATE, dict({'registered': {}, 'spent': {}, 'registering': {bean: entry}}, **extra))

    # --- candidates, order, one at a time
    def test_land_candidate_exists_while_the_lander_is_busy(self):
        self.add_team(self.A)
        self.seed({})
        self.m.lander_busy = lambda: True
        self.step()
        self.assertEqual(self.launched(), [])
        sample = self.kinds('sample')[-1]
        self.assertEqual((sample['busy'], sample['waiting']), (True, 1))       # the ready bean is a waiting candidate, not hidden
        self.assertEqual(len(self.kinds('ready')), 1)

    def test_land_starts_no_registration_while_the_host_is_overloaded(self):
        """2026-12-22: the gate refuses an overloaded run, so a start would only burn 10-15 minutes and add load."""
        self.add_team(self.A)
        self.age_receipt(self.A, 100)
        self.seed({})
        self.load = (44.5, 18)
        self.step()
        self.assertEqual(self.launched(), [])                 # must fire: nothing started
        self.load = (9.0, 18)
        self.step()
        self.assertEqual(self.launched(), [self.A])           # must stay quiet: starts once the host is quiet

    def test_land_starts_the_oldest_ready_receipt_first_one_per_tick(self):
        for bean, ago in ((self.A, 100), (self.B, 300), (self.C, 200)):
            self.add_team(bean)
            self.age_receipt(bean, ago)
        self.seed({})
        self.step()
        self.assertEqual(self.launched(), [self.B])
        self.step()
        self.step()
        self.assertEqual(self.launched(), [self.B, self.C, self.A])
        self.assertEqual(sorted(self.state()['registered']), [self.B, self.C])

    def test_land_starts_nothing_while_a_registration_is_running(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.seed_registering(self.A, self.running_entry(self.A))
        self.step()
        self.assertEqual(self.launched(), [])
        self.assertIn(self.A, self.state()['registering'])
        self.assertEqual(self.kinds('sample')[-1]['waiting'], 1)               # B waits; the registering A is not counted as waiting

    def test_land_starts_nothing_while_the_lander_runs_fleet_land(self):
        self.add_team(self.A)
        self.seed({})
        self.m.lander_busy = lambda: True
        self.step()
        self.step()
        self.assertEqual(self.launched(), [])

    def test_land_starts_the_next_bean_on_the_first_idle_tick(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 200)
        self.age_receipt(self.B, 100)
        self.seed({})
        self.step()
        self.assertEqual(self.launched(), [self.A])
        self.assertEqual(self.state()['registering'][self.A]['tip'], T1)
        self.step()
        state = self.state()
        self.assertEqual(self.launched(), [self.A, self.B])
        self.assertEqual(state['registered'][self.A]['tip'], T1)
        self.assertEqual(sorted(state['registering']), [self.B])

    def test_land_does_not_block_behind_a_bean_that_is_not_ready(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.receipt(self.A, 'sol', 'CHANGES')
        self.age_receipt(self.A, 500)
        self.seed({})
        self.step()
        self.assertEqual(self.launched(), [self.B])

    def test_the_oldest_bean_held_by_an_older_lander_tip_does_not_starve_the_next(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.tip = T1
        self.seed({})
        # the lander holds an OLDER tip of A (READY at T2 while the coder's tip is T1)
        self.status = status_with(ready=f'  {self.A}--1b9d fleet/rex-codex-coder-aaaa@{T2[:9]} bean={self.A}\n')
        self.step()
        self.assertEqual(self.launched(), [self.B])

    def test_a_bean_the_lander_already_holds_is_adopted_and_the_next_one_starts_in_the_same_pass(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.seed({})
        self.status = status_with(ready=f'  {self.A}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} bean={self.A}\n')
        self.step()
        self.assertEqual(self.launched(), [self.B])
        self.assertEqual(self.state()['registered'][self.A]['tip'], T1)
        adopted = self.kinds('registered')
        self.assertEqual([(e['bean'], e.get('adopted')) for e in adopted], [(self.A, True)])

    def test_an_oldest_transient_failure_goes_behind_a_ready_bean(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.age_receipt(self.B, 100)
        self.seed({})
        self.land_rc = 27
        self.step()                                    # A starts and fails
        self.land_rc = 0
        self.step()                                    # A is reaped as a transient failure; B starts, not A again
        self.assertEqual(self.launched(), [self.A, self.B])
        self.assertEqual(self.state().get('spent', {}), {})
        self.assertEqual(self.state()['retry_at'][self.A]['tip'], T1)

    def test_a_backed_off_bean_is_retried_when_it_is_the_only_one(self):
        self.add_team(self.A)
        self.seed({})
        self.land_rc = 27
        self.step()
        self.step()
        self.assertEqual(self.launched(), [self.A, self.A])

    def test_a_failure_after_the_launch_starts_nothing_more_and_is_no_failure_of_the_bean(self):
        # Opus round 1: save_state raising once the launcher runs must not read as "nothing launched" (-> a second launch)
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.seed({})
        self.land_hangs = True
        real = self.m.fc.save_state

        def save_state(path, state):
            if state.get('registering'):
                raise OSError(28, 'No space left on device')
            return real(path, state)
        self.m.fc.save_state = save_state
        self.addCleanup(setattr, self.m.fc, 'save_state', real)
        state = {'registered': {}, 'spent': {}}
        self.m.land([], state)
        self.assertEqual(self.launched(), [self.A])                      # exactly ONE launch
        self.assertIn(self.A, state['registering'])
        self.assertNotIn(self.A, state.get('retry_at', {}))              # not put into backoff
        self.assertFalse((self.m.TEAMS / self.A / 'lander-notice.md').exists())

    def test_a_held_other_bean_is_not_counted_as_waiting(self):
        self.add_team(self.A)
        self.seed({})
        self.status = status_with(ready=f'  {self.A}--1b9d fleet/rex-codex-coder-aaaa@{T2[:9]} bean={self.A}\n')
        self.step()
        self.assertEqual(self.kinds('sample')[-1]['waiting'], 0)

    def test_a_launcher_the_state_file_lost_is_still_running_so_no_second_one_starts(self):
        # Opus round 2: the state save keeps failing (disk full across the tick); the next tick has no registering entry
        self.add_team(self.A)
        self.seed({})
        self.land_hangs = True
        real = self.m.fc.save_state

        def save_state(path, state):
            if state.get('registering'):
                raise OSError(28, 'No space left on device')
            return real(path, state)
        self.m.fc.save_state = save_state
        self.addCleanup(setattr, self.m.fc, 'save_state', real)
        state = self.m.fc.load_state(self.m.STATE)
        self.m.land([], state)
        with self.assertRaises(OSError):
            self.m.fc.save_state(self.m.STATE, state)                  # the tick's own save fails too
        first_files = sorted(p.name for p in self.m.REGISTERING.iterdir())
        self.m.fc.save_state = real                                     # tick 2: saves work again
        state = self.m.fc.load_state(self.m.STATE)
        self.assertNotIn(self.A, state.get('registering', {}))
        self.m.land([], state)
        self.assertEqual(self.launched(), [self.A])                      # exactly ONE launch in total
        self.assertEqual(sorted(p.name for p in self.m.REGISTERING.iterdir()), first_files)   # none of its files deleted

    def test_the_real_process_list_finds_a_launcher_by_its_argv_only(self):
        fresh = load_conductor()
        fresh.REGISTERING = Path(self.tmp.name) / 'registering'
        mine = subprocess.Popen(['sh', '-c', 'sleep 30; :', 'factory-land-launch', str(fresh.REGISTERING / 'x.rc')], start_new_session=True)
        other = subprocess.Popen(['sh', '-c', 'sleep 30; :', 'factory-land-launch', '/elsewhere/x.rc'], start_new_session=True)
        for proc in (mine, other):
            self.addCleanup(lambda p=proc: (p.kill(), p.wait()))
        found = fresh.live_launchers()
        self.assertEqual([l['pid'] for l in found], [str(mine.pid)])
        self.assertIsNotNone(found[0]['age'])
        self.assertLess(found[0]['age'], 60)

    def lost(self, age, rc=None):
        rc = rc or str(self.m.REGISTERING / f'{self.A}-{T1[:10]}-zz.rc')
        return {'pid': '4242', 'age': age, 'command': f'sh -c x factory-land-launch /f/factory-land {self.A} {T1} {rc[:-3]}.log {rc}'}

    def record_commands(self):
        """Record every argv given to subprocess.run (passed through); the injected run helper and launch are read from self.calls."""
        self.argvs = []
        real = self.m.subprocess.run
        self.addCleanup(setattr, self.m.subprocess, 'run', real)
        self.m.subprocess.run = lambda argv, *a, **k: (self.argvs.append(list(argv) if not isinstance(argv, str) else [argv]), real(argv, *a, **k))[1]

    def assert_no_kill_command(self):
        every = self.argvs + [c[1] for c in self.calls if c[0] == 'run'] + [l['argv'] for l in getattr(self, 'launches', [])]
        bad = [a for a in every if any(w in os.path.basename(str(x)) for x in a for w in ('kill', 'pkill', 'killall'))
               or any(' kill ' in f' {x} ' or 'kill -' in str(x) for x in a)]
        self.assertEqual(bad, [])

    def lost_setup(self, age, with_child=False):
        self.add_team(self.A)
        self.seed({})
        self.m.REGISTERING.mkdir(parents=True, exist_ok=True)
        self.lost_files = [self.m.REGISTERING / f'{self.A}-{T1[:10]}-zz{suffix}' for suffix in ('.log', '.rc.tmp')]
        for f in self.lost_files:
            f.write_text('x')
        self.child = None
        if with_child:
            self.child = subprocess.Popen(['sleep', '60'], start_new_session=True)      # harmless: must still be alive afterwards
            self.addCleanup(lambda: (self.child.kill(), self.child.wait()))
        self.record_commands()
        self.live = [self.lost(age)]
        if self.child:
            self.live[0]['pid'] = str(self.child.pid)
        self.alerts = lambda: [e for e in self.state().get('alert_outbox', []) if e['kind'] == 'launcher_overdue']
        self.signals = []
        for name in ('kill', 'killpg'):                  # must-fire: any signal sent to anything raises the flag
            real = getattr(self.m.os, name)
            self.addCleanup(setattr, self.m.os, name, real)
            setattr(self.m.os, name, lambda pid, sig, _r=real: (self.signals.append((pid, sig)), _r(pid, sig))[1] if sig == 0 else self.signals.append((pid, sig)))

    def test_a_young_lost_launcher_raises_no_alert_and_blocks_a_start(self):
        self.lost_setup(60)
        self.step()
        self.assertEqual(self.alerts(), [])
        self.assertEqual(self.launched(), [])
        self.assertTrue(all(f.exists() for f in self.lost_files))

    def test_an_old_lost_launcher_raises_an_alert_and_is_not_killed(self):
        self.lost_setup(fc.LAUNCH_TIMEOUT_SECONDS + 1, with_child=True)
        self.step()
        alerts = self.alerts()
        self.assertEqual(len(alerts), 1)
        self.assertIn(self.A, alerts[0]['line'])
        self.assertIn(str(self.child.pid), alerts[0]['line'])
        self.assertIn(str(fc.LAUNCH_TIMEOUT_SECONDS + 1), alerts[0]['line'])
        self.assertIsNone(self.child.poll())                       # still alive
        self.assertEqual([s for s in self.signals if s[1] != 0], [])
        self.assert_no_kill_command()
        self.assertTrue(all(f.exists() for f in self.lost_files))   # its files are kept too
        self.assertEqual(self.launched(), [])                       # and it still blocks a second launch

    def test_an_old_lost_launcher_alerts_once_across_ticks(self):
        self.lost_setup(fc.LAUNCH_TIMEOUT_SECONDS + 100, with_child=True)
        self.step()
        self.step()
        self.assertEqual(len(self.alerts()) + sum(1 for k in self.state().get('alert_sent', []) if k.startswith('launcher_overdue:lost:')), 1)
        self.assertIsNone(self.child.poll())

    def test_a_lost_launcher_at_exactly_the_bound_raises_no_alert(self):
        self.lost_setup(fc.LAUNCH_TIMEOUT_SECONDS)
        self.step()
        self.assertEqual(self.alerts(), [])

    def test_a_lost_launcher_with_an_unparseable_age_raises_no_alert_and_blocks(self):
        self.lost_setup(None)
        self.step()
        self.assertEqual(self.alerts(), [])
        self.assertEqual(self.launched(), [])

    def test_parse_etime_is_exact_or_none(self):
        p = self.m.parse_etime
        self.assertEqual((p('00:05'), p('12:34'), p('1:02:03'), p('2-03:04:05')), (5, 754, 3723, 2 * 86400 + 3 * 3600 + 4 * 60 + 5))
        for bad in ('', 'abc', '5', '1:2', '1-2', '12:3x', None):
            self.assertIsNone(p(bad), bad)

    def test_a_failing_ps_is_cannot_tell_and_starts_nothing(self):
        self.add_team(self.A)
        self.seed({})
        self.m.live_launchers = self.real_live_launchers
        real = self.m.subprocess.run
        self.m.subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, '', 'ps: broken')
        self.addCleanup(setattr, self.m.subprocess, 'run', real)
        with self.assertRaises(RuntimeError):
            self.m.live_launchers()
        self.step()
        self.assertEqual(self.launched(), [])

    def test_when_the_process_list_cannot_be_read_nothing_starts(self):
        self.add_team(self.A)
        self.seed({})

        def broken():
            raise OSError('ps failed')
        self.m.live_launchers = broken
        self.step()
        self.assertEqual(self.launched(), [])

    # --- reaping
    def test_reap_refusal_exit_spends_the_tip_and_continues(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.seed({})
        self.land_rc = 10
        self.land_err = 'factory-land: held list lacks 1303_x.sql'
        self.step()
        self.land_rc = 0
        self.step()
        state = self.state()
        self.assertEqual(state['spent'], {self.A: [T1]})
        self.assertEqual(len(state['alert_outbox']), 1)
        self.assertEqual(self.launched(), [self.A, self.B])
        self.assertEqual([e['reason'] for e in self.kinds('closed')], ['refused'])

    def test_reap_transient_exit_does_not_spend_the_tip(self):
        self.add_team(self.A)
        self.seed({})
        self.land_rc = 27
        self.step()
        self.step()
        self.assertEqual(self.state().get('spent', {}), {})
        self.assertNotIn(self.A, self.state()['registered'])

    def test_reap_dead_pid_without_rc_is_transient(self):
        self.add_team(self.A)
        entry = self.running_entry(self.A, pid=2 ** 22 + 777)
        self.seed_registering(self.A, entry)
        self.land_hangs = True
        self.step()
        self.assertEqual(self.state().get('spent', {}), {})
        self.assertIn('did not finish', (self.m.TEAMS / self.A / 'lander-notice.md').read_text())
        self.assertEqual(self.launched(), [self.A])             # dropped, then retried (alone) in the same pass

    def test_an_unreadable_exit_file_is_transient(self):
        self.add_team(self.A)
        entry = self.running_entry(self.A, pid=2 ** 22 + 777)
        Path(entry['rc_file']).parent.mkdir(parents=True, exist_ok=True)
        Path(entry['rc_file']).write_text('garbage')
        self.seed_registering(self.A, entry)
        self.land_hangs = True
        self.step()
        self.assertEqual(self.state().get('spent', {}), {})

    def test_a_tracked_launch_past_the_local_bound_alerts_and_is_never_killed_and_keeps_its_entry(self):
        self.add_team(self.A)
        self.add_team(self.B)
        child = subprocess.Popen(['sleep', '60'], start_new_session=True)       # harmless child standing in for the launcher
        self.addCleanup(lambda: (child.kill(), child.wait()))
        sent = []
        for name in ('kill', 'killpg'):
            real = getattr(self.m.os, name)
            self.addCleanup(setattr, self.m.os, name, real)
            setattr(self.m.os, name, lambda pid, sig, _r=real: _r(pid, sig) if sig == 0 else sent.append((pid, sig)))
        self.record_commands()
        self.seed_registering(self.A, self.running_entry(self.A, pid=child.pid, age=700))
        self.step()
        self.assert_no_kill_command()
        self.assertIsNone(child.poll())                                          # still alive
        self.assertEqual(sent, [])
        self.assertIn(self.A, self.state()['registering'])                       # the entry stays: nothing overlaps it
        self.assertEqual(self.launched(), [])
        alerts = [e for e in self.state()['alert_outbox'] if e['kind'] == 'launcher_overdue']
        self.assertEqual(len(alerts), 1)
        self.assertIn(self.A, alerts[0]['line'])
        self.assertIn(str(child.pid), alerts[0]['line'])
        self.assertEqual(self.state().get('spent', {}), {})
        self.step()                                                              # alerts once per attempt
        self.assertEqual(len([e for e in self.state()['alert_outbox'] if e['kind'] == 'launcher_overdue']), 1)

    def test_an_overdue_launcher_that_then_exits_is_reaped_by_its_exit_file(self):
        self.add_team(self.A)
        entry = self.running_entry(self.A, age=700)
        self.seed_registering(self.A, entry)
        self.step()
        self.assertIn(self.A, self.state()['registering'])
        Path(entry['rc_file']).parent.mkdir(parents=True, exist_ok=True)
        Path(entry['rc_file']).write_text('0\n')
        self.step()
        self.assertNotIn(self.A, self.state().get('registering', {}))
        self.assertIn(self.A, self.state()['registered'])

    def test_no_production_code_path_can_signal_a_launcher(self):
        # guard: the tooling may probe a pid with signal 0 (pid_alive) and nothing else
        import re as _re
        root = Path(__file__).resolve().parent.parent
        for path in list((root / 'bin').glob('factory-*')) + list((root / 'lib').glob('factory_*.py')):
            if path.is_dir():
                continue
            text = path.read_text()
            self.assertNotRegex(text, r'\bkill_launcher\b', path.name)
            self.assertNotRegex(text, r'os\.killpg\s*\(', path.name)
            self.assertNotRegex(text, r'\bSIG(KILL|TERM|INT|HUP|QUIT)\b', path.name)
            self.assertNotRegex(text, r'(?<!\bos)\.(kill|terminate|send_signal)\s*\(', path.name)
            self.assertNotRegex(text, r"""\[\s*['"](kill|pkill|killall)['"]""", path.name)
            self.assertNotRegex(text, r'\b(pkill|killall)\b', path.name)
            self.assertNotRegex(text, r'(?<![\w.-])kill\s+-\w+', path.name)
            for call in _re.findall(r'os\.kill\s*\((.*)', text):
                self.assertTrue(call.replace(' ', '').rstrip(')').endswith(',0'), f'{path.name}: os.kill({call})')

    def test_pid_alive_is_the_existing_helper_and_a_permission_error_is_not_death(self):
        real = self.m.os.kill

        def kill(pid, sig):
            raise PermissionError()
        self.m.os.kill = kill
        self.addCleanup(setattr, self.m.os, 'kill', real)
        self.assertTrue(self.m.pid_alive(1234))
        self.assertEqual(self.m.fc.reap_decision({'at': 0}, 5, None, self.m.pid_alive(1234)), ('wait', None))

    def test_a_same_tip_retry_never_reads_the_previous_attempts_exit_file(self):
        self.add_team(self.A)
        self.seed({})
        self.land_rc = 27
        self.step()
        first = self.state()['registering'][self.A]['rc_file']
        self.assertTrue(Path(first).exists())
        self.land_hangs = True                         # the retry's launcher is alive and has written nothing yet
        self.step()                                    # reaps the transient rc, retries the same tip
        second = self.state()['registering'][self.A]
        self.assertNotEqual(first, second['rc_file'])
        self.assertFalse(Path(first).exists())          # the stale exit file was deleted before the retry
        self.step()
        self.step()
        self.assertEqual(self.launched(), [self.A, self.A])                 # still running: not reaped, no third launch
        self.assertEqual(self.state()['registering'][self.A]['rc_file'], second['rc_file'])
        self.assertNotIn(self.A, self.state()['registered'])

    def test_start_registration_returns_the_entry_persisted_without_waiting(self):
        self.add_team(self.A)
        state = {'registered': {}}
        self.land_hangs = True
        entry = self.m.start_registration(self.A, T1, state)
        self.assertEqual(entry, state['registering'][self.A])
        self.assertEqual(self.state()['registering'][self.A], entry)       # on disk before land() returns
        self.assertEqual(entry['pid'], os.getpid())
        self.assertIn(entry['attempt'], entry['rc_file'])

    def test_the_launch_is_positional_and_the_exit_file_atomic(self):
        self.add_team(self.A)
        self.seed({})
        self.step()
        argv = self.launches[-1]['argv']
        self.assertEqual(argv[:3], ['sh', '-c', self.m.LAUNCH_SCRIPT])
        self.assertNotIn(self.A, self.m.LAUNCH_SCRIPT)
        self.assertNotIn(T1, self.m.LAUNCH_SCRIPT)
        self.assertEqual(argv[4:7], [str(self.m.HERE / 'factory-land'), self.A, T1])
        # run the real script with a stand-in factory-land, in a directory whose name would break an interpolated shell
        folder = Path(self.tmp.name) / "odd dir; touch pwned '"
        folder.mkdir()
        fake = folder / 'factory-land'
        fake.write_text('#!/bin/sh\necho "hello $1 $2"; echo oops >&2; exit 7\n')
        fake.chmod(0o755)
        log_file, rc_file = folder / 'x.log', folder / 'x.rc'
        spy = folder / 'bin'
        spy.mkdir()
        (spy / 'mv').write_text(f'#!/bin/sh\necho "$1 $2" >> "{folder}/mv.calls"\nexec /bin/mv "$@"\n')
        (spy / 'mv').chmod(0o755)
        subprocess.run(['sh', '-c', self.m.LAUNCH_SCRIPT, 'launch', str(fake), self.A, T1, str(log_file), str(rc_file)], check=True,
                       env={'PATH': f'{spy}:/usr/bin:/bin'})
        self.assertEqual((folder / 'mv.calls').read_text().strip(), f'{rc_file}.tmp {rc_file}')   # published by rename, never written in place
        self.assertEqual(rc_file.read_text(), '7\n')
        self.assertIn('hello app4-aaaa', log_file.read_text())
        self.assertIn('oops', log_file.read_text())
        self.assertFalse((folder / 'x.rc.tmp').exists())
        self.assertFalse((folder.parent / 'pwned').exists())

    def test_reap_runs_after_check_registrations_so_an_ssh_failure_loses_nothing(self):
        self.add_team(self.A)
        self.add_team(self.B)
        done_entry = self.running_entry(self.A, pid=2 ** 22 + 5)
        Path(done_entry['rc_file']).parent.mkdir(parents=True, exist_ok=True)
        Path(done_entry['rc_file']).write_text('0\n')
        self.m.fc.save_state(self.m.STATE, {'registered': {self.B: {'tip': T1, 'at': self.m.fc.now() - OLD_AGE}}, 'spent': {},
                                            'registering': {self.A: done_entry}})
        before = self.m.STATE.read_bytes()
        self.raise_on_status = True
        self.step()
        self.assertEqual(self.m.STATE.read_bytes(), before)               # the entry is still there to be reaped next tick
        self.raise_on_status = False
        self.step()
        self.assertEqual(self.state()['registered'][self.A]['tip'], T1)

    def test_land_one_exception_does_not_stop_other_beans(self):
        self.add_team(self.A)
        self.add_team(self.B)
        self.age_receipt(self.A, 500)
        self.seed({})
        real = self.m.read_receipts

        def read_receipts(bean):
            if bean == self.A:
                raise RuntimeError('unreadable receipts')
            return real(bean)
        self.m.read_receipts = read_receipts
        self.step()
        self.assertEqual(self.launched(), [self.B])
        self.assertIn('unreadable receipts', self.m.LOG.read_text())

    def test_a_bean_that_is_registering_is_not_a_candidate(self):
        self.add_team(self.A)
        self.seed_registering(self.A, self.running_entry(self.A))
        self.step()
        self.assertEqual(self.kinds('ready'), [])

    # --- must not regress: the receipt rule is untouched
    def test_changes_receipt_at_the_exact_tip_still_refuses(self):
        self.add_team(self.A)
        self.receipt(self.A, 'sol', 'CHANGES')
        self.seed({})
        self.step()
        self.step()
        self.assertEqual(self.launched(), [])

    def test_stale_receipt_tip_still_does_not_register(self):
        self.add_team(self.A, approve_tip=T2)
        self.seed({})
        self.step()
        self.step()
        self.assertEqual(self.launched(), [])

    # --- throughput events
    def test_ready_event_written_once_per_tip(self):
        self.add_team(self.A)
        self.seed({})
        self.m.lander_busy = lambda: True
        for _ in range(3):
            self.step()
        self.assertEqual([(e['bean'], e['tip']) for e in self.kinds('ready')], [(self.A, T1)])
        self.tip = T2
        self.receipt(self.A, 'opus', 'APPROVE', tip=T2)
        self.step()
        self.assertEqual([e['tip'] for e in self.kinds('ready')], [T1, T2])

    def test_registered_event_is_the_exit_file_mtime(self):
        self.add_team(self.A)
        self.seed({})
        self.step()
        rc = Path(self.state()['registering'][self.A]['rc_file'])
        os.utime(rc, (1_700_000_000, 1_700_000_000))
        self.step()
        self.assertEqual([(e['bean'], e['at']) for e in self.kinds('registered')], [(self.A, 1_700_000_000)])

    def test_on_main_event_is_the_earliest_matching_commit(self):
        self.add_team(self.A)
        at = self.m.fc.now() - OLD_AGE
        self.seed({self.A: {'tip': T1, 'at': at}})
        lines = [f'{"c" * 40} {at + 900} feat({self.A}): second', f'{"d" * 40} {at + 300} fix({self.A}): first']
        self.step(lines=lines)
        self.assertEqual([(e['bean'], e['at']) for e in self.kinds('on_main')], [(self.A, at + 300)])

    def test_a_dropped_registration_closes_its_pair(self):
        self.add_team(self.A)
        self.seed({self.A: {'tip': T1, 'at': self.m.fc.now() - OLD_AGE}})
        self.status = status_with(dropped=f'  {self.A}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} cannot compose\n')
        self.step()
        self.assertEqual([e['reason'] for e in self.kinds('closed')], ['dropped'])

    def test_failed_metrics_write_does_not_abort_land(self):
        self.add_team(self.A)
        self.seed({})
        blocker = Path(self.tmp.name) / 'blocker'
        blocker.write_text('a file where a directory should be')
        self.m.THROUGHPUT_LOG = blocker / 'factory-throughput.jsonl'
        self.step()
        self.assertEqual(self.launched(), [self.A])
        self.assertIn('throughput log write failed', self.m.LOG.read_text())


class AlertOutbox(unittest.TestCase):
    def test_enqueue_is_idempotent_per_key(self):
        state = {}
        fc.enqueue_alert(state, 'k1', 'app4-aaaa', 'lander_refused', 'line1')
        fc.enqueue_alert(state, 'k1', 'app4-aaaa', 'lander_refused', 'line2')
        self.assertEqual(len(state['alert_outbox']), 1)

    def test_a_sent_key_is_never_queued_again(self):
        state = {'alert_sent': ['k1']}
        fc.enqueue_alert(state, 'k1', 'app4-aaaa', 'lander_refused', 'line1')
        self.assertEqual(state.get('alert_outbox', []), [])

    def test_a_new_tip_is_a_new_alert(self):
        state = {}
        fc.enqueue_alert(state, 'refused:app4-aaaa:aaaaaaaaaa', 'app4-aaaa', 'lander_refused', 'line1')
        fc.enqueue_alert(state, 'refused:app4-aaaa:bbbbbbbbbb', 'app4-aaaa', 'lander_refused', 'line2')
        self.assertEqual(len(state['alert_outbox']), 2)

    def test_the_sent_list_is_capped_at_500_newest_last(self):
        state = {'alert_outbox': [{'key': f'k{i}', 'bean': 'b', 'kind': 'k', 'line': 'l'} for i in range(600)]}
        fc.drain_outbox(state, lambda entry: None)
        self.assertEqual(len(state['alert_sent']), 500)
        self.assertEqual(state['alert_sent'][-1], 'k599')

    def test_drain_removes_only_what_was_written(self):
        state = {'alert_outbox': [{'key': 'k1', 'bean': 'b', 'kind': 'k', 'line': 'l1'},
                                  {'key': 'k2', 'bean': 'b', 'kind': 'k', 'line': 'l2'}]}

        def write(entry):
            if entry['key'] == 'k1':
                raise OSError('no write')

        delivered = fc.drain_outbox(state, write)
        self.assertEqual([e['key'] for e in delivered], ['k2'])
        self.assertEqual([e['key'] for e in state['alert_outbox']], ['k1'])
        self.assertEqual(state['alert_sent'], ['k2'])
        json.dumps(state)

    def test_state_with_outbox_survives_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            state = {}
            fc.enqueue_alert(state, 'k1', None, 'repeat_failure', 'line1')
            fc.save_state(Path(d) / 's.json', state)
            self.assertEqual(fc.load_state(Path(d) / 's.json')['alert_outbox'][0]['key'], 'k1')

    def test_a_state_file_from_before_this_change_takes_alerts_and_failures(self):
        state = {'registered': {}, 'spent': {}}
        fc.note_failure(state, 'release', None, 'x')
        fc.enqueue_alert(state, 'k', None, 'repeat_failure', 'l')
        self.assertEqual(len(state['failures']), 1)
        self.assertEqual(len(state['alert_outbox']), 1)


class ReviewerWiring(ConductorCase):
    """land() reads all four receipts, decides through fc.admission with the real criticality/roster wiring (app4-qpbi)."""
    A, B = 'app4-aaaa', 'app4-bbbb'
    ROSTER = 'export FLEET_ROSTER="factory-opus-reviewer:claude factory-carbon-reviewer:agy"\n'

    def team(self, bean, **verdicts):
        """A team whose reviewers wrote exactly these receipts (add_team's default Opus receipt is removed)."""
        self.add_team(bean)
        (self.m.REPORTS / f'factory-opus-reviewer-review-{bean}-by-codex-coder.md').unlink()
        for who, verdict in verdicts.items():
            self.receipt(bean, who, verdict)

    def registered_beans(self):
        return [c[1][1] for c in self.factory_land_calls()]

    def test_a_simple_bean_with_only_a_light_receipt_is_registered(self):
        self.team(self.A, light='APPROVE')
        self.step()
        self.assertEqual(self.registered_beans(), [self.A])
        self.step()
        self.assertEqual(self.state()['registered'][self.A]['tip'], T1)

    def test_a_critical_bean_with_only_a_light_receipt_is_not_registered(self):
        self.criticality_reasons = ['fleet_control']
        self.team(self.A, light='APPROVE')
        self.step()
        self.assertEqual(self.factory_land_calls(), [])

    def test_a_critical_bean_with_only_opus_is_not_registered_and_with_opus_plus_sol_or_carbon_is(self):
        self.criticality_reasons = ['migration_or_schema']
        cases = (({'opus': 'APPROVE'}, 0), ({'sol': 'APPROVE', 'carbon': 'APPROVE'}, 0),
                 ({'opus': 'APPROVE', 'sol': 'APPROVE'}, 1), ({'opus': 'APPROVE', 'carbon': 'APPROVE'}, 1))
        for n, (verdicts, expected) in enumerate(cases):
            with self.subTest(verdicts=verdicts):
                self.team_beans.clear()
                self.calls.clear()
                self.seed({})
                self.team(f'app4-c00{n}', **verdicts)
                self.step()
                self.assertEqual(len(self.factory_land_calls()), expected)

    def test_criticality_is_asked_about_the_first_coder_worktree_and_the_conductor_checkout(self):
        self.team(self.A, opus='APPROVE')
        self.step()
        self.assertEqual(self.criticality_calls, [(self.A, str(self.m.WORKTREES / f'{self.A}-coder-x'), T1, str(self.m.REPO))])

    def test_a_crashing_criticality_counts_as_critical_never_as_simple(self):
        self.criticality_reasons = RuntimeError('helper crashed')
        self.team(self.A, opus='APPROVE')
        self.step()
        self.assertEqual(self.factory_land_calls(), [])
        self.assertIn('treating it as critical', self.m.LOG.read_text())

    def test_criticality_is_not_read_when_nothing_can_register(self):
        self.team(self.A, opus='APPROVE')
        self.seed({self.A: {'tip': T1, 'at': self.m.fc.now()}})
        self.status = status_with(ready=f'  {self.A}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} bean={self.A}\n')
        self.step()
        self.assertEqual(self.criticality_calls, [])

    def test_a_changes_receipt_blocks_whoever_wrote_it(self):
        self.team(self.A, opus='APPROVE', light='CHANGES')
        self.step()
        self.assertEqual(self.factory_land_calls(), [])

    def test_carbon_alone_on_a_simple_bean_registers_only_when_the_lander_rosters_carbon(self):
        self.team(self.A, carbon='APPROVE')
        self.step()
        self.assertEqual(self.factory_land_calls(), [])
        self.roster_text = self.ROSTER
        self.step()
        self.assertEqual(self.registered_beans(), [self.A])

    def test_the_roster_is_read_over_ssh_with_the_sed_command_that_prints_the_line(self):
        self.team(self.A, carbon='APPROVE')
        self.roster_text = self.ROSTER
        self.step()
        commands = [c[1] for c in self.calls if c[0] == 'ssh' and 'FLEET_ROSTER' in c[1]]
        self.assertEqual(commands, [flp.ROSTER_REMOTE_COMMAND])
        self.assertEqual(flp.ROSTER_REMOTE_COMMAND, "sed -n '/^\\(export \\)\\{0,1\\}FLEET_ROSTER=/p' ~/.config/rex-fleet/env")

    def test_the_roster_is_not_read_when_the_answer_does_not_depend_on_it(self):
        self.team(self.A, opus='APPROVE')
        self.step()
        self.assertEqual([c for c in self.calls if c[0] == 'ssh' and 'FLEET_ROSTER' in c[1]], [])

    def test_an_unreadable_roster_is_a_notice_not_ready_not_spent_and_the_next_bean_goes_on(self):
        self.roster_fails = True
        self.team(self.A, carbon='APPROVE')
        self.team(self.B, opus='APPROVE')
        self.step()
        self.assertEqual(self.registered_beans(), [self.B])
        self.assertIn('roster', (self.m.TEAMS / self.A / 'lander-notice.md').read_text())
        self.assertNotIn(self.A, self.state().get('spent', {}))
        self.assertNotIn(self.A, self.state()['registered'])

    def test_a_roster_line_that_cannot_be_parsed_is_an_unreadable_roster_not_a_no(self):
        self.roster_text = 'FLEET_ROSTER="factory-carbon-reviewer:agy\n'
        self.team(self.A, carbon='APPROVE')
        self.step()
        self.assertEqual(self.factory_land_calls(), [])
        self.assertTrue((self.m.TEAMS / self.A / 'lander-notice.md').exists())

    def test_a_failing_notice_write_is_logged_and_the_next_bean_is_still_considered(self):
        self.roster_fails = True
        self.team(self.A, carbon='APPROVE')
        self.team(self.B, opus='APPROVE')
        self.m.TEAMS.rmdir()
        self.m.TEAMS.write_text('a file where the teams directory should be')
        self.step()
        self.assertEqual(self.registered_beans(), [self.B])
        self.assertIn('could not write lander-notice.md', self.m.LOG.read_text())

    def test_a_failing_notice_write_does_not_abort_a_transient_failure_pass_either(self):
        self.land_rc = 28
        self.land_err = 'admission helper failed'
        self.team(self.A, opus='APPROVE')
        self.team(self.B, opus='APPROVE')
        self.m.TEAMS.rmdir()
        self.m.TEAMS.write_text('a file where the teams directory should be')
        self.step()
        self.step()      # A is reaped (transient, behind B now), B starts
        self.assertEqual(self.registered_beans(), [self.A, self.B])

    def test_the_old_needed_reviewers_helper_is_gone(self):
        self.assertFalse(hasattr(self.m, 'needed_reviewers'))


class AdmitDecision(unittest.TestCase):
    """flp.admit: the decision factory-land runs, with unreadable diffs and beans and the refusal text."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.reports = Path(tmp.name)
        self.reasons = []
        original = flp.criticality
        flp.criticality = lambda *a: list(self.reasons)
        self.addCleanup(setattr, flp, 'criticality', original)

    def receipt(self, who, verdict='APPROVE', tip=TIP):
        (self.reports / f'factory-{who}-reviewer-review-app4-x-by-codex-coder.md').write_text(f'x\n\nREVIEWED: {tip}\nVERDICT: {verdict}\n')

    def admit(self, roster='', *, critical_called=None):
        return flp.admit(str(self.reports), '/wt', TIP, 'app4-x', '/co', lambda: roster)

    def test_an_unreadable_diff_or_bean_that_blocks_admission_raises_so_the_caller_exits_2(self):
        for reason in ('unreadable_diff', 'unreadable_bean'):
            with self.subTest(reason=reason):
                self.reasons = [reason]
                self.receipt('opus')
                with self.assertRaisesRegex(ValueError, reason):
                    self.admit()

    def test_an_unreadable_diff_does_not_block_what_opus_and_sol_already_admit(self):
        self.reasons = ['unreadable_diff']
        self.receipt('opus')
        self.receipt('sol')
        self.assertEqual(self.admit()[0], 'ADMIT')

    def test_a_genuinely_critical_refusal_is_a_refusal_not_an_error_and_names_the_reasons(self):
        self.reasons = ['migration_or_schema']
        self.receipt('opus')
        kind, message = self.admit()
        self.assertEqual(kind, 'REFUSE')
        self.assertIn('critical bean (migration_or_schema)', message)

    def test_a_light_receipt_is_listed_only_for_a_simple_bean(self):
        self.receipt('light')
        self.assertEqual(self.admit()[0], 'ADMIT')
        self.reasons = ['money']
        self.assertEqual(self.admit()[0], 'REFUSE')

    def test_a_roster_failure_propagates_and_is_asked_once(self):
        self.receipt('carbon')
        asked = []

        def roster():
            asked.append(1)
            raise ValueError('ssh died')
        with self.assertRaisesRegex(ValueError, 'ssh died'):
            flp.admit(str(self.reports), '/wt', TIP, 'app4-x', '/co', roster)
        self.assertEqual(asked, [1])

    def test_an_unreadable_receipt_is_an_error_not_an_absent_one(self):
        (self.reports / 'factory-opus-reviewer-review-app4-x-by-codex-coder.md').mkdir()
        with self.assertRaises(OSError):
            self.admit()


class LandAndConductorDecideTheSame(ConductorCase):
    """factory-land's `admit` (flp.admit, the function the script runs) and the conductor's land() (the real wiring, receipts
    read from the same directory) over every combination of the four reviewers, so neither can drift (app4-qpbi)."""
    BEAN = 'app4-aaaa'
    STATES = ('APPROVE', 'CHANGES', 'stale', None)

    def write(self, who, state):
        path = self.m.REPORTS / f'factory-{who}-reviewer-review-{self.BEAN}-by-codex-coder.md'
        if state is None:
            path.unlink(missing_ok=True)
        else:
            tip = 'd' * 40 if state == 'stale' else self.tip
            verdict = 'CHANGES' if state == 'CHANGES' else 'APPROVE'
            path.write_text(f'x\n\nREVIEWED: {tip}\nVERDICT: {verdict}\n')

    def test_every_combination(self):
        import itertools
        self.add_team(self.BEAN)
        checked = admitted = 0
        for states in itertools.product(self.STATES, repeat=4):
            for critical, rostered in itertools.product((False, True), repeat=2):
                self.criticality_reasons = ['migration_or_schema'] if critical else []
                self.roster_text = 'FLEET_ROSTER="factory-carbon-reviewer:agy"\n' if rostered else 'FLEET_ROSTER="factory-opus-reviewer:claude"\n'
                for who, state in zip(fc.REVIEWERS, states):
                    self.write(who, state)
                kind, detail = flp.admit(str(self.m.REPORTS), str(self.m.WORKTREES / f'{self.BEAN}-coder-x'), self.tip, self.BEAN,
                                         str(self.m.REPO), lambda: self.roster_text)
                self.calls.clear()
                self.seed({})
                self.step()
                conductor = len(self.factory_land_calls()) == 1
                self.assertEqual(kind == 'ADMIT', conductor, (states, critical, rostered, kind, detail))
                checked += 1
                admitted += conductor
        self.assertEqual(checked, 1024)
        self.assertTrue(0 < admitted < checked)


class AlertWiring(ConductorCase):
    BEAN = 'app4-aaaa'
    log_mtime = None

    def registered(self, tip=T1, age=OLD_AGE):
        return {self.BEAN: {'tip': tip, 'at': self.m.fc.now() - age}}

    def alerts(self):
        return self.m.ALERTS_LOG.read_text().splitlines() if self.m.ALERTS_LOG.exists() else []

    def drain(self):
        state = self.m.fc.load_state(self.m.STATE)
        self.m.fc.drain_outbox(state, self.m.write_alert)
        self.m.fc.save_state(self.m.STATE, state)

    def refused_setup(self, age=OLD_AGE, mtime_offset=0):
        self.add_team(self.BEAN)
        self.seed(self.registered(age=age))
        self.logs[self.BEAN] = REFUSAL
        self.log_mtime = self.m.fc.now() + mtime_offset
        self.status = status_with()
        self.ps = f'bash fleet-land.sh {self.BEAN}' if age < 900 else ''

    def fake_ssh(self, command, timeout=60):
        result = super().fake_ssh(command, timeout)
        if 'tail -n' in command and self.log_mtime is not None and result.stdout:
            result.stdout = f'MTIME {self.log_mtime}\n{result.stdout}'
        return result

    def test_a_refused_registration_writes_one_alert_line(self):
        self.refused_setup()
        self.step()
        state = self.state()
        self.assertEqual(state['spent'], {self.BEAN: [T1]})
        self.assertEqual([e['kind'] for e in state['alert_outbox']], ['lander_refused'])  # saved with the spent tip
        self.drain()
        self.assertEqual(len(self.alerts()), 1)
        self.assertRegex(self.alerts()[0], rf'Z {self.BEAN} lander_refused REFUSED READY')
        self.step()
        self.drain()
        self.assertEqual(len(self.alerts()), 1)

    def test_a_refusal_on_a_young_registration_is_read_at_once(self):
        self.refused_setup(age=YOUNG)
        self.step()
        self.assertEqual(self.state()['spent'], {self.BEAN: [T1]})

    def test_a_gating_registration_writes_no_alert(self):
        self.refused_setup()
        self.status = status_with(gating=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} bean={self.BEAN}\n')
        self.step()
        self.drain()
        self.assertEqual(self.alerts(), [])
        self.assertEqual(self.state().get('spent'), {})

    def test_a_stale_log_from_an_older_tip_is_ignored(self):
        self.refused_setup(age=YOUNG, mtime_offset=-3 * 3600)
        self.step()
        self.drain()
        self.assertEqual(self.alerts(), [])
        self.assertIn(self.BEAN, self.state()['registered'])

    def test_a_dropped_registration_alerts_as_dropped(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        self.status = status_with(dropped=f'  {self.BEAN}--1b9d fleet/rex-codex-coder-aaaa@{T1[:9]} cannot compose\n')
        self.step()
        self.drain()
        self.assertRegex(self.alerts()[0], rf' {self.BEAN} lander_dropped dropped by the lander')

    def test_a_malformed_log_header_changes_nothing_and_is_an_error(self):
        self.refused_setup()
        self.logs[self.BEAN] = 'MTIME oops\n' + REFUSAL
        self.log_mtime = None
        before = self.m.STATE.read_bytes()
        self.step()
        self.assertEqual(self.m.STATE.read_bytes(), before)
        self.assertIn('land failed', self.m.LOG.read_text())

    def test_a_factory_land_refusal_exit_alerts_once(self):
        self.add_team(self.BEAN)
        self.seed({})
        self.land_rc = 15
        self.land_err = 'factory-land: stacked'
        self.step()
        self.step()
        self.drain()
        self.assertEqual(len(self.alerts()), 1)
        self.assertIn('lander_refused factory-land: stacked', self.alerts()[0])
        self.step()
        self.drain()
        self.assertEqual(len(self.alerts()), 1)

    def test_an_alert_write_failure_is_retried_and_written_once(self):
        self.refused_setup()
        good_dir, good_log = self.m.ALERTS_DIR, self.m.ALERTS_LOG
        blocker = good_dir.parent / 'blocker'
        blocker.write_text('a file where the directory should be')
        self.m.ALERTS_DIR, self.m.ALERTS_LOG = blocker, blocker / 'seat-alerts.log'
        self.step()
        self.drain()
        state = self.state()
        self.assertEqual(len(state['alert_outbox']), 1)
        self.assertEqual(state.get('alert_sent', []), [])
        self.m.ALERTS_DIR, self.m.ALERTS_LOG = good_dir, good_log
        self.drain()
        self.drain()
        self.assertEqual(len(self.alerts()), 1)
        self.assertEqual(self.state()['alert_outbox'], [])

    def run_failing(self, state, name='release', times=1):
        def boom():
            raise RuntimeError('rex timeout')
        for _ in range(times):
            with self.assertRaises(RuntimeError):
                self.m.fc.run_step(state, name, boom)

    def lines_after(self, state):
        self.m.fc.drain_outbox(state, self.m.write_alert)
        return [l for l in self.alerts() if 'repeat_failure' in l]

    def test_ten_failed_release_steps_write_exactly_one_alert_line(self):
        state = {}
        self.run_failing(state, times=9)
        self.assertEqual(self.lines_after(state), [])
        self.run_failing(state)
        self.assertEqual(len(self.lines_after(state)), 1)
        self.assertRegex(self.alerts()[0], r'Z - repeat_failure release:-:rex timeout x10')
        self.run_failing(state, times=9)
        self.assertEqual(len(self.lines_after(state)), 1)
        self.run_failing(state)
        self.assertEqual(len(self.lines_after(state)), 2)

    def test_ten_failures_then_a_success_then_ten_failures_alert_twice(self):
        state = {}
        clock = [1_000_000]
        original_now = self.m.fc.now
        self.m.fc.now = lambda: clock[0]
        self.addCleanup(lambda: setattr(self.m.fc, 'now', original_now))
        self.run_failing(state, times=10)
        self.assertEqual(len(self.lines_after(state)), 1)
        self.m.fc.run_step(state, 'release', lambda: 'ok')
        clock[0] += 60
        self.run_failing(state, times=10)
        self.assertEqual(len(self.lines_after(state)), 2)

    def test_an_ssh_failure_reading_the_lander_is_counted_once_as_land(self):
        self.add_team(self.BEAN)
        self.seed(self.registered())
        self.raise_on_status = True
        state = self.m.fc.load_state(self.m.STATE)
        before = json.dumps(state, sort_keys=True)
        self.run_failing_land(state)
        self.assertEqual(json.dumps({k: v for k, v in state.items() if k != 'failures'}, sort_keys=True), before)
        self.assertEqual({k: v['count'] for k, v in state['failures'].items()}, {'land:-:ssh exited <n>': 1})

    def run_failing_land(self, state):
        with self.assertRaises(RuntimeError):
            self.m.fc.run_step(state, 'land', lambda: self.m.land([], state))

    def test_ten_transient_registration_failures_alert_once(self):
        self.add_team(self.BEAN)
        self.seed({})
        self.land_rc = 20
        self.land_err = 'git fetch origin main failed'
        for _ in range(10):      # the first tick only starts a launch: nine failures are reaped
            self.step()
        self.assertEqual(self.state().get('alert_outbox', []), [])
        self.step()
        self.assertEqual([e['kind'] for e in self.state()['alert_outbox']], ['repeat_failure'])
        self.land_rc = 0
        self.step()      # reaps the failed launch, starts one that succeeds
        self.step()      # reaps the success
        self.assertEqual(self.state()['failures'], {})

    def test_reconcile_starts_counts_a_dead_start_and_resets_on_a_team(self):
        self.m.pid_alive = lambda pid: False
        state = {'starting': {'app4-aaaa': {'at': 1, 'pid': 11}, 'app4-bbbb': {'at': 2, 'pid': 12}}}
        self.team_beans = ['app4-bbbb']
        self.m.fc.note_failure(state, 'start', 'app4-bbbb', 'rex-team start exited without a team')
        self.m.reconcile_starts(state)
        self.assertEqual({k: v['count'] for k, v in state['failures'].items()}, {'start:app4-aaaa:rex-team start exited without a team': 1})
        self.assertEqual(state['starting'], {})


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

    def test_a_queued_bean_with_an_open_blocker_is_skipped_and_dropped_from_the_queue(self):
        """2026-12-22: x2p3, 4k52 and z7vf sat in keepfull-queue.txt from an earlier refill and were started although blocked."""
        self.write_local('app4-aaaa', 'todo')
        self.write_local('app4-bbbb', 'todo')
        self.main_files = {'app4-aaaa': '---\nstatus: todo\n---\n', 'app4-bbbb': '---\nstatus: todo\n---\n'}
        self.beans = [{'id': 'app4-aaaa', 'title': 'a', 'status': 'todo', 'body': '', 'blockedByIds': ['app4-zzzz']},
                      {'id': 'app4-bbbb', 'title': 'b', 'status': 'todo', 'body': ''},
                      {'id': 'app4-zzzz', 'title': 'z', 'status': 'in-progress', 'body': ''}]
        self.start(['app4-aaaa', 'app4-bbbb'])
        self.assertEqual(self.started(), ['app4-bbbb'])              # must fire: the blocked bean did not start
        self.assertNotIn('app4-aaaa', self.m.QUEUE.read_text())
        self.assertIn('skipping app4-aaaa: blocked by an unfinished bean', self.m.LOG.read_text())

    def test_wip_and_bean_definition_commits_do_not_satisfy_blockers(self):
        self.write_local('app4-aaaa', 'todo')
        self.write_local('app4-bbbb', 'todo')
        self.main_files = {'app4-aaaa': '---\nstatus: todo\n---\n', 'app4-bbbb': '---\nstatus: todo\n---\n'}
        self.beans = [
            {'id': 'app4-aaaa', 'title': 'Warehouse dependent', 'status': 'todo', 'blockedByIds': ['app4-9r3f', 'app4-843q']},
            {'id': 'app4-bbbb', 'title': 'Warehouse ready', 'status': 'todo'},
        ]
        lines = [
            'a' * 40 + ' 1 wip(app4-9r3f): shared metric query module (parked, not in review)',
            'b' * 40 + ' 2 beans(app4-843q): MCS history store definition',
            'c' * 40 + ' 3 feat(app4-bgcw): freeze the catalog',
        ]
        self.assertEqual(self.m.landed_ids(lines), {'app4-bgcw'})
        self.m.QUEUE.write_text('app4-aaaa\napp4-bbbb\n')
        self.m.keepfull(lines)
        self.assertEqual(self.started(), ['app4-bbbb'])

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

    def test_a_skipped_bean_leaves_the_failure_ledger(self):
        self.write_local('app4-aaaa', 'todo')
        self.main_files = {'app4-aaaa': '---\nstatus: completed\n---\n'}
        self.m.QUEUE.write_text('app4-aaaa\n')
        state = {'start_failures': {'app4-aaaa': {'count': 2, 'alerted': True}, 'app4-keep': {'count': 1, 'alerted': False}}}
        self.m.keepfull([], None, state)
        self.assertEqual(state['start_failures'], {'app4-keep': {'count': 1, 'alerted': False}})

    def test_the_local_copy_line_is_not_logged_when_the_ceiling_blocks_the_start(self):
        self.write_local('app4-qqqq', 'todo')                       # absent on main: it would start from the local copy
        self.team_beans = [f'app4-t{n:03d}' for n in range(10)]
        observations = {b: {'state': 'waiting_for_foreman', 'streak': 1} for b in self.team_beans}
        observations[self.team_beans[0]] = {'state': 'unknown', 'streak': 40, 'undecided': 30}
        del observations[self.team_beans[1]]
        self.m.QUEUE.write_text('app4-qqqq\n')
        result = self.m.keepfull([], observations, {})
        self.assertEqual(self.started(), [])
        self.assertEqual(result, 'started nothing: team_ceiling')
        text = self.m.LOG.read_text()
        self.assertNotIn('starting from the local copy', text)
        line = next(l for l in text.splitlines() if 'started nothing: team_ceiling' in l)
        self.assertIn('working=1 non_parked=10 limit=10 queued=1', line)
        self.assertIn('held_by=app4-t000:undecided_expired,app4-t001:unobserved,app4-t002:waiting_for_foreman', line)
        self.assertEqual(line.count(':waiting_for_foreman'), 8)
        self.assertEqual(self.m.QUEUE.read_text().split(), ['app4-qqqq'])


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


class Criticality(unittest.TestCase):
    """critical_reasons (pure) and criticality() (the two bean copies, the diff)."""

    def test_ordinary_code_tests_docs_and_beans_are_simple(self):
        paths = ['frontend/src/pages/X.tsx', 'backend/src/services/pulse/a.ts', 'docs/x.md', '.beans/a.md',
                 'backend/src/services/metaPublish/__tests__/a.test.ts']
        self.assertEqual(fc.critical_reasons(paths, 'ordinary title', []), [])

    def test_each_critical_path_kind_is_named(self):
        cases = {'backend/src/db/migrations/123_x.sql': 'migration_or_schema', 'backend/src/services/metaPublish/run.ts': 'publish_receipt',
                 'backend/src/middleware/requestReceipt.ts': 'publish_receipt', 'backend/src/middleware/auth.ts': 'auth_or_tenant',
                 'backend/src/services/billing/x.ts': 'money', 'contracts/a.json': 'cross_service_contract',
                 'tools/herdr-fleet/bin/x': 'fleet_control', 'backend/src/services/agentExecution/x.ts': 'agent_execution'}
        for path, expected in cases.items():
            with self.subTest(path=path):
                self.assertIn(expected, fc.critical_reasons([path], '', []))

    def test_everything_the_lander_calls_risky_is_critical(self):
        import fleet_review_risk as frr
        paths = ['tools/herdr-fleet/bin/x', 'backend/src/db/migrations/1_x.sql', 'backend/src/services/billing/x.ts',
                 'backend/src/middleware/auth.ts', 'backend/src/services/agentExecution/x.ts']
        self.assertEqual(set(frr.classify(paths)), set(frr.RULES), 'the path list must hit every lander rule')
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue(set(frr.classify([path])) <= set(fc.critical_reasons([path], '', [])))

    def test_a_title_tag_or_tag_makes_it_critical(self):
        self.assertEqual(fc.critical_reasons(['frontend/src/x.ts'], '[critical] fix', []), ['title_tag'])
        self.assertEqual(fc.critical_reasons(['frontend/src/x.ts'], 'ordinary', ['CRITICAL']), ['title_tag'])

    def test_an_unreadable_diff_is_critical_and_a_title_tag_is_still_named(self):
        self.assertEqual(fc.critical_reasons(None, '', []), ['unreadable_diff'])
        self.assertEqual(fc.critical_reasons(None, '[critical] x', []), ['title_tag', 'unreadable_diff'])


class CriticalityTwoCopies(unittest.TestCase):
    """criticality() reads `beans show --json` in the checkout and in the worktree; a shim answers by the directory it runs in."""
    BEAN = 'app4-test'
    SHIM = r"""#!/bin/bash
mode=$(cat "$PWD/.mode") || exit 99
case "$mode" in
  absent) echo '{"success": false, "error": "bean not found", "code": "NOT_FOUND"}'; exit 1;;
  plain) echo '{"id": "app4-test", "title": "Plain", "tags": []}'; exit 0;;
  list) echo '[{"title": "Plain", "tags": []}]'; exit 0;;
  title_critical) echo '{"title": "[critical] Big", "tags": []}'; exit 0;;
  tag_critical) echo '{"title": "Plain", "tags": ["critical"]}'; exit 0;;
  fail) echo 'something broke' >&2; exit 3;;
  fail_json) echo '{"success": false, "code": "OTHER"}'; exit 1;;
  badjson) echo 'not json'; exit 0;;
  notitle) echo '{"tags": []}'; exit 0;;
esac
exit 98
"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'bin').mkdir()
        shim = self.root / 'bin' / 'beans'
        shim.write_text(self.SHIM)
        shim.chmod(0o755)
        self.checkout, self.worktree = self.root / 'checkout', self.root / 'worktree'
        self.checkout.mkdir()
        self.worktree.mkdir()
        from unittest import mock
        patched = mock.patch.dict(os.environ, {'PATH': f'{self.root / "bin"}:{os.environ["PATH"]}'})
        patched.start()
        self.addCleanup(patched.stop)
        self.paths = ['frontend/src/x.ts']
        changed = mock.patch('fleet_review_risk.changed_paths', side_effect=lambda *a, **k: self.paths_or_raise())
        changed.start()
        self.addCleanup(changed.stop)

    def paths_or_raise(self):
        if isinstance(self.paths, Exception):
            raise self.paths
        return self.paths

    def reasons(self, checkout, worktree):
        (self.checkout / '.mode').write_text(checkout)
        (self.worktree / '.mode').write_text(worktree)
        return flp.criticality(self.BEAN, self.worktree, 'a' * 40, self.checkout)

    def test_a_bean_in_only_one_copy_is_simple(self):
        self.assertEqual(self.reasons('plain', 'absent'), [])
        self.assertEqual(self.reasons('absent', 'plain'), [])
        self.assertEqual(self.reasons('list', 'plain'), [])   # a one-item list reads like an object

    def test_a_bean_in_neither_copy_is_unreadable(self):
        self.assertEqual(self.reasons('absent', 'absent'), ['unreadable_bean'])

    def test_a_critical_title_or_tag_in_either_copy_escalates_whatever_the_other_says(self):
        for checkout, worktree in (('title_critical', 'plain'), ('plain', 'title_critical'), ('tag_critical', 'plain'),
                                   ('plain', 'tag_critical'), ('title_critical', 'absent'), ('absent', 'tag_critical')):
            with self.subTest(checkout=checkout, worktree=worktree):
                self.assertEqual(self.reasons(checkout, worktree), ['title_tag'])

    def test_any_other_failure_in_one_copy_is_unreadable_even_when_the_other_is_fine(self):
        for bad in ('fail', 'fail_json', 'badjson', 'notitle'):
            for checkout, worktree in (('plain', bad), (bad, 'plain')):
                with self.subTest(checkout=checkout, worktree=worktree):
                    self.assertEqual(self.reasons(checkout, worktree), ['unreadable_bean'])

    def test_a_missing_beans_command_is_unreadable_not_a_crash(self):
        os.environ['PATH'] = '/nonexistent'
        self.assertEqual(flp.criticality(self.BEAN, self.worktree, 'a' * 40, self.checkout), ['unreadable_bean'])

    def test_an_unreadable_diff_is_critical_and_the_bean_is_still_read(self):
        self.paths = ValueError('no merge base')
        self.assertEqual(self.reasons('title_critical', 'plain'), ['title_tag', 'unreadable_diff'])
        self.assertEqual(self.reasons('plain', 'plain'), ['unreadable_diff'])

    def test_the_diff_decides_alongside_the_title(self):
        self.paths = ['backend/src/db/migrations/9_x.sql']
        self.assertEqual(self.reasons('plain', 'plain'), ['migration_or_schema'])

    def test_a_test_path_env_override_does_not_exist(self):
        from unittest import mock
        self.paths = ['backend/src/db/migrations/9_x.sql']
        with mock.patch.dict(os.environ, {'FACTORY_TEST_CHANGED_PATHS': ''}):
            self.assertEqual(self.reasons('plain', 'plain'), ['migration_or_schema'])

    def test_the_cli_prints_the_verdict_and_exits_2_on_a_helper_failure(self):
        script = Path(__file__).resolve().parents[1] / 'lib' / 'factory_land_policy.py'
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        bad = subprocess.run([sys.executable, '-B', str(script), 'criticality'], capture_output=True, text=True, env=env)
        self.assertEqual((bad.returncode, bad.stdout), (2, ''), bad.stderr)


class Admission(unittest.TestCase):
    """One test per row of the scratch-run table (needs-you.handled4.md) and the rules around it."""
    ROWS = [  # n, critical, approvals, carbon rostered, admitted
        (1, False, ('opus',), True, True), (2, False, ('carbon',), True, True), (3, False, ('sol',), True, False),
        (4, True, ('opus', 'sol'), True, True), (5, True, ('opus', 'carbon'), True, True), (6, True, ('sol', 'carbon'), True, False),
        (7, True, ('carbon',), True, False), (8, True, ('sol',), True, False), (9, False, ('carbon',), False, False),
        (10, True, ('opus', 'carbon'), False, True), (11, True, ('sol', 'carbon'), False, False)]

    def receipts(self, **verdicts):
        out = {who: None for who in fc.REVIEWERS}
        for who, verdict in verdicts.items():
            out[who] = verdict if verdict is None or '\n' in verdict else f'x\n\nREVIEWED: {TIP}\nVERDICT: {verdict}\n'
        return out

    def decide(self, receipts, critical=False, rostered=True):
        return fc.admission(receipts, TIP, lambda: critical, lambda: rostered)

    def test_light_changes_beside_opus_and_sol_refuses(self):
        self.assertEqual(self.decide(self.receipts(opus='APPROVE', sol='APPROVE', light='CHANGES'), True), ([], []))

    def test_any_changes_refuses_whoever_wrote_it(self):
        for who in fc.REVIEWERS:
            with self.subTest(who=who):
                self.assertEqual(self.decide(self.receipts(**{'opus': 'APPROVE', 'sol': 'APPROVE', who: 'CHANGES'})), ([], []))

    def test_a_stale_short_or_malformed_receipt_counts_for_nothing(self):
        for text in (f'x\n\nREVIEWED: {"b" * 40}\nVERDICT: APPROVE\n', f'x\n\nREVIEWED: {TIP[:7]}\nVERDICT: APPROVE\n', 'APPROVE\n', ''):
            with self.subTest(text=text[:30]):
                self.assertEqual(self.decide(self.receipts(light=text)), ([], []))
                needed, copy = self.decide(self.receipts(opus='APPROVE', light=text))
                self.assertEqual((needed, copy), (['opus'], ['opus']))

    def test_simple_light_only_admits_and_critical_light_only_does_not(self):
        self.assertEqual(self.decide(self.receipts(light='APPROVE')), (['light'], ['light']))
        self.assertEqual(self.decide(self.receipts(light='APPROVE'), True), ([], []))

    def test_critical_opus_only_refuses_simple_opus_only_admits(self):
        self.assertEqual(self.decide(self.receipts(opus='APPROVE'), True), ([], []))
        self.assertEqual(self.decide(self.receipts(opus='APPROVE'), False), (['opus'], ['opus']))

    def test_light_is_copied_beside_opus_on_a_simple_bean_and_never_on_a_critical_one(self):
        self.assertEqual(self.decide(self.receipts(opus='APPROVE', light='APPROVE'), False), (['opus'], ['opus', 'light']))
        self.assertEqual(self.decide(self.receipts(opus='APPROVE', sol='APPROVE', light='APPROVE'), True), (['opus', 'sol'], ['opus', 'sol']))

    def test_the_callables_run_only_when_the_answer_depends_on_them(self):
        def calls(receipts, critical=False, rostered=True):
            seen = []
            fc.admission(receipts, TIP, lambda: seen.append('critical') or critical, lambda: seen.append('rostered') or rostered)
            return seen
        self.assertEqual(calls(self.receipts(opus='APPROVE', sol='APPROVE')), [])
        self.assertEqual(calls(self.receipts(opus='APPROVE', carbon='APPROVE')), [])
        self.assertEqual(calls(self.receipts(sol='APPROVE')), [])
        self.assertEqual(calls(self.receipts()), [])
        self.assertEqual(calls(self.receipts(opus='APPROVE', sol='CHANGES')), [])
        self.assertEqual(calls(self.receipts(opus='APPROVE')), ['critical'])
        self.assertEqual(calls(self.receipts(light='APPROVE', carbon='APPROVE')), ['critical'])
        self.assertEqual(calls(self.receipts(carbon='APPROVE')), ['critical', 'rostered'])
        self.assertEqual(calls(self.receipts(carbon='APPROVE'), critical=True), ['critical'])
        self.assertEqual(calls(self.receipts(opus='APPROVE', sol='APPROVE', light='APPROVE')), ['critical'])


def _row_test(n, critical, approvals, rostered, admitted):
    def test(self):
        needed, copy = self.decide(self.receipts(**{w: 'APPROVE' for w in approvals}), critical, rostered)
        self.assertEqual(bool(needed), admitted, (needed, copy))
        self.assertEqual(bool(copy), admitted)
    return test


for _row in Admission.ROWS:
    setattr(Admission, f'test_row_{_row[0]}_{"critical" if _row[1] else "ordinary"}_{"_".join(_row[2])}_carbon_rostered_{"yes" if _row[3] else "no"}'
            f'_{"admit" if _row[4] else "refuse"}', _row_test(*_row))


class IdleSlotMinutes(unittest.TestCase):
    """U5: idle_slot_minutes(log_text, day, tick_seconds=120) with a six-line fixture."""

    FIXTURE = (
        "2026-12-18T06:17:55Z keepfull: started nothing: team_ceiling working=5 non_parked=10 limit=10 queued=1 held_by=\n"
        "2026-12-18T06:20:57Z keepfull: started nothing: team_ceiling working=3 non_parked=10 limit=10 queued=1 held_by=\n"
        "2026-12-18T06:23:59Z keepfull: started nothing: team_ceiling working=6 non_parked=10 limit=10 queued=1 held_by=\n"
        "2026-12-18T06:27:00Z keepfull: started nothing: working_full working=7 limit=7\n"
        "2026-12-18T06:30:00Z keepfull: started nothing: team_ceiling working=7 non_parked=10 limit=10 queued=1 held_by=\n"
        "2026-12-17T06:17:55Z keepfull: started nothing: team_ceiling working=5 non_parked=10 limit=10 queued=1 held_by=\n"
    )

    def test_fixture_three_qualifying_lines_equal_14_minutes(self):
        total = fc.idle_slot_minutes(self.FIXTURE, '2026-12-18')
        self.assertEqual(total, 14.0)

    def test_other_day_excluded(self):
        total = fc.idle_slot_minutes(self.FIXTURE, '2026-12-17')
        self.assertEqual(total, 4.0)  # (7-5)*120/60 = 4.0 minutes for one line with working=5

    def test_tick_seconds_parameter(self):
        total = fc.idle_slot_minutes(self.FIXTURE, '2026-12-18', tick_seconds=60)
        self.assertEqual(total, 7.0)  # (2+4+1)*1 = 7 min at 60s tick

    def test_no_matching_lines_returns_zero(self):
        total = fc.idle_slot_minutes("no matching lines\n", '2026-12-18')
        self.assertEqual(total, 0.0)

class ReleaseTimingTests(unittest.TestCase):
    """Founder 2026-12-21 (app4-release-gap): release within about an hour of a landing batch; the lead no longer mails stop/hold/wait."""

    def test_the_minimum_gap_between_releases_is_one_hour(self):
        self.assertEqual(fc.RELEASE_MIN_GAP_SECONDS, 3600)

    def test_the_plan_wait_is_five_minutes_and_longer_than_the_stop_mail_floor(self):
        self.assertEqual(fc.RELEASE_WAIT_SECONDS, 300)
        self.assertGreater(fc.RELEASE_WAIT_SECONDS, 60)  # stop_mails() only reads mail once the plan is 60 s old

    def test_the_plan_mail_announces_the_real_wait_not_a_hard_coded_20_minutes(self):
        src = (Path(__file__).resolve().parents[1] / 'bin' / 'factory-conductor').read_text()
        line = next(l for l in src.splitlines() if 'The conductor releases in' in l)
        self.assertIn('RELEASE_WAIT_SECONDS', line)
        self.assertNotIn('20 minutes', line)


if __name__ == '__main__':
    unittest.main()
