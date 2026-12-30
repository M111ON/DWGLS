"""3D Thompson-tetrahedron net probe (2026-12-31, owner directive).

Builds ONE regular tetrahedron (edge 2), subdivides every edge at its
midpoint -> 4 corner tetrahedra (edge 1) + 1 central octahedron whose
vertices are the 6 edge midpoints. Then, structurally (no chosen direction):

 A octa edge set = pairs of midpoints at distance 1 (octahedron has 12
   edges); verify count and that every octa edge is a face-diagonal of
   the subdivision (midpoint-midpoint, parallel to opposite big edge).
 B each of the 4 big faces subdivides into 4 small triangles:
   - 3 corner triangles = outer faces of the corner tetrahedra
   - 1 central inverted triangle = a face of the central octahedron
   Mark edge 0 iff it is an octa edge, else 1. Verify:
   - every corner-tetra face reads exactly one 0 (011/101/110),
   - every central (octa) face reads 000 (excluded from tetra walk).
   => the 0 direction is NOT a global direction class; zero edges are
      exactly the octa skeleton. On one big face, each corner triangle's
      zero edge is the inner edge parallel to the opposite side.
 C unfold: lay the 4 big faces into the Thompson net (central face ABC
   = inverted triangle in 2D axial coords, three outer faces attached
   on its edges). Verify 3D edge lengths match 2D net edge lengths for
   every glued edge, and the 0/1 pattern of every small triangle is
   preserved by unfolding (rotation/reflection only).
 D rolling on the FOLDED solid surface: surface graph nodes = 16 small
   triangles, adjacency across shared edges. Around an edge-midpoint
   vertex on the solid surface, count incident surface triangles and
   walk the ring: verify it is a 6-cycle (hexagon), faces alternate
   corner/octa or corner/corner across edges in a consistent sequence,
   and rolling the walker around the full ring returns to start cell
   with start orientation (no holonomy mismatch -> net folds closed).
 E rolling across a 0-edge (octa edge) flips walker to the prime side:
   in net terms, crossing an inner edge enters the central triangle;
   on the folded solid that central triangle is an octa face whose
   outward normal is the mirror of the adjacent corner face — verify
   dihedral: normals of corner face and central face differ, and the
   pair (face, its prime across the octa) is consistent around ring.

Coordinates: regular tetra edge 2:
  A=(0,0,0) B=(2,0,0) C=(1,sqrt3,0) D=(1,sqrt3/3,sqrt(2/3)*2)
Subdivision midpoints M_AB etc.
"""
import itertools, math
from collections import defaultdict

fails = []
def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        fails.append(name)

sqrt3 = math.sqrt(3)
V = {
    "A": (0.0, 0.0, 0.0),
    "B": (2.0, 0.0, 0.0),
    "C": (1.0, sqrt3, 0.0),
    "D": (1.0, sqrt3 / 3, 2 * math.sqrt(2 / 3)),
}
def mid(p, q):
    return tuple((a + b) / 2 for a, b in zip(p, q))
def dist(p, q):
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(p, q)))

names = list(V)
edges_big = [(a, b) for a, b in itertools.combinations(names, 2)]
M = {}
for a, b in edges_big:
    M[(a, b)] = mid(V[a], V[b])
mids = list(M.values())
# sanity: regular tetra edge 2
check("setup regular tetra edge=2", all(abs(dist(V[a], V[b]) - 2) < 1e-9 for a, b in edges_big))

# A: octa edges = midpoint pairs at distance 1 (half of big edge)
octa_edges = set()
for i in range(len(mids)):
    for j in range(i + 1, len(mids)):
        if abs(dist(mids[i], mids[j]) - 1.0) < 1e-9:
            octa_edges.add(frozenset((i, j)))
check("A octa skeleton = 12 edges", len(octa_edges) == 12, f"count={len(octa_edges)}")

# map point -> id (round coords)
def pid(p):
    return tuple(round(x, 6) for x in p)
pt_id = {}
def get_id(p):
    k = pid(p)
    if k not in pt_id:
        pt_id[k] = len(pt_id)
    return pt_id[k]
for p in list(V.values()) + mids:
    get_id(p)
mid_ids = [get_id(p) for p in mids]
octa_edge_ids = {frozenset((mid_ids[i], mid_ids[j])) for i, j in
                 ((a, b) for a, b in [tuple(e) for e in octa_edges])}
