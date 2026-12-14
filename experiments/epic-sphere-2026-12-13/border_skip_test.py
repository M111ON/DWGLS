#!/usr/bin/env python3
"""Does the border really hold the sparse weights? Test on a real tensor.

geo_dual_tiling.h claims: "World A (border) tends to have sparse/near-zero
weights ... World A can be skipped for speedup". Its own test only checks the
partition, and the demo's "border is sparser" came from zeroing `i % 4 == 0`,
which lines up with row-major border indices by accident.

This measures it on real GGUF weights: cut the tensor into 8x8 blocks (28
border cells, 36 inner), and compare zero fraction and magnitude per block.
Under the null (weights exchangeable inside a block) the per-block difference
has mean 0, so the mean and its standard error say whether border is sparser.

Run: python border_skip_test.py MODEL.gguf [name-substring]
"""
import sys

import numpy as np

BORDER = np.array([0 if (i in (0, 7) or j in (0, 7)) else 1
                   for i in range(8) for j in range(8)], bool)
INNER = ~BORDER


def blocks_of(W):
    nr, nc = W.shape
    r8, c8 = nr // 8, nc // 8
    if r8 == 0 or c8 == 0:
        return None
    B = W[:r8 * 8, :c8 * 8].reshape(r8, 8, c8, 8).transpose(0, 2, 1, 3)
    return B.reshape(-1, 64)


def analyse(name, W, thr_rel=0.05):
    blk = blocks_of(W)
    if blk is None:
        return None
    sd = float(np.std(W))
    thr = thr_rel * sd
    zero = np.abs(blk) < thr

    zb = zero[:, BORDER].sum(1) / BORDER.sum()
    zi = zero[:, INNER].sum(1) / INNER.sum()
    d = zb - zi

    ab = np.abs(blk[:, BORDER]).mean(1)
    ai = np.abs(blk[:, INNER]).mean(1)
    dm = ab - ai

    n = len(d)
    se = float(np.std(d) / np.sqrt(n)) if n > 1 else 0.0
    se_m = float(np.std(dm) / np.sqrt(n)) if n > 1 else 0.0
    return dict(name=name, n=n, zb=float(zb.mean()), zi=float(zi.mean()),
                d=float(d.mean()), se=se,
                mb=float(ab.mean()), mi=float(ai.mean()),
                dm=float(dm.mean()), se_m=se_m, thr=thr)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    from gguf import GGUFReader
    path = sys.argv[1]
    sub = sys.argv[2] if len(sys.argv) > 2 else None
    thr_rel = float(sys.argv[3]) if len(sys.argv) > 3 else 0.05
    reader = GGUFReader(path)

    rows = []
    skipped = 0
    for t in reader.tensors:
        name = t.name
        shape = tuple(int(x) for x in t.shape)
        if len(shape) != 2 or min(shape) < 16:
            continue
        if sub and sub not in name:
            continue
        arr = np.array(t.data, dtype=np.float32)
        if arr.size != shape[0] * shape[1]:
            skipped += 1          # quantized: the raw blocks are not floats
            continue
        W = arr.reshape(shape)
        r = analyse(name, W, thr_rel)
        if r:
            rows.append(r)

    if skipped:
        print(f"(skipped {skipped} quantized tensors: they need dequantization first)")

    if not rows:
        print("no matching 2D float tensor")
        return 1

    print(f"{path}\nthreshold = {thr_rel:.0%} of the tensor std\n")
    print(f"  {'tensor':<34} {'blocks':>7} {'zero B':>7} {'zero I':>7} "
          f"{'B-I':>8} {'+-se':>7} {'|w| B':>7} {'|w| I':>7} {'d|w|':>8}")
    for r in rows:
        print(f"  {r['name'][:34]:<34} {r['n']:>7} {r['zb']:>7.4f} {r['zi']:>7.4f} "
              f"{r['d']:>+8.4f} {r['se']:>7.4f} {r['mb']:>7.4f} {r['mi']:>7.4f} "
              f"{r['dm']:>+8.4f}")
    zb = np.mean([r["zb"] for r in rows])
    zi = np.mean([r["zi"] for r in rows])
    d = np.mean([r["d"] for r in rows])
    se = np.sqrt(np.mean([r["se"] ** 2 for r in rows]))
    print()
    print(f"  overall zero fraction: border {zb:.4f}  inner {zi:.4f}  "
          f"diff {d:+.4f} +- {se:.4f}")
    if abs(d) < 2 * se:
        print("  verdict: no significant difference -> the border-skip premise is NOT supported")
    elif abs(d) < 0.05:
        print(f"  verdict: statistically significant but tiny ({d:+.4f}); "
              "not usable for skipping -> premise NOT supported")
    elif d > 0:
        print("  verdict: border is significantly sparser -> premise supported")
    else:
        print("  verdict: border is significantly DENSER -> premise refuted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
