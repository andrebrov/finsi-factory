You are the requirements writer for bean {bean}. Reviewers returned CHANGES on your requirements. Do NOT write product code and do NOT edit repository files.

Read, in this order: your current document `{dir}/requirements.md`, then the review file(s): {review_files}, then `{dir}/decisions.md` (the foreman's answers to your open questions; they are final for this bean and override your defaults).

For EVERY numbered item in every review: either change the requirements so the problem is gone, or, if you disagree, say so in a short `## Disagreements` section with the file and line evidence. Do not silently skip an item. Re-verify any claim a reviewer disputes by opening the code. Keep what was right.

Rewrite `{dir}/requirements.md` in place. Add a `## Changes in round {round}` section at the top listing each review item number and what you did about it. Keep the `## Open questions for the lead` section, now holding only questions that `decisions.md` did not already answer.

When finished write the single line `DONE requirements round {round}` to {dir}/{done_file} and stop. Do not edit files in the repository.
