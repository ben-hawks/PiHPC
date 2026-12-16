#!/bin/bash
# filter.sbatch - batch version of the interactive image-filter session (see README.md):
# normally you would explore this with salloc, this script is for smoke tests.
#SBATCH -J image-filter
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=4
#SBATCH -t 00:05:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
module load python
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

srun python3 filter.py --size "${SIZE:-1024}" --out "img-$SLURM_JOB_ID"
