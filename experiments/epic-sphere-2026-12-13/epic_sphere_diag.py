#!/usr/bin/env python3
"""Tensor health check on the 20736 address: is this tensor's direction set
uniform, axis-aligned, or structured in a rotation-invariant way?

The only use of the epic-sphere address that has a real consumer today. Any
tensor tool can call it.

  chi2/df   ~ 1  -> uniform over S^2
  chi2/df >> 1  -> clumped. Compare with the same sample after a random rotation:
                   drops -> axis-aligned (sparsity in the index frame)
                   stays -> real structure in the directions themselves

Run:
  python epic_sphere_diag.py --selftest
  python epic_sphere_diag.py F:/model/Qwen3-Embedding-0.6B-Q8_0.gguf
  python epic_sphere_diag.py <gguf> token_embd 500000
"""
import math
import sys

import numpy as np

from epic_sphere_addr import encode_pair, N_CELL

MAX_CELL = N_CELL


def sample_directions(a, n, rng):
    f = np.asarray(a, dtype=np.float64).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > n:
        f = f[rng.choice(len(f), n, replace=False)]
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def random_rotation(rng):
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def stats(v):
    idx = encode_pair(v, n_lat=144, n_lon=144)
    counts = np.bincount(idx, minlength=MAX_CELL).astype(float)
    exp = len(v) / MAX_CELL
    chi2 = ((counts - exp) ** 2 / exp).sum() / (MAX_CELL - 1)
    p = counts / counts.sum()
    nz = p > 0
    h = -(p[nz] * np.log2(p[nz])).sum()
    return chi2, h, counts.max(), (counts > 0).sum()


def rot_stats(v, rng, k=8):
    """mean chi2/df over k random rotations = the rotation-invariant part."""
    out = []
    for _ in range(k):
        out.append(stats(v @ random_rotation(rng).T)[0])
    return float(np.mean(out))


def verdict(base, rot):
    if base < 1.5 and rot < 1.5:
        return "uniform"
    if base > 1.5 and rot < 0.6 * base:
        return "axis-aligned (frame-dependent)"
    return "structured (rotation invariant)"


def selftest():
    rng = np.random.default_rng(0)
    n = 200_000
    q = rng.normal(size=(n, 3))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    b, h, mx, hit = stats(q)
    r = rot_stats(q, rng)
    print(f"  uniform random      chi2/df {b:7.3f}  rot-mean {r:7.3f}  -> {verdict(b, r)}")
    ok1 = verdict(b, r) == "uniform"

    # a thin equatorial band: clumped only because of the frame's z axis
    az = rng.uniform(0, 2 * math.pi, n)
    zz = rng.normal(0, 0.01, n)
    rr = np.sqrt(np.clip(1 - zz * zz, 0, None))
    band = np.stack([rr * np.cos(az), rr * np.sin(az), zz], -1)
    band /= np.linalg.norm(band, axis=1, keepdims=True)
    b2, _, _, _ = stats(band)
    r2 = rot_stats(band, rng)
    print(f"  great circle        chi2/df {b2:7.3f}  rot-mean {r2:7.3f}  -> {verdict(b2, r2)}")
    ok2 = verdict(b2, r2) != "uniform"

    # rotation-invariant clustering: bunched around 20 directions
    c = rng.normal(size=(20, 3))
    c /= np.linalg.norm(c, axis=1, keepdims=True)
    pick = rng.integers(0, 20, n)
    s = c[pick] + 0.25 * rng.normal(size=(n, 3))
    s /= np.linalg.norm(s, axis=1, keepdims=True)
    b3, _, _, _ = stats(s)
    r3 = rot_stats(s, rng)
    print(f"  clustered (true)    chi2/df {b3:7.3f}  rot-mean {r3:7.3f}  -> {verdict(b3, r3)}")
    ok3 = verdict(b3, r3) == "structured (rotation invariant)"

    print(f"  selftest {'PASS' if ok1 and ok2 and ok3 else 'FAIL'} "
          f"(uniform {ok1}, axis-aligned {ok2}, clustered {ok3})")
    return 0 if ok1 and ok2 and ok3 else 1


def main(argv):
    if len(argv) < 2 or argv[1] == "--selftest":
        return selftest()
    path = argv[1]
    pattern = argv[2] if len(argv) > 2 else ""
    n = int(argv[3]) if len(argv) > 3 else 200_000

    from gguf import GGUFReader
    from epic_sphere_tensor import tensor_array

    reader = GGUFReader(path)
    tensors = [t for t in reader.tensors if pattern in t.name]
    tensors.sort(key=lambda t: -int(np.prod(t.shape)))
    rng = np.random.default_rng(5)
    print(f"address {MAX_CELL} cells ({math.log2(MAX_CELL):.2f} bits max) · "
          f"{n} directions per tensor")
    print(f"  {'tensor':>34} {'chi2/df':>8} {'rot-mean':>8} {'H bits':>7} "
          f"{'max':>5} {'hit':>6}  verdict")
    for t in tensors[:8]:
        v = sample_directions(tensor_array(t), n, rng)
        if len(v) < 1000:
            continue
        b, h, mx, hit = stats(v)
        r = rot_stats(v, rng)
        print(f"  {t.name[:34]:>34} {b:>8.3f} {r:>8.3f} {h:>7.2f} "
              f"{mx:>5} {hit:>6}  {verdict(b, r)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
