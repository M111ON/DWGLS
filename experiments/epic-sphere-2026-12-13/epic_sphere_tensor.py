#!/usr/bin/env python3
"""Try the epic-sphere equal-area address map on a real GGUF model tensor.

The address map is 2 dof on S^2, so a high-dimensional tensor is first seen as
3D directions two honest ways:
  (a) triples: every 3 consecutive weights as one 3D vector
  (b) rows:    each row projected to its top-3 PCA direction
Then we ask how well the 20736-cell address space is used, versus what uniform
random directions of the same count would give.

Run: python epic_sphere_tensor.py [path.gguf] [--max-tensors N]
"""
import math
import sys

import numpy as np
import gguf
from gguf import GGUFReader

from epic_sphere_addr import N_CELL, encode, decode

DEFAULT = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
MAX_TRIPLES = 1_000_000
SVD_ROWS = 4096


def tensor_array(t):
    a = np.asarray(t.data)
    if a.dtype.kind == "f":
        return a
    try:
        return np.asarray(gguf.dequantize(a, t.tensor_type))
    except Exception:
        return None


def triples_of(a, cap=MAX_TRIPLES, rng=None):
    f = a.ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > cap:
        f = f[(rng or np.random.default_rng(0)).choice(len(f), cap, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def metrics(v, label):
    idx = encode(v)
    c = decode(idx)
    cos = np.clip(np.sum(v * c, axis=1), -1, 1)
    ang = np.degrees(np.arccos(cos))
    counts = np.bincount(idx, minlength=N_CELL)
    hit = counts[counts > 0]
    prob = hit / counts.sum()
    H = float(-(prob * np.log2(prob)).sum())
    rel = np.linalg.norm(v - c, axis=1)
    print(f"  {label:<20} n={len(v):7d} cells={hit.size:5d} "
          f"cov={hit.size / N_CELL:.3f} H={H:5.2f}/{math.log2(N_CELL):.2f} "
          f"maxcell={hit.max():5d} ang={ang.mean():.2f}/{ang.max():.2f}deg "
          f"rel_err={rel.mean():.4f}")


def main():
    path = DEFAULT
    max_tensors = 40
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        path = args.pop(0)
    if "--max-tensors" in args:
        max_tensors = int(args[args.index("--max-tensors") + 1])

    print(f"file: {path}")
    reader = GGUFReader(path)
    total = sum(int(np.prod(t.shape)) for t in reader.tensors)
    print(f"tensors: {len(reader.tensors)}  logical elements: {total}")
    print()

    big = max(reader.tensors, key=lambda t: int(np.prod(t.shape)))
    print(f"largest tensor: {big.name}  shape={tuple(int(d) for d in big.shape)} "
          f"type={big.tensor_type.name}")
    arr = tensor_array(big)
    if arr is None:
        print("  could not dequantize")
        return
    print(f"  as {arr.dtype} {arr.shape}  n={arr.size}")
    print()

    rng = np.random.default_rng(0)
    tri = triples_of(arr, rng=rng)
    print("(a) 3-weight windows as 3D vectors:")
    metrics(tri, "triples")
    rnd = rng.normal(size=tri.shape)
    rnd /= np.linalg.norm(rnd, axis=1, keepdims=True)
    metrics(rnd, "random baseline")
    print()

    m = arr.reshape(arr.shape[0], -1).astype(np.float64)
    if m.shape[0] > SVD_ROWS:
        m = m[rng.choice(m.shape[0], SVD_ROWS, replace=False)]
        print(f"(b) rows (subsampled to {SVD_ROWS}) -> top-3 PCA:")
    else:
        print("(b) rows -> top-3 PCA:")
    m = m - m.mean(axis=1, keepdims=True)
    _, s, vt = np.linalg.svd(m, full_matrices=False)
    evr = float((s[:3] ** 2).sum() / (s ** 2).sum())
    x3 = m @ vt[:3].T
    nrm = np.linalg.norm(x3, axis=1)
    metrics(x3[nrm > 1e-12] / nrm[nrm > 1e-12, None], "rows->PCA3")
    print(f"  explained variance of 3 dims = {evr:.4f}  "
          f"(address keeps 2 dof, {1 - evr:.4f} of variance is outside)")
    print()

    idx = encode(tri)
    print(f"bijection: {len(idx)} triples -> {np.unique(idx).size} distinct cells "
          f"({'unique' if np.unique(idx).size == len(idx) else 'COLLISIONS (birthday)'})")
    exp = N_CELL * (1 - (1 - 1 / N_CELL) ** len(idx))
    print(f"  uniform-random expectation would hit {exp:.0f} cells; "
          f"this tensor hits {np.unique(idx).size}")
    print()

    ratios, names = [], []
    for t in reader.tensors[:max_tensors]:
        a = tensor_array(t)
        if a is None or a.size < 300:
            continue
        v = triples_of(a, cap=200_000, rng=rng)
        obs = np.unique(encode(v)).size
        exp = N_CELL * (1 - (1 - 1 / N_CELL) ** len(v))
        ratios.append(obs / exp)
        names.append(t.name)
    r = np.array(ratios)
    print(f"aggregate over {len(r)} tensors: observed coverage / uniform "
          f"expectation = {r.mean():.4f}  min={r.min():.4f}  max={r.max():.4f}")
    order = np.argsort(r)
    print("  lowest :", [(names[i], round(float(r[i]), 3)) for i in order[:3]])
    print("  highest:", [(names[i], round(float(r[i]), 3)) for i in order[-3:]])
    print("  1.0 = real weight directions spread exactly like uniform random")


if __name__ == "__main__":
    main()
