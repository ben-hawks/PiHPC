#!/bin/bash
# check.sh [summary-output] - validate the pipeline (default: newest bio-summary-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t bio-summary-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no summary output"; exit 1; }
res=$(grep '^RESULT' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no RESULT line"; exit 1; }
p=$(echo "$res" | sed 's/.*precision=\([0-9.]*\).*/\1/'); r=$(echo "$res" | sed 's/.*recall=\([0-9.]*\).*/\1/')
grep -q MISSING "$out" && { echo "FAIL: some samples have no VCF"; exit 1; }
awk -v p="$p" -v r="$r" 'BEGIN { exit !(p >= 0.95 && r >= 0.90) }' ||
    { echo "FAIL: precision $p / recall $r below 0.95 / 0.90"; exit 1; }
echo "PASS: bio-variants: $res"
