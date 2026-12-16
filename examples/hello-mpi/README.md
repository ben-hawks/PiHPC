# hello-mpi: your first Tiny Titan job

**Domain:** MPI fundamentals · **Pattern:** multi-node MPI, `debug` QOS · **Size:** 2 nodes × 4 ranks · **Runtime:** < 1 minute

## Background

A supercomputer is many ordinary computers ("nodes") connected by a network. A parallel
program runs as many copies of itself, called *ranks*, and the copies cooperate by sending
messages through MPI (the Message Passing Interface). On Tiny Titan, as on Perlmutter,
Slurm gives you the nodes and `srun` starts the ranks on them.

## What the job does

`hello.c` starts one rank per Pi core. Each rank reports its node and CPU core. Then the
ranks do two classic communication patterns and check the results:

* **ring**: a token goes from rank 0 to 1, 2, and so on, and back to 0. Each rank adds 1.
* **Allreduce**: every rank contributes its rank number, and every rank gets the sum.

## Run it

```bash
cp -r /global/common/software/examples/hello-mpi $SCRATCH/
cd $SCRATCH/hello-mpi
module load openmpi
make                      # compiles hello.c with mpicc
sbatch hello.sbatch       # prints: Submitted batch job 1234
sqs                       # or: squeue --me
cat hello-mpi-1234.out    # when the job has finished
./check.sh                # checks the newest output
```

## Expected output

```
Hello from rank   0 of   8 on nid0001      (core 0)
...
Hello from rank   7 of   8 on nid0002      (core 3)
Ranks: 8 on 2 node(s)
Ring: token=8 expected=8 time=950.0 us -> RING OK
Allreduce: sum=28 expected=28 -> ALLREDUCE OK
```

## Things to try

1. Change `-N` and `--ntasks-per-node`. What happens with `--ntasks-per-node=8` on a 4-core Pi?
   (Slurm refuses unless you oversubscribe. Why is that a good thing?)
2. Remove `--cpu-bind=cores` and run a few times. Do the core numbers move around?
3. Run `sacct -j <jobid> --format=JobID,JobName,NodeList,Elapsed,State`. A batch job has
   a `batch` step and one numbered step for each `srun`.
4. Ask for 3 nodes in the `debug` QOS. Read the error message. The debug QOS allows at most
   2 nodes per job (see `sacctmgr show qos debug`).
5. Interactive version: `salloc -q interactive -C cpu -N 2 -t 10`, then `srun -n 8 ./hello`.

## Scaling

The ring time grows with the number of ranks, and grows faster once the ring crosses the
network between nodes. Try 2, 4, 8, and (in the `regular` QOS) 32 ranks.
