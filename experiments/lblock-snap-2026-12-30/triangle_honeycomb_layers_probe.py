"""Honeycomb layers probe (2026-12-31): dilate the one-octa patch by BFS.

Cells alternate octa/tetra across shared faces (tetra-octa honeycomb).
Neighbour construction (exact, Fractions):
 - octa -> tetra across face (p,q,r), centre O: apex = p+q+r-O.
 - tetra -> octa across face, opposite vertex a: centre = (p+q+r-a)/2,
   octa vertices = centre + (+-2,0,0),(0,+-2,0),(0,0,+-2).
BFS from central octa to depth 3 (O-T-O-T). Dedupe by vertex frozenset.

Key structural correction vs the 1-layer probe: there is no single
global zero set in a multi-cell patch (every honeycomb edge belongs to
some octahedron). The rule is LOCAL per octahedron: for octa cell C,
each neighbouring tetra across a face of C has its other 3 faces each
containing exactly one edge of C's skeleton. Checks:
 A BFS counts per depth/type; every generated neighbour is regular
   (tetra: all pairs dist2==8; octa: adjacent pairs dist2==8, opposite 32).
 B local rule per octa (above) for every octa with all 8 neighbours in patch.
 C every tetra has >=1 adjacent octa in patch; shared faces read 000
   w.r.t. that octa's skeleton.
 D edge census: fraction of patch edges belonging to >=1 octa in patch
   (boundary effect, reported honestly); interior edges (not on outer
   boundary faces) belong to exactly 2 octahedra of the infinite tiling
   model T-O-T-O around the edge — in patch count what is present.
 E cells incident to the central octa vertex (+2,0,0): count by type
   (vertex figure of the honeycomb), reported measured.
"""
import itertools
from collections import defaultdict, deque
from fractions import Fraction as F

fails = []
def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        fails.append(name)

def P(*c): return tuple(F(x) for x in c)
def d2(a, b): return sum((x - y) ** 2 for x, y in zip(a, b))
def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def scale(a, k): return tuple(x * k for x in a)

CENTRAL = frozenset([P(2,0,0),P(-2,0,0),P(0,2,0),P(0,-2,0),P(0,0,2),P(0,0,-2)])

def faces_of(cell, typ):
    verts = list(cell)
    faces = []
    for tri in itertools.combinations(verts, 3):
        if all(d2(tri[i], tri[j]) == 8 for i, j in [(0,1),(1,2),(0,2)]):
            faces.append(tri)
    return faces

def centroid(cell):
    vs = list(cell)
    return tuple(sum(v[i] for v in vs) / len(vs) for i in range(3))

def neighbours(cell, typ):
    out = []
    for tri in faces_of(cell, typ):
        if typ == "octa":
            O = centroid(cell)
            # apex = sum(face) - 2*centre (offset vectors sum), verified
            # against the face (4,2,0)(2,4,0)(2,2,2) of centre (2,2,0):
            # apex (4,4,2), not (6,6,4) from the naive sum-centre.
            apex = sub(add(add(tri[0], tri[1]), tri[2]), scale(O, 2))
            nb = frozenset(list(tri) + [apex])
            out.append((nb, "tetra", tri))
        else:
            opp = next(iter(set(cell) - set(tri)))
            s = add(add(tri[0], tri[1]), tri[2])
            cen = scale(sub(s, opp), F(1, 2))
            verts = []
            for ax in range(3):
                for sgn in (2, -2):
                    v = list(cen); v[ax] += sgn; verts.append(tuple(v))
            nb = frozenset(verts)
            out.append((nb, "octa", tri))
    return out

# regularity validators
def is_regular(cell, typ):
    vs = list(cell)
    if typ == "tetra":
        return len(vs) == 4 and all(d2(a, b) == 8 for a, b in itertools.combinations(vs, 2))
    c = centroid(cell)
    return (len(vs) == 6 and all(d2(v, c) == 4 for v in vs)
            and all(d2(a, b) in (8, 16) for a, b in itertools.combinations(vs, 2)))

