#!/bin/bash
# eos-fit.sh <energies.dat> - least-squares parabola E(V) through (a, E) points; prints the
# equilibrium lattice constant a0 and the bulk modulus B = V d2E/dV2 at the minimum.
set -euo pipefail
awk '
  !/^#/ && NF >= 2 {
    a = $1; e = $2; v = a * a * a / 4          # fcc primitive cell volume (bohr^3)
    n++; x[n] = v; y[n] = e
  }
  END {
    if (n < 3) { print "need at least 3 points"; exit 1 }
    # normal equations for y = c0 + c1 x + c2 x^2 (x centred for numerical stability)
    for (i = 1; i <= n; i++) xm += x[i] / n
    for (i = 1; i <= n; i++) { t = x[i] - xm; s0++; s1 += t; s2 += t^2; s3 += t^3; s4 += t^4
                               r0 += y[i]; r1 += y[i] * t; r2 += y[i] * t^2 }
    # solve 3x3 by Cramer
    D  = s0*(s2*s4 - s3*s3) - s1*(s1*s4 - s3*s2) + s2*(s1*s3 - s2*s2)
    c1 = (s0*(r1*s4 - s3*r2) - r0*(s1*s4 - s3*s2) + s2*(s1*r2 - r1*s2)) / D
    c2 = (s0*(s2*r2 - r1*s3) - s1*(s1*r2 - r1*s2) + r0*(s1*s3 - s2*s2)) / D
    if (c2 <= 0) { print "RESULT fit failed: no minimum (curvature <= 0)"; exit 1 }
    v0 = xm - c1 / (2 * c2)
    a0 = (4 * v0) ^ (1 / 3)
    B  = v0 * 2 * c2 * 14710.507848      # Ry/bohr^3 -> GPa
    printf "RESULT a0=%.4f bohr (%.4f Angstrom) B=%.1f GPa\n", a0, a0 * 0.529177, B
    printf "(experiment: a0 = 10.26 bohr = 5.431 A, B = 98 GPa; LDA typically gives a0 ~1%% smaller)\n"
  }' "$1"
