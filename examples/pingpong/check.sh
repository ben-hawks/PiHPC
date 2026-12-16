#!/bin/bash
# check.sh [output-file] - validate a pingpong run (default: newest pingpong-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t pingpong-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
n=$(grep -c '^PINGPONG OK' "$out" || true)
[ "$n" -eq 2 ] || { echo "FAIL: expected 2 successful steps, got $n"; exit 1; }
grep -q 'INTER-node' "$out" || echo "WARNING: no inter-node step (single-node test environment?)"
echo "PASS: pingpong: small-message latency (us): $(awk '$1=="1"{printf "%s ", $2}' "$out")"
