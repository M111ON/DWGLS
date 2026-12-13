#!/usr/bin/env python3
"""Use the address as an index: bucket load and ordering locality.

Two questions that decide how to deploy it:
  1. bucket = one cell. How deep is the worst collision chain, and how does it
     compare with a uniform hash at the same capacity?
  2. does sorting blocks by address give a space-filling walk (small step
     between neighbours), i.e. cache-friendly traversal?

Run: python epic_sphere_block.py
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode_pair
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
N_LAT, N_LON = 81, 256          # square cells at the equator (see epic_sphere_chart)
SAMPLE = 200_000

reader = GGUFReader(PATH)
big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
f = tensor_array(big).ravel()
f = f[: f.size - f.size % 3].reshape(-1, 3)
rng = np.random.default_rng(9)
f = f[rng.choice(len(f), SAMPLE, replace=False)]
nrm = np.linalg.norm(f, axis=1)
v = f[nrm > 1e-12] / nrm[nrm > 1e-12, None]
N = len(v)
rnd = rng.normal(size=v.shape)
rnd /= np.linalg.norm(rnd, axis=1, keepdims=True)


def loads(dirs, n_lat, n_lon):
    idx = encode_pair(dirs, n_lat=n_lat, n_lon=n_lon)
    c = np.bincount(idx, minlength=n_lat * n_lon)
    return c[c > 0]


def step_stats(dirs, n_lat, n_lon):
    idx = encode_pair(dirs, n_lat=n_lat, n_lon=n_lon)
    order = np.argsort(idx, kind="stable")
    d = dirs[order]
    step = np.arccos(np.clip(np.sum(d[1:] * d[:-1], axis=1), -1, 1))
    sh = rng.permutation(N)
    ds = dirs[sh]
    step_r = np.arccos(np.clip(np.sum(ds[1:] * ds[:-1], axis=1), -1, 1))
    return np.degrees(step.mean()), np.degrees(step_r.mean())


print(f"tensor: {big.name}  {N} directions  chart {N_LAT}x{N_LON} "
      f"= {N_LAT * N_LON} cells")
print()
print(f"{'scale':>5} {'cells':>9} {'load':>6} {'max real':>8} {'max rand':>8} "
      f"{'chain>0':>8}")
for s in (1, 2, 4, 10):
    nlat, nlon = N_LAT * s, N_LON * s
    lr, lq = loads(v, nlat, nlon), loads(rnd, nlat, nlon)
    cells = nlat * nlon
    print(f"{s:>5} {cells:>9} {N / cells:>6.2f} {lr.max():>8} {lq.max():>8} "
          f"{1 - lr.size / N:>8.3f}")

print()
mr, mq = step_stats(v, N_LAT, N_LON)
print(f"ordering locality (mean step between consecutive blocks)")
print(f"  sorted by address : {mr:.3f} deg")
print(f"  shuffled          : {mq:.3f} deg")
print(f"  ratio             : {mq / mr:.2f}x smaller for address order")
