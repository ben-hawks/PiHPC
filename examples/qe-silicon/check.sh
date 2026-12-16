#!/bin/bash
# check.sh [output-file] - validate a qe-silicon run (default: newest qe-si-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t qe-si-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT a0=' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no EOS fit result"; exit 1; }
a0=$(echo "$res" | sed 's/RESULT a0=\([0-9.]*\).*/\1/')
B=$(echo "$res" | sed 's/.*B=\([0-9.]*\).*/\1/')
# LDA silicon: a0 ~ 10.1-10.25 bohr, B ~ 90-100 GPa. Allow for a coarse cutoff/k-grid.
awk -v a="$a0" -v b="$B" 'BEGIN { exit !(a > 9.9 && a < 10.5 && b > 60 && b < 130) }' ||
    { echo "FAIL: a0=$a0 bohr B=$B GPa outside the plausible range for Si"; exit 1; }
echo "PASS: qe-silicon: a0=$a0 bohr, B=$B GPa"
