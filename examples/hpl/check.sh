#!/bin/bash
# check.sh [output-file] - validate an hpcc run (default: newest hpcc-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t hpcc-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
grep -q '^HPL_Tflops=' "$out" || { echo "FAIL: no HPL result"; exit 1; }
grep -q '^Success=1' "$out" || { echo "FAIL: HPCC did not report Success=1"; exit 1; }
grep -q 'Ax-b.*PASSED' "$out" || { echo "FAIL: HPL residual check did not pass"; exit 1; }
grep -q 'checks: [0-9]* PASSED, 0 FAILED' "$out" || { echo "FAIL: some HPCC checks FAILED"; exit 1; }
gf=$(awk -F= '/^HPL_Tflops=/{printf "%.3f", $2*1000}' "$out")
echo "PASS: hpcc: HPL = $gf GFLOP/s"
