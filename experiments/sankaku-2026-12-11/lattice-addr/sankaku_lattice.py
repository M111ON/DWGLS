#!/usr/bin/env python3
"""
Sankaku (triangle) lattice addressing analysis for DWGLS.
Enumerate triples on n x n lattice points (x in 0..n-1, y in 0..n-1), analyze d=|cross|, Pick verification, addressing schemes.
"""
import math
from collections import Counter, defaultdict
from itertools import combinations
import sys


def gcd(a, b):
    a = abs(a)
    b = abs(b)
    while b:
        a, b = b, a % b
    return a


def cross2(a, b, c):
    # doubled area = |(b-a) x (c-a)|
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def det_sign(a, b, c):
    # sign of (b-a) x (c-a)
    v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if v > 0:
        return 1
    if v < 0:
        return -1
    return 0


def point_strictly_inside_triangle(p, a, b, c):
    d0 = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if d0 == 0:
        return False

    def sgn(x):
        return (x > 0) - (x < 0)

    s0 = sgn((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]))
    s1 = sgn((c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0]))
    s2 = sgn((a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0]))
    if s0 == 0 or s1 == 0 or s2 == 0:
        return False
    return s0 == s1 == s2


def boundary_count_B(a, b, c):
    B = gcd(b[0] - a[0], b[1] - a[1]) + gcd(c[0] - b[0], c[1] - b[1]) + gcd(a[0] - c[0], a[1] - c[1])
    return B


def interior_count_I(a, b, c, points_grid):
    cnt = 0
    for p in points_grid:
        if p == a or p == b or p == c:
            continue
        if point_strictly_inside_triangle(p, a, b, c):
            cnt += 1
    return cnt


def enumerate_triples(n):
    pts = [(x, y) for y in range(n) for x in range(n)]
    triples = list(combinations(pts, 3))
    return pts, triples


def analyze_n(n, do_pick_check=False):
    pts, triples = enumerate_triples(n)
    total = len(triples)
    collinear = 0
    dlist = []
    d_to_count = Counter()
    for i, (a, b, c) in enumerate(triples):
        d = cross2(a, b, c)
        dlist.append(d)
        d_to_count[d] += 1
        if d == 0:
            collinear += 1
    nonzero_ds = [dd for dd in d_to_count.keys() if dd != 0]
    max_share = 0
    max_share_d = None
    for dd, cnt in d_to_count.items():
        if cnt > max_share:
            max_share = cnt
            max_share_d = dd
    print(f"\n=== n={n} ===")
    print(f"points = {len(pts)} (grid {n}x{n}, coords x,y in 0..{n-1})")
    print(f"triples C({len(pts)},3) = {total}")
    print(f"collinear (d==0) = {collinear}")
    if nonzero_ds:
        print(f"distinct d>0 values = {len(nonzero_ds)}; range d>0: {min(nonzero_ds)}..{max(nonzero_ds)}")
    else:
        print("distinct d>0 values = 0")
    print(f"max triples sharing one d: {max_share} (for d={max_share_d})")
    print("d distribution (all d):")
    for dd in sorted(d_to_count.keys()):
        print(f"  d={dd}: {d_to_count[dd]}")

    if do_pick_check:
        print("\n-- Pick's theorem check (non-degenerate triangles only, d>0) --")
        mismatches = []
        checked = 0
        for i, (a, b, c) in enumerate(triples):
            d = cross2(a, b, c)
            if d == 0:
                continue
            B = boundary_count_B(a, b, c)
            # Pick: A = I + B/2 - 1, d=2A => d = 2I + B - 2 => I = (d - B + 2)/2
            if (d - B + 2) % 2 != 0:
                mismatches.append((i, a, b, c, d, B, None, "odd parity (d-B+2)%2!=0"))
                continue
            I_pick = (d - B + 2) // 2
            if I_pick < 0:
                mismatches.append((i, a, b, c, d, B, I_pick, "I_pick<0"))
                continue
            I_real = interior_count_I(a, b, c, pts)
            if I_real != I_pick:
                mismatches.append((i, a, b, c, d, B, I_pick, f"I_real={I_real}!=I_pick"))
            checked += 1
        print(f"checked={checked}, mismatches={len(mismatches)}")
        if mismatches:
            print("FIRST 10 mismatches:")
            for m in mismatches[:10]:
                print(" ", m)
        else:
            print("ALL OK: for every non-degenerate triangle, d == 2*I + B - 2 (Pick). Area A=d/2 matches I+B/2-1.")

    return {
        "n": n,
        "points": len(pts),
        "triples": total,
        "collinear": collinear,
        "d_counter": dict(d_to_count),
        "max_share": max_share,
        "max_share_d": max_share_d,
    }


