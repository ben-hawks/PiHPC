#!/bin/bash
# heat2d.sbatch - hybrid MPI+OpenMP solver with checkpoint/restart and automatic requeue.
#
# 2 nodes x 2 MPI ranks x 2 OpenMP threads = all 8 cores.
# If the job is about to hit its time limit, Slurm sends SIGUSR1 (see --signal);
# the solver writes a checkpoint and exits with status 3, and this script
# requeues the job. The requeued job finds the checkpoint and carries on.
#SBATCH -J heat2d
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=2
#SBATCH -t 00:10:00
#SBATCH --requeue                # this job may be put back in the queue
#SBATCH --signal=B:USR1@60       # send SIGUSR1 to this script 60 s before the time limit
#SBATCH --open-mode=append       # requeued runs append to the same output file
#SBATCH -o %x-%j.out
##SBATCH -A m0001

set -uo pipefail                 # no -e: we handle the solver's exit status ourselves
module load openmpi
[ -x ./heat2d ] || make

N=${N:-1023}                     # plate size (odd). Work grows ~ N^3: 2047 takes ~8x longer
MAX_RESTARTS=${MAX_RESTARTS:-3}
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK OMP_PROC_BIND=close OMP_PLACES=cores

# Checkpoints go to $SCRATCH (fast, large, purged) - not $HOME (small, backed up).
CKPT_DIR=${SCRATCH:-$PWD}/heat2d-ckpt
mkdir -p "$CKPT_DIR"
CKPT=$CKPT_DIR/heat2d-N$N.ckpt

echo "=== $(date) job $SLURM_JOB_ID restart #${SLURM_RESTART_COUNT:-0} on $SLURM_JOB_NODELIST"
# Run srun in the background so this shell can receive SIGUSR1 and pass it on.
read -ra extra <<< "${EXTRA_ARGS:-}"   # optional extra solver flags, e.g. EXTRA_ARGS="-s 20"
srun --cpu-bind=cores ./heat2d -n "$N" -f "$CKPT" -c 500 "${extra[@]}" &
pid=$!
trap 'echo "$(date): time limit near - asking the solver to checkpoint"; kill -USR1 $pid' USR1
wait $pid; rc=$?
while kill -0 $pid 2>/dev/null; do wait $pid; rc=$?; done   # 'wait' returns early when a trap fires

if [ $rc -eq 3 ]; then
    if [ "${SLURM_RESTART_COUNT:-0}" -lt "$MAX_RESTARTS" ]; then
        echo "solver stopped early; requeueing job $SLURM_JOB_ID"
        scontrol requeue "$SLURM_JOB_ID"
    else
        echo "giving up after $MAX_RESTARTS restarts; resubmit to continue from $CKPT"
    fi
    exit 0
fi
[ $rc -eq 0 ] && rm -f "$CKPT"   # finished: the checkpoint is no longer needed
exit $rc
