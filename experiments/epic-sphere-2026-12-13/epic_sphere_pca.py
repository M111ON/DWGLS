#!/usr/bin/env python3
"""Does a principal-axis frame remove the axis-aligned heat?

Open question from DECISION.md: the index frame shows excess chi2/df on real
weight directions, and a random rotation removes most of it, so the heat is
axis alignment. Is the *principal* frame (eigenvectors of the direction
covariance) the frame that removes it, and what is left that no rotation can
remove?

Measured per tensor (one model, one quant - chi2/df is never compared across
quant types):

  base      index frame
  rot-mean  mean chi2/df over 8 random rotations = the rotation-invariant part
  pca       3 frames, each with one principal axis as z (the address bins z)
  matched   synthetic cloud with the same covariance: is the heat only the
            second moment (an ellipse), or higher-order structure?
  quant     same tensor re-quantized to its own type, and a Gaussian cloud with
            the same per-block scale quantized the same way: how much heat the
            codebook alone creates

Run: python epic_sphere_pca.py
"""
import numpy as np
from gguf import GGUFReader
from gguf import quants

from epic_sphere_diag import MAX_CELL, random_rotation, stats
from epic_sphere_tensor import tensor_array

MODELS = [
    (r"F:\model\Qwen3-Embedding-0.6B-Q8_0.gguf",
     ["token_embd.weight", "blk.0.attn_v.weight", "blk.0.ffn_up.weight"]),
    (r"F:\model\Qwen3-4B-Q4_K_M.gguf", ["blk.0.attn_v.weight"]),
]
SAMPLE = 200_000
QUANT_MAX = 8_000_000          # only re-quantize tensors below this size
# levels of one 32-value block, for the dither step (max - min) / (levels - 1)
LEVELS = {"Q8_0": 256, "Q6_K": 64, "Q5_K": 32, "Q4_K": 16,
          "Q5_0": 32, "Q4_0": 16}


def sample_dirs(a, n, rng):
    f = np.asarray(a).ravel()
    f = f[: f.size - f.size % 3].reshape(-1, 3)
    if len(f) > n:
        f = f[rng.choice(len(f), n, replace=False)]
    f = f.astype(np.float64)
    nrm = np.linalg.norm(f, axis=1)
    return f[nrm > 1e-12] / nrm[nrm > 1e-12, None]


def pca_frame(v):
    """eigenvalues (descending) and eigenvectors of the direction covariance."""
    c = v.T @ v / len(v)
    w, e = np.linalg.eigh(c)
    order = np.argsort(w)[::-1]
    return w[order], e[:, order]


def rot_with_z(e, k):
    """rotation whose third row is eigenvector k (so z = v . e_k)."""
    others = [i for i in range(3) if i != k]
    return np.stack([e[:, others[0]], e[:, others[1]], e[:, k]], axis=1)


def matched_cloud(v, rng, draws=4):
    """unit vectors with the same second moment as v, averaged over draws."""
    c = v.T @ v / len(v)
    l = np.linalg.cholesky(c)
    out = []
    for _ in range(draws):
        g = rng.normal(size=(len(v), 3)) @ l.T
        g /= np.linalg.norm(g, axis=1, keepdims=True)
        out.append(stats(g)[0])
    return float(np.mean(out))


def requant(a, qtype):
    x = np.ascontiguousarray(a, dtype=np.float32)
    return np.asarray(quants.dequantize(quants.quantize(x, qtype), qtype))


def block_gauss(a, rng, block=32):
    """Gaussian weights with the same per-block scale as a."""
    f = np.asarray(a, dtype=np.float32).ravel()
    nb = f.size // block
    b = f[: nb * block].reshape(nb, block)
    sd = b.std(axis=1, keepdims=True) + 1e-12
    return (rng.normal(size=b.shape) * sd).astype(np.float32)


def unique_share(v):
    return np.unique(v, axis=0).shape[0] / len(v)


