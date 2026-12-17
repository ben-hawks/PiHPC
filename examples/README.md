# PiHPC example jobs

A starter catalogue of real HPC workloads, sized for a cluster of Raspberry Pi 3B+ nodes
(4 cores, 1 GB RAM each) and written the way you would run them on a **production HPC system**:
QOS and constraint flags, `srun` as the launcher, Lmod modules, and `$SCRATCH` for job data.
Everything works on a cluster with **no internet access**. Every input is either generated
by the job or small enough to ship here.

## Quick start: your first job

```bash
cp -r /global/common/software/examples/hello-mpi $SCRATCH/
cd $SCRATCH/hello-mpi
module load openmpi
make
sbatch hello.sbatch      # -> Submitted batch job 1234
sqs                      # watch the queue (or: squeue --me)
cat hello-mpi-1234.out
./check.sh               # PASS / FAIL
```

## Catalogue

Runtimes are for the default size on Pi 3B+ nodes, excluding queue wait. They are
estimates scaled from measurements on a test machine; see `RESEARCH.md`.

| Example | Domain | Pattern(s) | Nodes × ranks × threads | Runtime | What it teaches |
|---|---|---|---|---|---|
| [hello-mpi](hello-mpi/) | MPI fundamentals | multi-node MPI, `debug` QOS | 2 × 4 × 1 | < 1 min | sbatch/srun/squeue/sacct, ranks, ring and Allreduce |
| [pi-scaling](pi-scaling/) | numerical methods | **scaling study** script, summary job with `afterany` dependency | 1–2 (up to 8) × 1–8 (32) | ~3 min | strong vs weak scaling, speedup, efficiency, Amdahl |
| [stream](stream/) | performance | **single-node `shared` QOS**, OpenMP | 1 × 1 × 4 | < 1 min | memory bandwidth, why codes are memory-bound, `--mem` |
| [pingpong](pingpong/) | performance / network | two job **steps** with different placements | 2 × 1–2 | < 1 min | latency vs bandwidth, shared memory vs Ethernet |
| [hpl](hpl/) | dense linear algebra | packaged MPI app (HPCC), generated input | 2 × 4 × 1 | 2–8 min | HPL/TOP500, GFLOP/s, N/NB/P×Q tuning |
| [heat2d](heat2d/) | CFD / PDEs | **hybrid MPI+OpenMP**, 2-D halo exchange, **checkpoint/restart + requeue**, MPI-IO | 2 × 2 × 2 | 1–3 min | domain decomposition, `--signal`, `--requeue`, `$SCRATCH` checkpoints |
| [shallow-water](shallow-water/) | weather / ocean / climate | pure MPI **Fortran** (`mpi_f08`) | 2 × 4 × 1 | 1–2 min | geostrophic adjustment, CFL, conservation checks |
| [nbody](nbody/) | astrophysics | hybrid MPI+OpenMP, `Allgatherv`, post-processing plot | 2 × 1 × 4 | 1–3 min | O(N²) gravity, leapfrog, energy conservation |
| [lammps-lj](lammps-lj/) | molecular dynamics | packaged community code (LAMMPS), `-sf omp` hybrid | 2 × 2 × 2 | 1–4 min | MD, melting, MSD and g(r), reading timing breakdowns |
| [qe-silicon](qe-silicon/) | materials / quantum chemistry | packaged DFT code, in-job parameter sweep, k-point pools, `shared` QOS | 1 × 4 × 1 | 2–6 min | DFT, pseudopotentials (generated offline), equation of state |
| [bio-variants](bio-variants/) | bioinformatics | **job array** + **afterok dependency pipeline** | 1 × 1–2 per task, 8 tasks | 3–6 min | BWA/SAMtools/BCFtools, `--array`, `%` throttle, `--parsable` |
| [ml-sweep](ml-sweep/) | machine learning | Python + mpi4py, manager–worker, memory-aware placement | 2 × 2 × 2 | 2–5 min | hyper-parameter search, cross-validation, load balancing |
| [parallel-io](parallel-io/) | parallel I/O | multi-node writes to shared FS, `$SCRATCH` hygiene | 2 × 4 × 1 | < 2 min | file-per-process vs MPI-IO vs parallel HDF5 |
| [image-filter](image-filter/) | image processing | **interactive** `salloc` + `srun`, mpi4py halo exchange | 1 × 4 × 1 | seconds | interactive sessions, ghost rows in Python |

