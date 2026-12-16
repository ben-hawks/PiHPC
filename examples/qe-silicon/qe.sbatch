#!/bin/bash
# qe.sbatch - Quantum ESPRESSO: lattice constant and bulk modulus of silicon from DFT.
# Step 1: generate a pseudopotential with ld1.x (so nothing has to be downloaded).
# Step 2: a pw.x SCF calculation at several lattice constants (k-point parallel "pools").
# Step 3: fit E(V) to find the equilibrium lattice constant and bulk modulus.
#SBATCH -J qe-si
#SBATCH -q shared                # one node is plenty: shared QOS, 4 cores
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -n 4
#SBATCH --cpus-per-task=1
#SBATCH --mem=600M
#SBATCH -t 00:15:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
module load espresso

ECUT=${ECUT:-20}                       # plane-wave cutoff (Ry). Try 16..32: is a0 converged?
KGRID=${KGRID:-4}                      # k-point grid KGRID^3. Try 2, 4, 6
ALATS=${ALATS:-"9.9 10.0 10.1 10.2 10.3 10.4 10.5"}   # lattice constants (bohr)
NPOOL=${NPOOL:-$SLURM_NTASKS}          # k-point pools: split k-points over ranks
export OMP_NUM_THREADS=1

# QE writes large temporary files (wavefunctions): keep them in $SCRATCH, not $HOME
WORK=${SCRATCH:-$PWD}/qe-si-$SLURM_JOB_ID
mkdir -p "$WORK"
here=$PWD

echo "== step 1: pseudopotential (ld1.x, serial)"
(cd "$WORK" && ld1.x < "$here/Si.ld1.in" > ld1.out)    # writes $WORK/Si.pz-tm.UPF
echo "all-electron vs pseudo eigenvalues (they should agree):"
grep -A3 'n l     nl             e AE' "$WORK/ld1.out" | head -4

echo "== step 2: SCF at ${ALATS// /, } bohr (ecutwfc=$ECUT Ry, ${KGRID}^3 k-points, $NPOOL pools)"
: > "energies-$SLURM_JOB_ID.dat"
cd "$WORK"
for a in $ALATS; do
    "$here/make-pw-input.sh" "$a" "$ECUT" "$KGRID" "$WORK/tmp" > "si-$a.in"
    srun pw.x -nk "$NPOOL" -in "si-$a.in" > "si-$a.out"
    e=$(awk '/^!/ {print $5}' "si-$a.out")
    printf '%s %s\n' "$a" "$e" | tee -a "$here/energies-$SLURM_JOB_ID.dat"
done
cd "$here"

echo "== step 3: equation-of-state fit"
./eos-fit.sh "energies-$SLURM_JOB_ID.dat"
rm -rf "$WORK/tmp"                     # big scratch files; inputs/outputs stay in $WORK
echo "full pw.x outputs: $WORK"
