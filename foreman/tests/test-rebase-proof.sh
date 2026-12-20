#!/bin/bash
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/rebase-proof.sh"; T=$(mktemp -d); fail=0
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main $T/r; cd $T/r; echo a > a.txt; echo b > b.txt; git add .; git commit -qm base
git update-ref refs/remotes/origin/main HEAD
git checkout -q -b feat; echo feature > f.txt; git add f.txt; git commit -qm "app4-x: feature"; old=$(git rev-parse HEAD)
git checkout -q main; echo more >> b.txt; git commit -qam "main moves"; git update-ref refs/remotes/origin/main HEAD
# 1) pure rebase over an unrelated commit
git checkout -q -b pure feat; git rebase -q main; newpure=$(git rev-parse HEAD)
out=$(REBASE_BASE=origin/main bash "$S" $T/r $old $newpure) && case "$out" in PURE*) echo "ok pure rebase recognised";; *) echo "FAIL: $out"; fail=1;; esac || { echo "FAIL pure rebase refused: $out"; fail=1; }
# 2) a hunk changed during the rebase
git checkout -q -b semantic feat; git rebase -q main; echo extra >> f.txt; git commit -q --amend -a --no-edit; newsem=$(git rev-parse HEAD)
set +e; out=$(REBASE_BASE=origin/main bash "$S" $T/r $old $newsem); rc=$?; set -e
[ "$rc" = 1 ] && case "$out" in NOT_PURE*hunk*) echo "ok changed hunk refused";; *) echo "FAIL wrong text: $out"; fail=1;; esac || { echo "FAIL changed hunk accepted: rc=$rc $out"; fail=1; }
# 3) message changed
git checkout -q -b msg feat; git rebase -q main; git commit -q --amend -m "app4-x: feature (reworded)"; newmsg=$(git rev-parse HEAD)
set +e; out=$(REBASE_BASE=origin/main bash "$S" $T/r $old $newmsg); rc=$?; set -e
[ "$rc" = 1 ] && echo "ok changed message refused" || { echo "FAIL changed message accepted: $out"; fail=1; }
exit $fail
