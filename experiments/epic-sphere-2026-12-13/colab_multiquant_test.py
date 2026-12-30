#!/usr/bin/env python3
"""Same-source multi-quant test, meant to run on a Colab GPU.

The one test that separates quantization from tensor identity: take ONE model
published at several quant levels, run the same tensor, and report the two axes
apart.

  D (distribution): chi2/df, chi2/n, Cramer's V, KL = log2(20736) - H
  S (spatial)     : Laplacian band energies and band1 after a shuffle

Run:
  python colab_multiquant_test.py --q4 a-Q4_K_M.gguf --q8 a-Q8_0.gguf --f16 a-f16.gguf \
      [--tensor blk.0.ffn_up] [--out results.json]
"""
import argparse
import json
import sys

import numpy as np

NCELL = 20736
NLAT = NLON = 144
LOG2K = float(np.log2(NCELL))


def encode(D):
    x, y, z = D[:, 0], D[:, 1], D[:, 2]
    iz = np.minimum((((1.0 - z) * 0.5) * NLAT).astype(np.int64), NLAT - 1)
    phi = np.arctan2(y, x)
    ip = np.minimum(((phi + np.pi) / (2 * np.pi) * NLON).astype(np.int64), NLON - 1)
    return iz * NLON + ip


def directions(W):
    f = np.asarray(W, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    nrm = np.linalg.norm(f, axis=1)
    k = nrm > 1e-12
    return f[k] / nrm[k, None]


def dist_axis(D):
    idx = encode(D)
    cnt = np.bincount(idx, minlength=NCELL).astype(float)
    n, df = len(D), NCELL - 1
    e = n / NCELL
    chi2 = ((cnt - e) ** 2 / e).sum() / df
    p = cnt / n
    nz = p > 0
    H = float(-(p[nz] * np.log2(p[nz])).sum())
    return dict(n=n, chi2_df=float(chi2), chi2_over_n=float(df * (chi2 - 1) / n),
                cramers_v=float(np.sqrt(max(chi2, 1e-12) / n)), kl=float(LOG2K - H),
                H=H, occupied=int(nz.sum()), dmax=float(cnt.max()))


def blur_wrap(a):
    k = np.array([1.0, 2.0, 1.0]) / 4.0
    a = np.apply_along_axis(lambda r: np.convolve(np.r_[r[-1], r, r[0]], k, "valid"), 1, a)
    a = np.apply_along_axis(lambda r: np.convolve(np.r_[r[-1], r, r[0]], k, "valid"), 0, a)
    return a


def upsample(a, shape):
    r = np.repeat(np.repeat(a, 2, 0), 2, 1)
    return r[: shape[0], : shape[1]]


def pyramid(A):
    G = [A]
    while G[-1].shape[0] % 2 == 0 and G[-1].shape[1] % 2 == 0:
        G.append(blur_wrap(G[-1])[::2, ::2])
    L = [G[i] - upsample(G[i + 1], G[i].shape) for i in range(len(G) - 1)]
    L.append(G[-1])
    return L


def depth_map(W):
    flat = np.asarray(W, dtype=np.float64).ravel()
    flat = flat[: flat.size - flat.size % 3].reshape(-1, 3)
    nrm = np.linalg.norm(flat, axis=1)
    k = nrm > 1e-12
    idx = encode(flat[k] / nrm[k, None])
    cnt = np.bincount(idx, minlength=NCELL).astype(float)
    mag = np.bincount(idx, weights=nrm[k], minlength=NCELL)
    return np.where(cnt > 0, mag / np.maximum(cnt, 1), 0.0).reshape(NLAT, NLON)


def spatial_axis(W, seed=0):
    L = pyramid(depth_map(W))
    tot = sum((l ** 2).sum() for l in L)
    bands = [float(100 * (l ** 2).sum() / tot) for l in L]
    sh = np.asarray(W, dtype=np.float64).ravel().copy()
    np.random.default_rng(seed).shuffle(sh)
    L2 = pyramid(depth_map(sh.reshape(np.shape(W))))
    tot2 = sum((l ** 2).sum() for l in L2)
    b1_shuf = float(100 * (L2[1] ** 2).sum() / tot2)
    return dict(bands=bands, b1_shuf=b1_shuf,
                b1_ratio=float(bands[1] / b1_shuf) if b1_shuf else None)


def read_gguf(path, sub):
    from gguf import GGUFReader

    from epic_sphere_tensor import tensor_array     # repo helper, uploaded too
    r = GGUFReader(path)
    cands = [t for t in r.tensors if sub in t.name and len(t.shape) == 2]
    if not cands:
        raise KeyError(f"no 2D tensor matching {sub!r} in {path}")
    t = max(cands, key=lambda t: int(np.prod(t.shape)))
    return t.name, np.asarray(tensor_array(t), dtype=np.float32).reshape(
        tuple(int(x) for x in t.shape))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--q4", required=True)
    ap.add_argument("--q8", required=True)
    ap.add_argument("--f16", required=True)
    ap.add_argument("--tensor", default="blk.0.ffn_up")
    ap.add_argument("--out", default="multiquant_results.json")
    a = ap.parse_args()

    rows = []
    for level, path in (("Q4_K", a.q4), ("Q8", a.q8), ("F16", a.f16)):
        try:
            name, W = read_gguf(path, a.tensor)
        except Exception as e:  # noqa: BLE001
            rows.append(dict(level=level, path=path, error=str(e)))
            continue
        D = directions(W)
        row = dict(level=level, tensor=name, shape=list(W.shape))
        row.update(dist_axis(D))
        row.update(spatial_axis(W))
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)
    print(f"\nwrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
