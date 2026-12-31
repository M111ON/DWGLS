/*
 * geo_triangle_roll.h - triangle rolling walk on the subdivided
 * Thompson tetrahedron (owner design, 2026-12-30; 3D probe 2026-12-31).
 *
 * Geometry: ONE regular tetrahedron subdivided at edge midpoints gives
 * 4 corner tetrahedra + 1 central octahedron (vertices = 6 midpoints).
 * No direction class is chosen: the zero set is DERIVED from incidence.
 * An edge value is 0 iff the edge belongs to the central octahedron
 * (midpoint-midpoint pair at half the big edge length), else 1.
 * Measured (experiments triangle_3d_net_probe.py):
 *   - octa skeleton = exactly 12 edges;
 *   - every corner-tetra outer face reads exactly one 0 (011/101/110);
 *   - the 4 central inverted triangles read 000 -- they ARE octa faces
 *     and are excluded from the tetra walk;
 *   - crossing a 0-edge moves corner<->central, i.e. tetra cell <->
 *     octa cell (the prime-side flip on the folded solid).
 * Walking state therefore always has exactly two 1s. 111/000 are reserved
 * as front-back/top-bottom axis markers, never walking states.
 *
 * Rolling: the walker ROLLS over an edge each step (never steps straight
 * on one face). Face alternates up/down every roll; centre heading turns
 * 120deg every second roll (measured headings [0,0,2,2,4,4] in 60deg
 * units around a vertex). Six rolls around a surface vertex close the
 * hexagon ring exactly.
 *
 * Coordinates are doubled FCC integers: tetra vertices
 *   A(0,0,0) B(2,2,0) C(2,0,2) D(0,2,2)  (x2 scale below),
 * every pair at squared distance 8 (edge sqrt8). Midpoints stay integer
 * at this scale. Gear addition (seam value = sum of both sides) goes
 * through tr3_seam_sum: each side is read from its own face and the
 * shared-endpoint check is enforced (2D probe E verified the rule).
 * No malloc. Pure int.
 */

#ifndef GEO_TRIANGLE_ROLL_H
#define GEO_TRIANGLE_ROLL_H

#include <stdint.h>

typedef struct { int32_t x, y, z; } Tr3Pt;

/* Big tetra vertices (doubled scale), regular, edge^2 = 32 (x2 coords
 * below use factor 2 again so midpoints are integers: edge^2 = 32, and
 * midpoint-midpoint octa edges have squared length 8). */
static const Tr3Pt TR3_VERT[4] = {
    {0, 0, 0}, {4, 4, 0}, {4, 0, 4}, {0, 4, 4}
};
/* Big edges (vertex index pairs). */
static const uint8_t TR3_EDGES[6][2] = {
    {0,1}, {0,2}, {0,3}, {1,2}, {1,3}, {2,3}
};
/* Big faces (vertex index triples). */
static const uint8_t TR3_FACES[4][3] = {
    {0,1,2}, {0,1,3}, {0,2,3}, {1,2,3}
};

