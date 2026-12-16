#!/bin/bash
# check.sh [output-file] - validate a LAMMPS melt run (default: newest lammps-lj-*.out)
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-$(ls -t lammps-lj-*.out 2>/dev/null | head -1 || true)}
[ -n "$out" ] && [ -f "$out" ] || { echo "FAIL: no output file"; exit 1; }
grep -q '^Total wall time' "$out" || { echo "FAIL: LAMMPS did not finish"; exit 1; }
# thermo table: Step Temp E_pair TotEng Press v_msd
awk '
  /^ *Step +Temp/ { on = 1; next }
  /^Loop time/    { on = 0 }
  on && $1 ~ /^[0-9]+$/ { n++; if (n == 1) e0 = $4; e1 = $4; t1 = $2; msd = $6 }
  END {
    if (n < 2) { print "FAIL: no thermo output"; exit 1 }
    drift = (e1 - e0) / (e0 < 0 ? -e0 : e0); if (drift < 0) drift = -drift
    if (drift > 0.01) { printf "FAIL: total energy drift %.2e\n", drift; exit 1 }
    if (msd < 0.5)    { printf "FAIL: MSD %.3f - looks solid, did it melt?\n", msd; exit 1 }
    printf "PASS: lammps-lj: T=%.3f, energy drift %.1e, MSD=%.2f sigma^2 (liquid)\n", t1, drift, msd
  }' "$out"
