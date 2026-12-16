#!/bin/bash
# prep.sbatch - pipeline step 1: simulate data and index the reference genome.
#SBATCH -J bio-prep
#SBATCH -q shared
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=1
#SBATCH --mem=200M
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load python
module load bio
DATA=${DATA:-${SCRATCH:-$PWD}/bio-variants}
NSAMPLES=${NSAMPLES:-8}

python3 simulate.py "$DATA" --samples "$NSAMPLES"
bwa index "$DATA/ref.fa" 2> "$DATA/bwa-index.log"
samtools faidx "$DATA/ref.fa"
echo "prepared $NSAMPLES samples in $DATA"