def address_schemes_analysis(n):
    pts, triples = enumerate_triples(n)
    print(f"\n=== Addressing schemes analysis (n={n}, non-degenerate triangles only) ===")
    nondeg = []
    for (a, b, c) in triples:
        d = cross2(a, b, c)
        if d == 0:
            continue
        nondeg.append((a, b, c, d))
    print(f"non-degenerate triangles = {len(nondeg)} (out of {len(triples)})")

    # scheme 1: key = d alone
    m1 = defaultdict(list)
    for idx, (a, b, c, d) in enumerate(nondeg):
        m1[d].append(idx)
    injective1 = sum(1 for k, v in m1.items() if len(v) == 1)
    collision1 = len(m1) - injective1
    maxbucket1 = max((len(v) for v in m1.values()), default=0)
    print(f"[d only] distinct keys={len(m1)}, injective keys={injective1}, colliding keys={collision1}, max bucket size={maxbucket1}")

    # scheme 2: key = (d, sign of determinant)
    m2 = defaultdict(list)
    for idx, (a, b, c, d) in enumerate(nondeg):
        s = det_sign(a, b, c)  # +1/-1
        m2[(d, s)].append(idx)
    injective2 = sum(1 for k, v in m2.items() if len(v) == 1)
    collision2 = len(m2) - injective2
    maxbucket2 = max((len(v) for v in m2.values()), default=0)
    print(f"[d, orient(sign)] distinct keys={len(m2)}, injective keys={injective2}, colliding keys={collision2}, max bucket size={maxbucket2}")

    # scheme 3: key = (d, centroid) centroid = ((ax+bx+cx)/3,(ay+by+cy)/3) — can be fractional; use tuple of sums or rational key
    m3 = defaultdict(list)
    for idx, (a, b, c, d) in enumerate(nondeg):
        cx = a[0] + b[0] + c[0]
        cy = a[1] + b[1] + c[1]
        m3[(d, cx, cy)].append(idx)  # integer key representing centroid*3
    injective3 = sum(1 for k, v in m3.items() if len(v) == 1)
    collision3 = len(m3) - injective3
    maxbucket3 = max((len(v) for v in m3.values()), default=0)
    print(f"[d, centroid*3=(sumx,sumy)] distinct keys={len(m3)}, injective keys={injective3}, colliding keys={collision3}, max bucket size={maxbucket3}")

    # scheme 4: key = (d, bbox) bbox = (minx,maxx,miny,maxy)
    m4 = defaultdict(list)
    for idx, (a, b, c, d) in enumerate(nondeg):
        xs = [a[0], b[0], c[0]]
        ys = [a[1], b[1], c[1]]
        bbox = (min(xs), max(xs), min(ys), max(ys))
        m4[(d, bbox)].append(idx)
    injective4 = sum(1 for k, v in m4.items() if len(v) == 1)
    collision4 = len(m4) - injective4
    maxbucket4 = max((len(v) for v in m4.values()), default=0)
    print(f"[d, bbox(minx,maxx,miny,maxy)] distinct keys={len(m4)}, injective keys={injective4}, colliding keys={collision4}, max bucket size={maxbucket4}")

    # scheme 5: key = (d, sorted squared side lengths)
    def side_lens_sq(a, b, c):
        def d2(p, q):
            dx = p[0] - q[0]
            dy = p[1] - q[1]
            return dx * dx + dy * dy
        s = [d2(a, b), d2(b, c), d2(c, a)]
        s.sort()
        return tuple(s)

    m5 = defaultdict(list)
    for idx, (a, b, c, d) in enumerate(nondeg):
        m5[(d, side_lens_sq(a, b, c))].append(idx)
    injective5 = sum(1 for k, v in m5.items() if len(v) == 1)
    collision5 = len(m5) - injective5
    maxbucket5 = max((len(v) for v in m5.values()), default=0)
    print(f"[d, sorted(side^2)] distinct keys={len(m5)}, injective keys={injective5}, colliding keys={collision5}, max bucket size={maxbucket5}")

    return {
        "n": n,
        "nondeg": len(nondeg),
        "schemes": {
            "d_only": {"distinct": len(m1), "injective_keys": injective1, "colliding_keys": collision1, "max_bucket": maxbucket1},
            "d_orient": {"distinct": len(m2), "injective_keys": injective2, "colliding_keys": collision2, "max_bucket": maxbucket2},
            "d_centroid3": {"distinct": len(m3), "injective_keys": injective3, "colliding_keys": collision3, "max_bucket": maxbucket3},
            "d_bbox": {"distinct": len(m4), "injective_keys": injective4, "colliding_keys": collision4, "max_bucket": maxbucket4},
            "d_side2": {"distinct": len(m5), "injective_keys": injective5, "colliding_keys": collision5, "max_bucket": maxbucket5},
        },
    }


if __name__ == "__main__":
    # Run for n=3,4,12
    res3 = analyze_n(3, do_pick_check=False)
    res4 = analyze_n(4, do_pick_check=True)
    res12 = analyze_n(12, do_pick_check=False)
    print("\n\n######## ADDRESS SCHEMES ########")
    addr4 = address_schemes_analysis(4)
    addr12 = address_schemes_analysis(12)
    print("\n=== END ===")
