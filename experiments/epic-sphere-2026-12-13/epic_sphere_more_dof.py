#!/usr/bin/env python3
"""What does more than 2 dof buy?

Three different things hide behind "more dof", and they are not equal:

  (a) more address space : k cells -> 20736^k slots. Fewer collisions, but the
      address costs k*log2(20736) bits, which is never below log2(N).
  (b) refinement         : subdivide the current cell again. Error falls, but at
      the pole only as 1/sqrt(cells) because the cell is a cap.
  (c) independent axis   : add a second quantity (roll, magnitude) instead of
      more resolution. Only pays if that quantity is structured.

Run: python epic_sphere_more_dof.py
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode_pair
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
N_LAT, N_LON = 81, 256
CELLS = N_LAT * N_LON
BITS_PER_CELL = math.log2(CELLS)
SAMPLE = 200_000

reader = GGUFReader(PATH)
big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
f = tensor_array(big).ravel()
f = f[: f.size - f.size % 12].reshape(-1, 3)
rng = np.random.default_rng(9)
f = f[rng.choice(len(f), SAMPLE // 4, replace=False)]
nrm = np.linalg.norm(f, axis=1)
v = f[nrm > 1e-12] / nrm[nrm > 1e-12, None]
N = len(v)

print(f"tensor: {big.name}  {N} directions  chart {N_LAT}x{N_LON}")
print()

# ---------------------------------------------------------------- (a)
print("(a) address bits vs a flat index  (k cells, bits = k*log2(20736))")
print(f"{'N items':>12} {'k':>2} {'address bits':>13} {'flat log2 N':>12} {'excess':>7}")
for items in (50_000, 1_000_000, 100_000_000, 1_000_000_000):
    k = math.ceil(math.log2(items) / BITS_PER_CELL)
    bits = k * BITS_PER_CELL
    print(f"{items:>12} {k:>2} {bits:>13.2f} {math.log2(items):>12.2f} "
          f"{bits - math.log2(items):>7.2f}")
print("  -> more cells never beats a flat index; it only adds structure")
print()

# ---------------------------------------------------------------- (b)
print("(b) refinement: subdivide the cell, measure the angular error")
z = np.clip(v[:, 2], -1, 1)
delta = np.arctan2(v[:, 1], v[:, 0])
z0, z1, d0, d1 = -1.0, 1.0, -math.pi, math.pi
for level in range(1, 5):
    zi = np.clip(np.floor((z - z0) / (z1 - z0) * N_LAT).astype(int), 0, N_LAT - 1)
    di = np.clip(np.floor((delta - d0) / (d1 - d0) * N_LON).astype(int), 0, N_LON - 1)
    hz, hd = (z1 - z0) / N_LAT, (d1 - d0) / N_LON
    zc = z0 + (zi + 0.5) * hz
    dc = d0 + (di + 0.5) * hd
    r = np.sqrt(np.clip(1 - zc * zc, 0, None))
    c = np.stack([r * np.cos(dc), r * np.sin(dc), zc], axis=-1)
    err = np.degrees(np.arccos(np.clip(np.sum(v * c, axis=1), -1, 1)))
    z0, z1 = z0 + zi * hz, z0 + (zi + 1) * hz
    d0, d1 = d0 + di * hd, d0 + (di + 1) * hd
    print(f"  level {level}: cells {CELLS ** level:>18}  mean {err.mean():8.5f} deg"
          f"  max {err.max():8.5f} deg")

print()

# ---------------------------------------------------------------- (c)
print("(c) independent axis: chain depth when k triples share one block address")
print(f"{'k':>2} {'blocks':>8} {'max chain':>10} {'chain>1':>8} {'step tuple':>11} "
      f"{'step coarse':>12} {'step shuffled':>13}")
for k in (1, 2, 3, 4):
    nb = N // k
    blocks = v[: nb * k].reshape(nb, k, 3)
    mean_dir = blocks.mean(axis=1)
    nrm2 = np.linalg.norm(mean_dir, axis=1)
    mean_dir = mean_dir[nrm2 > 1e-12] / nrm2[nrm2 > 1e-12, None]
    addr = encode_pair(blocks.reshape(-1, 3), n_lat=N_LAT, n_lon=N_LON).reshape(nb, k)
    _, counts = np.unique(addr, axis=0, return_counts=True)

    def step(order):
        d = mean_dir[order]
        return np.degrees(np.arccos(np.clip(np.sum(d[1:] * d[:-1], axis=1), -1, 1))).mean()

    sh = rng.permutation(len(mean_dir))
    print(f"{k:>2} {nb:>8} {counts.max():>10} {(counts > 1).mean():>8.3f} "
          f"{step(np.lexsort(addr.T[::-1])):>11.3f} "
          f"{step(np.argsort(addr[:, 0], kind='stable')):>12.3f} {step(sh):>13.3f}")

print()
print("(c2) block address from the block's OWN mean direction")
print(f"{'k':>2} {'blocks':>8} {'max chain':>10} {'step sorted':>12} {'step shuffled':>13}")
for k in (1, 2, 3, 4):
    nb = N // k
    blocks = v[: nb * k].reshape(nb, k, 3)
    mean_dir = blocks.mean(axis=1)
    nrm2 = np.linalg.norm(mean_dir, axis=1)
    mean_dir = mean_dir[nrm2 > 1e-12] / nrm2[nrm2 > 1e-12, None]
    idx = encode_pair(mean_dir, n_lat=N_LAT, n_lon=N_LON)
    c = np.bincount(idx, minlength=CELLS)
    order = np.argsort(idx, kind="stable")
    d = mean_dir[order]
    st = np.degrees(np.arccos(np.clip(np.sum(d[1:] * d[:-1], axis=1), -1, 1))).mean()
    sh = rng.permutation(len(mean_dir))
    ds = mean_dir[sh]
    str_ = np.degrees(np.arccos(np.clip(np.sum(ds[1:] * ds[:-1], axis=1), -1, 1))).mean()
    print(f"{k:>2} {nb:>8} {c.max():>10} {st:>12.3f} {str_:>13.3f}")
