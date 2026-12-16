#!/bin/bash
# check.sh [output-file] - validate an image-filter run (default: newest image-filter-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t image-filter-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no RESULT line"; exit 1; }
field() { echo "$res" | tr ' ' '\n' | sed -n "s/^$1=//p"; }
r_noise_in=$(field noise_in); r_noise_out=$(field noise_out); r_edge_fraction=$(field edge_fraction)
awk -v i="$r_noise_in" -v o="$r_noise_out" -v e="$r_edge_fraction" 'BEGIN {
  if (!(o < i / 3)) { print "FAIL: blur did not reduce noise (" i " -> " o ")"; exit 1 }
  if (!(e > 0.001 && e < 0.2)) { print "FAIL: edge fraction " e " implausible"; exit 1 }
}'
echo "PASS: image-filter: noise $r_noise_in -> $r_noise_out, edges $r_edge_fraction of pixels"
