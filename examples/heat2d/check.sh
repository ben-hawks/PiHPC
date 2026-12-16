#!/bin/bash
# check.sh [output-file] - validate a heat2d run (default: newest heat2d-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t heat2d-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT' "$out" | grep -v 'status=stopped' | tail -1 || true)
[ -n "$res" ] || { echo "FAIL: no final RESULT line (still running or requeued?)"; exit 1; }
echo "$res" | grep -q 'status=converged' || { echo "FAIL: did not converge: $res"; exit 1; }
centre=$(echo "$res" | sed 's/.*centre=\([0-9.]*\).*/\1/')
awk -v c="$centre" 'BEGIN { exit !(c > 0.2495 && c < 0.2505) }' ||
    { echo "FAIL: centre temperature $centre, expected 0.25"; exit 1; }
[ -s heat2d.pgm ] || { echo "FAIL: no image"; exit 1; }
restarts=$(grep -c '^RESTART' "$out" || true)
echo "PASS: heat2d: centre=$centre (exact 0.25), restarts in this output: $restarts"
