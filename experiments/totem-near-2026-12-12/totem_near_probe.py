#!/usr/bin/env python3
"""Totem proximity probe - how near does a pinned totem stay to its embedded item?

Question (owner): if a totem is pinned for an embedded item, how do we keep it
near the item? "Near" is measured in HOPS on the bucket graph (a hop between
buckets is one O(dim) lookup regardless of geometric distance), never Euclidean.

Data (real): memcore anchor table (64 x 768) + Scifact doc embeddings (768-d).
Strategies compared before/after churn:
  fixed     - totem stays at the bucket assigned at t0
  reroute   - totem follows the item's current bucket (detection cost measured)
  centroid  - totem at the majority bucket of the item's k nearest neighbours
  coarse    - routing on 256-d, rescoring on 768-d (does the coarse bucket match?)
"""
import argparse
import json
import os
import struct
import sys

import numpy as np

HDR = struct.Struct("<5I")


def load_anchors(path):
    with open(path, "rb") as f:
        raw = f.read()
    magic, K, dim, ntr, cks = HDR.unpack_from(raw, 0)
    if magic != 0x414E4352:
        sys.exit(f"bad anchor magic {magic:#x}")
    C = np.frombuffer(raw, dtype="<f4", count=K * dim, offset=HDR.size).reshape(K, dim).astype(np.float64)
    return C / (np.linalg.norm(C, axis=1, keepdims=True) + 1e-12), K, dim, ntr


def load_docs(f32_path, dim, n):
    raw = np.fromfile(f32_path, dtype=np.float32)
    v = raw[: n * dim].reshape(n, dim).astype(np.float64)
    return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-12)


def assign(X, C):
    return np.argmax(X @ C.T, axis=1)


def bucket_graph(C, k):
    S = C @ C.T
    np.fill_diagonal(S, -np.inf)
    K = len(C)
    adj = np.zeros((K, K), dtype=bool)
    for i in range(K):
        for j in np.argsort(S[i])[::-1][:k]:
            adj[i, j] = adj[j, i] = True
    # BFS all pairs
    D = np.full((K, K), 10**6, dtype=int)
    for s in range(K):
        D[s, s] = 0
        frontier, d = [s], 0
        while frontier:
            d += 1
            nxt = []
            for u in frontier:
                for v in np.nonzero(adj[u])[0]:
                    if D[s, v] > d:
                        D[s, v] = d
                        nxt.append(int(v))
            frontier = nxt
    return D, adj


def hops(D, a, b):
    return D[a, b]


def stats(x):
    x = np.asarray(x)
    return f"mean {x.mean():.2f}  p95 {np.percentile(x, 95):.0f}  max {x.max()}"


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, "..", ".."))
    ap.add_argument("--anchors", default=r"I:\tools\ann\data\memcore\kv_anchors.bin")
    ap.add_argument("--f32", default=os.path.join(root, "experiments", "ann-vs-spanning-2026-12-10", "build", "docs.f32"))
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--k", type=int, default=6)
    ap.add_argument("--sigmas", default="0.02,0.05,0.10")
    ap.add_argument("--dup", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)

    C, K, dim, ntr = load_anchors(args.anchors)
    X = load_docs(args.f32, dim, args.n)
    D, adj = bucket_graph(C, args.k)
    print(f"anchors K {K} dim {dim} ntrained {ntr}   docs {len(X)}   bucket graph k {args.k}")

    b0 = assign(X, C)
    d_self = X @ C.T
    margin = np.sort(d_self, axis=1)[:, -1] - np.sort(d_self, axis=1)[:, -2]
    print(f"assign margin (best - 2nd)  mean {margin.mean():.3f}  p5 {np.percentile(margin, 5):.3f}")

    # neighbour majority totem at t0
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    nn = np.argsort(S, axis=1)[:, ::-1][:, : args.dup]
    maj = np.array([np.bincount(b0[r], minlength=K).argmax() for r in nn])
    print(f"t0  fixed-totem hops {stats(hops(D, b0, b0))}   centroid-totem hops {stats(hops(D, maj, b0))}")

    # coarse (256-d) routing vs fine (768-d)
    Cn, Xn = C[:, :256] / (np.linalg.norm(C[:, :256], axis=1, keepdims=True) + 1e-12), X[:, :256] / (
        np.linalg.norm(X[:, :256], axis=1, keepdims=True) + 1e-12)
    bc = assign(Xn, Cn)
    print(f"coarse 256-d bucket == fine 768-d bucket: {(bc == b0).mean() * 100:.1f}%   "
          f"hops(coarse, fine) {stats(hops(D, bc, b0))}")

    for sigma in [float(s) for s in args.sigmas.split(",")]:
        Xnz = X + sigma * rng.standard_normal(X.shape) / np.sqrt(dim)
        Xnz /= np.linalg.norm(Xnz, axis=1, keepdims=True)
        b1 = assign(Xnz, C)
        changed = b0 != b1
        # detection by stored-vector distance: can a threshold catch every bucket change?
        dist = np.linalg.norm(X - Xnz, axis=1)
        dmin_changed = dist[changed].min() if changed.any() else np.inf
        dmax_same = dist[~changed].max() if (~changed).any() else 0.0
        # centroid totem refreshed on the noisy items
        Sn = Xnz @ Xnz.T
        np.fill_diagonal(Sn, -np.inf)
        nn2 = np.argsort(Sn, axis=1)[:, ::-1][:, : args.dup]
        maj1 = np.array([np.bincount(b1[r], minlength=K).argmax() for r in nn2])
        print(f"\n-- drift sigma {sigma}")
        print(f"   bucket changed        {changed.mean() * 100:.1f}%")
        print(f"   fixed-totem hops      {stats(hops(D, b0, b1))}")
        print(f"   centroid-totem hops   {stats(hops(D, maj1, b1))}")
        print(f"   reroute hops          {stats(hops(D, b1, b1))}  (needs detection)")
        print(f"   detect by distance:   min|dx| when changed {dmin_changed:.4f}  max|dx| when same {dmax_same:.4f}"
              f"  -> separable {dmin_changed > dmax_same}")

    # anchor retrain: one Lloyd step
    C1 = np.zeros_like(C)
    for j in range(K):
        m = b0 == j
        if m.any():
            C1[j] = X[m].mean(axis=0)
    C1 /= np.linalg.norm(C1, axis=1, keepdims=True) + 1e-12
    b2 = assign(X, C1)
    D2, _ = bucket_graph(C1, args.k)
    changed = b0 != b2
    print(f"\n-- anchor retrain (1 Lloyd step)")
    print(f"   bucket changed        {changed.mean() * 100:.1f}%")
    print(f"   fixed-totem hops (new graph) {stats(hops(D2, b0, b2))}")

    # sanity: hop distances are symmetric and the graph is connected
    print(f"\ngraph connected: {(D < 10**6).all()}   diameter {D[D < 10**6].max()}")


if __name__ == "__main__":
    main()
