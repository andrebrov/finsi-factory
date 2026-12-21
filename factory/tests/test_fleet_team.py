#!/usr/bin/env python3
"""app4-eepa add-ephemeral-bean-teams: plan a bean team, decide whether it may dissolve, and prove it left nothing behind.

Run: python3 -B -m unittest tools/herdr-fleet/tests/test_fleet_team.py
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

import fleet_team as ft  # noqa: E402

ENV = {
    'FLEET_TEAM_ROLES': 'spec-sonnet:claude spec-terra:codex spec-agy:agy',
    'FLEET_TEAM_CODERS': 'coder-kilo-paid:kilo coder-kilo-free:kilo coder-pi-qwen:pi coder-pi-inkling:pi',
    'FLEET_ROLE_MODELS': 'coder-pi-qwen=omlx/Qwen4-35B-A3B-oQ8e-mtp coder-pi-inkling=omlx/Inkling-2-Mini-oQ4e-mtp',
    'FLEET_MAX_TEAMS': '3',
}


class Spawn(unittest.TestCase):
    def test_default_team_is_three_spec_roles_and_the_paid_coder(self):
        plan = ft.plan_spawn('app4-jet7', None, ENV, existing=[])
        self.assertEqual([m['seat'] for m in plan['members']],
                         ['app4-jet7-spec-sonnet', 'app4-jet7-spec-terra', 'app4-jet7-spec-agy', 'app4-jet7-coder-kilo-paid'])
        self.assertEqual([m['kind'] for m in plan['members']], ['claude', 'codex', 'agy', 'kilo'])

    def test_the_roster_tokens_keep_the_seat_harness_form(self):
        plan = ft.plan_spawn('app4-jet7', 'coder-pi-qwen', ENV, existing=[])
        self.assertEqual(plan['roster'].split()[-1], 'app4-jet7-coder-pi-qwen:pi')
        self.assertTrue(all(t.count(':') == 1 for t in plan['roster'].split()))

    def test_a_coder_is_pinned_to_its_role_model(self):
        plan = ft.plan_spawn('app4-jet7', 'coder-pi-qwen', ENV, existing=[])
        self.assertEqual(plan['pins'], 'app4-jet7-coder-pi-qwen=omlx/Qwen4-35B-A3B-oQ8e-mtp')

    def test_an_unpinned_role_adds_no_pin(self):
        self.assertEqual(ft.plan_spawn('app4-jet7', None, ENV, existing=[])['pins'], '')

    def test_a_bad_bean_id_is_refused_before_anything(self):
        for bad in ('jet7', 'app4-JET7', 'app4-jet7; rm -rf /', 'app4-jet', '../app4-jet7', ''):
            with self.subTest(bean=bad), self.assertRaises(ft.TeamError):
                ft.plan_spawn(bad, None, ENV, existing=[])

    def test_one_team_per_bean(self):
        with self.assertRaisesRegex(ft.TeamError, 'already has a team'):
            ft.plan_spawn('app4-jet7', None, ENV, existing=['app4-jet7'])

    def test_the_team_cap(self):
        with self.assertRaisesRegex(ft.TeamError, 'FLEET_MAX_TEAMS'):
            ft.plan_spawn('app4-jet7', None, ENV, existing=['app4-aaaa', 'app4-bbbb', 'app4-cccc'])

    def test_the_cap_still_admits_a_team_below_it(self):
        ft.plan_spawn('app4-jet7', None, ENV, existing=['app4-aaaa', 'app4-bbbb'])

    def test_the_free_router_coder_takes_an_app4_bean(self):
        # Founder 2026-12-15: the free-models router is the default coder model for every bean.
        plan = ft.plan_spawn('app4-jet7', 'coder-kilo-free', ENV, existing=[])
        self.assertIn('app4-jet7-coder-kilo-free', [m['seat'] for m in plan['members']])

    def test_live_beans_still_means_non_parked(self):
        # U3/D3 pin: live_beans returns non-parked only, regardless of registration/freeing records
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'state'
            state.mkdir()
            (state / 'teams').mkdir()
            teams_dir = Path(tmp) / 'teams'
            teams_dir.mkdir()
            for bean in ['app4-aaaa', 'app4-bbbb', 'app4-cccc']:
                plan = ft.plan_spawn(bean, None, ENV, existing=[])
                ft.write_record(state, plan)
            # park one
            rec = ft.read_record(state, 'app4-bbbb')
            rec['parked'] = True
            ft.write_record(state, rec)
            live = ft.live_beans(state)
            self.assertEqual(sorted(live), ['app4-aaaa', 'app4-cccc'])

    def test_pi_counts_ignores_slot_freeing(self):
        # U3: pi_counts uses live_beans (non-parked), so a registered team's pi seat still counts
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'state'
            state.mkdir()
            (state / 'teams').mkdir()
            env = dict(ENV, FLEET_TEAM_ROLES='spec-sonnet:claude spec-terra:codex spec-agy:agy',
                       FLEET_TEAM_CODERS='coder-kilo-paid:kilo coder-pi-qwen:pi')
            for bean in ['app4-aaaa', 'app4-bbbb']:
                plan = ft.plan_spawn(bean, 'coder-pi-qwen', env, existing=[])
                ft.write_record(state, plan)
            # register app4-bbbb (frees slot) but pi_counts still uses live_beans (non-parked)
            counts = ft.pi_counts(state)
            self.assertEqual(counts.get('coder-pi-qwen'), 2)

    def test_plan_spawn_cap_counts_only_slot_holders(self):
        # U3: cap 3, 3 teams one registered -> slot_beans returns 2, spawn plans; all 3 holding -> refused
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'state'
            state.mkdir()
            (state / 'teams').mkdir()
            teams_dir = Path(tmp) / 'teams'
            teams_dir.mkdir()
            for bean in ['app4-aaaa', 'app4-bbbb', 'app4-cccc']:
                plan = ft.plan_spawn(bean, None, ENV, existing=[])
                ft.write_record(state, plan)
                (teams_dir / bean).mkdir(parents=True, exist_ok=True)
                (teams_dir / bean / 'decisions.md').write_text('d')
            # slot_beans: all 3 hold slots (none registered)
            all_holding = ft.slot_beans(state, {}, teams_dir)
            self.assertEqual(len(all_holding), 3)
            with self.assertRaisesRegex(ft.TeamError, 'FLEET_MAX_TEAMS'):
                ft.plan_spawn('app4-dddd', None, ENV, existing=all_holding)
            # register one -> only 2 hold slots -> spawn succeeds
            registered = {'app4-aaaa': {'tip': 'abc', 'at': 1000}}
            holding = ft.slot_beans(state, registered, teams_dir)
            self.assertEqual(len(holding), 2)
            plan = ft.plan_spawn('app4-dddd', None, ENV, existing=holding)
            self.assertEqual(plan['bean'], 'app4-dddd')

    def test_spawn_refuses_a_bean_that_already_has_a_registered_team(self):
        # U3: a registered bean with a team is still refused as duplicate (taken check)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'state'
            state.mkdir()
            (state / 'teams').mkdir()
            plan = ft.plan_spawn('app4-jet7', None, ENV, existing=[])
            ft.write_record(state, plan)
            registered = {'app4-jet7': {'tip': 'abc', 'at': 1000}}
            teams_dir = Path(tmp) / 'teams'
            teams_dir.mkdir()
            (teams_dir / 'app4-jet7').mkdir(parents=True, exist_ok=True)
            (teams_dir / 'app4-jet7' / 'decisions.md').write_text('d')
            existing = ft.slot_beans(state, registered, teams_dir)  # app4-jet7 freed by registration
            # but taken check still blocks: app4-jet7 in existing OR taken
            with self.assertRaisesRegex(ft.TeamError, 'already has a team'):
                ft.plan_spawn('app4-jet7', None, ENV, existing=existing, taken=['app4-jet7'])

    def test_an_unknown_coder_is_refused(self):
        with self.assertRaisesRegex(ft.TeamError, 'unknown coder'):
            ft.plan_spawn('app4-jet7', 'coder-nope', ENV, existing=[])

    def test_a_spec_role_is_not_accepted_as_the_coder(self):
        with self.assertRaisesRegex(ft.TeamError, 'unknown coder'):
            ft.plan_spawn('app4-jet7', 'spec-sonnet', ENV, existing=[])

    def test_missing_declarations_fail_closed(self):
        with self.assertRaisesRegex(ft.TeamError, 'FLEET_TEAM_ROLES'):
            ft.plan_spawn('app4-jet7', None, {}, existing=[])


class Member:
    def __init__(self, seat, dirty=0, ahead=0, state='idle'):
        self.d = {'seat': seat, 'dirty': dirty, 'ahead': ahead, 'state': state}


def status(*members):
    return [m.d for m in members]


class Dissolve(unittest.TestCase):
    def test_a_clean_landed_idle_team_has_no_blockers(self):
        self.assertEqual(ft.dissolve_blockers(status(Member('b-x'), Member('b-y')), abandon=False), [])

    def test_dirty_files_block_and_name_the_member(self):
        out = ft.dissolve_blockers(status(Member('b-x', dirty=2)), abandon=False)
        self.assertEqual(len(out), 1)
        self.assertIn('b-x', out[0])
        self.assertIn('2 uncommitted', out[0])

    def test_unlanded_commits_block_with_a_count(self):
        out = ft.dissolve_blockers(status(Member('b-x', ahead=3)), abandon=False)
        self.assertIn('3 commit', out[0])

    def test_a_working_member_blocks_even_with_abandon(self):
        out = ft.dissolve_blockers(status(Member('b-x', state='working')), abandon=True)
        self.assertIn('working', out[0])

    def test_abandon_overrides_dirty_and_unlanded_only(self):
        self.assertEqual(ft.dissolve_blockers(status(Member('b-x', dirty=1, ahead=1)), abandon=True), [])

    def test_every_blocker_is_listed_not_just_the_first(self):
        out = ft.dissolve_blockers(status(Member('b-x', dirty=1), Member('b-y', ahead=1)), abandon=False)
        self.assertEqual(len(out), 2)

    def test_an_unknown_measurement_blocks(self):
        out = ft.dissolve_blockers([{'seat': 'b-x', 'dirty': None, 'ahead': 0, 'state': 'idle'}], abandon=False)
        self.assertTrue(out)


class Reviewers(unittest.TestCase):
    def test_a_busy_reviewer_is_skipped_and_named(self):
        clear, busy = ft.split_reviewers({'a': 'idle', 'b': 'working', 'c': 'unknown'})
        self.assertEqual((sorted(clear), busy), (['a', 'c'], ['b']))

    def test_every_reviewer_idle_means_all_cleared(self):
        clear, busy = ft.split_reviewers({'a': 'idle', 'b': 'idle'})
        self.assertEqual((sorted(clear), busy), (['a', 'b'], []))


class Cleanup(unittest.TestCase):
    def test_every_file_rex_fleet_wrote_for_the_seat_is_found_including_the_hook_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            seat = 'app4-jet7-spec-sonnet'
            for name in (f'rex-{seat}.model', f'rex-{seat}.status', f'rex-{seat}.judge.json', f'{seat}.account',
                         f'{seat}.label', f'{seat}.location.attempts', f'{seat}.recovery.log'):
                (state / name).write_text('x')
            self.assertEqual(len(ft.state_files(state, seat)), 7)

    def test_a_neighbour_seat_whose_name_starts_the_same_way_is_not_matched(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            (state / 'rex-app4-jet7-spec-sonnet.model').write_text('x')
            (state / 'rex-app4-jet7-spec-sonnet2.model').write_text('x')
            (state / 'rex-app4-jet70-spec-sonnet.model').write_text('x')
            self.assertEqual([f.name for f in ft.state_files(state, 'app4-jet7-spec-sonnet')], ['rex-app4-jet7-spec-sonnet.model'])

    def test_a_missing_state_dir_has_no_files(self):
        self.assertEqual(ft.state_files(Path('/nonexistent-dir-xyz'), 'app4-jet7-spec-sonnet'), [])

    def test_the_scan_finds_a_leftover_and_stays_quiet_on_a_clean_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            state, wt = Path(tmp) / 'state', Path(tmp) / 'wt'
            state.mkdir(), wt.mkdir()
            (state / 'rex-other-bean-spec-agy.model').write_text('x')
            self.assertEqual(ft.leftovers('app4-jet7', state, wt, worktrees=[]), [])
            (state / 'rex-app4-jet7-spec-agy.model').write_text('x')
            (wt / 'app4-jet7-coder-pi-qwen').mkdir()
            found = ft.leftovers('app4-jet7', state, wt, worktrees=['/x/app4-jet7-spec-sonnet'])
            self.assertEqual(len(found), 3)

    def test_a_bean_id_that_prefixes_another_is_not_a_false_leftover(self):
        with tempfile.TemporaryDirectory() as tmp:
            state, wt = Path(tmp) / 'state', Path(tmp) / 'wt'
            state.mkdir(), wt.mkdir()
            (state / 'rex-app4-jet70-spec-agy.model').write_text('x')
            self.assertEqual(ft.leftovers('app4-jet7', state, wt, worktrees=[]), [])


class Record(unittest.TestCase):
    def test_a_record_round_trips_and_lists_beans(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            plan = ft.plan_spawn('app4-jet7', None, ENV, existing=[])
            ft.write_record(state, plan)
            self.assertEqual(ft.team_beans(state), ['app4-jet7'])
            self.assertEqual(ft.read_record(state, 'app4-jet7')['members'][0]['seat'], 'app4-jet7-spec-sonnet')
            self.assertEqual((state / 'teams/app4-jet7.roster').read_text().split(), plan['roster'].split())
            ft.remove_record(state, 'app4-jet7')
            self.assertEqual(ft.team_beans(state), [])
            self.assertFalse((state / 'teams/app4-jet7.roster').exists())

    def test_a_missing_state_dir_means_no_teams(self):
        self.assertEqual(ft.team_beans(Path('/nonexistent-dir-xyz')), [])

    def test_a_corrupt_record_is_an_error_not_an_empty_team(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'teams').mkdir()
            (Path(tmp) / 'teams/app4-jet7.json').write_text('{not json')
            with self.assertRaises(ft.TeamError):
                ft.read_record(Path(tmp), 'app4-jet7')

class Prompts(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1] / 'prompts/factory'
    ALLOWED = {'bean', 'dir', 'review_file', 'done_file', 'round', 'review_files', 'tools', 'body', 'delta'}
    EXTRA = {'08-restamp': {'who', 'old_tip', 'tip', 'receipt'}}   # app4-6e6g: the restamp prompt is rendered by the conductor, not by rex-team

    def test_every_stage_has_a_template(self):
        for name in ('01-requirements', '02-review-requirements', '03-coder', '04-revise-requirements', '00-goal', '05-code-review', '06-coder-fix', '07-resume-coder'):
            self.assertTrue((self.ROOT / f'{name}.md').is_file(), name)

    def test_templates_use_only_declared_placeholders(self):
        import re
        for path in self.ROOT.glob('*.md'):
            used = set(re.findall(r'\{([a-z_]+)\}', path.read_text()))
            allowed = self.ALLOWED | self.EXTRA.get(path.stem, set())
            self.assertLessEqual(used, allowed, f'{path.name}: {used - allowed}')

    def test_rendering_leaves_no_placeholder_and_names_the_bean_and_dir(self):
        text = ft.render_prompt('02-review-requirements', bean='app4-jet7', dir='/d', review_file='r.md', done_file='x.done')
        self.assertNotRegex(text, r'\{[a-z_]+\}')
        self.assertIn('app4-jet7', text)
        self.assertIn('/d/requirements.md', text)
        self.assertIn('/d/r.md', text)

    def test_a_missing_variable_is_an_error_not_a_silent_blank(self):
        with self.assertRaisesRegex(ft.TeamError, 'review_file'):
            ft.render_prompt('02-review-requirements', bean='app4-jet7', dir='/d', done_file='x.done')

    def test_an_unknown_template_is_an_error(self):
        with self.assertRaisesRegex(ft.TeamError, 'no prompt template'):
            ft.render_prompt('99-nothing', bean='app4-jet7', dir='/d')

    def test_a_template_name_cannot_escape_the_directory(self):
        with self.assertRaises(ft.TeamError):
            ft.render_prompt('../../config/env.factory', bean='app4-jet7', dir='/d')

    def test_no_template_is_about_one_particular_bean(self):
        for path in self.ROOT.glob('*.md'):
            text = path.read_text()
            for word in ('ytz8', 'SK2', 'CPASpike', 'quarantine'):
                self.assertNotIn(word, text, f'{path.name} names {word}')

    def test_the_review_template_separates_blocking_problems_from_coder_notes(self):
        text = ft.render_prompt('02-review-requirements', bean='app4-jet7', dir='/d', review_file='r.md', done_file='x.done')
        self.assertIn('BLOCKING', text)
        self.assertIn('CODER NOTE', text)
        self.assertIn('## Coder notes', text)

    def test_the_goal_template_states_ready_the_round_cap_and_the_stop_conditions(self):
        text = ft.render_prompt('00-goal', bean='app4-jet7', dir='/d', tools='/t/herdr-fleet')
        for needle in ('/t/herdr-fleet/bin/rex-team', 'READY', 'TWO review rounds', 'needs-you.md', '/d/ready.md', 'app4-jet7', 'Never send to your own seat',
                       'Do not push or land'):
            self.assertIn(needle, text)
        self.assertNotRegex(text, r'\{[a-z_]+\}')

    def test_the_goal_routes_a_simple_bean_to_the_light_reviewer_only_and_keeps_the_strong_path_for_a_critical_one(self):
        text = ft.render_prompt('00-goal', bean='app4-jet7', dir='/d', tools='/t/herdr-fleet')
        self.assertIn('python3 -B /t/herdr-fleet/lib/factory_land_policy.py criticality <coder worktree> <tip> app4-jet7 /t/herdr-fleet/../..', text)
        simple = text[text.index('`VERDICT simple`'):text.index('`VERDICT critical`')]
        self.assertIn('ONLY `factory-light-reviewer`', simple)
        self.assertIn('Do not ask opus, sol or carbon', simple)
        self.assertIn('out of quota or cannot run', simple)
        self.assertIn('Opus APPROVE alone is then enough', simple)
        critical = text[text.index('`VERDICT critical`'):text.index('A reviewer that is out of quota')]
        for needle in ('factory-opus-reviewer', 'factory-sol-reviewer', 'factory-carbon-reviewer', 'Opus plus Sol or Carbon',
                       'an Opus outage means a critical bean waits', 'never counts for a critical bean'):
            self.assertIn(needle, critical)
        self.assertNotIn('at least one strong reviewer (opus or sol)', text)
        self.assertIn('~/.local/share/fleet-reports/factory-light-reviewer-review-app4-jet7-by-codex-coder.md', text)
        self.assertIn('`REVIEWED: <full tip sha>` then `VERDICT: APPROVE|CHANGES`', text)
        self.assertIn('<factory-light-reviewer|factory-opus-reviewer|factory-sol-reviewer|factory-carbon-reviewer>', text)
        self.assertNotRegex(text, r'\{[a-z_]+\}')

    def test_the_code_review_template_demands_verification_and_a_verdict_line(self):
        text = ft.render_prompt('05-code-review', bean='app4-jet7', dir='/d', review_file='r.md', done_file='x.done')
        for needle in ('git checkout --detach', 'VERIFY, do not trust', 'VERDICT: APPROVE', 'VERDICT: CHANGES', 'Coder notes',
                       'do NOT push', '/d/r.md', '/d/implementation.md'):
            self.assertIn(needle, text)

    def test_the_code_review_template_does_not_force_jest_on_bun_suites_and_separates_environment_failures(self):
        text = ft.render_prompt('05-code-review', bean='app4-jet7', dir='/d', review_file='r.md', done_file='x.done')
        self.assertIn('bun:test', text)
        self.assertIn('pristine parent commit', text)
        self.assertIn('environment note', text)

    def test_the_coder_template_forbids_completing_the_bean_before_landing(self):
        text = ft.render_prompt('03-coder', bean='app4-jet7', dir='/d')
        self.assertIn('Do NOT set the bean', text)
        self.assertIn('after it has landed', text)

    def test_the_coder_fix_template_limits_the_round_and_forbids_rewriting_history(self):
        text = ft.render_prompt('06-coder-fix', bean='app4-jet7', dir='/d', round=1, review_files='/d/r.md', done_file='f.done')
        for needle in ('fix round 1', 'NEW commit', 'BLOCKING', '/d/r.md', 'f.done', 'do not push', 'a second CHANGES goes to the founder'):
            self.assertIn(needle, text)

    def test_the_resume_template_points_at_the_worktree_state_and_keeps_the_rules(self):
        text = ft.render_prompt('07-resume-coder', bean='app4-jet7', dir='/d')
        for needle in ('git status', '/d/requirements.md', '/d/stage3.done', 'commit what already passes', 'do not push',
                       'do NOT set the bean'):
            self.assertIn(needle, text)

    def test_the_review_template_demands_a_verdict_line_the_parser_reads(self):
        text = ft.render_prompt('02-review-requirements', bean='app4-jet7', dir='/d', review_file='r.md', done_file='x.done')
        self.assertIn('VERDICT: APPROVE', text)
        self.assertIn('VERDICT: CHANGES', text)

class PiTrust(unittest.TestCase):
    FIX = Path(__file__).resolve().parent / 'fixtures/pi'
    WT = '/Users/mactower/.rex-fleet/worktrees/finsi-os/app4-h2ys-coder-pi-inkling'

    def dialog(self):
        return (self.FIX / 'trust-dialog.vt').read_text(encoding='utf-8', errors='replace')

    def idle(self):
        return (self.FIX / 'idle.txt').read_text()

    def run_settle(self, screens, worktree=None):
        sent, naps = [], []
        shown = iter(screens)
        result = ft.settle_pi_trust(lambda: next(shown, screens[-1]), sent.append, worktree or self.WT, tries=5, sleep=naps.append)
        return result, sent, naps

    def test_the_dialog_is_answered_once_and_then_it_stops(self):
        result, sent, _ = self.run_settle([self.dialog(), self.idle()])
        self.assertEqual((result, sent), ('answered', [['down', 'down', 'enter']]))

    def test_a_seat_that_never_asks_is_left_alone(self):
        result, sent, _ = self.run_settle([self.idle()])
        self.assertEqual((result, sent), ('not-asked', []))

    def test_a_late_dialog_is_still_caught(self):
        result, sent, naps = self.run_settle(['starting...', 'starting...', self.dialog(), self.idle()])
        self.assertEqual(result, 'answered')
        self.assertEqual(len(naps), 2)

    def test_a_dialog_for_a_different_folder_is_reported_not_answered(self):
        result, sent, _ = self.run_settle([self.dialog()], worktree='/somewhere/else')
        self.assertEqual((result, sent), ('unrecognised', []))

class Parking(unittest.TestCase):
    def state_with(self, tmp, beans):
        state = Path(tmp)
        for bean, parked in beans.items():
            plan = ft.plan_spawn(bean, None, ENV, existing=[])
            plan['parked'] = parked
            ft.write_record(state, plan)
        return state

    def test_a_parked_team_does_not_count_toward_the_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.state_with(tmp, {'app4-aaaa': True, 'app4-bbbb': True, 'app4-cccc': False})
            self.assertEqual(ft.team_beans(state), ['app4-aaaa', 'app4-bbbb', 'app4-cccc'])
            self.assertEqual(ft.live_beans(state), ['app4-cccc'])

    def test_a_parked_team_has_no_roster_file_so_the_watch_ignores_its_missing_seats(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.state_with(tmp, {'app4-aaaa': True, 'app4-bbbb': False})
            self.assertFalse((state / 'teams/app4-aaaa.roster').exists())
            self.assertTrue((state / 'teams/app4-bbbb.roster').exists())

    def test_unparking_by_rewriting_the_record_restores_the_roster_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = self.state_with(tmp, {'app4-aaaa': True})
            record = ft.read_record(state, 'app4-aaaa')
            record['parked'] = False
            ft.write_record(state, record)
            self.assertTrue((state / 'teams/app4-aaaa.roster').exists())

    def test_a_record_with_no_parked_key_is_live(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            ft.write_record(state, ft.plan_spawn('app4-aaaa', None, ENV, existing=[]))
            self.assertEqual(ft.live_beans(state), ['app4-aaaa'])

    def test_a_parked_team_still_blocks_a_second_team_for_the_same_bean(self):
        with self.assertRaisesRegex(ft.TeamError, 'already has a team'):
            ft.plan_spawn('app4-aaaa', None, ENV, existing=['app4-aaaa'])

class SessionNames(unittest.TestCase):
    """A team lives in its own Rex session, named in plain words after its task (never the bean id)."""

    def test_the_name_is_words_from_the_title(self):
        self.assertEqual(ft.session_name('Ads warehouse: guard ad-set grain and SK2 readers', []), 'ads-warehouse-guard-ad-set-grain-sk2')

    def test_stop_words_and_punctuation_are_dropped(self):
        self.assertEqual(ft.session_name('Copilot catalog loader failures must not render as an empty catalog', []),
                         'copilot-catalog-loader-failures-render')

    def test_the_name_is_short(self):
        name = ft.session_name('A very long title about many different things that goes on and on forever and ever', [])
        self.assertLessEqual(len(name), 40)
        self.assertFalse(name.endswith('-'))

    def test_a_bean_id_never_appears_in_the_name(self):
        name = ft.session_name('app4-ytz8 Ads warehouse: guard ad-set grain', [])
        self.assertNotRegex(name, r'app4|ytz8')
        self.assertEqual(name, 'ads-warehouse-guard-ad-set-grain')

    def test_four_letter_words_are_kept(self):
        self.assertEqual(ft.session_name('Fix page load race', []), 'fix-page-load-race')

    def test_a_taken_name_gets_a_counter_not_an_id(self):
        taken = ['copilot-catalog-loader-failures-render']
        self.assertEqual(ft.session_name('Copilot catalog loader failures must not render as an empty catalog', taken),
                         'copilot-catalog-loader-failures-render-2')

    def test_a_counter_skips_names_already_counted(self):
        base = 'copilot-catalog-loader-failures-render'
        self.assertEqual(ft.session_name('Copilot catalog loader failures must not render as an empty catalog', [base, base + '-2']),
                         base + '-3')

    def test_a_title_with_no_usable_words_falls_back_to_a_plain_word_not_an_id(self):
        self.assertEqual(ft.session_name('The of and', []), 'team')
        self.assertEqual(ft.session_name('', []), 'team')

    def test_the_name_never_collides_with_the_standing_session(self):
        self.assertEqual(ft.session_name('Factory', ['factory']), 'factory-2')

    def test_non_ascii_and_odd_characters_are_dropped_safely(self):
        name = ft.session_name('Élan: guard "quoted" $paths/slashes & more', [])
        self.assertRegex(name, r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

    def test_plan_spawn_records_the_session_when_given_a_title(self):
        plan = ft.plan_spawn('app4-jet7', None, ENV, existing=[], title='Guard ad-set readers against quarantine', sessions=['factory'])
        self.assertEqual(plan['session'], 'guard-ad-set-readers-against-quarantine')

    def test_plan_spawn_without_a_title_keeps_the_factory_session(self):
        self.assertNotIn('session', ft.plan_spawn('app4-jet7', None, ENV, existing=[]))

    def test_a_team_with_its_own_session_writes_no_roster_file_for_the_standing_watch(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = ft.plan_spawn('app4-jet7', None, ENV, existing=[], title='Guard readers', sessions=[])
            ft.write_record(Path(tmp), plan)
            self.assertFalse((Path(tmp) / 'teams/app4-jet7.roster').exists())
            self.assertTrue((Path(tmp) / 'teams/app4-jet7.json').exists())

class PiBalance(unittest.TestCase):
    """Half the pi seats run qwen and half run inkling: a generic `coder-pi` takes whichever has fewer live seats."""

    def coder_of(self, counts, ask='coder-pi'):
        plan = ft.plan_spawn('app4-jet7', ask, ENV, existing=[], pi_counts=counts)
        return plan['members'][-1]['role']

    def test_the_first_pi_seat_is_qwen(self):
        self.assertEqual(self.coder_of({}), 'coder-pi-qwen')

    def test_the_next_one_balances_to_inkling(self):
        self.assertEqual(self.coder_of({'coder-pi-qwen': 1}), 'coder-pi-inkling')

    def test_an_even_split_goes_back_to_qwen(self):
        self.assertEqual(self.coder_of({'coder-pi-qwen': 1, 'coder-pi-inkling': 1}), 'coder-pi-qwen')

    def test_the_less_used_model_wins_when_uneven(self):
        self.assertEqual(self.coder_of({'coder-pi-qwen': 3, 'coder-pi-inkling': 1}), 'coder-pi-inkling')
        self.assertEqual(self.coder_of({'coder-pi-qwen': 1, 'coder-pi-inkling': 4}), 'coder-pi-qwen')

    def test_a_run_of_ten_requests_ends_five_and_five(self):
        counts = {}
        for _ in range(10):
            role = self.coder_of(counts)
            counts[role] = counts.get(role, 0) + 1
        self.assertEqual(counts, {'coder-pi-qwen': 5, 'coder-pi-inkling': 5})

    def test_the_resolved_role_is_pinned_to_its_own_model(self):
        plan = ft.plan_spawn('app4-jet7', 'coder-pi', ENV, existing=[], pi_counts={'coder-pi-qwen': 1})
        self.assertIn('app4-jet7-coder-pi-inkling=omlx/Inkling-2-Mini-oQ4e-mtp', plan['pins'])
        self.assertTrue(plan['roster'].split()[-1].endswith('coder-pi-inkling:pi'))

    def test_naming_a_specific_pi_role_is_still_honoured(self):
        self.assertEqual(self.coder_of({}, ask='coder-pi-inkling'), 'coder-pi-inkling')

    def test_the_short_alias_pi_works(self):
        self.assertEqual(self.coder_of({}, ask='pi'), 'coder-pi-qwen')

    def test_pi_is_not_chosen_when_no_pi_role_is_declared(self):
        env = dict(ENV, FLEET_TEAM_CODERS='coder-kilo-paid:kilo')
        with self.assertRaisesRegex(ft.TeamError, 'unknown coder'):
            ft.plan_spawn('app4-jet7', 'coder-pi', env, existing=[], pi_counts={})

    def test_pi_counts_are_read_from_live_records_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            for bean, role, parked in (('app4-aaaa', 'coder-pi-qwen', False), ('app4-bbbb', 'coder-pi-qwen', True),
                                       ('app4-cccc', 'coder-pi-inkling', False)):
                plan = ft.plan_spawn(bean, role, ENV, existing=[])
                plan['parked'] = parked
                ft.write_record(state, plan)
            self.assertEqual(ft.pi_counts(state), {'coder-pi-qwen': 1, 'coder-pi-inkling': 1})


class LandedByPatchId(unittest.TestCase):
    """app4-2gpr: a member's `ahead` counts only commits not landed on origin/main by patch-id (real git; the lander cherry-picks)."""
    ENVG = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t',
            'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_SYSTEM': '/dev/null', 'PATH': '/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'}

    def g(self, cwd, *args):
        return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True, env=self.ENVG)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(root / 'o.git')], check=True, env=self.ENVG)
        self.repo = root / 'repo'
        subprocess.run(['git', 'clone', '-q', str(root / 'o.git'), str(self.repo)], check=True, env=self.ENVG, capture_output=True)
        self.g(self.repo, 'checkout', '-q', '-b', 'main')
        (self.repo / 'base.txt').write_text('base\n')
        self.g(self.repo, 'add', '.')
        self.g(self.repo, 'commit', '-q', '-m', 'base')
        self.g(self.repo, 'push', '-q', 'origin', 'main')

    def git(self, *args, cwd=None):
        return self.g(cwd or self.repo, *args)

    def seat(self, name='b-x'):
        wt = Path(self.tmp.name) / name
        self.g(self.repo, 'worktree', 'add', '-q', '-b', f'fleet/rex-{name}', str(wt), 'origin/main')
        return wt

    def commit(self, wt, name, text, msg=None):
        (wt / name).write_text(text)
        self.g(wt, 'add', name)
        self.g(wt, 'commit', '-q', '-m', msg or f'add {name}')

    def land(self, name, text):
        self.g(self.repo, 'checkout', '-q', 'main')
        self.commit(self.repo, name, text, msg=f'landed {name}')
        self.g(self.repo, 'push', '-q', 'origin', 'main')
        self.g(self.repo, 'fetch', '-q', 'origin')

    def ahead(self, wt, seat='b-x'):
        return ft.unlanded_ahead(self.git, wt, seat, ft.main_patch_ids(self.git))

    def test_a_cherry_picked_commit_with_a_new_sha_is_not_a_blocker(self):
        wt = self.seat()
        self.commit(wt, 'a.txt', 'one\n')
        self.land('a.txt', 'one\n')
        self.assertNotEqual(self.g(wt, 'rev-parse', 'HEAD').stdout, self.g(self.repo, 'rev-parse', 'origin/main').stdout)
        self.assertEqual(self.ahead(wt), 0)
        self.assertEqual(ft.dissolve_blockers([{'seat': 'b-x', 'dirty': 0, 'ahead': self.ahead(wt), 'state': 'idle'}], False), [])

    def test_an_unlanded_commit_still_blocks(self):
        wt = self.seat()
        self.commit(wt, 'a.txt', 'one\n')
        self.commit(wt, 'b.txt', 'two\n')
        self.land('a.txt', 'one\n')
        self.assertEqual(self.ahead(wt), 1)

    def test_a_whitespace_only_difference_still_blocks(self):
        wt = self.seat()
        self.commit(wt, 'a.txt', 'one two\n')
        self.land('a.txt', 'one  two\n')            # same words, different whitespace: a different patch
        self.assertEqual(self.ahead(wt), 1)

    def test_an_unlanded_commit_on_a_seat_branch_that_is_not_checked_out_blocks(self):
        wt = self.seat()
        self.g(wt, 'checkout', '-q', '-b', 'fleet/rex-b-x-extra')
        self.commit(wt, 'z.txt', 'never landed\n')
        self.g(wt, 'checkout', '-q', 'fleet/rex-b-x')
        self.assertEqual(self.ahead(wt), 1)

    def test_an_unreadable_main_or_member_is_unmeasurable(self):
        wt = self.seat()
        self.assertIsNone(ft.unlanded_ahead(self.git, wt, 'b-x', None))
        self.assertIsNone(ft.unlanded_ahead(self.git, Path(self.tmp.name) / 'nope', 'b-x', set()))
        self.assertTrue(ft.dissolve_blockers([{'seat': 'b-x', 'dirty': 0, 'ahead': None, 'state': 'idle'}], False))

    def test_a_dirty_landed_member_still_blocks(self):
        wt = self.seat()
        out = ft.dissolve_blockers([{'seat': 'b-x', 'dirty': 2, 'ahead': self.ahead(wt), 'state': 'idle'}], False)
        self.assertEqual(len(out), 1)
        self.assertIn('uncommitted', out[0])


