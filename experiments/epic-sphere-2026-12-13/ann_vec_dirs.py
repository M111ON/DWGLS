#!/usr/bin/env python3
"""Directions of real ANN embeddings in the 20736 address.

Reads an ann_index.jsonl (one {"vec": [...], "dim": D} per line), takes every
consecutive triple of every vector, normalizes it to a direction, and bins it
into the 20736-cell equal-area chart (z = cos 2a uniform in 144 bands, azimuth
in 144 sectors).

Reported against a uniform null: chi^2/df, entropy, max cell, occupied cells.
A second null shuffles all components before making the triples, so it keeps
the marginal distribution but destroys the within-vector structure.

Run: python ann_vec_dirs.py PATH.jsonl [max_vectors]
"""
import json
import sys

import numpy as np

NCELL = 20736
NLAT = 144
NLON = 144


def bin_dirs(D):
    """D: (n,3) unit vectors -> cell ids 0..20735 (equal-area z chart)."""
    x, y, z = D[:, 0], D[:, 1], D[:, 2]
    iz = np.minimum((((1.0 - z) * 0.5) * NLAT).astype(np.int64), NLAT - 1)
    phi = np.arctan2(y, x)                       # [-pi, pi]
    ip = np.minimum(((phi + np.pi) / (2 * np.pi) * NLON).astype(np.int64), NLON - 1)
    return iz * NLON + ip


def stats(D, label):
    n = len(D)
    cell = bin_dirs(D)
    cnt = np.bincount(cell, minlength=NCELL).astype(np.float64)
    e = n / NCELL
    chi2 = float(((cnt - e) ** 2 / e).sum())
    df = NCELL - 1
    p = cnt / n
    nz = p > 0
    H = float(-(p[nz] * np.log2(p[nz])).sum())
    print(f"  {label:<28} n {n:>8}  chi2/df {chi2/df:>7.3f}  H {H:>7.3f} / "
          f"{np.log2(NCELL):.3f} bits  max/e {cnt.max()/e:>6.2f}  "
          f"occupied {int(nz.sum()):>6}/{NCELL}  ({100*nz.sum()/NCELL:.1f}%)")
    return chi2 / df


def load(path, limit):
    if path.lower().endswith(".npy"):
        V = np.load(path, mmap_mode="r")
        V = np.array(V[:min(limit, len(V))], dtype=np.float64)
        return V
    vecs, dims = [], set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            if len(vecs) >= limit:
                break
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            v = o.get("vec")
            if not v:
                continue
            vecs.append(v)
            dims.add(o.get("dim") or len(v))
    return np.array(vecs, dtype=np.float64)


def main():
    path = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10 ** 9
    V = load(path, limit)
    n, d = V.shape
    print(f"{path}\n  {n} vectors, dim {d}")

    d3 = (d // 3) * 3
    tri = V[:, :d3].reshape(n, d3 // 3, 3)
    nrm = np.linalg.norm(tri, axis=2)
    keep = nrm > 1e-12
    D = tri[keep] / nrm[keep][:, None]
    print(f"  {len(D)} triples ({d3//3} per vector), "
          f"{100*(1-keep.mean()):.3f}% skipped as zero")
    print()
    print("  20736-cell occupancy of the directions:")
    r = stats(D, "real embeddings")
    rng = np.random.default_rng(7)
    G = rng.standard_normal(D.shape)
    G /= np.linalg.norm(G, axis=1, keepdims=True)
    stats(G, "null: gaussian")
    Sh = V[:, :d3].ravel().copy()
    rng.shuffle(Sh)
    tri2 = Sh.reshape(-1, 3)
    nrm2 = np.linalg.norm(tri2, axis=1)
    k2 = nrm2 > 1e-12
    stats(tri2[k2] / nrm2[k2][:, None], "null: shuffled components")
    mu = V.mean(0)
    Vc = V - mu
    tri3 = Vc[:, :d3].reshape(n, d3 // 3, 3)
    nrm3 = np.linalg.norm(tri3, axis=2)
    k3 = nrm3 > 1e-12
    stats(tri3[k3] / nrm3[k3][:, None], "real, mean removed")
    print()
    print(f"  uniform would be chi2/df ~ 1.000, H = {np.log2(NCELL):.3f} bits")


if __name__ == "__main__":
    main()
