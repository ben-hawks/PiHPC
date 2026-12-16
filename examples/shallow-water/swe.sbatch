#!/bin/bash
# swe.sbatch - rotating shallow-water model, pure MPI (Fortran), 2 nodes x 4 ranks.
#SBATCH -J swe
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=4
#SBATCH --cpus-per-task=1
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
[ -x ./swe ] || make

NX=${NX:-512}        # grid points per side; work ~ NX^3 (finer grid -> smaller time step)
DAYS=${DAYS:-2}      # simulated days

srun --cpu-bind=cores ./swe "$NX" "$DAYS" "swe_h-$SLURM_JOB_ID.pgm"
