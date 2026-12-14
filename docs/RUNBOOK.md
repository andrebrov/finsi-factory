# Runbook

## Start, review, land one bean
1. `rex-team start app4-xxxx --coder pi|kilo` (spawn plus a /goal on the lead). Answer `needs-you.md` with a `decisions.md`, then `rex-team run <bean> --self spec-sonnet` and send the printed prompt to the lead.
2. When the coder writes `stage3.done`: check the branch is on current `origin/main` (rebase if it is behind and tell the reviewers the new tip), then for complex beans render `prompts/05-code-review.md` for each reviewer and `rex-team review factory-<opus|sol|carbon>-reviewer <file>`.
3. On CHANGES render `06-coder-fix.md` with both review files and `rex-team send <bean> <coder-role> <file>`. Round 2 is last.
4. On two APPROVEs: push `fleet/rex-codex-coder-<bean>`, copy the receipts to the lander, create a worktree on the lander for the branch, link `node_modules`, put the pinned node and the fleet bin directory on PATH, run `FLEET_ID=rex scripts/fleet-land.sh <bean> <branch>`. The lander gates and lands on its own timer.
5. `rex-team dissolve <bean> --abandon` after the bean shows on main.

## Recipes
- Restart a Kilo coder on the free router: `REX_FLEET="<seat>:kilo" REX_FLEET_SESSION=<session> REX_FLEET_SEAT_MODELS="<seat>=kilo/kilo-auto/free" rex-fleet restart --fresh <seat>`, then render `07-resume-coder.md` and send it.
- A seat wedged at `not_idle` after an API error: `rex-fleet restart --fresh <seat>`.
- A pi seat never reports idle: if `rex-team send` refuses delivery, retry every minute in the background.
- Reading a seat: `rex block ls -s <session>` then `rex capture -s <session> -b <block>`.
- Mail to a lead: write a file in `lead-mail/to-<name>/` on the lead's machine, base64-encoded over `rex run`.

## Lessons
- The foreman must hand reviews to the reviewers itself; a lead can sit idle for hours.
- Run the parity check on the lander, not on a host whose node differs from the pinned one.
- Read the lead-mail inbox on every wake-up.
- A watcher keyed only on `.done` files misses reviews that skip the marker; also watch the review file.
- Run every suite of each directory a change touches; a narrow test run misses regressions.
- Kilo coders may stop after committing without writing the report: nudge them with a wrap-up prompt.
- Do not count a bean "landed" from its team record; count it from `origin/main`.
