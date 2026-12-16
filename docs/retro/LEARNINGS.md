# Learning ledger (recursive)

Rule: every learning has a measurable metric, a target and a check date. The daily retro re-measures each one on its check date and marks it KEPT, CHANGED or RETIRED. Learnings that do not move their metric are removed. Once a week the retro also asks which learnings, taken together, moved the headline metrics (landed beans/day, idle slot-hours, post-registration refusals) and which kinds of learning keep paying (tooling checks vs rules vs process).

| id | learning | root cause class | action (bean) | metric | baseline | target | check date | status |
|---|---|---|---|---|---|---|---|---|
| L1 | Run the lander's own checks on the Studio before registering: subject names the bean on every non-merge commit, replay each unlanded commit onto origin/main in a scratch worktree, migration listed in held-migrations.txt, merge-tree | lander refusals knowable in advance | app4-c4uj | post-registration refusals/drops per bean | ~2.5 | <=0.3 | 2026-12-19 | open |
| L2 | A seat-state judge (needs-you.md check now, Jev classifier next) counts only working seats | no component judges what a seat is doing | app4-j19o (+ watcher in place) | idle team-slot-hours per day | ~50 (estimate) | <3 | 2026-12-18 | open (watcher live) |
| L3 | The conductor reads bean status from origin/main, not this branch's stale copy | stale state source | app4-c4uj | beans started that are already landed | 1 | 0 | 2026-12-18 | open |
| L4 | Registration keyed by (bean, tip); a dropped or refused tip is never re-registered, a new tip is | state keyed too coarsely | app4-c4uj | hours of false 'gating' after a drop | ~5 | 0 | 2026-12-18 | open |
| L5 | Edit shared state files only under the conductor's lock | read-modify-write race | state-edit.py (done) | lost-edit incidents | 1 | 0 | 2026-12-17 | kept (done) |
| L6 | Read the lander ENTRY ([held:...]), never the READY section header, before saying a bean is clean | reading the wrong evidence | process rule | foreman misreports | 2 | 0 | 2026-12-18 | open |
| L7 | Allowed-difference lists in restamp prompts are computed by a tool (net-patch overlap with main), not hand-written | hand-written lists | app4-c4uj follow-up | false CHANGES from instruction gaps | 1 | 0 | 2026-12-19 | open |
| L8 | Cut large beans as a few squashed units (a merge commit does not satisfy a replay gate) | replay-based gate vs long histories | coder rule | replay-conflict drops | 1 | 0 | 2026-12-19 | open |
| L9 | Retry an environment-timeout hold once by rule; make migration pglite tests robust to load | flaky 5 s timeout under load | app4-iood, Sulu zp8u | collateral holds from timeout flakes | 4 beans held twice | 0 | after founder approval + 2 days | blocked on decision |
| L10 | Decide no-net-loss pin holds by rule (net deletions stay human) | person-wait for a routine decision | app4-iood | lead resumes per day | 3 | <=1 | after founder approval + 2 days | blocked on decision |
| L11 | Raise lander test concurrency only after three matched dry gates, ship the mechanism at 6 first | unmeasured performance change | app4-2iq1 | full gate wall time without new timeouts | 1017 s | -30% | 2026-12-22 | open |
| L12 | A light reviewer for simple beans; Opus/Sol only for critical changes | heavy reviewers on everything | app4-qpbi | heavy reviews per simple bean | 2 | 0 | 2026-12-22 | open |
| L13 | Run this retro daily and re-measure every learning on its check date | no feedback loop | retro + app4-ivxy | learnings with a verdict by their check date | 0% | 100% | 2026-12-19 | open |
