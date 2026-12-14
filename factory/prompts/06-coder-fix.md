You are the coder for bean {bean}, in your own worktree and branch. A standing reviewer returned CHANGES on your commits. This is fix round {round} (the last allowed: a second CHANGES goes to the founder).

Read the review file(s): {review_files}. Only the items under BLOCKING must be fixed; `## Coder notes` are optional. For each blocking item, either fix it (test-first where it concerns behaviour: show the new or changed test failing for the right reason, then passing) or, if the reviewer is wrong, say so with file and line evidence in implementation.md.

Rules unchanged: no production data, no provider calls, no migration applied, do not push, do NOT set the bean's status to completed. Commit the fix as a NEW commit on your branch (do not rewrite history); update `{dir}/implementation.md` with a `## Fix round {round}` section listing each blocking item, what you changed, the new commit id and the command results. Then write `DONE fix {round}` to {dir}/{done_file} and stop.
