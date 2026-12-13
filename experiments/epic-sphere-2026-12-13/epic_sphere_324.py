#!/usr/bin/env python3
"""324-root triangular hierarchy: 20736 = 324 * 4^3.

The proposal: seed the sphere with a golden-angle point set, triangulate it,
then take three 1->4 geodesic subdivisions. 324 = 2^2 * 3^4 carries no factor 5,
so the count stays inside the {2,3} basis while the geometry has no pole.

Two base meshes are built:
  A. 164 golden-angle points (asymmetric seed)
  B. 82 golden-angle points mirrored across the equator = the owner's
     "compound": two identical halves paired, 82 + 82 = 164 points

Measured: face count per level, area balance, triangle quality, covering and
packing radius, prefix ids, and locality on real tensor directions.

Run: python epic_sphere_324.py
"""
import math
import numpy as np
from scipy.spatial import ConvexHull

TAU = 2.0 * math.pi
N_CELL = 20736
LEVELS = 3


def golden_points(n):
    k = np.arange(n, dtype=float)
    z = (2.0 * k + 1.0) / n - 1.0
    th = TAU * k / ((1.0 + math.sqrt(5.0)) / 2.0)
    r = np.sqrt(np.clip(1.0 - z * z, 0.0, None))
    return np.stack([r * np.cos(th), r * np.sin(th), z], axis=-1)


def hull_faces(points):
    h = ConvexHull(points)
    return np.sort(h.simplices, axis=1)


