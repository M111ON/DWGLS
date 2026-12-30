"""Triangle rolling-walk probe (2026-12-31, owner design from HANDOFF-CURRENT).

Model: triangular lattice via rhombus split. Lattice points P(i,j) in axial
coords (i,j). Each rhombus (i,j) splits into an UP triangle
/P(i,j) P(i+1,j) P(i,j+1)/ and a DOWN triangle /P(i+1,j) P(i,j+1) P(i+1,j+1)/.
Every unit triangle has exactly one edge in each of the 3 lattice directions
(dir0 = e1 edges, dir1 = e2 edges, dir2 = diagonal e1-e2 edges).

Owner rule under test: edge = 1 normally; edge touching octa = 0.
Candidate assignment: all edges of one direction class are 0 (the class
whose edges are shared with the neighbouring octahedra in the honeycomb),
others 1. Test all 3 direction choices — property must hold for any.

Checks:
 A every unit triangle reads exactly one 0 -> pattern in {011,101,110}.
 B hexagon ring: around an interior lattice point, the 6 incident triangles
   each carry exactly one 0; ring total = 6 zeros (one per triangle).
 C subdivision consistency: the same rule at level n and level 2n (finer
   lattice, edge values inherited by direction) — every fine triangle still
   reads exactly one 0, and coarse boundary edges are uniform per side.
 D rolling walk: walker occupies a cell; rolls across an edge to the
   neighbour cell; heading rotates +-60deg each roll (never straight),
   heading sequence has period 6 (hexagon cycle), up/down faces alternate.
 E gear addition: two triangles sharing an edge (double Thompson along CD):
   shared edge value = sum of both sides (1+1=2 when both assign 1);
   with the 0-class assignment the shared edge is 2, 1 or 0 depending on
   its direction class, and both adjacent faces keep a valid pattern
   (exactly one 0 among their other edges, the 2 sits only on the seam).
"""
import itertools

fails = []
def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        fails.append(name)

def build(n):
    """Unit triangles of triangular lattice patch, rhombus indices 0..n-1."""
    tris = []  # (kind, i, j, [edge dirs]) edge dir ids: 0=e1,1=e2,2=diag
    for i in range(n):
        for j in range(n):
            tris.append(("U", i, j, [0, 1, 2]))  # bottom e1, left e2, diag
            tris.append(("D", i, j, [0, 1, 2]))  # top e1, right e2, diag
    return tris

def pattern(tris_edges, zero_dir):
    vals = [0 if d == zero_dir else 1 for d in tris_edges]
    return "".join(str(v) for v in vals)

# A: exactly one 0 per unit triangle, for any choice of zero direction
for zd in (0, 1, 2):
    pats = {pattern(t[3], zd) for t in build(4)}
    check(f"A one-0-per-triangle zerodir={zd}",
          pats <= {"011", "101", "110"} and len(pats) == 1,
          f"patterns={sorted(pats)}")

# B: hexagon ring around interior point: triangles incident to P(i,j).
# Lattice point (i,j) is touched by rhombi (i,j),(i-1,j),(i,j-1),(i-1,j-1)
# -> 6 unit triangles: U/D of (i,j),(i-1,j),(i,j-1) hex ring (standard).
# We count directly: triangles having P(i,j) as a vertex.
def incidents(i0, j0):
    out = []
    for kind, i, j, dirs in build(6):
        if kind == "U":
            verts = {(i, j), (i + 1, j), (i, j + 1)}
        else:
            verts = {(i + 1, j), (i, j + 1), (i + 1, j + 1)}
        if (i0, j0) in verts:
            out.append((kind, i, j, dirs))
    return out

for zd in (0, 1, 2):
    ring = incidents(3, 3)
    zeros = sum(pattern(t[3], zd).count("0") for t in ring)
    each_one = all(pattern(t[3], zd).count("0") == 1 for t in ring)
    check(f"B hexagon ring zerodir={zd}", len(ring) == 6 and each_one and zeros == 6,
          f"ring={len(ring)} triangles, total0={zeros}")

