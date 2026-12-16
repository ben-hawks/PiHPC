#!/bin/bash
# check.sh [output-file] - validate a stream run (default: newest stream-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t stream-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
nres=$(grep -c '^RESULT threads' "$out" || true)
nok=$(grep -c '^VALIDATION OK' "$out" || true)
[ "$nres" -ge 1 ] && [ "$nok" -eq "$nres" ] || { echo "FAIL: $nok/$nres runs validated"; exit 1; }
echo "PASS: stream: $(grep '^RESULT' "$out" | sed 's/RESULT //' | tr '\n' ' ')"
