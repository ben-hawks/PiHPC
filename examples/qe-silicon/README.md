# qe-silicon: the lattice constant of silicon from quantum mechanics

**Domain:** quantum chemistry / materials science (density functional theory) · **Pattern:** packaged code (Debian `quantum-espresso`), parameter sweep in one job, k-point pools, temporary files in `$SCRATCH`, `shared` QOS · **Size:** 1 node × 4 ranks · **Runtime:** about 2–6 minutes (estimate for a Pi 3B+)

## Background

**Density functional theory** (DFT) predicts the properties of a material from
quantum mechanics alone, with no fitted parameters. DFT codes such as **Quantum
ESPRESSO** (GPL-2.0), VASP, and NWChem use a large share of the cycles at big HPC centres.

We ask a textbook question: *how far apart are the atoms in a silicon crystal?* The
energy of the crystal is computed at several lattice constants `a`. The minimum of E(V)
gives the equilibrium lattice constant a₀. The curvature at the minimum gives the
**bulk modulus** B, which measures how hard the material is to compress. With the LDA
functional, the expected results are a₀ ≈ 10.2 bohr (5.39 Å; the measured value is 5.43 Å, and LDA is famous
for underestimating it by about 1%) and B ≈ 95 GPa (measured: 98 GPa).

**Fully offline:** a DFT calculation needs a *pseudopotential* for each element.
Normally you download one. Here, step 1 *generates* a norm-conserving
Troullier–Martins pseudopotential for Si with `ld1.x`, the atomic code shipped with
Quantum ESPRESSO, from the input `Si.ld1.in`. The job then checks that the
pseudo-atom's eigenvalues match the all-electron ones.

## What the job does

1. `ld1.x`: generates `Si.pz-tm.UPF` in `$SCRATCH/qe-si-<jobid>/`.
2. `pw.x`: runs an SCF calculation for each lattice constant in `ALATS`. `-nk` splits the
   k-points into "pools", the cheapest kind of parallelism in plane-wave DFT, because the
   pools hardly communicate.
3. `eos-fit.sh`: fits a parabola to E(V) and prints a₀ and B.

`make-pw-input.sh` writes the pw.x input. Read it: every line has a comment.

## Run it

```bash
cp -r /global/common/software/examples/qe-silicon $SCRATCH/ && cd $SCRATCH/qe-silicon
sbatch qe.sbatch
./check.sh
```

## Expected output

```
== step 2: SCF at 9.9, 10.0, ... bohr (ecutwfc=20 Ry, 4^3 k-points, 4 pools)
9.9 -15.85513054
...
10.5 -15.85398188
== step 3: equation-of-state fit
RESULT a0=10.1906 bohr (5.3926 Angstrom) B=93.4 GPa
```
(These values were measured on the test system with 2 pools. Results do not depend on the number of ranks.)

## Things to try (convergence testing is the daily bread of DFT users)

1. `ECUT=30 sbatch qe.sbatch`: is a₀ converged with respect to the plane-wave cutoff?
2. `KGRID=2` and `KGRID=6`: how sensitive is the result to k-point sampling?
3. `NPOOL=1` against `NPOOL=4` on 4 ranks: compare `PWSCF ... WALL` in the outputs.
4. Change `dft='PZ'` (LDA) to `dft='PBE'` in `Si.ld1.in`. PBE usually *over*estimates a₀.

## Scaling knobs

`ECUT`, `KGRID`, `ALATS` (more points give a better fit), and `-n`/`NPOOL`.
