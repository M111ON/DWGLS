#!/usr/bin/env python3
"""Bake maps from a tensor onto the 20736 chart, then a Laplacian pyramid.

The 3D idea: a low-res mesh plus baked maps (depth, normal, ...) carries the
detail of a high-res one. Here the "UV" is the equal-area 144x144 chart and the
baked maps are per-cell aggregates of the weights that land in each cell:
depth = mean |w|, density = count, normal = mean direction.

The Laplacian pyramid then splits each map into residual bands, exactly like
the outline extraction that was tried on images. Because the chart is a torus
both axes wrap, so the blur has no boundary artefact.

Run: python bake_pyramid.py PATH.safetensors [tensor-substring]
"""
import sys

import numpy as np
from safetensors import safe_open

from epic_sphere_diag import stats

NLAT = NLON = 144
NCELL = NLAT * NLON
LOG2K = float(np.log2(NLAT * NLON))


def encode(D):
    x, y, z = D[:, 0], D[:, 1], D[:, 2]
    iz = np.minimum((((1.0 - z) * 0.5) * NLAT).astype(np.int64), NLAT - 1)
    phi = np.arctan2(y, x)
    ip = np.minimum(((phi + np.pi) / (2 * np.pi) * NLON).astype(np.int64), NLON - 1)
    return iz * NLON + ip


