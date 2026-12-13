#!/usr/bin/env python3
"""Quantization null: is the clumping just the quantizer lattice?

A quantized weight can only take L values, so a direction from 3 consecutive
values can only take ~L^3 forms. Compare with 20736 cells:

  Q8_0  L=256 -> 16.7M  (>> 20736)
  Q6_K  L=64  -> 262k   (~12x)
  Q4_K  L=16  -> 4096   (< 20736, cells must starve and pile up)

If that is the whole story, a Gaussian tensor quantized the same way should
show the same chi2/df as the real tensor. Anything the real tensor has above
the null is the part that is not quantization.

Run: python epic_sphere_quant_null.py [gguf]
"""
import math
import sys

import numpy as np
from gguf import GGUFReader

from epic_sphere_diag import stats, random_rotation, rot_stats
from epic_sphere_tensor import tensor_array

PATH = sys.argv[1] if len(sys.argv) > 1 else r"F:\model\qwen3-06b-base-q4km.gguf"
N = 200_000

# level count and block size of the GGUF quant formats we meet
Q = {
    "Q8_0": (256, 32),
    "Q6_K": (64, 256),
    "Q5_K": (32, 256),
    "Q4_K": (16, 256),
    "Q4_0": (16, 32),
}
# size of one sub-block that shares a scale (and a min) in the K-quants
SUB = {"Q8_0": 32, "Q6_K": 16, "Q5_K": 32, "Q4_K": 32, "Q4_0": 32}


def quantize(w, levels, block):
    """symmetric per-block rounding to `levels` values, like a GGUF block quant."""
    n = (len(w) // block) * block
    b = w[:n].reshape(-1, block).astype(np.float64)
    amax = np.abs(b).max(1, keepdims=True)
    top = max(levels // 2 - 1, 1)
    scale = np.where(amax > 0, amax / top, 1.0)
    return (np.clip(np.round(b / scale), -top, top) * scale).ravel()


def dirs(a, n, rng):
    f = np.asarray(a, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > n:
        f = f[rng.choice(len(f), n, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def main():
    reader = GGUFReader(PATH)
    rng = np.random.default_rng(5)
    by_type = {}
    for t in reader.tensors:
        name = getattr(t.tensor_type, "name", str(t.tensor_type))
        if name in Q and name not in by_type:
            by_type[name] = t
    print(f"{PATH}")
    print(f"  {'type':>6} {'L^3':>10} {'L^3/20736':>10} {'real':>8} {'gauss':>8} "
          f"{'perm':>8} {'real/perm':>9} {'real rot':>9} {'perm-sub':>8}")
    for name, t in by_type.items():
        levels, block = Q[name]
        w = np.asarray(tensor_array(t), dtype=np.float64).ravel()
        v = dirs(w, N, rng)
        real, _, _, _ = stats(v)
        rrot = rot_stats(v, rng, k=4)
        sigma = w.std()
        gauss = []
        for _ in range(4):
            g = rng.normal(0.0, sigma, size=min(len(w), 4_000_000))
            gauss.append(stats(dirs(quantize(g, levels, block), N, rng))[0])
        gauss = float(np.mean(gauss))
        perm = []
        for _ in range(4):
            perm.append(stats(dirs(w[rng.permutation(len(w))], N, rng))[0])
        perm = float(np.mean(perm))
        sub = SUB[name]
        nb = (len(w) // sub) * sub
        blk = w[:nb].reshape(-1, sub)
        subn = []
        for _ in range(4):
            idx = rng.random(blk.shape).argsort(1)
            subn.append(stats(dirs(np.take_along_axis(blk, idx, 1).ravel(), N, rng))[0])
        subn = float(np.mean(subn))
        lv3 = levels ** 3
        print(f"  {name:>6} {lv3:>10} {lv3 / 20736:>10.2f} {real:>8.3f} {gauss:>8.3f} "
              f"{perm:>8.3f} {real / perm:>9.2f} {subn:>8.3f} {rrot:>9.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

