#!/usr/bin/env python3
"""Does scaling the address space remove the birthday collisions?

Same real GGUF tensor, same fixed sample of 3-weight directions, only the
scale s changes: n = 144 s, cells = 20736 s^2.
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode, decode
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
SAMPLE = 50000

reader = GGUFReader(PATH)
big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
arr = tensor_array(big)
print(f"tensor: {big.name}  shape={tuple(int(d) for d in big.shape)}")
f = arr.ravel()
f = f[: f.size - f.size % 3].reshape(-1, 3)
rng = np.random.default_rng(3)
f = f[rng.choice(len(f), SAMPLE, replace=False)]
nrm = np.linalg.norm(f, axis=1)
v = f[nrm > 1e-12] / nrm[nrm > 1e-12, None]
N = len(v)
print(f"sample: {N} directions")
print()
print(f"{'s':>3} {'cells':>10} {'unique':>7} {'collisions':>10} {'expected':>9} "
      f"{'ratio':>6} {'max_err':>8}")
for s in (1, 2, 3, 4, 6, 10):
    n = 144 * s
    M = n * n
    idx = encode(v, n=n)
    u = np.unique(idx).size
    exp_unique = M * (1 - (1 - 1 / M) ** N)
    c = decode(idx, n=n)
    ang = np.degrees(np.arccos(np.clip(np.sum(v * c, axis=1), -1, 1)))
    print(f"{s:>3} {M:>10} {u:>7} {N - u:>10} {N - exp_unique:>9.0f} "
          f"{(N - u) / max(N - exp_unique, 1):>6.2f} {ang.max():>8.4f}")

print()
print("expected = birthday collisions for uniform random points")
print("ratio 1.0 = collisions are pure capacity, not structure in the weights")