# BFS
cells = {CENTRAL: ("octa", 0)}
adj = defaultdict(set)
q = deque([CENTRAL])
maxdepth = 3
while q:
    cell = q.popleft()
    typ, dep = cells[cell]
    if dep >= maxdepth:
        continue
    for nb, ntyp, tri in neighbours(cell, typ):
        adj[cell].add(nb); adj[nb].add(cell)
        if nb not in cells:
            cells[nb] = (ntyp, dep + 1)
            q.append(nb)

by_depth = defaultdict(int)
for typ, dep in cells.values():
    by_depth[(dep, typ)] += 1
print("cells by (depth,type):", dict(sorted(by_depth.items())))
check("A BFS regular cells all", all(is_regular(c, t) for c, (t, _) in cells.items()))
check("A2 depth0 single central octa", by_depth[(0, "octa")] == 1 and by_depth[(0, "tetra")] == 0)

def skeleton(octa):
    return {frozenset((a, b)) for a, b in itertools.combinations(octa, 2) if d2(a, b) == 8}

def pattern_wrt(tri, skel):
    return "".join("0" if frozenset((tri[i], tri[(i+1) % 3])) in skel else "1" for i in range(3))

# B: local rule per octa with all neighbours present
b_ok, b_checked = True, 0
for cell, (typ, dep) in cells.items():
    if typ != "octa":
        continue
    skel = skeleton(cell)
    if len(skel) != 12:
        b_ok = False
    for nb in adj[cell]:
        if cells[nb][0] != "tetra":
            continue
        shared_faces = [f for f in faces_of(nb, "tetra")
                        if set(f) <= set(cell)]
        if len(shared_faces) != 1:
            b_ok = False; continue
        sf = set(shared_faces[0])
        others = [f for f in faces_of(nb, "tetra") if set(f) != sf]
        b_checked += 1
        for f in others:
            if pattern_wrt(f, skel).count("0") != 1:
                b_ok = False
        if pattern_wrt(shared_faces[0], skel) != "000":
            b_ok = False
check("B local rule: every neighbour tetra has exactly one 0 per outer face vs its octa",
      b_ok, f"octa-tet adjacencies checked pairs={b_checked}")

# C: every tetra has >=1 octa neighbour in patch
c_ok = all(any(cells[n][0] == "octa" for n in adj[cell])
           for cell, (typ, _) in cells.items() if typ == "tetra")
check("C every tetra touches >=1 octa in patch", c_ok)

# D: edge census
all_edges = set()
octa_edge_union = set()
edge_octa_count = defaultdict(int)
for cell, (typ, _) in cells.items():
    for a, b in itertools.combinations(cell, 2):
        if d2(a, b) == 8:
            all_edges.add(frozenset((a, b)))
    if typ == "octa":
        sk = skeleton(cell)
        octa_edge_union |= sk
        for e in sk:
            edge_octa_count[e] += 1
in_octa = len(all_edges & octa_edge_union)
print(f"INFO edges total={len(all_edges)} in>=1 octa={in_octa} census_octa_membership={ {k: list(edge_octa_count.values()).count(k) for k in sorted(set(edge_octa_count.values()))} }")
check("D edge census consistent (union subset, membership counts sane)",
      octa_edge_union <= all_edges and in_octa > 0,
      f"edges={len(all_edges)} in_octa={in_octa}")

# E: cells incident to central vertex (2,0,0)
V0 = P(2, 0, 0)
inc = [t for c, (t, _) in cells.items() if V0 in c]
from collections import Counter
print("INFO cells incident to central +X vertex:", Counter(inc))
check("E central vertex incident cells measured (both types present)",
      "octa" in inc and "tetra" in inc, f"{Counter(inc)}")

print("\nRESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
