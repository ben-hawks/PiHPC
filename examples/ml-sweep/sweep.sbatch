#!/bin/bash
# sweep.sbatch - hyper-parameter search, mpi4py + scikit-learn.
# 2 nodes x 2 ranks x 2 cores: Python + scikit-learn use ~150 MB per rank, so we run
# 2 ranks per 1 GB Pi rather than 4, and let each use 2 BLAS threads.
#SBATCH -J ml-sweep
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=2
#SBATCH -t 00:15:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
module load python

SCHEDULE=${SCHEDULE:-dynamic}   # dynamic | static
SIZE=${SIZE:-small}             # small (~20 settings) | medium (~40) | large (~80)
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK OPENBLAS_NUM_THREADS=$SLURM_CPUS_PER_TASK

srun python3 sweep.py --schedule "$SCHEDULE" --size "$SIZE" --out "sweep-$SLURM_JOB_ID.csv"
