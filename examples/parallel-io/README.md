# parallel-io: file-per-process vs MPI-IO vs parallel HDF5

**Domain:** parallel I/O / data management · **Pattern:** multi-node MPI writing to the shared filesystem, `$SCRATCH` usage and cleanup · **Size:** 2 nodes × 4 ranks · **Runtime:** under 2 minutes (estimate; limited by NFS and the Ethernet link)

## Background

Simulations must save their results, and on a supercomputer that means many ranks
writing at once to a shared parallel filesystem. Perlmutter uses Lustre for
`$SCRATCH`; Tiny Titan uses NFS from the head node, with the same paths. There are
three common approaches:

| method | files | pros | cons |
|---|---|---|---|
| file per process (POSIX) | N | simple, no coordination | 10,000 ranks means 10,000 files: metadata storms, painful to post-process, tied to the rank count |
| MPI-IO, shared file | 1 | one file, collective buffering optimises the access pattern | raw bytes, so you must document the layout yourself |
| parallel HDF5 | 1 | self-describing (datasets, shapes, attributes), portable, readable from Python, VisIt, ParaView | an extra library layer; the metadata needs care at scale |

`pio.c` writes the same distributed array (8 MiB per rank by default) all three ways,
reads it back, checks every value, and reports the bandwidth.

## Run it

```bash
cp -r /global/common/software/examples/parallel-io $SCRATCH/ && cd $SCRATCH/parallel-io
module load openmpi hdf5 && make         # or: make NOHDF5=1
sbatch pio.sbatch
./check.sh
```

The job writes into `$SCRATCH/pio-<jobid>/`, lists it, shows the HDF5 file's structure
with `h5ls`, and then **deletes it**. Scratch is shared and purged, so clean up after yourself.
To keep the files, comment out the last line and look at the HDF5 file with
`h5dump -H $SCRATCH/pio-<jobid>/shared.h5`.

## Expected output

```
RESULT method=posix op=write ranks=8 size_MiB=64 time=... MiBps=...
RESULT method=posix op=read  ranks=8 size_MiB=64 time=... MiBps=... VERIFY OK
RESULT method=mpiio op=write ...
RESULT method=hdf5  op=read  ... VERIFY OK
```

## Things to try

1. Why can the read bandwidth be *faster than the network*? (Page cache: the data was just
   written by the same node. Real benchmarks read on different nodes or drop caches.)
2. Double the ranks per node, then the nodes. Does the total bandwidth grow? Where is the
   bottleneck? (The head node's single network link serves the whole cluster's storage.)
3. Change `MB` to 0.01 (10 KB per rank). Now the run is metadata-bound. Which method suffers most?
4. Read `shared.h5` back with Python: `python3 -c "import h5py; print(h5py.File('shared.h5')['values'][:10])"`
   (needs `python3-h5py`).

## Notes

* MPI-IO on NFS needs working file locking (NFSv4 has it built in). This is one reason
  production centres use Lustre or GPFS for parallel I/O.
* `fsync()` / `MPI_File_sync` make sure the data has left the node. Without them a write
  benchmark measures memory, not storage.