def subdivide(verts, faces):
    cache, new = {}, []

    def mid(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in cache:
            m = verts[a] + verts[b]
            verts.append(m / np.linalg.norm(m))
            cache[key] = len(verts) - 1
        return cache[key]

    for (a, b, c) in faces:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        new += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return np.array(verts), np.array(new)


def tri_areas(T):
    def at(p, q, r):
        tq = q - np.sum(q * p, -1, keepdims=True) * p
        tr = r - np.sum(r * p, -1, keepdims=True) * p
        tq /= np.linalg.norm(tq, axis=-1, keepdims=True)
        tr /= np.linalg.norm(tr, axis=-1, keepdims=True)
        return np.arccos(np.clip(np.sum(tq * tr, -1), -1.0, 1.0))
    return at(T[:, 0], T[:, 1], T[:, 2]) + at(T[:, 1], T[:, 2], T[:, 0]) \
        + at(T[:, 2], T[:, 0], T[:, 1]) - math.pi


def tri_min_angle(T):
    def at(p, q, r):
        tq = q - np.sum(q * p, -1, keepdims=True) * p
        tr = r - np.sum(r * p, -1, keepdims=True) * p
        tq /= np.linalg.norm(tq, axis=-1, keepdims=True)
        tr /= np.linalg.norm(tr, axis=-1, keepdims=True)
        return np.arccos(np.clip(np.sum(tq * tr, -1), -1.0, 1.0))
    return np.minimum(np.minimum(at(T[:, 0], T[:, 1], T[:, 2]),
                                at(T[:, 1], T[:, 2], T[:, 0])),
                      at(T[:, 2], T[:, 0], T[:, 1]))


def cov_pack(V, F):
    T = V[F]
    c = T.sum(1)
    c /= np.linalg.norm(c, axis=1, keepdims=True)

    def ang(u, v):
        return np.degrees(np.arccos(np.clip(np.sum(u * v, -1), -1.0, 1.0)))

    cov = ang(c[:, None, :], T).max()
    M = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        m = T[:, a] + T[:, b]
        M.append(m / np.linalg.norm(m, axis=1, keepdims=True))
    pack = ang(c[:, None, :], np.stack(M, 1)).min()
    return cov, pack


def report(name, V, F):
    print(f"\n  [{name}] base: {len(V)} vertices, {len(F)} faces "
          f"(2V-4 = {2 * len(V) - 4})")
    A = tri_areas(V[F])
    mn = tri_min_angle(V[F])
    print(f"    base area: total {A.sum() / (4 * math.pi):.6f} of 4pi, "
          f"min {math.degrees(math.sqrt(2 * A.min())):.3f} deg, "
          f"max/min {A.max() / A.min():.3f}")
    print(f"    base min angle: {math.degrees(mn.min()):.2f} deg "
          f"(sliver if small), mean {math.degrees(mn.mean()):.2f}")
    Vc, Fc = V.copy(), F.copy()
    for lev in range(1, LEVELS + 1):
        Vc, Fc = subdivide(list(Vc), Fc)
        Vc = np.array(Vc)
        A = tri_areas(Vc[Fc])
        print(f"    L{lev}: {len(Fc):>6} faces  area max/min {A.max() / A.min():>7.3f}  "
              f"total {A.sum() / (4 * math.pi):.6f}")
    cov, pack = cov_pack(Vc, Fc)
    print(f"    L{LEVELS}: covering {cov:.4f} deg  packing {pack:.4f} deg  "
          f"ratio {cov / pack:.3f}")
    # prefix ids: root*64 + 3 levels of 2 bits
    ids = np.arange(len(Fc))
    roots = ids // 64
    assert roots.max() == len(F) - 1 and len(np.unique(ids)) == N_CELL
    print(f"    prefix ids: {len(np.unique(ids))} unique, "
          f"root range 0..{roots.max()} (contiguous 64 per root)")
    return Vc, Fc, cov, pack


def relax(points, iters=40, step=0.5):
    """Lloyd-like repulsion of the vertices on the sphere (topology re-hulled)."""
    P = points.copy()
    for _ in range(iters):
        F = hull_faces(P)
        nbr = [[] for _ in range(len(P))]
        for (a, b, c) in F:
            for x, y in ((a, b), (b, c), (c, a)):
                nbr[x].append(y)
                nbr[y].append(x)
        Q = P.copy()
        for i, ns in enumerate(nbr):
            if not ns:
                continue
            m = P[ns].mean(0)
            m -= (m @ P[i]) * P[i]
            Q[i] = P[i] + step * m
            Q[i] /= np.linalg.norm(Q[i])
        P = Q
    return P


def main():
    print("=" * 78)
    print("324-root hierarchy: 20736 = 324 * 4^3, 324 = 2^2 * 3^4")
    print("=" * 78)

    # A. plain golden-angle seed
    P = golden_points(164)
    FA = hull_faces(P)
    VA, FAc, covA, packA = report("A golden 164", P, FA)

    # B. the owner's compound: 82 points mirrored across the equator
    H = golden_points(164)[:82]
    H = H[np.abs(H[:, 2]) > 1e-6]
    M = H * np.array([1.0, 1.0, -1.0])
    P2 = np.vstack([H, M])
    F2 = hull_faces(P2)
    VB, FBc, covB, packB = report("B compound 82+82", P2, F2)

    # C. same seed after vertex relaxation (does the base quality improve?)
    P3 = relax(P, iters=40)
    F3 = hull_faces(P3)
    VC, FCc, covC, packC = report("C golden 164 + 40 relax", P3, F3)

    print()
    print("  reference: latlong 144x144 covering 6.756 / ratio 45.9 · "
          "ico L5 covering 1.368 / ratio 2.56")
    print("  golden-angle points alone (20736 pts): covering 1.005 / ratio 1.63")

    # locality on real directions for the better base
    print()
    print("=" * 78)
    print("locality on 200k real directions (nearest face centroid)")
    print("=" * 78)
    from epic_sphere_ico import real_directions, ang, mean_step
    v = real_directions()
    for name, Vc, Fc in (("A golden 164", VA, FAc), ("B compound 82+82", VB, FBc),
                        ("C relaxed", VC, FCc)):
        T = Vc[Fc]
        c = T.sum(1)
        c /= np.linalg.norm(c, axis=1, keepdims=True)
        fid = np.empty(len(v), dtype=int)
        for i in range(0, len(v), 500):
            fid[i:i + 500] = np.argmax(v[i:i + 500] @ c.T, axis=1)
        rng = np.random.default_rng(1)
        print(f"  {name:>18}: {len(np.unique(fid))}/{len(c)} faces hit · "
              f"mean step {mean_step(v, np.argsort(fid, kind='stable')):.3f} deg "
              f"(shuffled {mean_step(v, rng.permutation(len(v))):.3f})")


if __name__ == "__main__":
    main()
