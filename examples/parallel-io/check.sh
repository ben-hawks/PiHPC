#!/bin/bash
# check.sh [output-file] - validate a pio run (default: newest pio-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t pio-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
nread=$(grep -c '^RESULT .*op=read' "$out" || true)
nok=$(grep -c 'VERIFY OK' "$out" || true)
grep -q 'VERIFY FAILED' "$out" && { echo "FAIL: data verification failed"; exit 1; }
[ "$nread" -ge 2 ] && [ "$nok" -eq "$nread" ] || { echo "FAIL: $nok of $nread read-backs verified"; exit 1; }
echo "PASS: parallel-io: $nok methods verified; write MiB/s: $(awk '/^RESULT.*op=write/ {sub("method=","",$2); sub("MiBps=","",$7); printf "%s=%s ", $2, $7}' "$out")"
