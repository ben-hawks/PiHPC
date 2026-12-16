#!/bin/bash
# nbody.sbatch - star cluster simulation, hybrid MPI + OpenMP:
# 2 nodes x 1 MPI rank per node x 4 OpenMP threads per rank.
#SBATCH -J nbody
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=4
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
[ -x ./nbody ] || make

NSTARS=${NSTARS:-8192}     # work per step ~ NSTARS^2
STEPS=${STEPS:-100}
DT=${DT:-0.01}
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK OMP_PROC_BIND=close OMP_PLACES=cores

srun --cpu-bind=cores ./nbody "$NSTARS" "$STEPS" "$DT" "snapshot-$SLURM_JOB_ID.csv"
echo "Make a picture on the login node:  module load python; python3 plot.py snapshot-$SLURM_JOB_ID.csv"
