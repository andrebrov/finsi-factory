#!/usr/bin/env python3
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location('retro_kpis', Path(__file__).parents[1] / 'retro-kpis.py')
retro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retro)


def instant(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()


class RetroKpisTest(unittest.TestCase):
    def test_reports_capacity_and_coverage_without_inventing_eligibility(self):
        lines = [
            '2026-12-23T00:00:00Z keepfull: started nothing: working_full working=7 limit=7',
            '2026-12-23T00:02:00Z keepfull: started nothing: no_startable_bean working=6 has_team=0 gate_skipped=2',
            '2026-12-23T00:04:00Z keepfull: started nothing: team_ceiling working=0 non_parked=10 limit=10 queued=2',
            '2026-12-23T00:12:00Z keepfull: started nothing: working_full working=7 limit=7',
        ]
        r = retro.measure(lines, instant('2026-12-23T00:00:00Z'), instant('2026-12-23T00:14:00Z'), 7)
        self.assertEqual(r['sampled_minutes'], 11)
        self.assertEqual(r['unknown_minutes'], 3)
        self.assertEqual(r['unused_slot_minutes_proxy'], 37)
        self.assertEqual(r['unused_slot_minutes_eligibility_unknown'], 2)
        self.assertEqual(r['zero_work_with_queue_minutes_proxy'], 5)

    def test_cross_midnight_outcomes_pair_and_open_attempt_not_failed(self):
        lines = [
            '2026-12-22T23:58:00Z app4-abcd: registration of 0123456789 started detached (pid 12, attempt aa)',
            '2026-12-23T00:01:00Z app4-abcd registration failed (transient, will retry) rc=25: failure',
            '2026-12-23T00:02:00Z app4-abcd: registration of 0123456789 started detached (pid 13, attempt bb)',
            '2026-12-23T00:05:00Z app4-abcd registered at 0123456789: success',
            '2026-12-23T00:06:00Z app4-efgh: registration of 1234567890 started detached (pid 14, attempt cc)',
        ]
        r = retro.measure(lines, instant('2026-12-23T00:00:00Z'), instant('2026-12-23T00:07:00Z'), 7)
        self.assertEqual(r['registrations_started'], 2)
        self.assertEqual(r['registration_outcomes'], {'failed:25': 1, 'registered': 1})
        self.assertEqual(r['incoming_attempts_completed'], 1)
        self.assertEqual(r['registration_attempts_open'], 1)
        self.assertEqual(r['registration_failed_minutes'], 1)
        self.assertEqual(r['registration_failed_minutes_by_outcome'], {'failed:25': 1})
        self.assertEqual(r['registration_active_minutes'], 1)
        self.assertEqual(r['unknown_minutes'], 7)


    def test_attributes_exact_attempt_evidence_without_counting_duplicate_lines(self):
        with TemporaryDirectory() as folder:
            logs = Path(folder)
            (logs / 'app4-abcd-0123456789-aa.log').write_text(
                'native-gate – (fail) migration 810 > the template and migrated table agree\n'
                '(fail) migration 810 > the template and migrated table agree\n'
            )
            (logs / 'app4-abcd-0123456789-bb.log').write_text(
                'native-gate – (pass) FORGE frozen evidence > valid output\n'
                'native-gate – (fail) stable suite > proof\n'
                '  ^ this test timed out after 5000ms.\n'
            )
            lines = [
                '2026-12-23T23:58:00Z app4-abcd: registration of 0123456789 started detached (pid 12, attempt aa)',
                '2026-12-24T00:01:00Z app4-abcd registration failed (transient, will retry) rc=25: failure',
                '2026-12-24T00:02:00Z app4-abcd: registration of 0123456789 started detached (pid 13, attempt bb)',
                '2026-12-24T00:05:00Z app4-abcd registration failed (transient, will retry) rc=25: failure',
                '2026-12-24T00:06:00Z app4-efgh: registration of 1234567890 started detached (pid 14, attempt cc)',
                '2026-12-24T00:07:00Z app4-efgh registration failed (transient, will retry) rc=25: failure',
            ]
            r = retro.measure(lines, instant('2026-12-24T00:00:00Z'), instant('2026-12-24T00:08:00Z'), 7, logs)
            self.assertEqual(r['registration_failed_minutes'], 5)
            self.assertEqual(r['registration_failed_minutes_by_evidence'], {
                'migration_810_parity': 1, 'test_timeout': 3, 'attempt_log_unavailable': 1,
            })
            self.assertEqual(r['registration_failed_attempts_by_evidence'], {
                'migration_810_parity': 1, 'test_timeout': 1, 'attempt_log_unavailable': 1,
            })

    def test_distinguishes_mixed_signatures_from_unknown_failures(self):
        self.assertEqual(retro.failure_evidence([
            'native-gate – (fail) FORGE frozen evidence > policy',
            'native-gate –   ^ this test timed out after 5000ms.',
        ]), 'multiple_signatures')
        self.assertEqual(retro.failure_evidence([
            'native-gate – (pass) FORGE frozen evidence > healthy',
            '[pre-push] backend tests FAILED — push refused',
        ]), 'unclassified')

    def test_timeout_and_parity_signatures_require_the_failing_case(self):
        self.assertEqual(retro.failure_evidence([
            '(fail) migration 1071: a fixture assertion',
            '(fail) another suite: timed work',
            '  ^ this test timed out after 5000ms.',
            '(fail) migration 810 > refuses a malformed row',
        ]), 'test_timeout')


    def test_records_recurring_native_fixture_signatures_once(self):
        misha = 'not ok 12 - the Misha filter model build copies the pinned weights from the private bucket and refuses another file set'
        self.assertEqual(retro.failure_evidence([
            'native-gate – ' + misha,
            'native-gate –     127 !== 0',
            misha,
            '    127 !== 0',
        ]), 'cloudrun_weights_exit_127')
        self.assertEqual(retro.failure_evidence([
            '(fail) keeps the active unsuppressed control visible to all consumers [7ms]',
            '(fail) A5 rollback on to off preserves episode visibility and keeps retracted episodes withheld [6.48ms]',
        ]), 'active_consumer_visibility')
        self.assertEqual(retro.failure_evidence([
            misha,
            '    127 !== 0',
            'not ok 26 - maintained release owns real-worktree cleanup and migration rechecks',
        ]), 'multiple_signatures')

    def test_exit_127_requires_the_failing_weights_tap_case(self):
        name = 'the Misha filter model build copies the pinned weights from the private bucket and refuses another file set'
        for lines in (
            ['ok 12 - ' + name, '    127 !== 0'],
            ['not ok 12 - ' + name, 'not ok 13 - unrelated case', '    127 !== 0'],
            ['not ok 12 - ' + name, '    2 !== 0'],
            ['not ok 12 - ' + name, '  ...', '    127 !== 0'],
        ):
            with self.subTest(lines=lines):
                self.assertEqual(retro.failure_evidence(lines), 'unclassified')



if __name__ == '__main__':
    unittest.main()
