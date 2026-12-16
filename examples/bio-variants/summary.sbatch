#!/bin/bash
# summary.sbatch - pipeline step 3: compare every sample's calls with the truth.
#SBATCH -J bio-summary
#SBATCH -q shared
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --mem=100M
#SBATCH -t 00:05:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load python
DATA=${DATA:-${SCRATCH:-$PWD}/bio-variants}
python3 compare.py "$DATA"
