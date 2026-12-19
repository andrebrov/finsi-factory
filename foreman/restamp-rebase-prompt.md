# Restamp prompt for a REBASED tip (use instead of a hand-written allowed-differences list; L7, L47)

RESTAMP of the exact new tip for app4-<bean> (not a new round). You APPROVED <OLD> (receipt saved as .at-<old10>). Main moved (<what landed>) and the lander builds the EXACT tip, so the coder re-cut the commit(s) onto origin/main <main10>: new tip <NEW> (worktree <W>).
Compare the commit's OWN patch, never tip to tip (a tip-to-tip diff across a rebase lists everything main gained: 55 files made Sol write a false CHANGES):
  git range-diff <OLD>^..<OLD> origin/main..<NEW>        # `=` means a patch-identical rebase
  diff <(git diff --name-only <OLD>^ <OLD> | sort) <(git diff --name-only <NEW>^ <NEW> | sort)
Claimed differences outside rebase context: <list: regenerated pin shards, message-only changes, resolved conflicts>.
Confirm (1) the range-diff shows only those; (2) re-run one relevant mutation and see it red; (3) one touched test file passes under Bun 1.3.10 / Node 22.23.4 / the test DB (one literal file per command); (4) merge-tree 0 CONFLICT.
Write your OWN receipt: short summary, LAST TWO LINES exactly `REVIEWED: <NEW>` and `VERDICT: <APPROVE or CHANGES>`.
(If Sulu's rebase-equiv.py proves the rebase is a pure rebase, the restamp may be waived for a simple bean.)
