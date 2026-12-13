#!/usr/bin/env python3
"""Compare equal-area cell charts on real tensor directions.

Every (n_lat, n_lon) with n_lat*n_lon = 20736 is equally perfect in area
(z is uniform). What changes is the cell shape (aspect) and the pole cap
radius (worst case error). Measure both on real Q8_0 weights.

Run: python epic_sphere_chart.py
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode_pair, decode_pair
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
SAMPLE = 200_000
CHARTS = [(144, 144), (162, 128), (128, 162), (81, 256), (256, 81),
          (192, 108), (108, 192)]

reader = GGUFReader(PATH)
big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
arr = tensor_array(big)
f = arr.ravel()
f = f[: f.size - f.size % 3].reshape(-1, 3)
rng = np.random.default_rng(5)
f = f[rng.choice(len(f), SAMPLE, replace=False)]
nrm = np.linalg.norm(f, axis=1)
v = f[nrm > 1e-12] / nrm[nrm > 1e-12, None]

print(f"tensor: {big.name}  {len(v)} directions")
print(f"{'chart':>10} {'cells':>7} {'mean_err':>9} {'max_err':>8} "
      f"{'aspect':>7} {'pole_cap':>8}")
for nlat, nlon in CHARTS:
    assert nlat * nlon == 20736, (nlat, nlon)
    idx = encode_pair(v, n_lat=nlat, n_lon=nlon)
    c = decode_pair(idx, n_lat=nlat, n_lon=nlon)
    ang = np.degrees(np.arccos(np.clip(np.sum(v * c, axis=1), -1, 1)))
    aspect = (2 / nlat) / (2 * math.pi / nlon)      # height / width at the equator
    pole = math.degrees(math.acos(1 - 1 / nlat))    # angular radius of the cap
    print(f"{nlat:>4}x{nlon:<5} {nlat * nlon:>7} {ang.mean():>9.4f} "
          f"{ang.max():>8.4f} {aspect:>7.3f} {pole:>8.3f}")

print()
print("aspect 1.0 = square cells at the equator; pole_cap = worst case error")
