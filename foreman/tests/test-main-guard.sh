#!/bin/bash
# must-fire: a commit by another committer; must-stay-quiet: only lander commits; plus the real bwvy case when the repo is present.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/main-guard.sh"; T=$(mktemp -d); fail=0
git init -q -b main $T/r; cd $T/r; git config user.name x; git config user.email x@x
mk(){ GIT_COMMITTER_NAME="$1" GIT_AUTHOR_NAME="a" GIT_COMMITTER_EMAIL=c@c GIT_AUTHOR_EMAIL=a@a git commit -q --allow-empty -m "$2"; }
mk "GCP shadow operator" "lander one"; mk "GCP shadow operator" "lander two"; base=$(git rev-parse HEAD)
git update-ref refs/remotes/origin/main HEAD
out=$(MAIN_GUARD_REPO=$T/r bash "$S"); [ -z "$out" ] && echo "ok quiet on lander-only history" || { echo "FAIL fired on lander-only: $out"; fail=1; }
mk "Some Person" "direct fix"; mk "GCP shadow operator" "lander three"; git update-ref refs/remotes/origin/main HEAD
out=$(MAIN_GUARD_REPO=$T/r bash "$S"); case "$out" in *"Some Person"*"direct fix"*) echo "ok fires on a foreign committer";; *) echo "FAIL did not fire: $out"; fail=1;; esac
out=$(MAIN_GUARD_REPO=$T/r bash "$S" $base); [ "$(printf '%s\n' "$out" | grep -c DIRECT)" = 1 ] && echo "ok since-sha scopes the check" || { echo "FAIL since scope: $out"; fail=1; }
REAL=${REAL_REPO:-$HOME/finsi-os}
if git -C $REAL cat-file -e 9c18b3b41e 2>/dev/null; then out=$(MAIN_GUARD_REPO=$REAL bash "$S" 9c18b3b41e^); case "$out" in *9c18b3b41e*) echo "ok real case: bwvy 9c18b3b41e is flagged";; *) echo "FAIL real bwvy not flagged: $out"; fail=1;; esac; fi
exit $fail
