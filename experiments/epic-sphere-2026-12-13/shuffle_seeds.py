#!/usr/bin/env python3
"""Is band1 of ffn_up position structure or just the value histogram?

bake_pyramid showed band1 barely moves under a global shuffle (about 1.13x on
average), yet one Q4_K ffn_up went 7.46 -> 14.84. One seed proves nothing, and a
Q4_K tensor is stored in 256-value super-blocks with a shared scale, so values
inside a block are related by the format itself. This runs many seeds and three
shuffle scopes to separate the two explanations:

  global        all values shuffled (destroys everything)
  within-block  shuffle inside each 256-value super-block (keeps block layout)
  between-block permute whole super-blocks (keeps each block's content)

If within-block keeps band1 low and between-block raises it, the structure is
the block layout, not the model.

Run: python shuffle_seeds.py [n_seeds]
"""
import sys

import numpy as np

from bake_pyramid import bake, laplacian_pyramid, load_tensor

PATH = r"I:\models\Spark-X2.6-1.7B-GGUF\Spark-X2.6-1.7B-Q4_K_M.gguf"
SUB = "blk.0.ffn_up"
BLOCK = 256


def band1(W):
    depth, _ = bake(W)
    _, L = laplacian_pyramid(depth)
    tot = sum((l ** 2).sum() for l in L)
    return 100 * (L[1] ** 2).sum() / tot


def main():
    nseeds = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    key, W = load_tensor(PATH, SUB)
    flat = np.asarray(W, dtype=np.float64).ravel()
    nb = flat.size // BLOCK
    blocks = flat[: nb * BLOCK].reshape(nb, BLOCK)
    print(f"{key} {W.shape}  {flat.size} values  {nb} blocks of {BLOCK}")

    b0 = band1(W)
    print(f"  original band1 = {b0:.3f}%")

    rng = np.random.default_rng(0)
    res = {"global": [], "within-block": [], "between-block": []}
    for s in range(nseeds):
        r = np.random.default_rng(100 + s)
        res["global"].append(band1(r.permutation(flat).reshape(W.shape)))
        wb = blocks.copy()
        for i in range(nb):
            wb[i] = r.permutation(wb[i])
        res["within-block"].append(band1(wb.ravel().reshape(W.shape)))
        bb = blocks[r.permutation(nb)]
        res["between-block"].append(band1(bb.ravel().reshape(W.shape)))

    print(f"\n  {'scope':<14} {'mean':>7} {'sd':>6} {'min':>7} {'max':>7}  ratio to original")
    for k, v in res.items():
        v = np.array(v)
        print(f"  {k:<14} {v.mean():>7.3f} {v.std():>6.3f} {v.min():>7.3f} {v.max():>7.3f}  "
              f"{v.mean() / b0:>5.2f}x")


if __name__ == "__main__":
    main()
