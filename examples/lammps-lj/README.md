# lammps-lj: melting a crystal with LAMMPS

**Domain:** molecular dynamics / materials · **Pattern:** packaged community code (Debian `lammps`), hybrid MPI + OpenMP via `-sf omp` · **Size:** 2 nodes × 2 ranks × 2 threads · **Runtime:** about 1–4 minutes (estimate for a Pi 3B+)

## Background

**Molecular dynamics** (MD) moves atoms with Newton's laws. The forces come from an
interatomic potential. The Lennard-Jones (LJ) potential, V(r) = 4ε[(σ/r)¹² − (σ/r)⁶],
describes noble gases such as argon and is the "hydrogen atom" of MD. **LAMMPS**
(Sandia; GPL-2.0) is one of the most widely used MD codes on Perlmutter and other
supercomputers.

We start 32,000 atoms on a perfect face-centred-cubic lattice at liquid-argon density
and give them a temperature far above melting (T* = 3.0 in reduced units). In about 100
steps the crystal melts. Half the kinetic energy turns into potential energy, so T drops
to about 1.6. Then the atoms diffuse like a liquid. Two diagnostics show it:

* **mean-squared displacement** (MSD): flat in a solid, growing linearly in a liquid;
* **radial distribution function** g(r): sharp lattice peaks in a crystal, smooth shells
  in a liquid. It is written to `rdf.dat`.

The run uses constant energy (NVE), so total energy must stay flat. `check.sh` tests that.

LAMMPS splits the box into sub-domains, one per MPI rank, and exchanges "ghost" atoms
near the sub-domain edges. `-sf omp -pk omp 2` adds 2 OpenMP threads per rank.

## Files

* `in.melt`: the LAMMPS input. It is adapted from LAMMPS's own `examples/melt`
  (https://github.com/lammps/lammps/tree/develop/examples/melt, GPL-2.0) and adds MSD,
  g(r), and size variables.

## Run it

```bash
cp -r /global/common/software/examples/lammps-lj $SCRATCH/ && cd $SCRATCH/lammps-lj
sbatch lammps.sbatch
./check.sh
```

## Expected output (thermo table)

```
   Step          Temp          E_pair         TotEng         Press          v_msd
         0   3             -6.7733681     -2.2755653     -3.7039539      0
       100   1.64          -4.745          -2.282          5.85           0.256
       ...
      1000   1.6x          ...             -2.28x          ...            3.x
Loop time of ... on 4 procs for 1000 steps with 32000 atoms
```

At the end LAMMPS prints a timing breakdown (Pair, Neigh, Comm, Output, ...). This is
the first thing to read when you tune an MD run.

## Things to try

1. Start at `T = 0.5` instead of 3.0 (edit the `velocity` line). Does it melt? Look at the MSD.
2. Compare 4 ranks × 1 thread with 2 ranks × 2 threads per node. Which is faster on a Pi?
3. Uncomment the `dump` line, write to `$SCRATCH`, and look at the trajectory with OVITO
   or VMD on your own computer.
4. Read the "Comm" percentage in the timing breakdown as you go from 1 to 2 to 4 nodes.

## Scaling knobs

`CELLS` (atoms = 4·CELLS³; the work grows linearly with atoms) and `STEPS` (a multiple of 100).
