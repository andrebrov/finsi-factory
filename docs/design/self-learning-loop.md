# The factory's self-learning loop (design, 2026-12-20)

Founder ask: a recursive self-learning loop for this factory. Goal: land as many beans as possible while maintaining quality, and keep or reduce cost.

## 1. What we have and what it lacks
We already have a loop: the daily retro re-measures a ledger (`docs/retro/LEARNINGS.md`, 55 rows, each with metric, baseline, target, check date). It is the right skeleton and it is not yet self-learning, for five reasons measured today:
1. **No cost metric.** Nothing in the ledger measures tokens or money. Until today nobody could say what a landed bean costs.
2. **Hand-gathered numbers.** The retro numbers are assembled by the foreman, and one of them (idle slot-hours) was wrong by half for two days because a constant went stale.
3. **No experiment discipline.** Changes ship together; effects are confounded; nothing is reverted automatically when a metric does not move.
4. **No quality ledger.** Quality is judged by gate and review outcomes, but "defects that reached production" is not recorded, so a change that trades quality for speed would look good.
5. **The loop's own cost is large.** See section 2.

## 2. First cost measurement (tokens, Claude transcripts only; `foreman/cost-by-bean.py`, tested)
Today to 19:00Z: about 4,100 assistant turns. The foreman's own session, which includes the sub-agents it spawns, is **91% of all cache-read tokens (1.24 of 1.36 billion)**; the reviewer seats are 7%; every spec and coder team seat is a few hundred thousand output tokens at most. The average turn re-reads about 370,000 cached tokens. So the dominant cost today is not building beans, it is the foreman re-reading a very long context on every watcher expiry, tick and status check (3,300 turns). Hypothesis, not yet measured: halving the foreman's turns per landed bean, by moving the mechanical duties into the conductor (ledger row L32) and by using fresh short sessions, would cut the largest cost line by about half with no effect on quality. Caveats: tokens are a proxy (no prices applied); Codex/Sol seats log elsewhere and are not counted; sub-agent turns are inside the foreman's number.

## 3. The loop (daily, mostly automatic)
1. **Scoreboard (script, no judgement).** One table per day from logs: throughput (non-batch commits, beans landed, hours READY to main), quality (lander gate pass rate and failure class, review CHANGES that found a real defect, **escaped defects** = production reverts or hotfixes within 7 days of landing), cost (tokens per landed bean by seat group and model; foreman turns per landed bean), flow (idle slot-hours with the limit read from the tick line, hours blocked on a person). Same definitions every day; the script, not the foreman, owns them.
2. **Waste classification.** Every lost hour or token is assigned a root-cause class from a fixed list (bypass of the gate, red main, tip-bound approval churn, seat protocol failure, unowned step, stalled agent, polling). The list grows only by decision in the retro.
3. **One change at a time per class.** Each ledger row names the knob it turns and the metric it must move. Knobs: model per role, review depth by criticality, WIP and slot limits, coder slicing, prompt checklist version, polling interval, which duties run in the conductor.
4. **Decision rule on the check date.** KEEP only if the target metric improved AND no quality metric regressed (gate pass rate not lower, escaped defects not higher, CHANGES-found-late not higher). Otherwise REVERT. A change with no measurable effect is retired, not defended.
5. **Guardrail beans.** A small fixed set of historical beans of mixed size and criticality is the replay benchmark for process changes that cannot be judged on live traffic (a cheaper model for a role, a lighter review): re-run them offline, compare gate pass, review rounds and tokens. This is the autoresearch analogue. It costs tokens, so it is run only for a proposed change, never as a schedule, and needs the founder's yes each time.
6. **Cost routing.** Per task class (spec, port, fixer, rebase, review, fixture repair), record which model passed the gate first time. Route each class to the cheapest model that holds first-pass rate; Opus only where the data shows it earns its tokens (critical reviews, root-cause fixes).

## 4. Build order
1. `cost-by-bean.py` (done) and a daily scoreboard that adds the lander gate pass rate and escaped defects. [foreman/ this week]
2. Move the foreman's mechanical duties into the conductor so the long session stops polling (L32, needs the founder's decision already recorded as pending).
3. Escaped-defect ledger: record every production revert, hotfix or post-landing finding against the bean that caused it.
4. Waste classifier over conductor.log and lander runs.
5. Replay benchmark of about ten past beans, for model routing and review-depth experiments.

## 5. What this loop must never do
Optimise the number at the expense of the property behind it: a drop in gate pass rate, a rise in escaped defects, a review skipped on a critical bean, or a gate weakened to land faster is a revert, whatever it does to throughput or tokens. Dollars are not measured here; apply your rates to the token columns.