class NoSpec(unittest.TestCase):
    """app4-uy92: one coder seat; the owning record is an exact line in the bean body."""

    def test_the_plan_is_the_coder_alone_and_says_so(self):
        plan = ft.plan_spawn('app4-jet7', 'coder-pi-qwen', ENV, existing=[], no_spec=True)
        self.assertEqual([m['role'] for m in plan['members']], ['coder-pi-qwen'])
        self.assertEqual(plan['roster'], 'app4-jet7-coder-pi-qwen:pi')
        self.assertTrue(plan['no_spec'])

    def test_no_spec_needs_no_spec_roles_declared(self):
        env = {k: v for k, v in ENV.items() if k != 'FLEET_TEAM_ROLES'}
        self.assertEqual(len(ft.plan_spawn('app4-jet7', None, env, existing=[], no_spec=True)['members']), 1)
        with self.assertRaises(ft.TeamError):
            ft.plan_spawn('app4-jet7', None, env, existing=[])

    def test_the_waiver_is_an_exact_line_only(self):
        self.assertTrue(ft.spec_waived('a\nSpec stage: waived\nb'))
        for body in ('', None, 'Spec stage: waived later', 'spec stage: waived', 'not Spec stage: waived', 'Spec stage: waived.'):
            self.assertFalse(ft.spec_waived(body), body)


if __name__ == '__main__':
    unittest.main()
