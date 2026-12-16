#!/bin/bash
# check.sh [output-file] - validate a shallow-water run (default: newest swe-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t swe-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
res=$(grep '^RESULT' "$out" || true)
[ -n "$res" ] || { echo "FAIL: no RESULT line"; exit 1; }
# fields are "key= value" because Fortran pads numbers; squeeze the blanks out first
field() { echo "$res" | sed 's/= */=/g' | tr ' ' '\n' | sed -n "s/^$1=//p"; }
r_mass_drift=$(field mass_drift); r_energy_drift=$(field energy_drift); r_max_h=$(field max_h)
awk -v m="$r_mass_drift" -v e="$r_energy_drift" -v h="$r_max_h" 'BEGIN {
  if (!(m < 1e-10)) { print "FAIL: mass not conserved, drift " m; exit 1 }
  if (!(e < 0.02))  { print "FAIL: energy drift " e " > 2%"; exit 1 }
  if (!(h > 0.01 && h < 1.0)) { print "FAIL: max height " h " out of range"; exit 1 }
}'
echo "PASS: shallow-water: mass drift $r_mass_drift, energy drift $r_energy_drift, max h $r_max_h m"
