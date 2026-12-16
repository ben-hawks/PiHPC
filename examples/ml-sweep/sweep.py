#!/usr/bin/env python3
"""sweep.py - parallel hyper-parameter search with mpi4py + scikit-learn.

Task: recognise hand-written digits (the 8x8 "digits" dataset that ships inside
scikit-learn, so nothing is downloaded). We try many model settings, score each with
5-fold cross-validation, then retrain the best one and test it on held-out data.

Each setting is independent, so this is "embarrassingly parallel". Two ways to share
the work between MPI ranks:
  --schedule static   rank r takes settings r, r+P, r+2P, ... (no communication, but
                      ranks that drew slow models finish last)
  --schedule dynamic  rank 0 is a manager that hands out one setting at a time to
                      whichever worker is free (better load balance, one rank "wasted")

usage: srun python3 sweep.py [--schedule dynamic|static] [--size small|medium|large]
"""
import argparse
import csv
import itertools
import os
import time
import warnings

from mpi4py import MPI

import numpy as np
from sklearn.datasets import load_digits
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.svm import SVC

warnings.filterwarnings("ignore", category=UserWarning)  # e.g. MLP ConvergenceWarning
comm = MPI.COMM_WORLD
rank, size = comm.Get_rank(), comm.Get_size()

ap = argparse.ArgumentParser()
ap.add_argument("--schedule", choices=["static", "dynamic"], default="dynamic")
ap.add_argument("--size", choices=["small", "medium", "large"], default="medium")
ap.add_argument("--out", default="sweep-results.csv")
args = ap.parse_args()

# ---- the search space: (model name, parameters) -------------------------------------
n = {"small": 3, "medium": 5, "large": 8}[args.size]
grid = []
for C, g in itertools.product(np.logspace(-1, 2, n), np.logspace(-4, -2, n)):
    grid.append(("SVC", {"C": round(float(C), 4), "gamma": round(float(g), 6)}))
for trees, depth in itertools.product([25, 50, 100][: max(2, n // 2)], [5, 10, None]):
    grid.append(("RandomForest", {"n_estimators": trees, "max_depth": depth}))
for hidden, alpha in itertools.product([(32,), (64,), (64, 32)][: max(2, n // 2)], [1e-4, 1e-2]):
    grid.append(("MLP", {"hidden_layer_sizes": hidden, "alpha": alpha}))


def make(name, p):
    if name == "SVC":
        return SVC(kernel="rbf", **p)
    if name == "RandomForest":
        return RandomForestClassifier(random_state=0, n_jobs=1, **p)
    return MLPClassifier(max_iter=200, early_stopping=True, random_state=0, **p)


X, y = load_digits(return_X_y=True)
X = X / 16.0  # pixel values 0..16 -> 0..1
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)


def evaluate(i):
    name, p = grid[i]
    t = time.time()
    score = cross_val_score(make(name, p), Xtr, ytr, cv=5).mean()
    return {"id": i, "model": name, "params": str(p), "cv_accuracy": round(float(score), 4),
            "seconds": round(time.time() - t, 2), "rank": rank, "host": MPI.Get_processor_name()}


t0 = MPI.Wtime()
results = []
if args.schedule == "static" or size == 1:
    for i in range(rank, len(grid), size):
        results.append(evaluate(i))
    gathered = comm.gather(results, root=0)
    if rank == 0:
        results = [r for part in gathered for r in part]
else:
    TAG_WORK, TAG_STOP = 1, 2
    if rank == 0:  # manager: hand out task ids, collect results
        status = MPI.Status()
        next_task, active = 0, 0
        for w in range(1, size):
            if next_task < len(grid):
                comm.send(next_task, dest=w, tag=TAG_WORK); next_task += 1; active += 1
            else:
                comm.send(None, dest=w, tag=TAG_STOP)
        while active:
            r = comm.recv(source=MPI.ANY_SOURCE, status=status)
            results.append(r)
            w = status.Get_source()
            if next_task < len(grid):
                comm.send(next_task, dest=w, tag=TAG_WORK); next_task += 1
            else:
                comm.send(None, dest=w, tag=TAG_STOP); active -= 1
    else:          # worker: evaluate until told to stop
        status = MPI.Status()
        while True:
            task = comm.recv(source=0, status=status)
            if status.Get_tag() == TAG_STOP:
                break
            comm.send(evaluate(task), dest=0)
elapsed = MPI.Wtime() - t0

if rank == 0:
    results.sort(key=lambda r: -r["cv_accuracy"])
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader(); w.writerows(results)
    busy = {}
    for r in results:
        busy[r["rank"]] = busy.get(r["rank"], 0) + r["seconds"]
    print(f"{len(results)} settings on {size} ranks ({args.schedule}) in {elapsed:.1f} s")
    print("busy seconds per rank:", " ".join(f"r{k}={v:.1f}" for k, v in sorted(busy.items())))
    print(f"\n{'model':13} {'cv acc':>7} {'sec':>6}  params")
    for r in results[:8]:
        print(f"{r['model']:13} {r['cv_accuracy']:7.4f} {r['seconds']:6.2f}  {r['params']}")
    best = results[0]
    model = make(best["model"], grid[best["id"]][1]).fit(Xtr, ytr)
    test = model.score(Xte, yte)
    print(f"\nbest: {best['model']} {best['params']} -> held-out test accuracy {test:.4f}")
    print(f"RESULT settings={len(results)}/{len(grid)} ranks={size} schedule={args.schedule} "
          f"time={elapsed:.2f} best_cv={best['cv_accuracy']:.4f} test={test:.4f}")
    print(f"all results: {os.path.abspath(args.out)}")
