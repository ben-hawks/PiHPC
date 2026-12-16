# nbody: a star cluster

**Domain:** astrophysics · **Pattern:** hybrid MPI + OpenMP, `MPI_Allgatherv` every step, post-processing on the login node · **Size:** 2 nodes × 1 rank × 4 threads · **Runtime:** about 1–3 minutes (estimate for a Pi 3B+)

## Background

A globular cluster is a ball of up to a million stars held together by their own
gravity. We model it with N "stars" in a **Plummer sphere**, the classic analytic
cluster model (Plummer 1911), sampled with the method of Aarseth, Hénon & Wielen (1974).
We use N-body units: G = 1, total mass 1, and total energy −1/4.

Each star feels the pull of every other star: N² interactions per step, the
"direct-summation" method used for collisional stellar dynamics. A small *softening
length* keeps close encounters from blowing up. **Leapfrog** (kick-drift-kick) time
integration is cheap and conserves energy well over long times, and the run checks this.
Real codes replace the O(N²) sum with tree or fast-multipole methods to reach billions of particles.

## Parallelism

Each MPI rank owns N/P stars. Every step:

1. each rank moves its own stars (drift);
2. `MPI_Allgatherv` gives every rank all positions;
3. each rank computes forces on its own stars, with OpenMP threads splitting the loop (kick).

The communication volume is O(N) and the work is O(N²/P), so this scales well while N is large.

## Run it

```bash
cp -r /global/common/software/examples/nbody $SCRATCH/ && cd $SCRATCH/nbody
module load openmpi && make
sbatch nbody.sbatch
./check.sh
module load python && python3 plot.py snapshot-<jobid>.csv     # -> snapshot-<jobid>.png
```

## Expected output

```
nbody: N=8192 steps=100 dt=0.01 ranks=2 threads/rank=4
  step     time      kinetic    potential        total virial 2K/|W|
     0    0.000     0.25...    -0.49...      -0.24...       1.0...
   ...
RESULT N=8192 ranks=2 threads=4 steps=100 time=... interactions/s=... energy_error=2e-06
```
The virial ratio 2K/|W| stays close to 1: the cluster is in equilibrium.

## Things to try

1. Increase `DT` until the energy error exceeds 10⁻³. Leapfrog has second-order error,
   so halving dt should cut the error by about 4×.
2. Start "cold": set all velocities to zero in `plummer()`. The cluster collapses and
   bounces (violent relaxation). Watch the virial ratio.
3. Compare 2 ranks × 4 threads with 8 ranks × 1 thread (`--ntasks-per-node=4 --cpus-per-task=1`).
4. Measure `comm` against total time as N shrinks. Where does communication start to matter?

## Scaling knobs

`NSTARS` (the work grows as NSTARS²), `STEPS`, `DT`.
