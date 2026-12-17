# Credits

## Tiny Titan

PiHPC is built on [Tiny Titan](https://tinytitan.github.io/), the Raspberry Pi cluster that the Oak
Ridge Leadership Computing Facility (OLCF) at Oak Ridge National Laboratory built to teach
parallel computing. Tiny Titan supplied:
* the idea, a small cluster people can touch, named after the OLCF's Titan supercomputer;
* the original setup scripts, kept unchanged in [`legacy/`](legacy/);
* the two interactive demos, which PiHPC ports to current Raspberry Pi OS:
  * **SPH** (TinySPH), a real-time 2-D smoothed particle hydrodynamics fluid simulation:
    original at [AdamSimpson/SPH](https://github.com/AdamSimpson/SPH), PiHPC fork at
    [ben-hawks/sph](https://github.com/ben-hawks/sph);
  * **PiBrot**, an interactive parallel Mandelbrot explorer: original at
    [AdamSimpson/PiBrot](https://github.com/AdamSimpson/PiBrot), PiHPC fork at
    [ben-hawks/pibrot](https://github.com/ben-hawks/pibrot).

The demos were written by Adam Simpson at OLCF. Other contributors are listed in each
repository's git history. This repository started as a fork of Tiny Titan's `TinySetup`, whose
history (Adam Simpson, Robert D. French and others) is preserved here.

The original Tiny Titan repositories have no licence file. Copyright in that code stays with its
original authors. The forks keep the full history and authorship, and PiHPC's changes are marked
in the commit log.

## Third-party code and data

| What | Where | Licence |
|---|---|---|
| LodePNG (Lode Vandevenne) | PiBrot, `lodepng.c/h` | zlib (in the file header) |
| Droid Serif font | SPH, `DroidSerif-Regular.ttf` | Apache License 2.0 |
| LAMMPS `examples/melt` input, adapted | `examples/lammps-lj/in.melt` | GPL-2.0 (LAMMPS), noted in the file |
| Example job code written for PiHPC | `examples/` | MIT, see [`examples/LICENSE-EXAMPLES`](examples/LICENSE-EXAMPLES) |

Packaged software (Slurm, OpenLDAP, Open MPI, LAMMPS, Quantum ESPRESSO, BWA, SAMtools and the
rest) is installed from Debian and Raspberry Pi OS packages under its own licences. Nothing
third-party is vendored into this repository except as listed above.

## Inspiration

Several conventions (node naming, filesystem paths, QOS names, SSH certificates from the portal,
a self-service account portal) follow common practice at large HPC centres, as described in their
public user documentation. PiHPC is not affiliated with or endorsed by any HPC centre, ORNL, OLCF
or Raspberry Pi Ltd.
