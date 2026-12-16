#!/bin/bash
# pio.sbatch - compare file-per-process, MPI-IO and parallel HDF5 on the shared filesystem.
#SBATCH -J pio
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=4
#SBATCH -t 00:10:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi
module load hdf5
[ -x ./pio ] || make

MB=${MB:-8}                    # MiB per rank (total per method = MB x ranks)
# Big, temporary job data belongs in $SCRATCH: never in $HOME (small quota, backed up).
OUTDIR=${SCRATCH:-$PWD}/pio-$SLURM_JOB_ID

srun ./pio "$OUTDIR" "$MB"
echo "--- what was written:"
ls -l "$OUTDIR" | head -5 || true; echo "... $(ls "$OUTDIR" | wc -l) files"
command -v h5ls >/dev/null && h5ls -v "$OUTDIR/shared.h5" | grep -E 'values|Attribute|nranks' || true
rm -rf "$OUTDIR"               # clean up after yourself
