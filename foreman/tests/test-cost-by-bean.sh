#!/bin/bash
# fixture: two beans' transcripts on the day, one turn on another day (must be ignored), foreman dir; sums must match exactly.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)/cost-by-bean.py"; T=$(mktemp -d); fail=0
mkdir -p $T/-x-app4-aaaa-coder-k $T/-x-app4-bbbb-spec-sonnet $T/-Users-x-finsi-os
row(){ printf '{"timestamp":"%s","message":{"model":"m1","usage":{"output_tokens":%s,"input_tokens":%s,"cache_creation_input_tokens":%s,"cache_read_input_tokens":%s}}}\n' "$1" "$2" "$3" "$4" "$5"; }
{ row 2026-12-20T01:00:00Z 1000 10 2000 500000; row 2026-12-20T02:00:00Z 3000 20 0 700000; row 2026-12-19T23:00:00Z 99999 99 99 99; } > $T/-x-app4-aaaa-coder-k/s.jsonl
row 2026-12-20T03:00:00Z 500 5 100 1000 > $T/-x-app4-bbbb-spec-sonnet/s.jsonl
row 2026-12-20T04:00:00Z 7000 70 0 9000000 > $T/-Users-x-finsi-os/s.jsonl
out=$(python3 "$S" 2026-12-20 --projects $T)
echo "$out" | grep -E '^aaaa +2 +4 ' && echo "ok aaaa: 2 turns, 4k out (the 12-19 turn is excluded)" || { echo "FAIL aaaa: $out"; fail=1; }
echo "$out" | grep -E '^bbbb ' | grep -q ' 1 ' && echo "ok bbbb counted" || { echo "FAIL bbbb"; fail=1; }
echo "$out" | grep -E '^foreman ' | grep -q ' 7 ' && echo "ok foreman group" || { echo "FAIL foreman"; fail=1; }
exit $fail
