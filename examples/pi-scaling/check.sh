#!/bin/bash
# check.sh [output-file] - validate one pi run (default: newest pi-*.out here or in results-*/)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t pi-*.out results-*/pi-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
grep -q '^PI OK' "$out" || { echo "FAIL: pi estimate outside 6 sigma ($out)"; exit 1; }
echo "PASS: pi-scaling: $(grep '^RESULT mode' "$out")"
