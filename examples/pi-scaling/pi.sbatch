#!/bin/bash
# pi.sbatch - one Monte Carlo pi run. Submitted many times by scale.sh with
# different -N/-n; you can also submit it on its own:
#   sbatch pi.sbatch                         # 8 ranks, strong scaling problem
#   sbatch -N 1 -n 2 --export=ALL,MODE=weak pi.sbatch
#SBATCH -J pi
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH -n 8                     # total MPI ranks (Slurm spreads them over the nodes)
#SBATCH --cpus-per-task=1
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
[ -x ./pi ] || make

MODE=${MODE:-strong}             # strong | weak
# strong: total samples (fixed); weak: samples per rank (fixed)
if [ "$MODE" = strong ]; then SAMPLES=${SAMPLES:-1000000000}; else SAMPLES=${SAMPLES:-125000000}; fi

echo "mode=$MODE samples=$SAMPLES nodes=$SLURM_JOB_NUM_NODES ntasks=$SLURM_NTASKS"
srun --cpu-bind=cores ./pi "$MODE" "$SAMPLES"
