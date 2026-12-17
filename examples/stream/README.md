# stream: how fast is memory?

**Domain:** performance measurement · **Pattern:** single-node OpenMP job in the `shared` QOS · **Size:** 1 node, 1 task × 4 threads · **Runtime:** under 1 minute

## Background

Most scientific codes spend their time waiting for data from memory, not doing
arithmetic. The STREAM benchmark (John McCalpin) measures *sustainable memory bandwidth*
with four simple loops over arrays much larger than the CPU caches:

| kernel | operation      | bytes moved per element |
|--------|----------------|------------------------|
| Copy   | `c = a`        | 16 |
| Scale  | `b = s*c`      | 16 |
| Add    | `c = a + b`    | 24 |
| Triad  | `a = b + s*c`  | 24 |

A Pi 3B+ moves a few GB/s, while a modern supercomputer's CPU node moves around 400 GB/s. That
ratio, more than clock speed, explains why many codes are about 100× slower on a Pi.

`stream.c` is a fresh, small implementation in the spirit of STREAM. It is not the
official benchmark, so do not report its numbers as "STREAM results".

## What the job does

It runs the benchmark with 1, 2, and 4 OpenMP threads on one node. Each run checks its
results and reports the best bandwidth for each kernel.

The `shared` QOS gives you only the cores (`--cpus-per-task`) and memory (`--mem`) you ask for, and other
jobs may share the node. Use it for small jobs so you don't hold a whole node.

## Run it

```bash
cp -r /global/common/software/examples/stream $SCRATCH/ && cd $SCRATCH/stream
make                       # plain gcc -fopenmp, no MPI needed
sbatch stream.sbatch
./check.sh
```

## Expected output (per thread count)

```
threads=4 elements=4000000 (96.0 MB total) reps=10
Kernel    Best MB/s     Avg time     Min time
Copy         2100.0     ...
Triad        1900.0     ...
RESULT threads=4 triad_MBps=1900.0
VALIDATION OK (relative error 0.0e+00)
```
(These figures are illustrative. A Pi 3B+ usually gives 1–2.5 GB/s.)

## Things to try

1. Does bandwidth double from 1 to 2 threads? From 2 to 4? The memory bus *saturates*:
   adding cores stops helping. That is why 4 ranks on one Pi can be slower than 2 ranks
   on each of two Pis.
2. Make the arrays small enough to fit in the 512 KB L2 cache (`N=10000`). How much faster is it?
3. Set `OMP_PROC_BIND=false` and compare the results.
4. Compare the Triad bandwidth with HPCC's `StarSTREAM_Triad` in the `hpl` example.

## Scaling knob

`N` = elements per array (memory used = 24·N bytes). Keep it at least 4× the cache size
and well below the `--mem` request.