Want to cover the patterns in a sensible order? Try hello-mpi → pi-scaling → stream →
pingpong → heat2d → bio-variants → image-filter. Then pick a science domain.

## Getting an example

The read-only master copies live in `/global/common/software/examples/`. Copy an
example to your scratch space and work there:

```bash
cp -r /global/common/software/examples/<name> $SCRATCH/
cd $SCRATCH/<name>
less README.md
```

## Conventions used in every example

* **Batch header.** As on many production systems, you choose a QOS (`-q debug|regular|shared|interactive`) and a
  constraint (`-C cpu`), not a partition:
  ```bash
  #SBATCH -q debug            # debug: <= 30 min, <= 2 nodes; regular: whole nodes, <= 4 h
  #SBATCH -C cpu              # compute nodes (a job without -C is rejected)
  #SBATCH -N 2                # nodes
  #SBATCH --ntasks-per-node=4 # MPI ranks per node (a Pi has 4 cores)
  #SBATCH --cpus-per-task=1   # cores per rank (OpenMP threads)
  #SBATCH -t 00:10:00         # wall-clock limit
  ##SBATCH -A m0001           # project to charge: remove one '#' and use YOUR project
  ```
  Without `-A`, jobs are charged to your default project (see `pihpc-projects` / `sshare`).
* **Launcher.** Use `srun`, never `mpirun`/`mpiexec`. Slurm starts the ranks through PMIx
  and binds them to cores (`--cpu-bind=cores`).
* **Hybrid jobs** set `OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK`, and keep ranks × threads ≤ 4 per node.
* **Size knobs** are environment variables read by the scripts, for example
  `N=2047 sbatch heat2d.sbatch`. sbatch passes your environment to the job. Each README lists the knobs.
* **Output** goes to `<jobname>-<jobid>.out` in the submit directory. `./check.sh [file]`
  validates the newest (or the given) output and exits 0 on success. Admins use these as
  cluster smoke tests.
* **Compiling.** `make` on the login node uses the MPI wrappers (`mpicc`, `mpif90`) from the loaded
  module. Job scripts run `make` themselves if the binary is missing.

## Where to put files

| Path | Variable | Use it for | Don't use it for |
|---|---|---|---|
| `/global/homes/<u>/<user>` | `$HOME` | source code, scripts, small results you want backed up | job I/O, big files (one 10 GiB quota covers all your files; see `showquota`) |
| `/pscratch/sd/<u>/<user>` | `$SCRATCH` | running jobs, checkpoints, large temporary data | anything you can't regenerate: **purged** after 14 days unused |
| `/global/cfs/cdirs/<project>` | `$CFS` | data shared with your project group (reference genomes, final results) | per-job temporary files |
| `/global/common/software` | | read-only software and these examples | writing (read-only on clients) |

Examples that write big or many files (heat2d checkpoints, qe-silicon wavefunctions,
bio-variants alignments, parallel-io test files) put them in `$SCRATCH` and clean up when
they are finished.

## For administrators

* `packages.txt`: the Debian packages the catalogue needs (input for the offline repo).
* `modules.md`: the modulefiles the scripts load.
* `RESEARCH.md`: why these examples, what was verified, and the known risks.
* Smoke test: for each example, `make` (if there is a Makefile), `sbatch <script>` (for
  bio-variants: `./pipeline.sh`; for pi-scaling: `./scale.sh`), wait, then `./check.sh`.

All code written for PiHPC is MIT-licensed (`LICENSE-EXAMPLES`). Third-party
programs keep their own licenses (see each README and RESEARCH.md).
