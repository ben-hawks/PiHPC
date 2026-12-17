# Modulefiles expected by the example catalogue

The examples call `module load <name>`, as users do on most HPC systems. Everything comes from
Debian packages installed under `/usr`, so most of these modules are thin. They make the
user experience match a real centre (`module avail`, `module spider`, `module help`) and
they set a few environment variables that matter. The `software` Ansible role installs
them as Lmod Lua modulefiles under `/global/common/software/modulefiles/<name>/<version>.lua`
(templates in `ansible/roles/software/templates/`, list in `pihpc_app_modules` in the role's
defaults), with the default MPI module (`pihpc_default_mpi`, normally `openmpi`) loaded for
every user at login (like the default programming environment on a Cray system). The version is the
Debian package version (`bio` uses the release codename). An application module is only
written if its packages are installed.

| Module | Default? | Used by | What it sets / does |
|---|---|---|---|
| `openmpi` | **yes** (loaded at login) | hello-mpi, pi-scaling, pingpong, hpl, heat2d, shallow-water, nbody, lammps-lj, qe-silicon, ml-sweep, parallel-io, image-filter | `family("mpi")`. Prepends `/global/common/software/mpi/openmpi/<version>/bin`, a directory of symlinks `mpicc`, `mpicxx`, `mpif90`, `mpifort`, `mpiexec`, `mpirun` → `/usr/bin/*.openmpi`, so the wrappers follow the module rather than Debian's `update-alternatives`. Sets `SLURM_MPI_TYPE=pmix` (srun uses PMIx). Optional: `OMPI_MCA_btl_tcp_if_include=<cluster NIC>`. |
| `mpich` | no | pingpong exercise; **the default MPI on 32-bit trixie** (see below) | `family("mpi")` (swapping with `openmpi`). Symlink directory → `/usr/bin/*.mpich`. Sets `SLURM_MPI_TYPE=none`: Debian's MPICH uses its own Hydra launcher, so run `mpiexec` inside the allocation rather than `srun`. |
| `python` | no | bio-variants, ml-sweep, image-filter, nbody (plot.py) | Debian's `/usr/bin/python3` with numpy, scipy, scikit-learn, matplotlib, PIL, h5py and mpi4py from apt. Loads the default MPI module (for mpi4py). Sets `PYTHONNOUSERSITE=1` so `~/.local` packages do not break the shared stack, and `MPLBACKEND=Agg` (no display on compute nodes). `help()` says that mpi4py is built against **Debian's default MPI** (`mpi-default-bin`), which is Open MPI everywhere except 32-bit trixie (MPICH). |
| `lammps` | no | lammps-lj | Loads the default MPI module. Sets `LAMMPS_POTENTIALS=/usr/share/lammps/potentials`. `whatis`: Debian `lammps` (binary `lmp`, OPENMP package included). |
| `espresso` | no | qe-silicon | Quantum ESPRESSO from Debian (`pw.x`, `ld1.x`, ...). Loads the default MPI module. Sets `OMP_NUM_THREADS=1` (pure-MPI default) and `ESPRESSO_TMPDIR=$SCRATCH/espresso-tmp` (QE's default `outdir`, so stray runs never fill `$HOME`; `$SCRATCH` is read when the module loads). |
| `bio` | no | bio-variants | A bundle "module" for `bwa`, `samtools`, `bcftools` (all in `/usr/bin`). Only `whatis`/`help` with versions; nothing to set. Large centres would offer these one by one or through conda; one bundle keeps `module avail` short. |
| `hdf5` | no | parallel-io | Loads the default MPI module. Sets `HDF5_USE_FILE_LOCKING=FALSE`, which is needed on NFS (and is a common recommendation on shared filesystems), and `HDF5_PC=hdf5-<default MPI>` (the pkg-config name `parallel-io/Makefile` uses; without the module it falls back to `hdf5-mpi`). `h5ls`/`h5dump` come from `hdf5-tools`. |

Modules from the architecture (`sph`, `pibrot`) are unchanged and not listed here.

## Example: `lammps.lua` (as rendered, `help` shortened)

```lua
help([[LAMMPS <version> (Debian package): classical molecular dynamics. ...]])
whatis("Name: LAMMPS")
whatis("Version: <version>")   -- dpkg version, e.g. lammps/20240207.lua
whatis("Category: molecular dynamics")
depends_on("openmpi")        -- pihpc_default_mpi; Lmod swaps the "mpi" family if mpich is loaded
setenv("LAMMPS_POTENTIALS", "/usr/share/lammps/potentials")
```

`depends_on()` is a reference-counted `load()`: unloading `lammps` also unloads `openmpi`
only if `lammps` was what loaded it.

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
2. Choose the default MPI module from the platform and set `pihpc_default_mpi` in
   `ansible/group_vars/all.yml` to match (it is not detected automatically). Check the
   flavour on a node with `basename $(readlink -f /usr/bin/mpirun)`, which gives
   `mpirun.openmpi` or `mpirun.mpich`.
3. The application modules (`lammps`, `espresso`, `python`, `hdf5`) call
   `depends_on("<pihpc_default_mpi>")`. Lmod swaps the `mpi` family automatically, so a
   script that says `module load mpich` and then `module load lammps` still gets the MPI
   that LAMMPS was linked against.
4. On 32-bit trixie, also set `MpiDefault=pmi2` in `slurm.conf` (there is no PMIx), and
   make `mpich` the login default. The compiled examples work with either MPI. The
   `module load openmpi` lines in the scripts then simply get swapped, or you can edit
   them with `sed -i 's/module load openmpi/module load mpich/' */*.sbatch`.
