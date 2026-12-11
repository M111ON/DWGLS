#!/usr/bin/env python3
"""Sankaku anonymous-clue test.

Clue = "some 3 points of hidden set H span squared-doubled-area S" (vertices NOT given).
Bits gained by a clue = -log2( P[random k-subset Q contains a triple with that S] ).
Compares lattices with ~same point count: 2D vs 4D (12^4 = 144^2 = 20736).

Usage: python sankaku_anon.py
"""
import itertools
import numpy as np

# ---- config ----
SEED = 20736
N_SAMPLES = 200_000      # random Q per board (Monte Carlo)
N_HIDDEN = 40            # hidden sets H averaged per board
K = 5                    # points in hidden set
BOARDS = [(144, 2), (12, 4), (6, 4), (24, 3), (4, 2)]   # (side n, dims d)
EXACT = [((4, 2), 5), ((5, 2), 5), ((3, 3), 4), ((3, 4), 4)]  # exact greedy checks
TRI = list(itertools.combinations(range(K), 3))


def gram(P, i, j, k):
    """squared doubled area = |u|^2|v|^2-(u.v)^2, vectorised over axis 0."""
    u = P[:, j] - P[:, i]
    v = P[:, k] - P[:, i]
    uu = (u * u).sum(-1)
    vv = (v * v).sum(-1)
    uv = (u * v).sum(-1)
    return uu * vv - uv * uv


def tri_areas(P, tri):
    return np.stack([gram(P, *t) for t in tri], axis=1)  # (N, ntri)


def mc_board(n, d, rng):
    Q = rng.integers(0, n, size=(N_SAMPLES, K, d)).astype(np.int64)
    SQ = tri_areas(Q, TRI)
    H = rng.integers(0, n, size=(N_HIDDEN, K, d)).astype(np.int64)
    SH = tri_areas(H, TRI)
    first, avg = [], []
    for row in SH:
        fr = []
        for s in set(row.tolist()):
            if s == 0:
                continue  # collinear: skip
            f = (SQ == s).any(axis=1).mean()
            fr.append(max(f, 1.0 / N_SAMPLES))   # floor: 0 hits -> >= log2(N) bits
        if fr:
            first.append(-np.log2(min(fr)))   # best clue
            avg.append(-np.log2(np.mean(fr)))  # typical clue
    distinct = len(np.unique(SQ[SQ > 0]))
    return np.mean(first), np.mean(avg), distinct


def exact_greedy(n, d, k, rng):
    P = list(itertools.product(range(n), repeat=d))
    arr = np.array(P)

    def S(a, b, c):
        u, v = arr[b] - arr[a], arr[c] - arr[a]
        return int(u @ u) * int(v @ v) - int(u @ v) ** 2

    subs = list(itertools.combinations(range(len(P)), k))
    sets = [frozenset(S(*t) for t in itertools.combinations(q, 3)) - {0} for q in subs]
    h = rng.integers(0, len(subs))
    want = list(sets[h])
    alive = list(range(len(subs)))
    trace = [len(alive)]
    while len(alive) > 1 and want:
        s = min(want, key=lambda s: sum(1 for i in alive if s in sets[i]))
        want.remove(s)
        alive = [i for i in alive if s in sets[i]]
        trace.append(len(alive))
    return len(subs), trace


def main():
    rng = np.random.default_rng(SEED)
    print(f"== Monte Carlo, anonymous clue, k={K}, {N_SAMPLES} samples ==")
    print("board        pts      distinct S   best-clue bits   typical-clue bits")
    for n, d in BOARDS:
        best, typ, dist = mc_board(n, d, rng)
        print(f"{n:>3}^{d:<2d}  {n**d:>9d}  {dist:>10d}   {best:>12.1f}   {typ:>14.1f}")
    print("\n== Exact greedy (survivors after each clue; includes symmetric twins) ==")
    for (n, d), k in EXACT:
        tot, tr = exact_greedy(n, d, k, rng)
        print(f"{n}^{d} k={k}: subsets={tot}  trace={tr}")


if __name__ == "__main__":
    main()