def dither(a, rng, levels=256, block=32):
    """dequantized weights + uniform noise of one quantization step per block.

    A block has `levels` values over its range, so the step is
    (max - min) / (levels - 1). If the heat lives on that lattice it
    disappears after dithering.
    """
    f = np.asarray(a, dtype=np.float32).ravel()
    nb = f.size // block
    b = f[: nb * block].reshape(nb, block)
    step = (b.max(axis=1) - b.min(axis=1)) / (levels - 1)
    out = f.copy()
    out[: nb * block] = (b + (rng.random(b.shape) - 0.5) * step[:, None]).ravel()
    return out.reshape(np.shape(a))


def near_zero_share(v):
    return float((np.abs(v).min(axis=1) < 1e-3).mean())


def main():
    rng = np.random.default_rng(17)
    print(f"address {MAX_CELL} cells, sample {SAMPLE}. chi2/df: ~1 uniform, "
          f">1 clumped.")
    print("Each model/quant is measured on its own - chi2/df is never compared "
          "across quant types.")
    print("PCA z = which principal axis is the address z.")
    for path, tensors in MODELS:
        reader = GGUFReader(path)
        by_name = {t.name: t for t in reader.tensors}
        print()
        print(f"# {path.rsplit(chr(92), 1)[-1]}")
        for name in tensors:
            t = by_name.get(name)
            if t is None:
                continue
            arr = tensor_array(t)
            v = sample_dirs(arr, SAMPLE, rng)
            base = stats(v)[0]
            rot = float(np.mean([stats(v @ random_rotation(rng).T)[0]
                                 for _ in range(8)]))
            w, e = pca_frame(v)
            pca = [stats(v @ rot_with_z(e, k).T)[0] for k in range(3)]
            best = int(np.argmin(pca))
            mat = matched_cloud(v, rng)
            print(f"{name}  type={t.tensor_type.name}  "
                  f"shape={tuple(int(d) for d in t.shape)}  n={len(v)}")
            print(f"  base {base:7.3f}   rot-mean {rot:7.3f}   "
                  f"pca z=1/2/3 {pca[0]:6.3f}/{pca[1]:6.3f}/{pca[2]:6.3f}  "
                  f"(best z={best + 1})")
            print(f"  eigenvalues {w[0]:.4f}/{w[1]:.4f}/{w[2]:.4f}  "
                  f"anisotropy {w[0] / w[2]:.3f}  "
                  f"matched-covariance chi2 {mat:6.3f}")
            if arr.size <= QUANT_MAX:
                gs = block_gauss(arr, rng)
                try:
                    vq = sample_dirs(requant(arr, t.tensor_type), SAMPLE, rng)
                    vgq = sample_dirs(requant(gs, t.tensor_type), SAMPLE, rng)
                except NotImplementedError:
                    vq = vgq = None
                vg = sample_dirs(gs, SAMPLE, rng)
                lev = LEVELS.get(t.tensor_type.name, 256)
                vd = sample_dirs(dither(arr, rng, levels=lev), SAMPLE, rng)
                rq = f"{stats(vq)[0]:6.3f}" if vq is not None else "   n/a"
                gq = f"{stats(vgq)[0]:6.3f}" if vgq is not None else "   n/a"
                print(f"  quant: real {stats(v)[0]:6.3f}  requant(real) "
                      f"{rq}  gauss {stats(vg)[0]:6.3f}  "
                      f"gauss+quant {gq}  dithered real "
                      f"{stats(vd)[0]:6.3f}  (dither {lev} levels)")
                uq = (f"{100 * unique_share(vgq):.2f}%"
                      if vgq is not None else "n/a")
                nq = (f"{100 * near_zero_share(vgq):.2f}%"
                      if vgq is not None else "n/a")
                print(f"  unique directions: real "
                      f"{100 * unique_share(v):.2f}%  gauss+quant {uq}  gauss "
                      f"{100 * unique_share(vg):.2f}%  ·  near-zero share: "
                      f"real {100 * near_zero_share(v):.2f}%  gauss+quant "
                      f"{nq}  gauss {100 * near_zero_share(vg):.2f}%")
            print()

    print("How to read: if pca(best z) ~ rot-mean, the principal frame removes "
          "the heat.")
    print("If matched-covariance ~ pca(best z), only the second moment is left "
          "(an ellipse).")
    print("If gauss+quant ~ real and dithered ~ rot-mean, the codebook alone "
          "explains the heat.")


if __name__ == "__main__":
    main()
