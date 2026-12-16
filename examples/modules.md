# Modulefiles expected by the example catalogue

The examples call `module load <name>`, as users do on Perlmutter. Everything comes from
Debian packages installed under `/usr`, so most of these modules are thin. They make the
user experience match a real centre (`module avail`, `module spider`, `module help`) and
they set a few environment variables that matter. The Ansible role should install them
as Lmod Lua modulefiles under `/global/common/software/modulefiles/` (or the site's
`MODULEPATH`), with `openmpi` loaded by default for every user (like `PrgEnv-gnu` and
`cray-mpich` on Perlmutter).

| Module | Default? | Used by | What it sets / does |
|---|---|---|---|
| `openmpi` | **yes** (loaded at login) | hello-mpi, pi-scaling, pingpong, hpl, heat2d, shallow-water, nbody, lammps-lj, qe-silicon, ml-sweep, parallel-io, image-filter | `family("mpi")`. Prepends `/global/common/software/mpi/openmpi/bin`, a directory of symlinks `mpicc`, `mpicxx`, `mpif90`, `mpifort`, `mpiexec` → `/usr/bin/*.openmpi`, so the wrappers follow the module rather than Debian's `update-alternatives`. Sets `SLURM_MPI_TYPE=pmix` (srun uses PMIx) and `HDF5_PC=hdf5-openmpi` (used by `parallel-io/Makefile`). Optional: `OMPI_MCA_btl_tcp_if_include=<cluster NIC>`. |
| `mpich` | no | pingpong exercise; **the default MPI on 32-bit trixie** (see below) | `family("mpi")` (swapping with `openmpi`). Symlink directory → `/usr/bin/*.mpich`. Sets `SLURM_MPI_TYPE=pmi2` and `HDF5_PC=hdf5-mpich`. |
| `python` | no | bio-variants, ml-sweep, image-filter, nbody (plot.py) | Debian's `/usr/bin/python3` with numpy, scipy, scikit-learn, matplotlib, PIL and mpi4py from apt. Sets `PYTHONNOUSERSITE=1` so `~/.local` packages do not break the shared stack, and `MPLBACKEND=Agg` (no display on compute nodes). `help()` should say that mpi4py is built against **Debian's default MPI** (`mpi-default-bin`), which is Open MPI everywhere except 32-bit trixie (MPICH). |
| `lammps` | no | lammps-lj | `prereq("openmpi")` or any `mpi` family. Sets `LAMMPS_POTENTIALS=/usr/share/lammps/potentials`. `whatis`: Debian `lammps` (binary `lmp`, OPENMP package included). |
| `espresso` | no | qe-silicon | Quantum ESPRESSO from Debian (`pw.x`, `ld1.x`, ...). Sets `OMP_NUM_THREADS=1` (pure-MPI default) and `ESPRESSO_TMPDIR=$SCRATCH/espresso-tmp` (QE's default `outdir`, so stray runs never fill `$HOME`). |
| `bio` | no | bio-variants | A bundle "module" for `bwa`, `samtools`, `bcftools` (all in `/usr/bin`). Only `whatis`/`help` with versions; nothing to set. Perlmutter users would load these one by one or with conda; one bundle keeps `module avail` short. |
| `hdf5` | no | parallel-io | `prereq` an `mpi` family module. Sets `HDF5_USE_FILE_LOCKING=FALSE`, which is needed on NFS (and is what NERSC recommends on some filesystems). `h5ls`/`h5dump` come from `hdf5-tools`. |

Modules from the architecture (`sph`, `pibrot`) are unchanged and not listed here.

## Example: `openmpi.lua`

```lua
whatis("Open MPI (Debian package) with PMIx; launch with srun")
family("mpi")
local base = "/global/common/software/mpi/openmpi"
prepend_path("PATH", pathJoin(base, "bin"))      -- mpicc -> /usr/bin/mpicc.openmpi, ...
setenv("SLURM_MPI_TYPE", "pmix")
setenv("HDF5_PC", "hdf5-openmpi")
```

## MPI flavour caveat (important for 32-bit Raspberry Pi OS)

Which MPI the *packaged* applications (`lammps`, `hpcc`, `quantum-espresso`,
`python3-mpi4py`, `libhdf5-mpi-dev`) are linked against depends on the platform's
`mpi-default-bin`. We checked the package indexes (details in RESEARCH.md):

| Platform | Open MPI available? | PMIx (`libpmix*`) | Packaged apps linked to | Recommended default module / `MpiDefault` |
|---|---|---|---|---|
| Raspberry Pi OS **64-bit** (= Debian arm64), bookworm | 4.1.4 | yes | Open MPI | `openmpi` / `pmix` |
| Raspberry Pi OS **64-bit** (= Debian arm64), trixie | 5.0.7 | yes | Open MPI | `openmpi` / `pmix` |
| Raspberry Pi OS **32-bit** (Raspbian armhf), bookworm | 4.1.4 | yes | Open MPI | `openmpi` / `pmix` |
| Raspberry Pi OS **32-bit** (Raspbian armhf), trixie | 4.1.6 (Raspbian rebuild) | **no** | **MPICH** | `mpich` / `pmi2` |
| (Debian armhf proper, trixie: for reference) | **no** | no | MPICH | `mpich` / `pmi2` |

Recommendations for the Ansible role:

1. **Prefer the 64-bit OS.** A Pi 3B+ runs it, and it is the configuration with the
   fewest surprises.
2. Choose the default MPI module from the platform. Read the flavour with
   `basename $(readlink -f /usr/bin/mpirun)`, which gives `mpirun.openmpi` or `mpirun.mpich`.
3. In application modules (`lammps`, `espresso`, `python`, `hdf5`), call
   `load("<that flavour>")`. Lmod swaps the `mpi` family automatically, so a script that
   says `module load openmpi` and then `module load lammps` still gets a matching MPI.
4. On 32-bit trixie, also set `MpiDefault=pmi2` in `slurm.conf` (there is no PMIx), and
   make `mpich` the login default. The compiled examples work with either MPI. The
   `module load openmpi` lines in the scripts then simply get swapped, or you can edit
   them with `sed -i 's/module load openmpi/module load mpich/' */*.sbatch`.
