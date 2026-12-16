# ml-sweep: parallel hyper-parameter search (mpi4py + scikit-learn)

**Domain:** data science / machine learning · **Pattern:** Python + MPI (mpi4py), manager–worker dynamic load balancing compared with a static split, memory-aware rank placement · **Size:** 2 nodes × 2 ranks × 2 cores · **Runtime:** about 2–5 minutes with `SIZE=small` (estimate for a Pi 3B+)

## Background

Machine-learning models have *hyper-parameters* that cannot be learned from the data
directly: the SVM's C and γ, a forest's number of trees, a neural network's width. The
usual answer is to try many settings and keep the one with the best
**cross-validated** accuracy. Each setting can be evaluated on its own, so the search
parallelises easily, and it is one of the most common kinds of "HPC for AI" work.

The data is scikit-learn's built-in **digits** set: 1,797 handwritten digits as 8×8
images. It ships inside the `python3-sklearn` package, so nothing is downloaded. We
search over three model families: RBF support-vector machines, random forests, and small
multi-layer perceptrons. Each setting is scored with 5-fold cross-validation on 75% of
the data. The winner is retrained and tested once on the held-out 25%.

## Static or dynamic scheduling

* `--schedule static`: rank r takes settings r, r+P, r+2P, and so on. This needs no communication, but
  an SVM fits in under a second while an MLP takes much longer, so some ranks sit idle.
* `--schedule dynamic` (the default): rank 0 is a **manager**. It gives the next setting
  to whichever worker is free. The load balance is better, but the manager only
  coordinates and does no evaluation itself.

The output shows "busy seconds per rank" so you can compare the two.

## Why 2 ranks per node?

Python, NumPy, and scikit-learn take about 130 MB per process (measured), and a 1 GB Pi
has about 800 MB for jobs. So we run 2 ranks per node with `--cpus-per-task=2`, and the
BLAS library uses 2 threads per rank (`OPENBLAS_NUM_THREADS`). Fitting the job to the
memory, not just the cores, is a daily task on GPU and high-memory nodes too.

## Run it

```bash
cp -r /global/common/software/examples/ml-sweep $SCRATCH/ && cd $SCRATCH/ml-sweep
sbatch sweep.sbatch
SCHEDULE=static sbatch sweep.sbatch
./check.sh
```
Results for every setting are saved to `sweep-<jobid>.csv`.

## Expected output

```
19 settings on 4 ranks (dynamic) in 95.0 s
busy seconds per rank: r1=90.1 r2=88.7 r3=91.0
model          cv acc    sec  params
SVC            0.9814   0.9   {'C': 100.0, 'gamma': 0.01}
...
best: SVC {'C': 100.0, 'gamma': 0.01} -> held-out test accuracy 0.9800
```
(The accuracies were measured on the test system. Times are illustrative.)

## Things to try

1. `SIZE=medium` or `large` gives more settings. How does the run time scale with the number of ranks?
2. Run with 4 ranks per node (`--ntasks-per-node=4 --cpus-per-task=1`) and watch memory
   with `sstat -j <jobid> --format=MaxRSS` or `seff <jobid>` afterwards.
3. Add another model family, such as `KNeighborsClassifier`, to the search space in `sweep.py`.
4. Make it a **job array** instead: one array task per model family. Which approach is
   simpler? Which uses the cluster better?

## Scaling knobs

`SIZE` (small/medium/large), the number of ranks, and `SCHEDULE`.
