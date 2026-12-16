# heat2d: heat flow, halo exchange, and checkpoint/restart

**Domain:** CFD / partial differential equations · **Pattern:** hybrid MPI + OpenMP, 2-D domain decomposition, MPI-IO checkpoints, automatic **requeue** · **Size:** 2 nodes × 2 ranks × 2 threads · **Runtime:** about 1–3 minutes (estimate for a Pi 3B+)

## Background

A square metal plate has its top edge held at temperature 1 and the other three edges at 0.
What is the temperature inside once things settle? The steady state satisfies Laplace's
equation ∇²T = 0. On a grid this becomes: *every point equals the average of its four
neighbours*. We sweep that rule over the grid until nothing changes. We use red-black
successive over-relaxation (SOR), which converges much faster than plain Jacobi
iteration. By symmetry the exact answer at the centre of the plate is exactly 1/4, which
gives a built-in correctness check.

Big grids are split into tiles, one per MPI rank (a 2-D Cartesian communicator). Points
at a tile edge need their neighbours' values, so after every sweep each rank exchanges a
one-cell-wide **halo** with up to four neighbours. Inside each rank, OpenMP threads
share the loop. Weather, climate, CFD, and seismic codes all use this pattern.

## Checkpoint/restart and requeue

Real jobs run for longer than the queue's time limit, or get killed by node failures. So
they **checkpoint**: they save their state and later restart from it. This job:

* writes a checkpoint every 500 iterations to `$SCRATCH/heat2d-ckpt/` with collective
  MPI-IO (`MPI_File_write_all`). It writes to a temporary file and then renames it, so a
  crash never corrupts the previous checkpoint. The file layout does not depend on the
  decomposition, so a restart may use a different number of ranks.
* asks Slurm for a warning: `--signal=B:USR1@60` sends SIGUSR1 to the batch script 60 s
  before the time limit. The script passes the signal on to the solver. The solver
  writes a checkpoint and exits with status 3, and the script runs `scontrol requeue`.
  The requeued job (same job ID, `SLURM_RESTART_COUNT` + 1) resumes from the checkpoint.
  `--open-mode=append` keeps all attempts in one output file.

## Run it

```bash
cp -r /global/common/software/examples/heat2d $SCRATCH/ && cd $SCRATCH/heat2d
module load openmpi && make
sbatch heat2d.sbatch
./check.sh
```

**See the requeue happen:** give the job too little time for a larger plate. The minimum
is 2 minutes because the warning arrives 60 s before the limit:
`N=2047 sbatch -t 00:02:00 heat2d.sbatch`. Watch `squeue --me` and
`sacct -j <id> --duplicates`. Then read the output: you will see `CHECKPOINT written`, then
`RESTART from checkpoint`. Or test it by hand with `EXTRA_ARGS="-s 20"`, which makes the
solver stop by itself after 20 s, as if the time limit had arrived.

## Expected output

```
heat2d: N=1023 ranks=4 (grid 2x2) threads/rank=2 tol=1e-07
iter      500  max change 1.193e-02
...
RESULT N=1023 ranks=4 threads=2 iters=2352 time=... Mupdates/s=... centre=0.249996 status=converged
image written to heat2d.pgm
```
`heat2d.pgm` is a greyscale picture of the plate. Open it with any image viewer, or
convert it to PNG with `python3 -c "from PIL import Image; Image.open('heat2d.pgm').save('heat2d.png')"`.

## Things to try

1. Compare 4 ranks × 2 threads, 8 ranks × 1 thread, and 2 ranks × 4 threads. Change
   `--ntasks-per-node` and `--cpus-per-task` together so that ranks × threads = 4 per node.
2. Change ω (omega) in the code to 1.0 (Gauss-Seidel). How many more iterations does it take?
3. Restart a checkpoint with a *different* number of ranks. It works. Why? (Look at `make_types`.)
4. Why does the job write checkpoints to `$SCRATCH` and not `$HOME`? (Size, speed, and backups: see
   the storage table in `../README.md`.)

## Scaling knobs

`N` (odd). The work grows roughly as N³, because there are N² points and the iteration count grows with N.
`-c` checkpoint interval, `-t` tolerance, `MAX_RESTARTS`.
