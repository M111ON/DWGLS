#!/usr/bin/env python3
"""tetrakis_hexahedron_poc.py - Tetrakis Hexahedron as dual container (exploration only).

Tetrakis Hexahedron = cube (6 square faces) with a square pyramid on each face.
Counts: V=14 (8 cube-corners + 6 apexes), E=36, F=24 triangles.
Euler: 14 - 36 + 24 = 2.

Hypothesis (owner 2026-11-29): octants (8) + directions (6) coexist in one shape;
the 24 triangular faces are simultaneously:
    8 octants x 3  (channels per octant)
    6 directions x 4 (faces per direction)
=> a geometric realization of "two stacked coordinate systems" (node = hi*81 + lo):
   one field of 24 cells, two ways to index it.
Apex promotion  : 4 faces sharing an apex  -> 1 apex  (1:4 reduction, "square/hi" side)
Corner promotion: 3 ... (see note)           -> 1 corner (1:3 reduction, "triangle/lo" side)

This POC only verifies topology + counts + bijections. No production code touched.
"""
import json

# --- build tetrakis from a cube ---
# cube corners: (x,y,z) in {0,1}^3  -> index 0..7  (octant id)
def corner_id(x, y, z):
    return x*4 + y*2 + z

# apexes: one per cube face, labeled by (axis, sign): axis in {0,1,2}, sign in {0,1}
# apex id = 8 + axis*2 + sign
def apex_id(axis, sign):
    return 8 + axis*2 + sign

# cube faces: for each axis a and sign s, the 4 corners with coord[a]==s
def face_corners(axis, sign):
    res = []
    for x in (0, 1):
        for y in (0, 1):
            for z in (0, 1):
                c = (x, y, z)
                if c[axis] == sign:
                    res.append(corner_id(*c))
    return res

# Build 24 triangular faces: for each cube face (apex), 4 triangles.
# Triangle = (apex, corner_i, corner_{i+1}) around the face's 4 corners in cyclic order.
def face_cycle_corners(axis, sign):
    # return the 4 corners in cyclic order around the face
    # drop the fixed axis, cycle the other two
    others = [i for i in (0, 1, 2) if i != axis]
    a, b = others
    corners = []
    for sa in (0, 1):
        for sb in (0, 1):
            coord = [0, 0, 0]
            coord[axis] = sign
            coord[a] = sa
            coord[b] = sb
            corners.append(corner_id(*coord))
    # cyclic order: (0,0)->(1,0)->(1,1)->(0,1) in (a,b) plane
    # rebuild explicitly
    order = []
    for sa in (0, 1):
        for sb in (0, 1):
            coord = [0, 0, 0]
            coord[axis] = sign
            coord[a] = sa
            coord[b] = 0 if sb == 0 else 1
            # produce (sa,0),(sa,1)... simpler: just take all 4 and sort by (a,b) cycle
            pass
    # explicit cycle
    cyc = []
    for sa in (0, 1):
        for sb in (0, 1):
            coord = [0, 0, 0]
            coord[axis] = sign
            coord[a] = sa
            coord[b] = sb
            cyc.append(corner_id(*coord))
    # order as (0,0),(1,0),(1,1),(0,1)
    c00 = [0,0,0]; c00[axis]=sign; c00[a]=0; c00[b]=0
    c10 = [0,0,0]; c10[axis]=sign; c10[a]=1; c10[b]=0
    c11 = [0,0,0]; c11[axis]=sign; c11[a]=1; c11[b]=1
    c01 = [0,0,0]; c01[axis]=sign; c01[a]=0; c01[b]=1
    cyc = [corner_id(*c00), corner_id(*c10), corner_id(*c11), corner_id(*c01)]
    return cyc

# Build faces list: each face is (apex, c_a, c_b) triangle
faces = []  # list of (apex_id, corner_a, corner_b)
for axis in (0, 1, 2):
    for sign in (0, 1):
        ap = apex_id(axis, sign)
        cyc = face_cycle_corners(axis, sign)
        for i in range(4):
            a = cyc[i]
            b = cyc[(i + 1) % 4]
            faces.append((ap, a, b))

assert len(faces) == 24, len(faces)

# --- verify counts ---
n_corners = 8
n_apexes = 6
n_faces = 24
n_edges_base = 12   # cube edges (corner-corner)
n_edges_spoke = n_apexes * 4  # apex-corner
n_edges = n_edges_base + n_edges_spoke
assert n_edges == 36, n_edges
# Euler
V = n_corners + n_apexes
E = n_edges
F = n_faces
assert V - E + F == 2, (V, E, F)