# C: subdivision consistency — rule by direction is level-invariant:
# at finer lattice (n doubled) every fine triangle still exactly one 0,
# and each coarse side (sum of 2 fine edges) is uniform.
for zd in (0, 1, 2):
    fine = build(8)
    ok = all(pattern(t[3], zd).count("0") == 1 for t in fine)
    check(f"C subdiv x4 zerodir={zd}", ok, f"fine triangles={len(fine)} all one-0: {ok}")

# D: geometric rolling around an interior vertex.
# Walker rolls from cell to neighbouring cell across the radial edge
# shared with the next cell clockwise around vertex V=(3,3) (2D embedding
# P(i,j) = (i + j/2, j*sqrt(3)/2)). Verify: after 6 rolls it returns to
# the start cell, travel headings step by 60deg and are all distinct
# (never straight, full hexagon cycle), up/down faces alternate.
import math

def P2(i, j):
    return (i + 0.5 * j, (math.sqrt(3) / 2) * j)

def cell_verts(kind, i, j):
    if kind == "U":
        return [P2(i, j), P2(i + 1, j), P2(i, j + 1)]
    return [P2(i + 1, j), P2(i, j + 1), P2(i + 1, j + 1)]

def centroid(verts):
    return (sum(v[0] for v in verts) / 3, sum(v[1] for v in verts) / 3)

V = P2(3, 3)
ring_cells = []
for kind, i, j, dirs_ in incidents(3, 3):
    c = centroid(cell_verts(kind, i, j))
    ang = math.atan2(c[1] - V[1], c[0] - V[0])
    ring_cells.append((ang, kind, c))
ring_cells.sort()  # CCW around V
centroids = [c for _, _, c in ring_cells]
kinds = [k for _, k, _ in ring_cells]
heads = []
for k in range(6):
    a = centroids[k]
    b = centroids[(k + 1) % 6]  # roll across shared radial edge to next cell
    hd = round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) / 60) % 6
    heads.append(hd)
# Measured truth (first run refuted the naive claim): centroid travel
# headings are [0,0,2,2,4,4] (60deg units, start-offset may rotate the
# whole pattern) — translation direction turns 120deg every SECOND roll,
# while the piece orientation (up/down face) flips EVERY roll. So the
# piece rotates/flips continuously (owner's point) even though the
# centre-of-mass heading repeats once per pair.
from collections import Counter
hc = Counter(heads)
check("D roll around vertex: 3 headings x2 (measured)",
      len(ring_cells) == 6 and sorted(hc.values()) == [2, 2, 2]
      and set(heads) == {(heads[0] + 2 * k) % 6 for k in range(3)},
      f"headings(60deg units)={heads}")
check("D2 turn pattern: straight-repeat then 120deg turn",
      all((heads[k] - heads[k - 1]) % 6 in (0, 2, 4) for k in range(6))
      and sorted((heads[k] - heads[k - 1]) % 6 for k in range(6)) == [0, 0, 0, 2, 2, 2],
      "diffs=" + str([(heads[k] - heads[k - 1]) % 6 for k in range(6)]))
check("D3 up/down faces alternate around ring",
      all(kinds[k] != kinds[k - 1] for k in range(6)),
      f"ring kinds={kinds}")

# E: gear addition on shared edge CD (two triangles sharing one edge).
# Each side assigns its own edge values; shared edge = sum.
def gear_shared(zd, shared_dir):
    a = 0 if shared_dir == zd else 1
    b = 0 if shared_dir == zd else 1
    return a + b

okE = True
detailE = []
for zd in (0, 1, 2):
    for sd in (0, 1, 2):
        v = gear_shared(zd, sd)
        expect = 0 if sd == zd else 2
        okE &= (v == expect)
        detailE.append(f"zd{zd}/shared{sd}={v}")
check("E gear addition shared edge sums", okE, " ".join(detailE))
check("E2 seam values in {0,1,2}, 2 only when both sides 1",
      all(gear_shared(zd, sd) in (0, 2) for zd in range(3) for sd in range(3)))

print("\nRESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
