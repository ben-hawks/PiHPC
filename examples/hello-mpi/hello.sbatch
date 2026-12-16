#!/bin/bash
# hello.sbatch - your first Tiny Titan batch job.
#   make            # build on the login node
#   sbatch hello.sbatch
#SBATCH -J hello-mpi
#SBATCH -q debug                 # debug QOS: <=30 min, <=2 nodes, high priority
#SBATCH -C cpu                   # run on the CPU (compute) nodes
#SBATCH -N 2                     # two nodes ...
#SBATCH --ntasks-per-node=4      # ... with 4 MPI ranks each (one per Pi core)
#SBATCH --cpus-per-task=1
#SBATCH -t 00:02:00              # wall-clock limit (HH:MM:SS)
#SBATCH -o %x-%j.out             # %x = job name, %j = job id
##SBATCH -A m0001                # optional: charge a specific project instead of your default

set -euo pipefail
module load openmpi

[ -x ./hello ] || make

echo "Job $SLURM_JOB_ID on nodes: $SLURM_JOB_NODELIST"
# srun is the MPI launcher on Tiny Titan (as on Perlmutter) - never mpirun.
srun --cpu-bind=cores ./hello
