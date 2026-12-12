#!/usr/bin/env python3
"""2D anchor test with the FULL area-symmetry group: integer affine maps x->Mx+t, det M=+-1 (shears included).
Equivalence = exists such a map taking set Q1 onto set Q2 (map may leave the board).
For d>=3 the Gram-area S is only isometry-invariant, so the signed-permutation group in sankaku_anchor.py is already complete."""
import itertools
import numpy as np

SEED = 20736
CASES = [(4, 5), (5, 5)]          # (n, k), d=2
ANCHORS = [0, 1, 2]
TRIALS = 5


def a2(p, q, r):
    return (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])


def equivalent(P, Q):
    """P,Q tuples of 2D points. True iff GL2(Z) affine map sends P onto Q."""
    Qs = set(Q)
    P = list(P)
    base = None
    for t in itertools.combinations(P, 3):
        if a2(*t) != 0:
            base = t
            break
    if base is None:
        return False
    p0, p1, p2 = base
    ax, ay = p1[0]-p0[0], p1[1]-p0[1]
    bx, by = p2[0]-p0[0], p2[1]-p0[1]
    detA = ax*by - ay*bx
    for q0, q1, q2 in itertools.permutations(Q, 3):
        cx, cy = q1[0]-q0[0], q1[1]-q0[1]
        dx, dy = q2[0]-q0[0], q2[1]-q0[1]
        if abs(cx*dy - cy*dx) != abs(detA):
            continue
        # M = [c d] * inv([a b]);  inv = adj/detA
        m00n, m01n = cx*by - dx*ay, -cx*bx + dx*ax
        m10n, m11n = cy*by - dy*ay, -cy*bx + dy*ax
        if any(v % detA for v in (m00n, m01n, m10n, m11n)):
            continue
        m00, m01, m10, m11 = m00n//detA, m01n//detA, m10n//detA, m11n//detA
        ok = True
        for p in P:
            x, y = p[0]-p0[0], p[1]-p0[1]
            im = (q0[0] + m00*x + m01*y, q0[1] + m10*x + m11*y)
            if im not in Qs:
                ok = False
                break
        if ok:
            return True
    return False


def area_sig(Q):
    return tuple(sorted(abs(a2(*t)) for t in itertools.combinations(Q, 3)))


def count_orbits(sets):
    buckets = {}
    for Q in sets:
        buckets.setdefault(area_sig(Q), []).append(Q)
    total = 0
    for B in buckets.values():
        reps = []
        for Q in B:
            if not any(equivalent(Q, R) for R in reps):
                reps.append(Q)
        total += len(reps)
    return total


def run(n, k, rng):
    P = list(itertools.product(range(n), repeat=2))
    subs = list(itertools.combinations(P, k))
    sets = [frozenset(a2(*t)**2 for t in itertools.combinations(q, 3)) - {0} for q in subs]
    out = {a: [] for a in ANCHORS}
    for _ in range(TRIALS):
        h = int(rng.integers(0, len(subs)))
        H = subs[h]
        for a in ANCHORS:
            fixed = set(H[:a])
            alive = [i for i, q in enumerate(subs) if fixed <= set(q)]
            for s in sets[h]:
                alive = [i for i in alive if s in sets[i]]
            out[a].append((len(alive), count_orbits([subs[i] for i in alive])))
    return len(subs), out


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    for n, k in CASES:
        tot, out = run(n, k, rng)
        print(f"{n}^2 k={k} subsets={tot}  (full unimodular-affine orbits)")
        for a in ANCHORS:
            print(f"  anchors={a}: survivors={np.mean([r for r,_ in out[a]]):7.1f}  orbits={np.mean([o for _,o in out[a]]):6.2f}  per-trial {out[a]}")
