#!/usr/bin/env python3
"""Does LABELLING a clue compound? Exact enumeration on 6^2 and 8^2, k=5.

Labelled clue = the 3 points are named -> survivors = C(N-u, k-u), u = points fixed.
Unlabelled clue = only the area is named -> survivors = sets containing a triple
with that area. Both are counted exactly over all k-subsets, for c = 1..4 clues
taken from a hidden H, averaged over many H. Clues come in a random order of H's
triples; a repeated area adds nothing to the unlabelled side (its condition is
already satisfied), which is the honest semantics of that clue.

Each k-set is stored as a 64-bit mask over its area values, so a multi-clue
unlabelled query is one vectorized bitmask test.
"""
import itertools
import math
import numpy as np

SEED = 20736
K = 5
MAXC = 4
BOARDS = [(6, 2, 300), (8, 2, 100)]   # (n, d, trials)
CHUNK = 1_000_000


def run(n, d, trials, rng):
    pts = np.array(list(itertools.product(range(n), repeat=d)), dtype=np.int64)
    N = len(pts)
    TRIP = list(itertools.combinations(range(N), 3))
    TP = np.array(TRIP)
    U = pts[TP[:, 1]] - pts[TP[:, 0]]
    V = pts[TP[:, 2]] - pts[TP[:, 0]]
    AREA = (U * U).sum(-1) * (V * V).sum(-1) - (U * V).sum(-1) ** 2
    VAL, AIDX = np.unique(AREA, return_inverse=True)
    NV = len(VAL)
    assert NV <= 64
    TIDX = -np.ones((N, N, N), dtype=np.int64)
    for t, (i, j, k) in enumerate(TRIP):
        TIDX[i, j, k] = t
    BITS = np.uint64(1) << AIDX.astype(np.uint64)

    ncomb = math.comb(N, K)
    masks = np.zeros(ncomb, dtype=np.uint64)
    pos = 0
    for chunk in np.array_split(np.arange(ncomb), math.ceil(ncomb / CHUNK)):
        combos = np.array(list(itertools.islice(itertools.combinations(range(N), K),
                                               int(chunk[0]), int(chunk[-1]) + 1)),
                          dtype=np.int64)
        m = np.zeros(len(combos), dtype=np.uint64)
        for a, b, c in itertools.combinations(range(K), 3):
            m |= BITS[TIDX[combos[:, a], combos[:, b], combos[:, c]]]
        masks[pos:pos + len(combos)] = m
        pos += len(combos)

    lab = np.zeros(MAXC)
    unl = np.zeros(MAXC)
    for _ in range(trials):
        H = set(rng.choice(N, K, replace=False).tolist())
        tris = [t for t in TRIP if set(t) <= H]
        rng.shuffle(tris)
        fixed, qm = set(), np.uint64(0)
        for c in range(MAXC):
            t = tris[c]
            fixed |= set(t)
            qm |= BITS[TIDX[t[0], t[1], t[2]]]
            sl = math.comb(N - len(fixed), K - len(fixed))
            su = int(((masks & qm) == qm).sum())
            lab[c] += math.log2(ncomb / sl)
            unl[c] += math.log2(ncomb / max(su, 1))
    lab /= trials
    unl /= trials
    print(f"{n}^{d}  N={N} k={K}: {ncomb} sets, {NV} distinct S values, {trials} hidden sets")
    for c in range(MAXC):
        print(f"  clues={c+1}: labelled {lab[c]:5.2f} bits   unlabelled {unl[c]:5.2f} bits   "
              f"gap {lab[c]-unl[c]:4.2f}")


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    for n, d, tr in BOARDS:
        run(n, d, tr, rng)