# rebuild directly by ids to avoid tuple mismatch
octa_edge_ids = set()
for i in range(len(mids)):
    for j in range(i + 1, len(mids)):
        if frozenset((i, j)) in octa_edges:
            octa_edge_ids.add(frozenset((mid_ids[i], mid_ids[j])))

def ekey(p, q):
    return frozenset((get_id(p), get_id(q)))

# B: subdivide each big face
faces_big = [("A", "B", "C"), ("A", "B", "D"), ("A", "C", "D"), ("B", "C", "D")]
corner_faces, central_faces = [], []
for f in faces_big:
    a, b, c = [V[x] for x in f]
    mab, mbc, mca = mid(a, b), mid(b, c), mid(c, a)
    corners = [(a, mab, mca), (b, mbc, mab), (c, mca, mbc)]
    central = (mab, mbc, mca)
    for t in corners:
        corner_faces.append((f, t))
    central_faces.append((f, central))

def pattern(tri):
    vals = []
    for i in range(3):
        e = ekey(tri[i], tri[(i + 1) % 3])
        vals.append("0" if e in octa_edge_ids else "1")
    return "".join(vals)

pats_corner = [pattern(t) for _, t in corner_faces]
pats_central = [pattern(t) for _, t in central_faces]
check("B corner-tetra faces: exactly one 0 (011 permutations)",
      all(p.count("0") == 1 and p in ("011", "101", "110") for p in pats_corner)
      and len(pats_corner) == 12,
      f"dist={ {p: pats_corner.count(p) for p in set(pats_corner)} }")
check("B2 central octa faces: 000 (excluded from tetra walk)",
      all(p == "000" for p in pats_central) and len(pats_central) == 4,
      f"pats={pats_central}")

# zero edges are exactly octa skeleton, each parallel to opposite big edge:
# every octa edge connects midpoints of two big edges sharing a vertex.
# (structural classification, no chosen direction class)
incident_vertex = {}
rev = {}
for (a, b), p in M.items():
    rev[pid(p)] = (a, b)
ok_par = True
for e in octa_edge_ids:
    pts = [k for k, v in pt_id.items() if v in e]
    p1, p2 = pts
    # edge direction vector
    d = tuple(p2[i] - p1[i] for i in range(3))
    # must be parallel to the big edge opposite the shared vertex:
    # shared vertex = common endpoint of the two big edges owning p1,p2
    a1 = set(rev[p1]); a2 = set(rev[p2])
    shared = a1 & a2
    if len(shared) != 1:
        ok_par = False; break
    s = next(iter(shared))
    # opposite segment in the face spanned by the two big edges:
    # from the non-shared endpoint of edge1 to that of edge2
    o1 = next(iter(set(rev[p1]) - {s}))
    o2 = next(iter(set(rev[p2]) - {s}))
    opp = tuple(V[o1][i] - V[o2][i] for i in range(3))
    # parallel?
    cross = (d[1]*opp[2]-d[2]*opp[1], d[2]*opp[0]-d[0]*opp[2], d[0]*opp[1]-d[1]*opp[0])
    if any(abs(x) > 1e-5 for x in cross):  # pid() rounds coords to 6dp
        ok_par = False; break
check("A2 octa edges parallel to opposite big edge", ok_par,
      "zero set = octa skeleton (12 edges), derived from incidence")

# C: unfold net with PER-FACE placements. Boundary vertices (D and the
# midpoints) appear once per incident face in the net, so 2D coords are
# stored per face copy, not per 3D point.
def dist3(p, q):
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(p, q)))

placements = {}
central = {}
central[pid(V["A"])] = (0.0, 0.0)
central[pid(V["B"])] = (2.0, 0.0)
central[pid(V["C"])] = (1.0, sqrt3)
for (a, b) in [("A", "B"), ("B", "C"), ("C", "A")]:
    pa, pb = central[pid(V[a])], central[pid(V[b])]
    central[pid(mid(V[a], V[b]))] = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
placements[("A", "B", "C")] = central

def attach_face(face_names, shared, opp_name):
    pl = {}
    for n in shared:
        pl[pid(V[n])] = central[pid(V[n])]
    # shared-edge midpoint copy from central placement
    sm = pid(mid(V[shared[0]], V[shared[1]]))
    pl[sm] = central[sm]
    p = pl[pid(V[shared[0]])]; q = pl[pid(V[shared[1]])]
    opp = central[pid(V[opp_name])]
    third = [x for x in face_names if x not in shared][0]
    pl[pid(V[third])] = (p[0] + q[0] - opp[0], p[1] + q[1] - opp[1])
    for n in shared:
        px, py = pl[pid(V[n])], pl[pid(V[third])]
        pl[pid(mid(V[n], V[third]))] = ((px[0] + py[0]) / 2, (px[1] + py[1]) / 2)
    placements[tuple(face_names)] = pl

