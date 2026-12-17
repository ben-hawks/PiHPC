# pingpong: latency and bandwidth of the interconnect

**Domain:** performance measurement / networking · **Pattern:** two job steps with different placements in one allocation · **Size:** 2 nodes · **Runtime:** under 1 minute

## Background

Two numbers describe how fast messages move between ranks:

* **latency**: the time to send a tiny message, in microseconds. It limits codes that
  exchange many small messages.
* **bandwidth**: the rate for big messages, in MB/s. It limits codes that move a lot of data.

A modern supercomputer interconnect gives about 2 µs and 25 GB/s. A Pi 3B+'s Gigabit
Ethernet is attached through USB 2.0, which caps it at roughly 300 Mbit/s, so it gives
about 50–100 µs and about 35 MB/s. Inside one node, ranks talk through shared memory,
which is much faster. `pingpong.c` follows the OSU Micro-Benchmarks (`osu_latency`,
`osu_bw`): rank 0 sends, rank 1 replies, and this repeats over message sizes from 0 B to 4 MiB.

## What the job does

One allocation of 2 nodes runs two **job steps**:

1. `srun -N 1 -n 2`: both ranks on one node (shared memory).
2. `srun -N 2 -n 2 --ntasks-per-node=1`: one rank on each node (Ethernet).

## Run it

```bash
cp -r /global/common/software/examples/pingpong $SCRATCH/ && cd $SCRATCH/pingpong
module load openmpi && make
sbatch pingpong.sbatch
./check.sh
sacct -j <jobid>              # two steps: .0 and .1
```

## Expected output (shape)

```
# rank 0 on nid0001, rank 1 on nid0002 -> INTER-node (network)
#      bytes    latency[us] bandwidth[MB/s]
           1          80.00           0.01
     4194304      120000.00          35.00
PINGPONG OK
```

## Things to try

1. Find the message size where the inter-node bandwidth reaches half its peak (the "n½"
   point). What does it tell you about sending many small messages compared with one big one?
2. Model the time as `t(n) = latency + n / bandwidth`. Does that fit your table?
3. Run it with `module load mpich` (rebuild with `make clean && make`). Are the results different?
4. Run it while someone else's job is using the network. The numbers change: the network is shared.

## Scaling knob

`MAXBYTES` (default 4 MiB).
