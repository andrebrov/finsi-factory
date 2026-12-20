#!/usr/bin/env bash
# related-tests.sh <worktree> [<base-ref>]: list (and with RUN=1 run) every backend test that mentions a changed source file.
# Why: assemblers ran only the suites their diff touches; whole-tree censuses and indirect tests (an optimisation cycle that
# reaches a changed guard, a tools/list hash, an ownership census) failed at the lander gate on 5 of 6 beans on 2026-12-20.
# This lists those tests from the diff; with RUN=1 it runs each one under the pinned Bun, and re-runs every failure on a
# pristine worktree of <base-ref> so only NEW failures are reported.
set -euo pipefail
wt=${1:?usage: related-tests.sh <worktree> [base-ref]}
base=${2:-origin/main}
cd "$wt"
git rev-parse --verify "$base" >/dev/null 2>&1 || { echo "related-tests: base ref $base not found; run git fetch origin main" >&2; exit 2; }
mb=$(git merge-base "$base" HEAD)
changed=$(git diff --name-only "$mb"..HEAD -- 'backend/src/**/*.ts' | grep -v -E '(__tests__/|\.test\.ts$)' || true)
[ -n "$changed" ] || { echo "related-tests: no changed non-test backend source files"; exit 0; }
list=$(mktemp)
trap 'rm -f "$list"; return 0' EXIT
while IFS= read -r f; do
  b=$(basename "$f" .ts)
  rc=0
  # an import or a mock of that module path: from '.../name(.js)' | import('.../name(.js)') | mock.module('.../name(.js)')
  grep -rlE --include='*.test.ts' "(from|import\\(|mock\\(|module\\()[[:space:]]*['\"][^'\"]*/${b}(\\.js|\\.ts)?['\"]" backend/src backend/scripts scripts 2>/dev/null >> "$list" || rc=$?
  [ "$rc" -le 1 ] || { echo "related-tests: grep failed (rc=$rc) for $b" >&2; exit 2; }
done <<<"$changed"
# whole-tree census / guard files are always related
find backend/src backend/scripts scripts -name '*ensus*.test.*' 2>/dev/null >> "$list" || true
sort -u "$list" -o "$list"
echo "related-tests: $(wc -l < "$list" | tr -d ' ') test files for $(printf '%s\n' "$changed" | wc -l | tr -d ' ') changed source files"
if [ "${RUN:-0}" != 1 ]; then cat "$list"; exit 0; fi
BUN=${BUN:-$HOME/.local/share/bun-1.3.10/bun-darwin-aarch64/bun}
fails=$(mktemp)
while IFS= read -r t; do
  case "$t" in backend/*) ;; *) continue;; esac
  rc=0
  (cd backend && timeout 280 "$BUN" --no-env-file test --preload ./bun.prepush.mjs --max-concurrency=1 --timeout 120000 "${t#backend/}" >/dev/null 2>&1) || rc=$?
  [ "$rc" -eq 0 ] || echo "$t" >> "$fails"
done < "$list"
if [ ! -s "$fails" ]; then echo "related-tests: ALL PASS"; exit 0; fi
echo "related-tests: failing at the tip (checking against $base):"
pw=$(mktemp -d); git worktree add -q --detach "$pw" "$base"
ln -sfn "$wt/node_modules" "$pw/node_modules"; [ -d "$wt/backend/node_modules" ] && ln -sfn "$wt/backend/node_modules" "$pw/backend/node_modules"
new=0
while IFS= read -r t; do
  rc=0
  (cd "$pw/backend" && timeout 280 "$BUN" --no-env-file test --preload ./bun.prepush.mjs --max-concurrency=1 --timeout 120000 "${t#backend/}" >/dev/null 2>&1) || rc=$?
  if [ "$rc" -eq 0 ]; then echo "  NEW FAILURE (passes on $base): $t"; new=1; else echo "  also fails on $base: $t"; fi
done < "$fails"
git worktree remove --force "$pw"
exit "$new"
