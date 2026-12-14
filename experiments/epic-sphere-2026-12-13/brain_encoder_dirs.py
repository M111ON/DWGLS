#!/usr/bin/env python3
"""Direction occupancy of the universal-brain encoder weights in 20736.

Reads a safetensors checkpoint, turns every 2D tensor into directions (each
consecutive triple, normalized), bins them into the 20736-cell equal-area chart
and reports chi2/df, entropy and the max cell. A second pass removes the mean
vector, which separates "the weights lean one way" from "the chart is biased".

Run: python brain_encoder_dirs.py PATH.safetensors
"""
import sys

import numpy as np
from safetensors import safe_open

from epic_sphere_diag import stats

NMAX = 400_000


def dirs(a):
    f = np.asarray(a, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > NMAX:
        f = f[:NMAX]
    nrm = np.linalg.norm(f, axis=1)
    k = nrm > 1e-12
    return f[k] / nrm[k, None]


def main():
    path = sys.argv[1]
    rows = []
    with safe_open(path, framework="numpy") as f:
        keys = [k for k in f.keys() if len(f.get_slice(k).get_shape()) == 2]
        for k in keys:
            W = f.get_tensor(k)
            D = dirs(W)
            if len(D) < 1000:
                continue
            chi2, h, mx, occ = stats(D)
            mu = D.mean(0)
            Dc = D - mu
            nn = np.linalg.norm(Dc, axis=1)
            kk = nn > 1e-12
            chi2c, hc, _, _ = stats(Dc[kk] / nn[kk, None])
            rows.append((k, len(D), chi2, h, occ, chi2c))
    print(f"{path}\n  {len(rows)} 2D tensors, {sum(r[1] for r in rows)} directions\n")
    print(f"  {'tensor':<46} {'n':>8} {'chi2/df':>8} {'H':>7} {'used':>6} {'mean-removed':>13}")
    for k, n, c, h, o, cc in sorted(rows, key=lambda r: -r[2])[:12]:
        print(f"  {k[:46]:<46} {n:>8} {c:>8.3f} {h:>7.3f} {o:>6} {cc:>13.3f}")
    allc = np.array([r[2] for r in rows])
    allcc = np.array([r[5] for r in rows])
    print()
    print(f"  chi2/df  median {np.median(allc):.3f}  max {allc.max():.3f}")
    print(f"  after removing the mean vector: median {np.median(allcc):.3f}  max {allcc.max():.3f}")
    print("  uniform = 1.000, H max = 14.340 bits")


if __name__ == "__main__":
    main()
