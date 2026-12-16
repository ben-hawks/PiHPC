#!/usr/bin/env python3
"""plot.py snapshot.csv [out.png] - scatter plot of a star-cluster snapshot (needs matplotlib)."""
import sys

import matplotlib
matplotlib.use("Agg")  # no display needed: write a PNG file
import matplotlib.pyplot as plt
import numpy as np

src = sys.argv[1]
dst = sys.argv[2] if len(sys.argv) > 2 else src.rsplit(".", 1)[0] + ".png"
d = np.loadtxt(src, delimiter=",", skiprows=1)
fig, ax = plt.subplots(1, 2, figsize=(10, 5))
ax[0].scatter(d[:, 0], d[:, 1], s=0.5, c="k")
ax[0].set(xlim=(-3, 3), ylim=(-3, 3), xlabel="x", ylabel="y", title=f"{len(d)} stars", aspect="equal")
r = np.sqrt((d[:, :3] ** 2).sum(1))
ax[1].hist(r, bins=60, range=(0, 5))
ax[1].set(xlabel="radius", ylabel="stars", title="radial distribution")
fig.tight_layout()
fig.savefig(dst, dpi=100)
print("wrote", dst)
