#!/bin/bash
# check.sh [output-file] - validate a hello-mpi run (default: newest hello-mpi-*.out).
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t hello-mpi-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
nranks=$(sed -n 's/^Ranks: \([0-9]*\) on.*/\1/p' "$out")
nhello=$(grep -c '^Hello from rank' "$out" || true)
grep -q 'RING OK' "$out"      || { echo "FAIL: ring";      exit 1; }
grep -q 'ALLREDUCE OK' "$out" || { echo "FAIL: allreduce"; exit 1; }
[ -n "$nranks" ] && [ "$nhello" -eq "$nranks" ] || { echo "FAIL: $nhello hello lines for $nranks ranks"; exit 1; }
echo "PASS: hello-mpi ($nranks ranks, $(grep '^Ranks:' "$out" | sed 's/.* on //'))"
