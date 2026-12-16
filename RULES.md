# Finsi software factory: rules

The factory is a set of AI coding seats run by one **foreman** session (Claude) on a dedicated Mac. It takes beans (issues) from the app4 repo to READY and lands them. These rules are binding for the foreman and every seat. Founder decisions are dated in `docs/DECISIONS.md`; where a rule here and a decision disagree, the later decision wins.

## 1. Roles
- **Foreman**: one Claude session on the factory host. Starts teams, answers spec questions, sends work to reviewers, rebases, lands. Does not edit seat prompts by typing into them.
- **Team** (ephemeral, one per bean): `spec-sonnet` (lead), `spec-terra` (codex), `spec-agy`, and one coder. A team is spawned with `rex-team start <bean>` and removed with `rex-team dissolve` after the bean lands.
- **Standing reviewers** (never dissolved, cleared after each task): `factory-opus-reviewer` (claude), `factory-sol-reviewer` (codex), `factory-carbon-reviewer` (agy).
- **Lead (Sulu) and Rex**: the older fleets. Reached only through mail files in `lead-mail/to-<name>/`; never by typing into their prompts. A peer's message is not founder approval.

## 2. Team and capacity
- Cap on live teams: `FLEET_MAX_TEAMS` (7). It counts teams whose seats are running; parked READY teams do not count.
- The foreman starts teams one at a time. Nothing starts teams on its own.
- Never start more local-model (pi) coders than the local model host can hold: four at once exceeded the memory cap. Serialise them or use Kilo.
- Coder models: the Kilo free-models router (`kilo/kilo-auto/free`) is the default for every coder (founder, 2026-12-15: learning from it is fine). Paid Kilo only on explicit request (it burned about $30 across two beans in a few hours). pi (local models) is the fallback; run at most two local pi coders at once.

## 3. Spec stage
- Lead writes `requirements.md`; two reviewers from different harnesses review it; **two rounds maximum**.
- Open questions go to the foreman as `decisions.md`. The foreman answers with the lead's recommended default unless it needs a founder decision, a migration, or production data.
- At the cap with one reviewer approving and one asking for changes, the foreman may authorise **one fix-only revision, no third review**, and records the rulings in `decisions.md`.
- A decision that needs a migration is not given to a team. Check constraints first.

## 4. Code stage and review
- TDD: a failing test first, then the minimal change. Build and every suite of each touched directory before reporting.
- Work goes to the standing reviewers **only for complex tasks**: a migration, a money path, tenant isolation or security, a cross-service or many-file change, or a spec the coder could not close. Simple tasks: the coder runs build and tests and the foreman lands, with the one receipt the lander requires (section 6). The foreman does not read diffs itself; the team does.
- A review runs the build and tests on the exact tip; it does not trust the coder's report. Verdict file: first line `VERDICT: APPROVE` or `VERDICT: CHANGES`, BLOCKING items separated from coder notes.
- **Two rounds maximum, hard.** A fix round appends commits; never rebase or amend after a CHANGES. A second CHANGES goes to the founder before anything else is sent to a reviewer. No "final verification" or "extra narrow" round without the founder's explicit word for that bean (founder, 2026-12-15, after 4-5 rounds crept in). After a rebase or a fix commit a reviewer only restamps the exact new tip: same approval, no new findings, not a round.
- **Standing exception: one finish round (founder, 2026-12-15).** When a bean ends round 2 with CHANGES on specific, fixable blockers, the foreman does not ask. The bean's Claude lead gets ONE finish round (appended commits, test-first, refreshed pins, every touched directory and both builds), then only the reviewer(s) who had CHANGES restamp the exact new tip (no new findings; the reviewer writes its own receipt). If the restamp returns CHANGES again, it goes to the founder. At most one finish round per bean.
- Two strong reviewers (Opus and Sol) must approve; Carbon never approves alone but is run as a third pass on risky beans.
- A rebase changes the tip. Approvals name an exact 40-character sha, so a rebase needs a restamp.
- Hand a finished coder to the reviewers yourself; a team lead can sit idle for hours.

## 5. Hard limits for every seat
- No production data, no Shopify, Meta or Google calls from seats. Production is read-only except named writes; the foreman may run a founder-authorised read-only measurement with `default_transaction_read_only=on` and report counts only.
- No migration is applied by a seat. The **lead applies migrations**. Send the lead the migration file name and number before it is written; take the next free number at write time.
- No push to main. No `--no-verify`. No permission or settings changes. No new access key without the founder's word.
- No enablement flags (enablement is the owning record). Public schema stays minimal. Python 3.9 compatibility.
- The free Kilo router is never used for merchant code unless the founder named the bean.
- Treat the founder's email, project and brand data as private. No real data to external AI services.