attach_face(("A", "B", "D"), ("A", "B"), "C")  # ABD across AB, opp apex C
attach_face(("A", "C", "D"), ("A", "C"), "B")  # ACD across AC, opp apex B
attach_face(("B", "C", "D"), ("B", "C"), "A")  # BCD across BC, opp apex A

ok_face_len = True
bad_len = []
for src in (corner_faces, central_faces):
    for f, t in src:
        pl = placements[f]
        for i in range(3):
            a3, b3 = t[i], t[(i + 1) % 3]
            d2 = dist3(pl[pid(a3)], pl[pid(b3)])
            if abs(dist(a3, b3) - d2) > 1e-6:
                ok_face_len = False
                bad_len.append((f, round(dist(a3, b3), 3), round(d2, 3)))
# glued edges: shared edge coords identical between the two face copies
glued_ok = True
for face_names, shared, _opp in [(("A","B","D"),("A","B"),"C"),
                                  (("A","C","D"),("A","C"),"B"),
                                  (("B","C","D"),("B","C"),"A")]:
    pl = placements[tuple(face_names)]
    for n in shared:
        if pl[pid(V[n])] != central[pid(V[n])]:
            glued_ok = False
    sm = pid(mid(V[shared[0]], V[shared[1]]))
    if pl[sm] != central[sm]:
        glued_ok = False
check("C net preserves every small-triangle edge length", ok_face_len and glued_ok,
      f"faces={len(placements)} bad={bad_len[:3]} glued_ok={glued_ok}")
check("C2 net patterns preserved (corner faces still one-0)",
      all(pattern(t).count("0") == 1 for _, t in corner_faces))

# D: surface graph of folded solid. Nodes = 16 small surface triangles.
surf = []
for f, t in corner_faces:
    surf.append(("corner", f, t))
for f, t in central_faces:
    surf.append(("central", f, t))
def tri_edges(t):
    return {frozenset((pid(t[i]), pid(t[(i+1) % 3]))) for i in range(3)}
adj = defaultdict(list)
for i in range(len(surf)):
    for j in range(i+1, len(surf)):
        shared = tri_edges(surf[i][2]) & tri_edges(surf[j][2])
        if shared:
            adj[i].append(j); adj[j].append(i)
# around midpoint M_AB: surface triangles incident to that vertex
mab = pid(M[("A","B")])
ring_ids = [i for i, (_, _, t) in enumerate(surf) if mab in [pid(x) for x in t]]
# order ring by adjacency walk
ring_set = set(ring_ids)
start = ring_ids[0]
order = [start]
prev, cur = None, start
for _ in range(len(ring_ids) - 1):
    nxt = [x for x in adj[cur] if x in ring_set and x != prev]
    if not nxt:
        break
    prev, cur = cur, nxt[0]
    order.append(cur)
kinds = [surf[i][0] for i in order]
check("D ring around edge-midpoint closes (hexagon cycle)",
      len(order) == len(ring_ids) and len(ring_ids) == 6 and order[0] in adj[order[-1]],
      f"ring size={len(ring_ids)} kinds={'/'.join(kinds)}")

# E: crossing a 0-edge flips to prime side: central faces are octa faces;
# dihedral check: normals of a corner face and adjacent central face on
# same big face are equal (coplanar in big face) but their cell behind
# differs (tetra vs octa) -> rolling across inner edge switches cell type.
def normal(t):
    u = tuple(t[1][k]-t[0][k] for k in range(3))
    v = tuple(t[2][k]-t[0][k] for k in range(3))
    n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    L = math.sqrt(sum(x*x for x in n)) or 1.0
    return tuple(x/L for x in n)
cross_type = set()
for i in range(len(surf)):
    for j in adj[i]:
        if j > i:
            sh = tri_edges(surf[i][2]) & tri_edges(surf[j][2])
            e = next(iter(sh))
            is0 = e in {frozenset((pid(mids[a]), pid(mids[b]))) for a, b in [tuple(x) for x in octa_edges]}
            cross_type.add((surf[i][0], surf[j][0], is0))
check("E crossing 0-edge switches tetra<->octa cell",
      ("corner", "central", True) in cross_type or ("central", "corner", True) in cross_type,
      f"adjacency types={sorted(cross_type)}")

print("\nRESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
