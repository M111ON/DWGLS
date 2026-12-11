#!/usr/bin/env python3
"""
Sankaku (triangle-area) sign vs Futoshiki (<,>) sign on Latin squares (orders 2,3,4).

Assumptions (stated explicitly):
- Latin square L of order n is an n×n grid with values in {0..n-1}, each value once per row and column.
- Futoshiki sign (as in tower_futoshiki.py): for adjacent (4-neigh) cells p,q, require L[p] < L[q].
- Sankaku sign (positional, per task note): pick any 3 distinct cell POSITIONS p1,p2,p3 in the n×n grid
  of cells. The geometric triangle of these three points has doubled area A = |(p2-p1)×(p3-p1)| (int).
  Task notes: n=3 => C(9,3)=84 triples, 8 collinear, A>0 in {1..4}; n=4 => C(16,3)=560, 44 collinear,
  A>0 in {1..9}. This A depends only on positions, not on L values => positional Sankaku signs do NOT
  constrain which Latin square L is valid. We report this honestly.

We still compute:
- exact counts/enumeration of Latin squares for n=2,3,4 (verify counts)
- Futoshiki: min signs to uniquely pin a Latin square (among enumerated), and how many cannot be separated
  (matches tower_futoshiki.py: n=4 gives 576 squares, 226 cannot be separated by <,> alone)
- Sankaku (positional): all candidate (triple, A>0) clues = C(n^2,3)-collinear per n: 76 (n=3), 516 (n=4).
  Each is a positional constraint with no effect on L => filtering power on L is zero (cannot separate any).
  We also list distribution of A values (how many triples per A) as "informativeness by area class".
"""
import itertools
import math
import sys
from collections import defaultdict, Counter

# ---------------- Latin squares ----------------

def latin_squares(n):
    """Enumerate all Latin squares of order n as tuples of tuples (0..n-1)."""
    perms = list(itertools.permutations(range(n)))
    out = []
    def rec(rows):
        if len(rows) == n:
            out.append(tuple(tuple(r) for r in rows))
            return
        for p in perms:
            if all(p[j] != r[j] for r in rows for j in range(n)):
                rec(rows + [list(p)])
    rec([])
    return out


def is_latin(T):
    n = len(T)
    u = set(range(n))
    for r in range(n):
        if set(T[r]) != u:
            return False
    for c in range(n):
        if {T[r][c] for r in range(n)} != u:
            return False
    return True


# ---------------- Futoshiki (adjacent <) ----------------

def adj_pairs(n):
    ps = []
    for i in range(n):
        for j in range(n):
            if j + 1 < n:
                ps.append(((i, j), (i, j + 1)))  # right
            if i + 1 < n:
                ps.append(((i, j), (i + 1, j)))  # down
    return ps


def futoshiki_sig(T, ps):
    # bit k set means left < right (or upper < lower) is true
    s = 0
    for k, (a, b) in enumerate(ps):
        if T[a[0]][a[1]] < T[b[0]][b[1]]:
            s |= (1 << k)
    return s


def minimal_masks(masks):
    masks = sorted(set(masks), key=lambda x: bin(x).count("1"))
    keep = []
    for m in masks:
        if not any((k & m) == k for k in keep):
            keep.append(m)
    return keep


def min_hitting_set(masks):
    best = [None]
    def rec(left, chosen):
        if best[0] is not None and len(chosen) >= len(best[0]):
            return
        if not left:
            best[0] = list(chosen)
            return
        # pick mask with smallest popcount
        m = min(left, key=lambda x: bin(x).count("1"))
        k = 0
        while (m >> k):
            if (m >> k) & 1:
                rec([x for x in left if not (x >> k) & 1], chosen + [k])
            k += 1
    rec(masks, [])
    return best[0]


def futoshiki_min_hints_for(T, squares, ps):
    sT = futoshiki_sig(T, ps)
    masks = []
    for U in squares:
        if U == T:
            continue
        masks.append(sT ^ futoshiki_sig(U, ps))
    masks = minimal_masks(masks)
    if 0 in masks:
        return None  # cannot be distinguished by any set of adjacent < signs
    hs = min_hitting_set(masks)
    return hs


