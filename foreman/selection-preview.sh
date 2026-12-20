#!/bin/bash
# selection-preview.sh <worktree> [base=origin/main] [tip=HEAD]   -> the test files the lander's own selector will run for this change.
# Founder 2026-12-20 (item 3): "show candidates the lander's selection beforehand". It calls the repo's selector
# (scripts/git-hooks/prepush-jest-lanes.mjs `select`, the same code the lander's gate uses), prints the count and the list, and writes
# them to <out>/selection.txt. Running the list is the coder's job, one file at a time; before registering, run at least every suite
# in the families the change touches and every census/whole-tree suite in the list.
set -euo pipefail
w=$(cd "$1" && pwd); base=${2:-origin/main}; tip=${3:-HEAD}
out=$(mktemp -d "${TMPDIR:-/tmp}/selection-preview.XXXXXX"); cache=$out/cache; mkdir -p "$cache"
git -C "$w" diff --name-only --no-renames "$base" "$tip" > "$out/changed.txt"
[ -s "$out/changed.txt" ] || { echo "selection-preview: no changed files between $base and $tip" >&2; exit 2; }
PATH="$HOME/.nvm/versions/node/v22.23.4/bin:$PATH" node "$w/scripts/git-hooks/prepush-jest-lanes.mjs" select "$w" "$out/changed.txt" "$out" "$cache" "$(git -C "$w" rev-parse "$base")" "$(git -C "$w" rev-parse "$tip")" > "$out/select.log" 2>&1 || { echo "selection-preview: selector failed, see $out/select.log" >&2; tail -5 "$out/select.log" >&2; exit 3; }
[ -s "$out/selection.json" ] || { echo "selection-preview: no selection.json in $out" >&2; exit 3; }
python3 - "$out" "$w" <<'P'
import json,sys,os
out,w=sys.argv[1:3]
d=json.load(open(out+'/selection.json'))
rows=d.get('rows') or d.get('files') or d.get('suites') or []
names=[]
for r in rows:
    n=r if isinstance(r,str) else (r.get('file') or r.get('path') or r.get('suite') or '')
    names.append(os.path.relpath(n,w) if n.startswith('/') else n)
names=sorted(set(x for x in names if x))
open(out+'/selection.txt','w').write('\n'.join(names)+'\n')
print(f"selection-preview: {len(names)} test files selected (list: {out}/selection.txt)")
fam={}
for n in names:
    k='/'.join(n.split('/')[:4]); fam[k]=fam.get(k,0)+1
for k,v in sorted(fam.items(), key=lambda x:-x[1])[:8]: print(f"  {v:4d}  {k}")
P
