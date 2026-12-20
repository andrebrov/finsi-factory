#!/bin/bash
# fixture repo: main with a landed commit; worktree A has the SAME patch (rebased, different sha) -> LANDED; worktree B has a different patch -> KEEP.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/dissolve-landed.sh"; T=$(mktemp -d); fail=0
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main $T/repo; cd $T/repo; echo base > f.txt; git add f.txt; git commit -qm base
git branch -q origin-main; git update-ref refs/remotes/origin/main HEAD
mkdir -p $T/wt
git worktree add -q -b a $T/wt/app4-aaaa-coder-x main; git worktree add -q -b b $T/wt/app4-bbbb-coder-x main
(cd $T/wt/app4-aaaa-coder-x; echo feature > g.txt; git add g.txt; git commit -qm "app4-aaaa: feature")
(cd $T/wt/app4-bbbb-coder-x; echo other > h.txt; git add h.txt; git commit -qm "app4-bbbb: other")
# land A's patch on main with a DIFFERENT sha (new parent time), as the lander's cherry-pick does
git checkout -q main; echo feature > g.txt; git add g.txt; GIT_COMMITTER_DATE="2030-01-01T00:00:00" git commit -qm "app4-aaaa: feature (landed)"; git update-ref refs/remotes/origin/main HEAD
out=$(DISSOLVE_NO_FETCH=1 DISSOLVE_REPO=$T/repo DISSOLVE_WORKTREES=$T/wt bash "$S" 2>&1) || true
case "$out" in *"LANDED app4-aaaa"*) echo "ok landed team recognised (different sha, same patch)";; *) echo "FAIL aaaa not recognised: $out"; fail=1;; esac
case "$out" in *"KEEP app4-bbbb"*) echo "ok unlanded team kept";; *) echo "FAIL bbbb not kept: $out"; fail=1;; esac
case "$out" in *"LANDED app4-bbbb"*) echo "FAIL bbbb wrongly landed"; fail=1;; esac
exit $fail
