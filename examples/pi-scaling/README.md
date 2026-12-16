# pi-scaling: strong and weak scaling with Monte Carlo π

**Domain:** numerical methods / performance · **Pattern:** a scaling study submitted by a script, with a summary job (`--dependency=afterany`) · **Size:** 1 to 8 ranks (up to 32 in `regular`) · **Runtime:** each run is under 1 minute; about 3 minutes with queueing

## Background

Throw darts at random into a unit square. The fraction that lands inside the quarter
circle of radius 1 is π/4. More darts give a better estimate: the error shrinks like
1/√N. Each dart is independent, so the work splits perfectly between ranks. That makes
this a clean way to learn the two kinds of scaling every HPC user must know:

* **Strong scaling**: the problem size is fixed and you add ranks. Ideally the time falls
  as 1/P, so the speedup is P. Amdahl's law: serial parts and communication eventually win.
* **Weak scaling**: the work *per rank* is fixed and you add ranks. Ideally the time stays
  flat (efficiency 100%). This is how most big science runs grow (Gustafson's law).

## What the job does

`pi.c` runs either `strong <total samples>` or `weak <samples per rank>`, times itself with
`MPI_Wtime`, and prints a `RESULT` line. `scale.sh` submits `pi.sbatch` once for each rank
count, then submits a small summary job with `--dependency=afterany:<all those jobs>`.
That job runs `summary.sh`, which prints speedup and efficiency tables.

## Run it

```bash
cp -r /global/common/software/examples/pi-scaling $SCRATCH/ && cd $SCRATCH/pi-scaling
module load openmpi && make
./scale.sh strong            # 1, 2, 4, 8 ranks in the debug QOS
./scale.sh weak
squeue --me                  # the summary job waits with reason "Dependency"
cat results-strong/summary.txt
./check.sh
```

Whole-cluster study (8 nodes, `regular` QOS, which uses whole nodes):
`RANKS="1 2 4 8 16 32" QOS=regular ./scale.sh strong`

## Expected output (summary.txt)

```
strong scaling (baseline: 1 rank(s), 40.1 s)
 ranks    time[s]   speedup  efficiency  efficiency bar
     1     40.100      1.00      100.0%  ########################################
     2     20.100      1.99       99.8%  ########################################
     4     10.200      3.93       98.3%  #######################################
     8      5.150      7.79       97.3%  #######################################
```
(These are illustrative Pi 3B+ figures. Your numbers will vary.)

## Things to try

1. Make the strong-scaling problem 10× smaller (`SAMPLES=100000000`). Efficiency drops.
   Why? Startup time and the reduction no longer hide behind computation.
2. Compare 4 ranks on 1 node (`-N 1 -n 4`) with 4 ranks on 4 nodes (`-N 4 -n 4`, in `regular`).
3. A Pi that gets too hot slows its clock. Check the efficiency bars for runs that were
   slower than they should be, then ask an admin to look at `vcgencmd get_throttled`.
4. Plot time against ranks on log-log axes. What slope does perfect strong scaling give?

## Scaling knobs

`SAMPLES` (environment variable, read by `pi.sbatch`), `RANKS`, `QOS`.
