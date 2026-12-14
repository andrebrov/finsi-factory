Foreman note for the coder of bean {bean}. Your harness was restarted on a different model (the founder's policy: Kilo coders run DeepSeek). Your conversation is gone, but your work is not: it is in your worktree and branch.

Resume now. Run `git status`, `git diff --stat` and `git log --oneline origin/main..HEAD` to see what is done, then read `{dir}/requirements.md` and `{dir}/decisions.md` and `{dir}/implementation.md` if it exists. Find the first unit that is not implemented and tested, and continue test-first from there. Commit finished units in small commits as you go (commit what already passes: do not leave a large uncommitted diff). When every unit is implemented, tested and committed, write the commit ids, the files changed and the exact commands and results to `{dir}/implementation.md`, then write `DONE implementation` to `{dir}/stage3.done`.

If `{dir}/stage3.done` already exists, you were past that point: read the review files in `{dir}` and fix only the BLOCKING items, as a new commit.

Same rules as before: no production data, no provider calls, no migration applied, do not push, do NOT set the bean's status to completed. If you hit a connection error, wait a minute and continue; do not stop.