static inline Tr3Pt tr3_midpoint(uint32_t ei)
{
    Tr3Pt a = TR3_VERT[TR3_EDGES[ei % 6u][0]];
    Tr3Pt b = TR3_VERT[TR3_EDGES[ei % 6u][1]];
    Tr3Pt m = { (a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2 };
    return m;
}

static inline int32_t tr3_dist2(Tr3Pt a, Tr3Pt b)
{
    int32_t dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return dx*dx + dy*dy + dz*dz;
}

static inline int tr3_pt_eq(Tr3Pt a, Tr3Pt b)
{
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

/* Midpoint index 0..5 for a point, or -1. */
static inline int tr3_midpoint_index(Tr3Pt p)
{
    for (uint32_t i = 0; i < 6u; i++)
        if (tr3_pt_eq(p, tr3_midpoint(i))) return (int)i;
    return -1;
}

/* Octa edge iff both endpoints are midpoints at octa-edge distance
 * (half the big edge: squared length 8 at doubled scale). */
static inline int tr3_is_octa_edge(Tr3Pt a, Tr3Pt b)
{
    if (tr3_midpoint_index(a) < 0 || tr3_midpoint_index(b) < 0) return 0;
    return tr3_dist2(a, b) == 8;
}

/* Edge value: 0 on the octa skeleton, 1 elsewhere. */
static inline int tr3_edge_value(Tr3Pt a, Tr3Pt b)
{
    return tr3_is_octa_edge(a, b) ? 0 : 1;
}

/* Midpoint of the big edge between vertex indices u,v (unordered). */
static inline Tr3Pt tr3_edge_midpoint_v(uint32_t u, uint32_t v)
{
    if (u > v) { uint32_t t = u; u = v; v = t; }
    for (uint32_t i = 0; i < 6u; i++)
        if (TR3_EDGES[i][0] == u && TR3_EDGES[i][1] == v) return tr3_midpoint(i);
    Tr3Pt z = {0,0,0};
    return z;
}

/* Corner small triangle of big face f at corner vertex slot k
 * (k in 0..2 selects the face vertex). Correct construction: */
static inline void tr3_corner_tri(uint32_t f, uint32_t k, Tr3Pt out[3])
{
    uint8_t ctr = TR3_FACES[f & 3u][k % 3u];
    uint8_t o1  = TR3_FACES[f & 3u][(k + 1u) % 3u];
    uint8_t o2  = TR3_FACES[f & 3u][(k + 2u) % 3u];
    out[0] = TR3_VERT[ctr];
    out[1] = tr3_edge_midpoint_v(ctr, o1);
    out[2] = tr3_edge_midpoint_v(ctr, o2);
}

/* Central inverted triangle of big face f (an octa face). */
static inline void tr3_central_tri(uint32_t f, Tr3Pt out[3])
{
    uint8_t a = TR3_FACES[f & 3u][0], b = TR3_FACES[f & 3u][1], c = TR3_FACES[f & 3u][2];
    out[0] = tr3_edge_midpoint_v(a, b);
    out[1] = tr3_edge_midpoint_v(b, c);
    out[2] = tr3_edge_midpoint_v(c, a);
}

/* One face's OWN reading of its edge e (0..2 = edge (e,(e+1)%3)). */
static inline int tr3_face_edge_value(const Tr3Pt tri[3], uint32_t e)
{
    return tr3_edge_value(tri[e % 3u], tri[(e + 1u) % 3u]);
}

/* Gear seam: edge ea of face a meeting edge eb of face b. The two faces
 * must hold the SAME endpoint pair (unordered — inner octa edges are
 * walked reversed by the two faces, big-edge halves in the SAME
 * direction by their corner vertices) — anything else is not a seam
 * (-1). Each side's value is read from ITS OWN face
 * (tr3_face_edge_value on that face's ordered endpoints), then summed.
 * Both readings derive from the same unordered endpoint pair, so they
 * agree by construction today (values {0,1}); the seam sum is
 * therefore 0 (octa edge, both 0) or 2 (half edge, both 1) — a future
 * face-local rule that disagreed would break this. */
static inline int tr3_seam_sum(const Tr3Pt *a, uint32_t ea,
                               const Tr3Pt *b, uint32_t eb)
{
    Tr3Pt p = a[ea % 3u], q = a[(ea + 1u) % 3u];
    Tr3Pt r = b[eb % 3u], s = b[(eb + 1u) % 3u];
    int same = (tr3_pt_eq(p, r) && tr3_pt_eq(q, s)) ||
               (tr3_pt_eq(p, s) && tr3_pt_eq(q, r));
    if (!same) return -1;
    return tr3_face_edge_value(a, ea) + tr3_face_edge_value(b, eb);
}

/* Edge-value triple of a small triangle, packed (e01<<2)|(e12<<1)|e20
 * where eij is tr3_edge_value between point i and j. */
static inline uint32_t tr3_pattern3(const Tr3Pt tri[3])
{
    return (uint32_t)(tr3_edge_value(tri[0], tri[1]) * 4
                    + tr3_edge_value(tri[1], tri[2]) * 2
                    + tr3_edge_value(tri[2], tri[0]));
}

/* --- Rolling state machine (measured geometry, probe D) ---
 * heading in 60deg units (0..5), face 0=up/1=down.
 * Each roll flips the face; the centre heading advances +2 (120deg)
 * on flips into face 1, holds on flips into face 0. After 6 rolls:
 * heading and face both return to start (hexagon ring closes). */
typedef struct { uint8_t heading; uint8_t face; } Tr3Roll;

static inline void tr3_roll_step(Tr3Roll *s)
{
    s->face ^= 1u;
    if (s->face) s->heading = (uint8_t)((s->heading + 2u) % 6u);
}

#endif /* GEO_TRIANGLE_ROLL_H */
