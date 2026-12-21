#!/bin/bash
# git-config-guard.sh [repo]   prints ONE line when the shared git config of the main checkout sets core.worktree.
# 2026-12-21 09:59Z: a seat left core.worktree=<65sc coder worktree> in ~/finsi-os/.git/config; every git command in the main checkout then
# worked on that worktree (git rev-parse --show-toplevel lied) and every registration failed ("every worktree is redirected").
set -euo pipefail
repo=${1:-$HOME/finsi-os}
v=$(git -C "$repo" config --file "$repo/.git/config" --get core.worktree 2>/dev/null) || v=""
# hk (the hook runner) sets core.worktree while a pre-push runs and clears it when it ends; a value with NO hk process running is a
# leftover from a crashed run and refuses every later registration (2026-12-21: 65sc left it, qa4e was refused)
if [ -n "$v" ] && pgrep -f 'hk run pre-push' >/dev/null 2>&1; then v=""; fi
[ -z "$v" ] || echo "SHARED GIT CONFIG core.worktree IS SET to $v: every worktree of $repo is redirected and registrations fail; unset it with: git -C $repo config --file $repo/.git/config --unset core.worktree (then find the seat that set it)"
exit 0
