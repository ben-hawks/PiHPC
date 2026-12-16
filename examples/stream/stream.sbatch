#!/bin/bash
# stream.sbatch - memory bandwidth vs. number of OpenMP threads on ONE node.
# Uses the "shared" QOS: you get only the cores/memory you ask for, and other
# people's jobs may run on the same Pi at the same time.
#SBATCH -J stream
#SBATCH -q shared
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -n 1                     # one process ...
#SBATCH --cpus-per-task=4        # ... with 4 cores for its OpenMP threads
#SBATCH --mem=300M               # shared jobs should say how much memory they need
#SBATCH -t 00:05:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
[ -x ./stream ] || make

N=${N:-4000000}                  # elements per array; 3 arrays x 8 bytes x N
export OMP_PROC_BIND=close OMP_PLACES=cores
for t in 1 2 4; do
    [ "$t" -le "$SLURM_CPUS_PER_TASK" ] || continue
    echo "=== OMP_NUM_THREADS=$t ==="
    OMP_NUM_THREADS=$t srun -n 1 -c "$SLURM_CPUS_PER_TASK" ./stream "$N" 10
done
