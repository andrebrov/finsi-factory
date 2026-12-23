#!/usr/bin/env python3
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
