#!/bin/bash
# pingpong.sbatch - compare shared-memory and network message passing.
# One allocation of 2 nodes; two job *steps* use different rank placements.
#SBATCH -J pingpong
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=2
#SBATCH -t 00:05:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
[ -x ./pingpong ] || make
MAXBYTES=${MAXBYTES:-4194304}

echo "### step 1: both ranks on ONE node"
srun -N 1 -n 2 ./pingpong "$MAXBYTES"
echo "### step 2: one rank on EACH of two nodes"
srun -N 2 -n 2 --ntasks-per-node=1 ./pingpong "$MAXBYTES"
echo "Compare the two tables. Then look at the steps with: sacct -j $SLURM_JOB_ID"
