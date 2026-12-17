# hpl: HPL / HPC Challenge (the TOP500 benchmark)

**Domain:** performance measurement / dense linear algebra · **Pattern:** packaged MPI application, input file generated per job · **Size:** 2 nodes × 4 ranks · **Runtime:** about 2–8 minutes (estimate for a Pi 3B+)

## Background

The TOP500 list ranks supercomputers by **HPL** (High-Performance Linpack). HPL solves a
dense N×N linear system `Ax = b` by LU factorisation. That takes about (2/3)·N³
floating-point operations, so it reports GFLOP/s. A large supercomputer's CPU partition runs
at petaflops; a Pi 3B+ manages roughly 1–5 GFLOP/s. **HPCC** (HPC Challenge) runs HPL plus
benchmarks that stress other parts of the machine: DGEMM (matrix multiply), STREAM
(memory), PTRANS (transpose, network), RandomAccess (GUPS, random memory updates),
FFT, and the latency and bandwidth of the network. We use the Debian `hpcc` package
(BSD-style license).

## What the job does

`make-hpccinf.sh` writes `hpccinf.txt` (HPL.dat format) for the problem size `N`, the
block size `NB`, and a process grid P×Q that is as square as possible for the number of
ranks. `hpcc` runs in a per-job directory `run-<jobid>/` and writes `hpccoutf.txt`.
The job then prints the key results.

## Run it

```bash
cp -r /global/common/software/examples/hpl $SCRATCH/ && cd $SCRATCH/hpl
sbatch hpcc.sbatch                 # N=4000 by default
N=8000 sbatch hpcc.sbatch          # bigger: closer to peak, takes ~8x longer
./check.sh
```

## Expected output

```
HPL_Tflops=0.0035          (3.5 GFLOP/s, illustrative)
StarDGEMM_Gflops=...
WR11C2R4  4000  128  2  4  ...  3.5e+00
||Ax-b||_oo/(...)=  0.004 ...... PASSED
```

## Things to try (this is how HPL tuning works)

1. **N**: HPL efficiency rises with N until memory runs out. The matrix needs 8·N² bytes
   spread over all nodes. Keep it below about 50% of RAM (2 nodes: N ≈ 10000). What
   happens if the Pi starts swapping?
2. **NB** (block size): try 32, 64, 128, 192. The best NB depends on the cache size and the BLAS library.
3. **P×Q**: edit `make-hpccinf.sh` to force 1×8 or 8×1. Which is faster, and why?
4. Compare `StarDGEMM_Gflops` (per core, no communication) × 8 with the HPL GFLOP/s.
   The gap is the cost of parallelisation.
5. Look at `MPIRandomAccess_GUPs`. Random access over Ethernet is very slow.

## Notes

* `OPENBLAS_NUM_THREADS=1` stops each of the 4 ranks per node from starting 4 BLAS
  threads, which would put 16 threads on 4 cores.
* HPCC speed depends on the BLAS library that the `libblas.so.3` alternative points to.
  OpenBLAS (`libopenblas0`) is much faster than the reference BLAS. See `../RESEARCH.md`.
