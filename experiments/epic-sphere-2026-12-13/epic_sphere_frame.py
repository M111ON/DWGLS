#!/usr/bin/env python3
"""Is the weight-direction clustering only axis alignment?

Three measurements per tensor, at s=4 (n=576):
  base    : as is
  no-near : drop triples with min|component| < 1e-3 (2% of them)
  rotated : apply one random rotation to the whole cloud

If base >> 1 but no-near and rotated are ~1, the structure was the coordinate
axes (sparsity), not a shape in the weights.

Run: python epic_sphere_frame.py
"""
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
S = 4
N = 144 * S
SAMPLE = 200_000
TENSORS = ["token_embd.weight", "blk.0.ffn_up.weight", "blk.0.attn_v.weight"]

reader = GGUFReader(PATH)
by_name = {t.name: t for t in reader.tensors}
rng = np.random.default_rng(11)


def dirs(arr):
    f = arr.ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > SAMPLE:
        f = f[rng.choice(len(f), SAMPLE, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def chi2_pair(v):
    idx = encode(v, n=N)
    zi, di = idx // N, idx % N
    out = []
    for h in (zi, di):
        c = np.bincount(h, minlength=N).astype(float)
        e = c.mean()
        out.append(((c - e) ** 2 / e).sum() / (N - 1))
    return out


print(f"s={S} (n={N} per axis), sample {SAMPLE}, chi2/df reported as lat/lon")
print()
for name in TENSORS:
    t = by_name.get(name)
    if t is None:
        continue
    v = dirs(tensor_array(t))
    base = chi2_pair(v)
    mn = np.abs(v).min(axis=1)
    keep = mn >= 1e-3
    no_near = chi2_pair(v[keep])
    R = np.linalg.qr(rng.normal(size=(3, 3)))[0]
    rot = chi2_pair(v @ R.T)
    print(f"{name}  shape={tuple(int(d) for d in t.shape)}")
    print(f"  base      lat/lon = {base[0]:6.2f}/{base[1]:6.2f}")
    print(f"  no-near   lat/lon = {no_near[0]:6.2f}/{no_near[1]:6.2f}   "
          f"(dropped {100 * (1 - keep.mean()):.2f}%)")
    print(f"  rotated   lat/lon = {rot[0]:6.2f}/{rot[1]:6.2f}")
    print()
