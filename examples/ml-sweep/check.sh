#!/bin/bash
# check.sh [output-file] - validate an ml-sweep run (default: newest ml-sweep-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t ml-sweep-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no RESULT line"; exit 1; }
done_=$(echo "$res" | sed 's/.*settings=\([0-9]*\)\/\([0-9]*\).*/\1 \2/')
read -r got want <<< "$done_"
[ "$got" -eq "$want" ] || { echo "FAIL: only $got of $want settings evaluated"; exit 1; }
test=$(echo "$res" | sed 's/.*test=\([0-9.]*\).*/\1/')
awk -v t="$test" 'BEGIN { exit !(t > 0.95) }' || { echo "FAIL: test accuracy $test <= 0.95"; exit 1; }
echo "PASS: ml-sweep: $got settings, held-out accuracy $test"
