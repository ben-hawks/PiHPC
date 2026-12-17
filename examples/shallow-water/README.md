# shallow-water: a mini weather/ocean model in Fortran

**Domain:** climate, weather and earth science · **Pattern:** pure MPI Fortran (`mpi_f08`), 1-D decomposition with halo rows · **Size:** 2 nodes × 4 ranks · **Runtime:** about 1–2 minutes (estimate for a Pi 3B+)

## Background

The **shallow-water equations** describe a thin layer of fluid on a rotating planet. They
are the simplest equations with the key ingredients of weather and ocean models: gravity
waves, and the Coriolis force from the planet's rotation. Every new dynamical core
(including those in climate models run on supercomputers) is tested on them first.

We drop a 1 m high Gaussian mound of water, 100 km wide, into a 2000 km periodic basin on
an "f-plane" (constant Coriolis parameter f = 10⁻⁴ s⁻¹, as at mid-latitudes). Gravity
waves race outward at √(gH) ≈ 31 m/s. Rotation stops the mound from spreading out
completely. What remains is a slowly rotating eddy in **geostrophic balance**, about one
**Rossby radius** (√(gH)/f ≈ 310 km) across. This is *geostrophic adjustment*, the
reason weather systems have the sizes they do.

## Numerics and parallelism

The equations are linearised and solved on an Arakawa C-grid with forward-backward time
stepping. The time step is set by the CFL limit dt = 0.35·dx/√(gH). The grid is split
into horizontal strips. In Fortran the second index is contiguous in memory, so a whole
row of halo cells moves in one `MPI_Sendrecv`. The model checks two invariants:

* **mass** (total water) is conserved to round-off, about 10⁻¹⁵;
* **energy** is conserved approximately (it varies by much less than 1%).

## Run it

```bash
cp -r /global/common/software/examples/shallow-water $SCRATCH/ && cd $SCRATCH/shallow-water
module load openmpi && make          # mpif90
sbatch swe.sbatch
./check.sh
```

## Expected output

```
swe: grid 512 x 512 on 8 ranks
dx =    3.91 km, dt =   43.6 s, 3963 steps, Rossby radius =  313.2 km
    step     hours                  mass                energy   max h [m]
       0      0.00   6.2831853071796E+10   1.54...E+11     0.99...
     ...
RESULT nx=512 ranks=8 time= ... mass_drift= 1.1E-15 energy_drift= 9.3E-04 max_h= 0.2...
```
`swe_h-<jobid>.pgm` shows the final height field. You should see the central eddy and
rings of gravity waves.

## Things to try

1. Set `f0 = 0` in `swe.f90` (no rotation). Does any eddy remain?
2. Make f bigger, which shrinks the Rossby radius. How does the eddy's size change?
3. Increase the time step factor from 0.35 to 0.8. What goes wrong, and why? (CFL condition.)
4. Strong scaling: run `NX=1024` on 1, 2, 4, and 8 nodes (`-q regular`). The 1-D strips
   get thin. When does halo exchange start to dominate?

## Scaling knobs

`NX` (grid points per side; the work grows as NX³, because the time step shrinks as dx does) and `DAYS`.