def bake(W):
    """per-cell maps from a weight tensor."""
    f = np.asarray(W, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    nrm = np.linalg.norm(f, axis=1)
    k = nrm > 1e-12
    f, nrm = f[k], nrm[k]
    cell = encode(f / nrm[:, None])
    cnt = np.bincount(cell, minlength=NCELL).astype(np.float64)
    mag = np.bincount(cell, weights=np.abs(nrm), minlength=NCELL)
    depth = np.where(cnt > 0, mag / np.maximum(cnt, 1), 0.0).reshape(NLAT, NLON)
    dens = cnt.reshape(NLAT, NLON)
    return depth, dens


def blur_wrap(a):
    """binomial 1-2-1 blur, periodic on both axes (the chart is a torus)."""
    k = np.array([1.0, 2.0, 1.0]) / 4.0
    a = np.apply_along_axis(lambda r: np.convolve(np.r_[r[-1], r, r[0]], k, "valid"), 1, a)
    a = np.apply_along_axis(lambda r: np.convolve(np.r_[r[-1], r, r[0]], k, "valid"), 0, a)
    return a


def upsample(a, shape):
    r = np.repeat(np.repeat(a, 2, 0), 2, 1)
    return r[: shape[0], : shape[1]]


def laplacian_pyramid(A, levels=None):
    G = [A]
    while levels is None or len(G) < levels:
        if G[-1].shape[0] % 2 or G[-1].shape[1] % 2:
            break
        G.append(blur_wrap(G[-1])[::2, ::2])
    L = [G[i] - upsample(G[i + 1], G[i].shape) for i in range(len(G) - 1)]
    L.append(G[-1])
    return G, L


def load_tensor(path, sub):
    """read one 2D tensor from .safetensors or .gguf."""
    if path.lower().endswith(".gguf"):
        from gguf import GGUFReader

        from epic_sphere_tensor import tensor_array
        r = GGUFReader(path)
        cands = [t for t in r.tensors if sub in t.name and len(t.shape) == 2]
        t = max(cands, key=lambda t: int(np.prod(t.shape)))
        return t.name, np.asarray(tensor_array(t), dtype=np.float32)
    with safe_open(path, framework="numpy") as f:
        key = next(k for k in f.keys()
                   if sub in k and len(f.get_slice(k).get_shape()) == 2)
        return key, f.get_tensor(key)


JOBS = [
    (r"F:\model\model.safetensors", ["wq", "wv", "w1"]),
    (r"I:\models\Spark-X2.6-1.7B-GGUF\Spark-X2.6-1.7B-Q4_K_M.gguf",
     ["blk.0.attn_q", "blk.2.attn_qkv", "blk.0.ffn_up"]),
    (r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf", ["blk.0.attn_q", "blk.0.ffn_up"]),
    (r"F:\model\huihui-moe-1b-q4_k_m.gguf", ["blk.0.attn_q", "blk.0.ffn_up"]),
    (r"I:\models\nomic-embed-text-v2-moe.f16.gguf", ["blk.0.attn_q", "blk.0.ffn_up"]),
]


def _one(path, sub, ncap, rng):
    key, W = load_tensor(path, sub)
    depth, dens = bake(W)
    G, L = laplacian_pyramid(depth)
    tot = sum((l ** 2).sum() for l in L)
    bands = [100 * (l ** 2).sum() / tot for l in L]
    Wsh = np.asarray(W, dtype=np.float64).ravel().copy()
    rng.shuffle(Wsh)
    d2, _ = bake(Wsh.reshape(np.shape(W)))
    _, L2 = laplacian_pyramid(d2)
    tot2 = sum((l ** 2).sum() for l in L2)
    b1_shuf = 100 * (L2[1] ** 2).sum() / tot2
    f = np.asarray(W, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    nrm = np.linalg.norm(f, axis=1)
    k = nrm > 1e-12
    D = f[k] / nrm[k, None]
    if ncap and len(D) > ncap:
        D = D[rng.choice(len(D), ncap, replace=False)]
    chi2, h, mx, occ = stats(D)
    n, df = len(D), NCELL - 1
    return dict(name=key, shape=W.shape, n=n, chi2=chi2,
                dP=df * (chi2 - 1) / n, V=np.sqrt(max(chi2, 1e-12) / n),
                kl=LOG2K - h, occ=int((depth > 0).sum()), dmax=dens.max(),
                b0=bands[0], b1=bands[1], b1s=b1_shuf,
                b23=bands[2] + bands[3], bc=bands[4])


def _corr(rows, field):
    if len(rows) < 4:
        return float("nan")
    x = np.log10([r["chi2"] for r in rows])
    y = np.array([r[field] for r in rows])
    return float(np.corrcoef(x, y)[0, 1])


def batch():
    from epic_sphere_diag import stats  # noqa: F401  (used inside _one)
    for ncap in (None, 196608):
        rows = []
        rng = np.random.default_rng(11)
        for path, subs in JOBS:
            for sub in subs:
                try:
                    rows.append(_one(path, sub, ncap, rng))
                except (StopIteration, ValueError):
                    continue
        rows.sort(key=lambda r: -r["chi2"])
        print(f"\n  n_cap = {ncap or 'none'}")
        print(f"  {'tensor':<38} {'n':>7} {'chi2/df':>8} {'chi2/n':>7} {'V':>6} {'KL':>6} "
              f"{'b1':>6} {'b1 shuf':>7} {'dmax':>6}")
        for r in rows:
            print(f"  {r['name'][:38]:<38} {r['n']:>7} {r['chi2']:>8.2f} {r['dP']:>7.3f} "
                  f"{r['V']:>6.3f} {r['kl']:>6.4f} {r['b1']:>6.2f} {r['b1s']:>7.2f} "
                  f"{r['dmax']:>6.0f}")
        low = [r for r in rows if r["chi2"] < 20]
        print(f"  r(log chi2, b1) all {_corr(rows,'b1'):+.3f} | "
              f"low group only ({len(low)} pts) {_corr(low,'b1'):+.3f} | "
              f"r(log chi2, b1 shuf) {_corr(rows,'b1s'):+.3f}")
        print(f"  band1 kept after shuffling: "
              f"{np.mean([r['b1s'] / r['b1'] for r in rows]):.2f}x on average")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--batch":
        batch()
        return
    path = sys.argv[1]
    sub = sys.argv[2] if len(sys.argv) > 2 else "wq"
    key, W = load_tensor(path, sub)
    print(f"{path}\n  tensor {key} {W.shape}")

    depth, dens = bake(W)
    print(f"  baked depth map: {int((depth > 0).sum())}/{NCELL} cells, "
          f"occupied density min/median/max {dens[dens>0].min():.0f}/"
          f"{np.median(dens[dens>0]):.0f}/{dens.max():.0f}")

    for name, M in (("depth", depth), ("density", dens)):
        G, L = laplacian_pyramid(M)
        tot = sum((l ** 2).sum() for l in L)
        rec = L[-1]
        for l in reversed(L[:-1]):
            rec = upsample(rec, l.shape) + l
        err = np.abs(rec - M).max()
        sizes = " -> ".join(str(g.shape[0]) for g in G)
        print(f"\n  {name} pyramid {sizes}  (all sizes 2,3-smooth)")
        print(f"    reconstruction max error {err:.3e}")
        for i, l in enumerate(L[:-1]):
            e = 100 * (l ** 2).sum() / tot
            print(f"    band {i}: {G[i].shape[0]:>3}x{G[i].shape[1]:<3} energy {e:>6.2f}%")
        print(f"    coarse {G[-1].shape[0]:>3}x{G[-1].shape[1]:<3} energy "
              f"{100 * (L[-1] ** 2).sum() / tot:>6.2f}%")

    L = laplacian_pyramid(depth)[1][0]
    print("\n  finest residual of the depth map (the 'outline', 36x36 view):")
    v = np.abs(L)
    v = v.reshape(36, 4, 36, 4).mean((1, 3))
    v = v / v.max()
    ramp = " .:-=+*#%@"
    for row in v:
        print("    " + "".join(ramp[min(len(ramp) - 1, int(x * len(ramp)))] for x in row))


if __name__ == "__main__":
    main()
