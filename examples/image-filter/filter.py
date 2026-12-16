#!/usr/bin/env python3
"""filter.py - parallel image processing with mpi4py + NumPy (domain decomposition).

A synthetic "microscope" image (generated, so nothing is downloaded) is split into
horizontal strips, one per MPI rank. Each rank smooths its strip with a Gaussian
blur and then finds edges with the Sobel operator. Both filters look at neighbouring
pixels, so before each pass every rank swaps a few "ghost" rows with the ranks above
and below - the same halo exchange used by weather and fluid codes.

usage: srun -n 4 python3 filter.py [--size 2048] [--blur-passes 4] [--out result]
writes <out>-input.pgm, <out>-blur.pgm, <out>-edges.pgm (view them with any image viewer)
"""
import argparse
import time

from mpi4py import MPI

import numpy as np

comm = MPI.COMM_WORLD
rank, size = comm.Get_rank(), comm.Get_size()
ap = argparse.ArgumentParser()
ap.add_argument("--size", type=int, default=2048, help="image is size x size pixels")
ap.add_argument("--blur-passes", type=int, default=4)
ap.add_argument("--out", default="result")
a = ap.parse_args()
H = W = a.size
G = 2  # ghost rows needed by the widest filter (5x5 Gaussian)

# --- my strip of rows -------------------------------------------------------------
counts = [H // size + (r < H % size) for r in range(size)]
y0 = sum(counts[:rank]); ny = counts[rank]
if ny < G:
    raise SystemExit("image too small for this many ranks")


def synthetic(y0, ny):
    """cells (bright discs) of random sizes on a gradient background, plus noise."""
    rng = np.random.default_rng(7)                     # same cells on every rank
    cells = rng.uniform([0, 0, 0.01], [1, 1, 0.05], size=(120, 3)) * [W, H, W]
    yy, xx = np.mgrid[y0:y0 + ny, 0:W].astype(np.float64)
    img = 0.2 + 0.2 * xx / W
    for cx, cy, r in cells:
        img += 0.6 * (((xx - cx) ** 2 + (yy - cy) ** 2) < r * r)
    noise = np.random.default_rng(1000 + rank).normal(0, 0.08, img.shape)  # per-strip noise
    return np.clip(img + noise, 0, 1)


def halo(strip):
    """return the strip with G ghost rows above and below (edge rows copied at the border)."""
    up = rank - 1 if rank > 0 else MPI.PROC_NULL
    down = rank + 1 if rank < size - 1 else MPI.PROC_NULL
    top = np.repeat(strip[:1], G, axis=0)        # defaults used at the image border
    bot = np.repeat(strip[-1:], G, axis=0)
    comm.Sendrecv(np.ascontiguousarray(strip[-G:]), dest=down, recvbuf=top, source=up)
    comm.Sendrecv(np.ascontiguousarray(strip[:G]), dest=up, recvbuf=bot, source=down)
    return np.vstack([top, strip, bot])


def pad_x(p):
    return np.pad(p, ((0, 0), (G, G)), mode="edge")


def gaussian(strip):
    k = np.array([1, 4, 6, 4, 1], float) / 16       # separable 5x5 binomial ~ Gaussian
    p = pad_x(halo(strip))
    rows = sum(k[i] * p[i:i + ny] for i in range(5))           # vertical pass
    return sum(k[j] * rows[:, j:j + W] for j in range(5))     # horizontal pass


def sobel(strip):
    p = pad_x(halo(strip))[G - 1:G + ny + 1, G - 1:G + W + 1]  # 1-pixel border is enough
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    return np.hypot(gx, gy)


def save(strip, name, norm=1.0):
    """gather all strips on rank 0 and write an 8-bit PGM image."""
    full = comm.gather(strip, root=0)
    if rank == 0:
        img = np.vstack(full)
        px = np.clip(img / norm * 255, 0, 255).astype(np.uint8)
        with open(f"{a.out}-{name}.pgm", "wb") as f:
            f.write(b"P5\n%d %d\n255\n" % (W, H))
            f.write(px.tobytes())
        return img
    return None


img = synthetic(y0, ny)
comm.Barrier()
t0 = MPI.Wtime()
blur = img
for _ in range(a.blur_passes):
    blur = gaussian(blur)
t1 = MPI.Wtime()
edges = sobel(blur)
t2 = MPI.Wtime()

emax = comm.allreduce(float(edges.max()), op=MPI.MAX)
noise_in = comm.allreduce(float(np.std(np.diff(img, axis=1))), op=MPI.SUM) / size
noise_out = comm.allreduce(float(np.std(np.diff(blur, axis=1))), op=MPI.SUM) / size
save(img, "input")
save(blur, "blur")
full_edges = save(edges, "edges", norm=emax)
# fraction of "edge" pixels: cell outlines should be a small, non-zero fraction
frac = None
if rank == 0:
    frac = float((full_edges > 0.3 * emax).mean())
    print(f"filter: {W}x{H} image, {size} ranks (strips of ~{H // size} rows), "
          f"{a.blur_passes} blur passes")
    print(f"blur {t1 - t0:.3f} s, sobel {t2 - t1:.3f} s; pixel-to-pixel noise {noise_in:.4f} -> "
          f"{noise_out:.4f}; edge pixels {100 * frac:.2f}%")
    print(f"RESULT size={W} ranks={size} time={t2 - t0:.3f} noise_in={noise_in:.4f} "
          f"noise_out={noise_out:.4f} edge_fraction={frac:.4f}")
    print(f"images: {a.out}-input.pgm {a.out}-blur.pgm {a.out}-edges.pgm")
