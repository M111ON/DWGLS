#!/usr/bin/env python3
"""Anchor test: anonymous area clues + revealed anchor points; survivors raw vs modulo lattice symmetry."""
import itertools
import numpy as np

SEED = 20736
CASES = [((4, 2), 5), ((5, 2), 5), ((3, 3), 4)]   # (n,d), k
ANCHORS = [0, 1, 2]
TRIALS = 5


def sym_group(d):
    for perm in itertools.permutations(range(d)):
        for sg in itertools.product((1, -1), repeat=d):
            yield perm, sg


def canon(Q, arr, n, G):
    """min over symmetries of translate-to-origin sorted coordinate tuple."""
    pts = arr[list(Q)]
    best = None
    for perm, sg in G:
        t = pts[:, perm] * np.array(sg)
        t = t - t.min(axis=0)
        key = tuple(sorted(map(tuple, t.tolist())))
        if best is None or key < best:
            best = key
    return best


def run(n, d, k, rng):
    P = list(itertools.product(range(n), repeat=d))
    arr = np.array(P)
    G = list(sym_group(d))

    def S(a, b, c):
        u, v = arr[b] - arr[a], arr[c] - arr[a]
        return int(u @ u) * int(v @ v) - int(u @ v) ** 2

    subs = list(itertools.combinations(range(len(P)), k))
    sets = [frozenset(S(*t) for t in itertools.combinations(q, 3)) - {0} for q in subs]
    out = {a: [] for a in ANCHORS}
    for _ in range(TRIALS):
        h = int(rng.integers(0, len(subs)))
        H = subs[h]
        for a in ANCHORS:
            fixed = set(H[:a])
            alive = [i for i, q in enumerate(subs) if fixed <= set(q)]
            for s in sets[h]:
                alive = [i for i in alive if s in sets[i]]
            orbits = len({canon(subs[i], arr, n, G) for i in alive})
            out[a].append((len(alive), orbits))
    return len(subs), out


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    for (n, d), k in CASES:
        tot, out = run(n, d, k, rng)
        print(f"{n}^{d} k={k} subsets={tot}")
        for a in ANCHORS:
            raw = np.mean([r for r, _ in out[a]])
            orb = np.mean([o for _, o in out[a]])
            print(f"  anchors={a}: survivors={raw:8.1f}  distinct up to symmetry={orb:5.2f}  (per-trial {out[a]})")