def futoshiki_stats(n, squares=None):
    if squares is None:
        squares = latin_squares(n)
    ps = adj_pairs(n)
    res = []
    for T in squares:
        hs = futoshiki_min_hints_for(T, squares, ps)
        res.append(hs)
    counts = [len(h) for h in res if h is not None]
    bad = sum(1 for h in res if h is None)
    if counts:
        return {
            'n': n,
            'num_squares': len(squares),
            'num_adj_pairs': len(ps),
            'min_hints_best': min(counts),
            'min_hints_worst': max(counts),
            'min_hints_avg': sum(counts) / len(counts),
            'cannot_separate_by_futoshiki': bad,
            'explain_bad': f"{bad} of {len(squares)} Latin squares share the same adjacent-< sign pattern as some other square(s) => no set of < signs can distinguish them." if bad > 0 else "all distinguishable by some set of < signs",
        }
    else:
        return {
            'n': n,
            'num_squares': len(squares),
            'num_adj_pairs': len(ps),
            'min_hints_best': None,
            'min_hints_worst': None,
            'min_hints_avg': None,
            'cannot_separate_by_futoshiki': bad,
        }


# ---------------- Sankaku (positional triangle area) ----------------

def doubled_area_pos(p1, p2, p3):
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    return abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))


def all_cell_positions(n):
    return [(x, y) for x in range(n) for y in range(n)]


def sankaku_positional_catalog(n):
    """Return list of (triple_positions, doubled_area) for all C(n^2,3) triples; also stats."""
    pts = all_cell_positions(n)
    triples = list(itertools.combinations(pts, 3))
    catalog = []  # (p1,p2,p3,A)
    area_dist = Counter()
    collinear = 0
    for t in triples:
        A = doubled_area_pos(t[0], t[1], t[2])
        if A == 0:
            collinear += 1
        else:
            area_dist[A] += 1
        catalog.append((t[0], t[1], t[2], A))
    nonzero = [(p1, p2, p3, A) for (p1, p2, p3, A) in catalog if A > 0]
    return {
        'n': n,
        'num_cells': len(pts),
        'num_triples_total': len(triples),
        'num_collinear': collinear,
        'num_noncollinear': len(nonzero),
        'area_distribution_nonzero': dict(sorted(area_dist.items())),
        'area_min': min(area_dist.keys()) if area_dist else None,
        'area_max': max(area_dist.keys()) if area_dist else None,
        'noncollinear_list': nonzero,  # list of (p1,p2,p3,A)
    }


def sankaku_positional_effect_on_latin():
    """
    Positional Sankaku: clue is (triple of cell positions, A). A is geometric area of those positions.
    This does not depend on L values => any Latin square L is consistent with any positional clue.
    So it provides 0 filtering power to identify which L among all Latin squares.
    """
    return {
        'effect': 'none_on_L',
        'reason': 'doubled area A = |cross(p2-p1,p3-p1)| depends only on cell positions, not on values L[p_i]. Thus any assignment L satisfies any positional triple-area clue.'
    }


# ---------------- Value-based Sankaku-like (transparent experiment) ----------------

def value_triple_area_signature(n, T, triple_pos):
    """
    A simple testable value constraint: for 3 cell positions, let v1..v3 be L values.
    Treat as points Q1=(v1,0), Q2=(v2,1), Q3=(v3,2) in value-index space => doubled area
    A_v = |(v2-v1)*(2)-(v3-v1)*(1)| = |2*v2 - v1 - v3|. This is a value-derived constraint
    (depends on L). We report its candidate space size for info (not the task's stated definition).
    """
    (p1, p2, p3) = triple_pos
    v1, v2, v3 = T[p1[0]][p1[1]], T[p2[0]][p2[1]], T[p3[0]][p3[1]]
    A_v = abs(2 * v2 - v1 - v3)
    return A_v


if __name__ == '__main__':
    print('This module is imported by the main runner script.')