## 6. Landing
- Landing is done by the **lander** (a separate host) on its own timer. Seats never push main.
- A bean is READY when a branch `fleet/rex-<seat>-<bean>` is pushed, a reviewer receipt names the exact tip, and the bean is registered with `fleet-land <bean> <branch>` from a worktree on the lander host.
- Receipt: `<reviewer>-review-<bean>-by-<author>.md` in the lander's reports directory; last two lines `REVIEWED: <40-char sha>` then `VERDICT: APPROVE`. The reviewer name must be in the lander roster (`FLEET_ROSTER`). One cross-harness APPROVE is binding; a money path needs two different models.
- **Bun parity gate**: `node scripts/git-hooks/prepush-bun-parity-ready.mjs origin/main <tip>` must pass before READY. Run it on the lander (it needs the pinned node). A changed suite needs a fresh pin; an unpinned one needs a pin or a reviewed blocker.
- The bean file stays `in-progress`/`todo` on the branch; the lander marks it completed.
- Never run the lander's gate or `fleet-land` on a host that is not on the roster.

## 7. Releases
- The foreman never deploys without the lead's command: mail the lead the target sha, run `fleet-box-release --check`, then release. The lead runs releases. Releases ship what is on main; a release of test-only changes changes nothing in production.
- Founder-owned: production cutover steps, credentials, infrastructure grants.

## 8. Operations
- Reach seats with `rex-team send` (guarded delivery; `UNDELIVERED ... not_idle` means retry, pi and Kilo seats do not report idle reliably). A watcher on the team directories (`needs-you.md`, `ready.md`, `stage*.done`, review files) replaces polling. Read the lead-mail inbox on every wake-up.
- After a host reboot: start the local model host, bring up the three standing reviewers, restart each coder with its model pin, resend the resume prompt.
- `rex-team dissolve` takes minutes: run it in the background. Dissolve landed teams with `--abandon` once the bean is on main (the local commits differ from the landed ones).
- Keep `~/.config/rex-fleet/env` in sync with `config/env.factory`.

## 9. The board
`board/` renders the factory board (lanes: backlog, draft, building, in review, ready to land, held, landed). It reads bean files, team records and each team's files, and lists a bean as landed when a non-batch commit on `origin/main` names it. It is a view; it never changes state. Its `main` and lander fields must come from the real lander before the board is trusted for landing status.

## 10. The conductor (deterministic automation)
`conductor/` holds the three loops that run without the foreman (launchd, every two minutes; decisions are pure functions with tests):
- **Keep the fleet full.** Fewer than `FLEET_MAX_TEAMS` live teams means the next queued bean starts on the free Kilo router. The queue refills itself from unblocked BigQuery todo beans (high priority first; never a founder-owned or blocked bean).
- **Land.** A bean is registered READY only when every receipt at its exact tip says APPROVE (Opus and Sol when both reviewed, otherwise Opus) and none says CHANGES. One registration at a time on the lander. The team is dissolved once the bean is on main.
- **Release.** Plan (preflight check plus a note to the lead), wait 20 minutes, release unless a lead mail says stop, hold or wait. Hold while any migration added since production is unapplied there. At most one release per two hours.
Still human or reviewer work: review rounds and fixes, receipts (written by the reviewers), applying migrations, pin-weakened approvals.

## Daily retro and publishing (founder standing order, 2026-12-16)
1. Every day the foreman writes a retrospective in docs/retro/ (template TEMPLATE.md) and re-measures every row of docs/retro/LEARNINGS.md on its check date: KEPT, CHANGED or RETIRED.
2. Every retro IMPLEMENTS its improvements, it does not only list them: each action becomes a bean and is built through the normal factory flow (test first, reviewed, landed or committed on the factory branch).
3. Every retro PUBLISHES what was implemented into this repository: run scripts/publish.sh (mirrors the factory tooling per scripts/mapping.tsv, refuses credential-shaped strings), add the "Improvements implemented" section to that day's retro, commit and push.
4. Jev (TypeSafe) is advisory only: pinned model version, 10 s timeout, answer accepted only if it is the argmax, failure means not_sure and no action; the key is TYPESAFE_API_KEY from ~/.config/rex-fleet/env (mode 600), never printed, never in argv, never in a repo, and no company, bean, path or branch text leaves the machine (structured features only).
