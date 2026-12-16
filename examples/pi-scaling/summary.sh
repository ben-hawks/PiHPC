#!/bin/bash
# summary.sh <results-dir> - tabulate speedup and parallel efficiency from pi-*.out
set -euo pipefail
dir=${1:-results-strong}
grep -h '^RESULT mode=' "$dir"/pi-*.out | sed 's/[a-z]*=//g' | sort -k3,3n -k1,1 |
awk '
{ mode=$2; r=$3; t=$5; rate=$6; n[NR]=r; tt[NR]=t; rr[NR]=rate }
END {
  if (NR == 0) { print "no results"; exit 1 }
  printf "%s scaling (baseline: %d rank(s), %.3f s)\n", mode, n[1], tt[1]
  printf "%6s %10s %9s %11s  %s\n", "ranks", "time[s]", "speedup", "efficiency", "efficiency bar"
  for (i = 1; i <= NR; i++) {
    if (mode == "strong") { s = tt[1] / tt[i]; e = s / (n[i] / n[1]) }
    else                  { s = (tt[1] / tt[i]) * (n[i] / n[1]); e = tt[1] / tt[i] }
    bar = ""; for (k = 0; k < int(e * 40 + 0.5) && k < 60; k++) bar = bar "#"
    printf "%6d %10.3f %9.2f %10.1f%%  %s\n", n[i], tt[i], s, 100 * e, bar
  }
  print "(strong: speedup = T1/Tn, ideal = n.  weak: efficiency = T1/Tn, ideal = 100%)"
}'