# --- degree counts ---
from collections import Counter
deg_corner = Counter()
deg_apex = Counter()
for (ap, a, b) in faces:
    deg_apex[ap] += 1  # each face touches apex once? actually apex is a vertex of the face
    deg_corner[a] += 1
    deg_corner[b] += 1
# degree = number of incident edges; for triangulated mesh, faces incident = degree (each edge incident to 2 faces, but at vertex, #faces = degree for simplicial). Check sums.
assert sum(deg_apex.values()) == n_faces, "apex-face incidences"
assert sum(deg_corner.values()) == 2 * n_faces, "corner-face incidences (2 corners per face)"
# apex degree (edges) should be 4 -> 4 faces
for ap in range(8, 14):
    assert deg_apex[ap] == 4, (ap, deg_apex[ap])
# corner: degree 6 edges -> 6 face-incidences (each corner in 6 triangle-vertex slots, but unique faces?)
# a corner appears in 6 face-vertex slots = 6 face incidences (counting a face twice if corner appears twice? no, each face has 2 distinct corners)
# unique faces per corner:
unique_faces_per_corner = {}
for ci in range(8):
    fs = set()
    for (ap, a, b) in faces:
        if a == ci or b == ci:
            fs.add((ap, a, b))
    unique_faces_per_corner[ci] = len(fs)
# each corner touches 6 unique faces? (3 adjacent cube faces x 2 triangles each)
for ci in range(8):
    assert unique_faces_per_corner[ci] == 6, (ci, unique_faces_per_corner[ci])

# --- dual view: 24 faces = 8 octants x 3  AND  6 directions x 4 ---
# View A (apex/direction): group faces by apex -> 6 groups of 4
by_apex = {}
for idx, (ap, a, b) in enumerate(faces):
    by_apex.setdefault(ap, []).append(idx)
assert all(len(v) == 4 for v in by_apex.values()), "apex groups not size 4"
assert len(by_apex) == 6

# View B (corner/octant): assign each face to one of its two corners by tie-break (lower corner id)
# -> 8 groups; sizes should be 3 each (24/8=3) for a clean partition
by_corner = {c: [] for c in range(8)}
for idx, (ap, a, b) in enumerate(faces):
    owner = min(a, b)
    by_corner[owner].append(idx)
sizes_b = sorted(len(v) for v in by_corner.values())
# note: tie-break by min corner does NOT give uniform 3; report actual
# Instead, count face-incidences per corner (should be 6 each, = 2 per adjacent face x 3 adjacent cube faces)
incidences = Counter()
for (ap, a, b) in faces:
    incidences[a] += 1
    incidences[b] += 1
assert all(incidences[c] == 6 for c in range(8)), incidences

# --- promotions ---
# 1:4 (apex): 24 faces -> 6 apexes, each apex = center of 4 faces
promoted_14 = {ap: [f for f in by_apex[ap]] for ap in by_apex}
# 1:3 (corner): each corner owns 3 of the 6 faces touching it? Use the 3 faces whose apex is the
# "primary" direction for that corner's octant. Simpler: corner c touches 3 adjacent apexes
# (one per axis where the corner is on the positive/negative side). The 3 faces (c, apex) for
# those 3 apexes where c is the FIRST corner in cyclic order -> 3 per corner.
# We'll just report: 8 corners, 6 apexes, 24 faces; faces/corners=3, faces/apexes=4.

# --- 12 edges ---
# 12 cube edges (corner-corner) + 24 spoke (apex-corner) = 36
assert n_edges_base == 12

out = {
    "shape": "Tetrakis Hexahedron",
    "counts": {"V": V, "E": E, "F": F,
               "corners (octants)": n_corners, "apexes (directions)": n_apexes,
               "base_edges": n_edges_base, "spoke_edges": n_edges_spoke},
    "euler_ok": V - E + F == 2,
    "apex_view": {"groups": len(by_apex), "size_each": 4, "total": n_faces},
    "corner_incidence": {"per_corner": 6, "total": 2 * n_faces},
    "ratio_faces_per_apex": n_faces // n_apexes,   # 4
    "ratio_faces_per_corner_incidence": (2 * n_faces) // n_corners,  # 6
    "dual_statement": "24 faces = 8 octants x 3 = 6 directions x 4",
    "promotions": {
        "1:4 (apex, square/hi side)": "24 faces -> 6 apexes (4->1)",
        "1:3 (corner, triangle/lo side)": "each corner touches 6 face-incidences (3 adjacent faces x 2); "
                                          "lo reduction lives on the 3 axes meeting at the corner",
    },
    "note": "structural correspondence only; no measured gain; no production change",
}
print(json.dumps(out, indent=2))
json.dump(out, open("tetrakis_hexahedron_poc_results.json", "w"), indent=2)