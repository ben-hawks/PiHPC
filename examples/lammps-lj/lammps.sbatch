#!/bin/bash
# lammps.sbatch - Lennard-Jones melt with the Debian LAMMPS package.
# Hybrid: 2 nodes x 2 MPI ranks x 2 OpenMP threads (LAMMPS OPENMP package, "-sf omp").
#SBATCH -J lammps-lj
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=2
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
module load lammps

CELLS=${CELLS:-20}       # 4*CELLS^3 atoms; work ~ CELLS^3
STEPS=${STEPS:-1000}     # multiple of 100
NREP=$(( STEPS / 200 > 0 ? STEPS / 200 : 1 ))   # g(r) samples: average over the last half
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK OMP_PROC_BIND=close OMP_PLACES=cores

srun --cpu-bind=cores lmp -sf omp -pk omp "$OMP_NUM_THREADS" \
     -var cells "$CELLS" -var steps "$STEPS" -var nrep "$NREP" -in in.melt -log "log-$SLURM_JOB_ID.lammps"
