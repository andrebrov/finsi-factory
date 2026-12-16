#!/usr/bin/env python3
"""The conductor's decisions, as pure functions.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_factory_conductor.py
"""
import sys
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


if __name__ == '__main__':
    unittest.main()
