#!/bin/bash
# hpcc.sbatch - HPC Challenge: HPL (the TOP500 benchmark) plus DGEMM, STREAM,
# PTRANS, RandomAccess, FFT and network latency/bandwidth, from the Debian 'hpcc' package.
#SBATCH -J hpcc
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=4
#SBATCH --cpus-per-task=1
#SBATCH -t 00:20:00
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -euo pipefail
module load openmpi

# Problem size. The matrix needs 8*N^2 bytes spread over all nodes; a Pi 3B+ has
# ~800 MB usable, so keep 8*N^2 below ~50% of (nodes x 800 MB) - e.g. N=10000 on
# 2 nodes uses 800 MB. Runtime grows as N^3: default N=4000 takes a few minutes.
N=${N:-4000}
NB=${NB:-128}
# one BLAS thread per MPI rank, or the 4 ranks on each Pi fight over 4 cores
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

# HPCC reads ./hpccinf.txt and writes ./hpccoutf.txt, so run in a per-job directory
run=run-$SLURM_JOB_ID
mkdir -p "$run" && cd "$run"
../make-hpccinf.sh "$N" "$NB" "$SLURM_NTASKS"
srun --cpu-bind=cores hpcc
echo "---- summary (from $run/hpccoutf.txt) ----"
grep -E '^(HPL_Tflops|HPL_N|HPL_NB|HPL_nprow|HPL_npcol|StarDGEMM_Gflops|StarSTREAM_Triad|MPIRandomAccess_GUPs|MPIFFT_Gflops|MaxPingPongLatency_usec|MinPingPongBandwidth_GBytes|Success)=' hpccoutf.txt
echo "---- HPL (T/V N NB P Q time Gflops) and its residual check:"
sed -n '/Begin of HPL section/,/End of HPL section/p' hpccoutf.txt | grep -E '^WR|Ax-b.*(PASSED|FAILED)'
echo "checks: $(grep -c PASSED hpccoutf.txt) PASSED, $(grep -c FAILED hpccoutf.txt || true) FAILED"
