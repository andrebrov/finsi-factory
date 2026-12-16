#!/usr/bin/env bash
# publish.sh [path-to-finsi-os-checkout]: mirror the factory tooling from the company repo's factory branch into this repo.
# Run by the daily retro after it implements its improvements. A missing source file STOPS the script (no hidden failures);
# secrets and production data never live in these files (env.factory holds names and model pins only; checked below).
set -euo pipefail
src="${1:-$HOME/finsi-os}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -d "$src/tools/herdr-fleet" ] || { echo "publish: $src has no tools/herdr-fleet; pass the finsi-os checkout path" >&2; exit 2; }
copied=0
while IFS=$'\t' read -r dst rel; do
  [ -n "$dst" ] || continue
  [ -f "$src/$rel" ] || { echo "publish: missing source $rel" >&2; exit 3; }
  mkdir -p "$(dirname "$here/$dst")"
  cp -p "$src/$rel" "$here/$dst"
  copied=$((copied + 1))
done < "$here/scripts/mapping.tsv"
# refuse to publish anything shaped like a credential
if grep -rnIE '(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|xox[abp]-[A-Za-z0-9-]{10,}|TYPESAFE_API_KEY=[^[:space:]]+)' "$here/conductor" "$here/board" "$here/factory" >/dev/null; then
  echo "publish: a credential-shaped string is in the mirrored files; not publishing" >&2; exit 4
fi
echo "publish: mirrored $copied files from $src @ $(git -C "$src" rev-parse --short HEAD)"
git -C "$here" status --short | head -20
