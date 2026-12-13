#!/usr/bin/env python3
"""Where does the weight-direction clustering sit on the sphere?

At large scale the real directions collide ~2x more than uniform random, so
some cells are hot. This checks whether the heat is structured (a latitude or
longitude band) or just isotropic clumping.

Run: python epic_sphere_structure.py
"""
import math
import numpy as np
from gguf import GGUFReader

from epic_sphere_addr import encode
from epic_sphere_tensor import tensor_array

PATH = r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf"
S = 4                    # n = 576, cells = 331776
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


def analyse(v, label):
    idx = encode(v, n=N)
    zi, di = idx // N, idx % N
    out = [label, f"n={len(v)}"]
    mn = np.abs(v).min(axis=1)
    out.append(f"min|comp|={mn.mean():.3f} frac<1e-3={np.mean(mn < 1e-3):.3f}")
    for name, h in (("lat", zi), ("lon", di)):
        c = np.bincount(h, minlength=N).astype(float)
        e = c.mean()
        chi = ((c - e) ** 2 / e).sum() / (N - 1)
        top = np.argsort(c)[-3:][::-1]
        out.append(f"{name} chi2/df={chi:6.2f}")
        if name == "lat":
            zs = [1 - 2 * (i + 0.5) / N for i in top]
            out.append("hot z=" + ",".join(f"{z:+.2f}" for z in zs))
        else:
            ds = [(i + 0.5) / N * 360 - 180 for i in top]
            out.append("hot lon=" + ",".join(f"{d:+.0f}" for d in ds))
    print("  " + "  ".join(out))


print(f"tensor directions at s={S} (n={N}), sample {SAMPLE}")
print("chi2/df ~ 1 = uniform; > 1 = structured")
print()
for name in TENSORS:
    t = by_name.get(name)
    if t is None:
        continue
    a = tensor_array(t)
    if a is None:
        continue
    print(f"{name}  shape={tuple(int(d) for d in t.shape)}")
    analyse(dirs(a), "real  ")
    rnd = rng.normal(size=(SAMPLE, 3))
    analyse(rnd / np.linalg.norm(rnd, axis=1, keepdims=True), "random")
    print()
