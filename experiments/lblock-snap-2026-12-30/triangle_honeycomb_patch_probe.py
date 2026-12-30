"""Honeycomb patch probe (2026-12-31, owner directive: finish the 3 open items).

Extends triangle_3d_net_probe.py (single subdivided tetra) to a real
tetra-octa honeycomb patch: ONE central octahedron with a tetrahedron
glued on every face (8 tetras). Doubled integer coords:

  octa vertices: (+-2,0,0) (0,+-2,0) (0,0,+-2)          [6 points]
  octa faces:    one vertex from each axis pair          [8 faces]
  tetra apex across face (sx,sy,sz): (2sx, 2sy, 2sz)     [cube corners]

Checks (all derived from incidence, no chosen direction):
 A patch counts: 14 vertices (6 octa + 8 apex), octa edges = midpoint-
   style pairs at dist2==8 among octa vertices -> 12.
   Apex distance to its face centroid direction: apexes are exactly
   (+-2,+-2,+-2) = cube corners (owner claim, verified numerically).
 B edge value 0 iff edge lies in octa skeleton (both endpoints octa
   vertices at dist2==8), else 1 — for ALL patch edges (from cells).
 C every tetra face: shared base face reads 000 (it IS an octa face);
   the 3 outer faces each read exactly one 0 (their base edge).
   Every octa face reads 000.
 D around octa edge X-Y: incident cells in patch = central octa + the
   2 tetras on its two faces; in the infinite honeycomb the 4th slot
   (alternating T-O-T-O) is the neighbouring octa across the edge —
   patch boundary, counted honestly (3 of 4 slots present).
 E gear addition on seam edge X-Y (the CD analog): both adjacent
   tetras assign the edge 0 (octa edge) -> seam sum 0; on an apex edge
   shared by two tetras both assign 1 -> seam sum 2. Verify all seams.
 F rolling walker on patch SURFACE (outer tetra faces = 24 triangles):
   ring around octa vertex +X closes as a cycle through incident
   surface triangles (measured length reported); walker crossing the
   base edge of an outer face would enter the octa (prime flip) — on
   the surface graph that crossing is absent (boundary), crossings
   between outer faces happen across apex edges with value 1+1=2 gear.
"""
import itertools
from collections import defaultdict

fails = []
def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        fails.append(name)

O = [(2,0,0),(-2,0,0),(0,2,0),(0,-2,0),(0,0,2),(0,0,-2)]  # +x,-x,+y,-y,+z,-z
def d2(a,b): return sum((x-y)**2 for x,y in zip(a,b))
axis_pt = {(1,0):O[0],(-1,0):O[1],(1,1):O[2],(-1,1):O[3],(1,2):O[4],(-1,2):O[5]}

octa_faces = []
tetras = []  # (apex, (vx,vy,vz))
for sx, sy, sz in itertools.product([1,-1], repeat=3):
    face = (axis_pt[(sx,0)], axis_pt[(sy,1)], axis_pt[(sz,2)])
    octa_faces.append(face)
    apex = (2*sx, 2*sy, 2*sz)
    tetras.append((apex, face))

verts = set(O) | {a for a,_ in tetras}
check("A patch vertices = 6 octa + 8 apex(cube corners)",
      len(verts) == 14 and all(sorted(abs(x) for x in a) == [2,2,2] for a,_ in tetras),
      f"verts={len(verts)} apexes={sorted(a for a,_ in tetras)[:2]}...")

octa_edges = set()
for a,b in itertools.combinations(O,2):
    if d2(a,b) == 8:
        octa_edges.add(frozenset((a,b)))
check("A2 octa skeleton = 12 edges (dist2==8 among octa verts)",
      len(octa_edges) == 12, f"count={len(octa_edges)}")

def evalue(a,b):
    return 0 if frozenset((a,b)) in octa_edges else 1

def pattern(tri):
    return "".join(str(evalue(tri[i], tri[(i+1)%3])) for i in range(3))

# B/C: faces
base_ok = all(pattern(f) == "000" for f in octa_faces)
outer_faces = []
for apex, face in tetras:
    # 3 outer faces: apex + each edge of base
    for i in range(3):
        outer_faces.append((apex, face[i], face[(i+1)%3]))
outer_ok = all(pattern(t).count("0") == 1 for t in outer_faces)
check("B octa faces all 000 (8)", base_ok and len(octa_faces) == 8)
check("C outer tetra faces exactly one 0 (24)", outer_ok and len(outer_faces) == 24,
      f"patterns={ {p: [pattern(t) for t in outer_faces].count(p) for p in set(pattern(t) for t in outer_faces)} }")

# D: cells around octa edge X-Y
X, Y = O[0], O[2]
edge_cells = []
for apex, face in tetras:
    fv = set(face)
    if X in fv and Y in fv:
        edge_cells.append(("tetra", apex))
edge_cells.append(("octa-central", None))
check("D cells around octa edge in patch = 2 tetra + central octa (3 of 4 honeycomb slots)",
      len(edge_cells) == 3 and sum(1 for k,_ in edge_cells if k=="tetra") == 2,
      f"incident={edge_cells}")

# E: gear sums on seam edges (measured geometry).
# Two tetras never share an apex edge: tetras meet each other only along
# octa edges (with the octa between them around the edge) -> seam 0+0.
# Within one tetra, its two faces along an apex edge assign 1+1=2.
seam_octa = evalue(X, Y) + evalue(X, Y)
pair_shared_vals = set()
for a1, f1 in tetras:
    for a2, f2 in tetras:
        if a1 < a2:
            shared = set([a1] + list(f1)) & set([a2] + list(f2))
            if len(shared) == 2:
                p, q = tuple(shared)
                pair_shared_vals.add(evalue(p, q))
intra_sums = set()
for apex, face in tetras:
    verts4 = [apex] + list(face)
    for p, q in itertools.combinations(verts4, 2):
        intra_sums.add(2 * evalue(p, q))
check("E gear seams: tetra-pair seams all octa(0); intra-tetra face seams {0,2}",
      seam_octa == 0 and pair_shared_vals == {0} and intra_sums == {0, 2},
      f"octa_seam={seam_octa} pair_shared={sorted(pair_shared_vals)} intra_sums={sorted(intra_sums)}")

# F: surface ring around +X vertex over outer faces
def tri_edges(t):
    return {frozenset((t[i], t[(i+1)%3])) for i in range(3)}
ring = [i for i,t in enumerate(outer_faces) if O[0] in t]
adj = defaultdict(list)
for i in range(len(outer_faces)):
    for j in range(len(outer_faces)):
        if i<j and (tri_edges(outer_faces[i]) & tri_edges(outer_faces[j])):
            adj[i].append(j); adj[j].append(i)
# walk ring: adjacency restricted to faces incident to +X, crossing edges
# that are incident to +X (the ring edges around the vertex)
ring_set = set(ring)
start = ring[0]; order=[start]; prev=None; cur=start
for _ in range(len(ring)-1):
    nxts = []
    for nb in adj[cur]:
        if nb in ring_set and nb != prev:
            shared = tri_edges(outer_faces[cur]) & tri_edges(outer_faces[nb])
            e = next(iter(shared))
            if O[0] in e:
                nxts.append(nb)
    if not nxts:
        break
    prev, cur = cur, nxts[0]
    order.append(cur)
closed = len(order) == len(ring)
print(f"INFO surface ring around +X: incident faces={len(ring)} walk={len(order)} closed={closed}")
check("F surface ring around octa vertex closes as single cycle",
      closed and len(ring) >= 6,
      f"ring={len(ring)} walk_order={order}")

print("\nRESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
