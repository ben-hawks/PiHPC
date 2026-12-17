# image-filter: interactive parallel image processing

**Domain:** image processing / computer vision · **Pattern:** **interactive** job (`salloc` + `srun`), mpi4py + NumPy, halo exchange · **Size:** 1 node × 4 ranks · **Runtime:** seconds per run

## Background

Microscopes, telescopes, and satellites produce images far too large for one CPU. Two
everyday operations:

* **Gaussian blur**: replace each pixel with a weighted average of its neighbours. This
  removes noise. We use a separable 5×5 binomial kernel.
* **Sobel edge detection**: estimate the brightness gradient. A large gradient means an
  edge, such as a cell membrane.

`filter.py` generates a synthetic "microscope" image of bright cells on a noisy
background, so nothing is downloaded. It cuts the image into horizontal strips, one per
MPI rank. Both filters need neighbouring pixels, so ranks first swap **ghost rows** with
the ranks above and below (`comm.Sendrecv`). This is the same halo exchange as in
`heat2d` and `shallow-water`, written in Python. The strips are then gathered on rank 0
and written as PGM images.

## Run it interactively (the point of this example)

On a Slurm cluster you use `salloc` to get nodes for an interactive session and then
experiment with `srun`. PiHPC works the same way:

```bash
cp -r /global/common/software/examples/image-filter $SCRATCH/ && cd $SCRATCH/image-filter
salloc -q interactive -C cpu -N 1 -t 00:30:00     # wait for "Granted job allocation"
module load openmpi python
srun -n 1 python3 filter.py --size 2048           # note the time
srun -n 2 python3 filter.py --size 2048
srun -n 4 python3 filter.py --size 2048 --blur-passes 10
exit                                               # give the node back!
```

The `interactive` QOS allows one job per user, starts quickly, and is meant for exactly
this. Always `exit` when you are done: an idle allocation blocks the node for others.

To smoke-test without a terminal session: `sbatch filter.sbatch && ./check.sh`.

## Expected output

```
filter: 2048x2048 image, 4 ranks (strips of ~512 rows), 4 blur passes
blur 0.9 s, sobel 0.2 s; pixel-to-pixel noise 0.1216 -> 0.0195; edge pixels 8.85%
RESULT size=2048 ranks=4 time=... noise_in=0.1216 noise_out=0.0195 edge_fraction=0.0885
images: result-input.pgm result-blur.pgm result-edges.pgm
```

Copy the `.pgm` files to your computer (`scp`) or convert them:
`python3 -c "from PIL import Image; Image.open('result-edges.pgm').save('edges.png')"`.

## Things to try

1. Remove the halo exchange (make `halo()` pad with the strip's own edge rows). Look at
   the edges image: you will see seams at every strip boundary. That is the bug the halo prevents.
2. Time 1, 2, and 4 ranks. Why is the speedup less than perfect? (Gathering the image on
   rank 0 and writing it is serial.)
3. Add a threshold step that counts the cells (`scipy.ndimage.label`, from `python3-scipy`).

## Scaling knobs

`--size`, `--blur-passes`, `-n`. Memory: rank 0 collects the full images, so the whole
job used about 250 MB at `--size 1024` and about 460 MB at `--size 2048` with 4 ranks
(measured). `--size 4096` will not fit in a 1 GB Pi.
