#!/bin/bash
# git-config-guard.sh [repo]   prints ONE line when the shared git config of the main checkout sets core.worktree.
# 2026-12-21 09:59Z: a seat left core.worktree=<65sc coder worktree> in ~/finsi-os/.git/config; every git command in the main checkout then
# worked on that worktree (git rev-parse --show-toplevel lied) and every registration failed ("every worktree is redirected").
set -euo pipefail
repo=${1:-$HOME/finsi-os}
rc=0; v=$(git -C "$repo" config --file "$repo/.git/config" --get core.worktree) || rc=$?
# git config exits 1 when the key is unset (a result); anything else means the tool failed and must not read as a clean config
case "$rc" in 0|1) ;; *) echo "git-config-guard: git config failed rc=$rc for $repo; check the path and rerun" >&2; exit 1;; esac
# hk (the hook runner) sets core.worktree while a pre-push runs and clears it when it ends; a value with NO hk process running is a
# leftover from a crashed run and refuses every later registration (2026-12-21: 65sc left it, qa4e was refused)
if [ -n "$v" ] && pgrep -f "${GUARD_HK_PATTERN:-hk run pre-push}" >/dev/null; then v=""; fi
if [ -n "$v" ] && [ "${GUARD_FIX:-0}" = 1 ]; then
  # no hk is running (checked above), so the value is the leftover of a finished or killed pre-push: clear it and say so
  git -C "$repo" config --file "$repo/.git/config" --unset core.worktree
  echo "git-config-guard: cleared leftover core.worktree=$v (no hk pre-push was running); registrations no longer refuse on it"
  exit 0
fi
[ -z "$v" ] || echo "SHARED GIT CONFIG core.worktree IS SET to $v: every worktree of $repo is redirected and registrations fail; unset it with: git -C $repo config --file $repo/.git/config --unset core.worktree (then find the seat that set it)"
exit 0
