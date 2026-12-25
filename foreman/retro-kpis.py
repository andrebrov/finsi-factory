#!/usr/bin/env python3
"""Aggregate conductor samples and paired registration attempts for a bounded retro.

Seat counts are a conductor-reported proxy, not proof of task activity or eligibility.
A sample covers at most five minutes; gaps and missing eligibility remain explicit.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

SAMPLE = re.compile(r'keepfull: started nothing: (\w+) .*?\bworking=(\d+)\b')
START = re.compile(r'(app4-\w+): registration of (\w+) started detached .*?attempt (\w+)\)')
FAILED = re.compile(r'(app4-\w+) (?:registration failed[^:]*|refused by factory-land) rc=(\d+)')
REGISTERED = re.compile(r'(app4-\w+) registered at \w+')
TEST_TIMEOUT = re.compile(r'\^ this test timed out after \d+ms\.')
TAP_CASE = re.compile(r'^(ok|not ok) \d+ - (.+)$')
WEIGHTS_CASE = 'the Misha filter model build copies the pinned weights from the private bucket and refuses another file set'
RELEASE_CLEANUP_CASE = 'maintained release owns real-worktree cleanup and migration rechecks'
ACTIVE_CONSUMER_CASES = (
    'keeps the active unsuppressed control visible to all consumers',
    'retains intentional pre-provisioning legacy fallback when business_events does not exist (42P01)',
    'A5 rollback on to off preserves episode visibility and keeps retracted episodes withheld',
)
MAX_SAMPLE_SECONDS = 300


def parse_time(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()


def overlap(first, last, start, end):
    return max(0, min(last, end) - max(first, start))


def failure_evidence(lines):
    """Classify recorded failure signatures without inferring candidate blame."""
    signatures = set()
    failing_case = ''
    failing_tap_case = ''
    for line in lines:
        message = line.strip().removeprefix('native-gate – ').strip()
        tap = TAP_CASE.match(message)
        if tap:
            failing_tap_case = tap[2] if tap[1] == 'not ok' else ''
            if failing_tap_case == RELEASE_CLEANUP_CASE:
                signatures.add('cloudrun_release_cleanup')
        if message == '...':
            failing_tap_case = ''
        if failing_tap_case == WEIGHTS_CASE and message == '127 !== 0':
            signatures.add('cloudrun_weights_exit_127')
        if '(fail) ' in line:
            failing_case = line.partition('(fail) ')[2]
            if failing_case.startswith('migration 810') and 'the template and migrated table agree' in failing_case:
                signatures.add('migration_810_parity')
            if failing_case.startswith('FORGE frozen evidence'):
                signatures.add('frozen_evidence_assertion')
            if failing_case.startswith(ACTIVE_CONSUMER_CASES):
                signatures.add('active_consumer_visibility')
        elif '(pass) ' in line:
            failing_case = ''
        elif TEST_TIMEOUT.search(line):
            kind = 'migration_1071_timeout' if failing_case.startswith('migration 1071') else 'test_timeout'
            signatures.add(kind)
    if len(signatures) > 1:
        return 'multiple_signatures'
    return next(iter(signatures), 'unclassified')


def attempt_evidence(directory, bean, tip, attempt):
    try:
        path = directory / f'{bean}-{tip}-{attempt}.log'
        with path.open(errors='replace') as lines:
            return failure_evidence(lines)
    except OSError:
        return 'attempt_log_unavailable'


def measure(lines, start, end, capacity, attempt_logs=None):
    if end <= start or capacity <= 0:
        raise ValueError('A positive window and working capacity are required')
    samples = []
    pending = {}
    outcomes = Counter()
    failure_seconds_by_outcome = Counter()
    failures_by_evidence = Counter()
    failure_seconds_by_evidence = Counter()
    starts = incoming = unmatched = failed_seconds = registered_seconds = 0
    for line in lines:
        stamp, _, message = line.partition(' ')
        try:
            at = parse_time(stamp)
        except ValueError:
            continue
        if at >= end:
            continue
        sample = SAMPLE.search(message)
        if sample:
            reason, working = sample.groups()
            queued = re.search(r'\bqueued=(\d+)\b', message)
            samples.append((at, reason, int(working), int(queued[1]) if queued else 0))
        launch = START.search(message)
        if launch:
            bean, tip, attempt = launch.groups()
            if bean in pending and start <= at:
                unmatched += 1
            pending[bean] = (at, tip, attempt)
            starts += int(at >= start)
            continue
        failure = FAILED.search(message)
        success = REGISTERED.search(message)
        if not (failure or success):
            continue
        bean = (failure or success)[1]
        previous = pending.pop(bean, None)
        if at < start:
            continue
        outcome = ('failed:' + failure[2]) if failure else 'registered'
        outcomes[outcome] += 1
        if previous is None:
            unmatched += 1
            continue
        began, tip, attempt = previous
        incoming += int(began < start)
        elapsed = overlap(began, at, start, end)
        if failure:
            failed_seconds += elapsed
            failure_seconds_by_outcome[outcome] += elapsed
            if attempt_logs is not None:
                evidence = attempt_evidence(attempt_logs, bean, tip, attempt)
                failures_by_evidence[evidence] += 1
                failure_seconds_by_evidence[evidence] += elapsed
        else:
            registered_seconds += elapsed

    covered = unused = unknown_eligibility = zero_with_queue = 0
    samples.sort()
    for index, (at, reason, working, queued) in enumerate(samples):
        following = samples[index + 1][0] if index + 1 < len(samples) else end
        seconds = overlap(at, min(following, at + MAX_SAMPLE_SECONDS), start, end)
        covered += seconds
        idle_slots = max(0, capacity - working)
        unused += idle_slots * seconds
        if queued == 0 or reason == 'no_startable_bean':
            unknown_eligibility += idle_slots * seconds
        elif working == 0:
            zero_with_queue += seconds
    active_seconds = sum(overlap(at, end, start, end) for at, *_ in pending.values())
    minutes = lambda seconds: round(seconds / 60, 2)
    report = {
        'window_minutes': minutes(end - start),
        'sampled_minutes': minutes(covered),
        'unknown_minutes': minutes(end - start - covered),
        'sample_count': sum(start <= at < end for at, *_ in samples),
        'working_capacity': capacity,
        'unused_slot_minutes_proxy': minutes(unused),
        'unused_slot_minutes_eligibility_unknown': minutes(unknown_eligibility),
        'zero_work_with_queue_minutes_proxy': minutes(zero_with_queue),
        'registrations_started': starts,
        'registration_outcomes': dict(outcomes),
        'incoming_attempts_completed': incoming,
        'registration_attempts_open': len(pending),
        'registration_unmatched_events': unmatched,
        'registration_failed_minutes': minutes(failed_seconds),
        'registration_failed_minutes_by_outcome': {
            outcome: minutes(seconds) for outcome, seconds in failure_seconds_by_outcome.items()
        },
        'registration_registered_minutes': minutes(registered_seconds),
        'registration_active_minutes': minutes(active_seconds),
    }
    if attempt_logs is not None:
        report['registration_failed_attempts_by_evidence'] = dict(failures_by_evidence)
        report['registration_failed_minutes_by_evidence'] = {
            evidence: minutes(seconds) for evidence, seconds in failure_seconds_by_evidence.items()
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', type=Path, default=Path.home() / '.rex-fleet/conductor.log')
    parser.add_argument('--attempt-logs', type=Path, help='Native attempt log directory for optional evidence breakdown')
    parser.add_argument('--start', required=True, help='UTC ISO timestamp')
    parser.add_argument('--end', default=datetime.now(timezone.utc).isoformat(), help='UTC ISO timestamp')
    parser.add_argument('--capacity', required=True, type=int, help='Approved working-team cap')
    args = parser.parse_args()
    report = measure(args.log.read_text().splitlines(), parse_time(args.start), parse_time(args.end),
                     args.capacity, args.attempt_logs)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
