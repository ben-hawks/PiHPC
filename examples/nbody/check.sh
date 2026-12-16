#!/bin/bash
# check.sh [output-file] - validate an nbody run (default: newest nbody-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t nbody-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no RESULT line"; exit 1; }
err=$(echo "$res" | sed 's/.*energy_error=\([^ ]*\).*/\1/')
awk -v e="$err" 'BEGIN { exit !(e < 1e-3) }' || { echo "FAIL: energy error $err >= 1e-3"; exit 1; }
echo "PASS: nbody: relative energy error $err ($(echo "$res" | grep -o 'interactions/s=[^ ]*'))"
