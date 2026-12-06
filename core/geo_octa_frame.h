/* core/geo_octa_frame.h — Direction Body: octahedron 14 directions / 24 orientations
 *
 * ตัวอ้างอิงทิศของ L-block = octahedron ตัวเดียว (owner 2026-12-07 "octa อันเดียวก็จบแล้ว")
 *
 *   14 directions = 6 vertices (±x,±y,±z) + 8 faces (±1,±1,±1)
 *   24 orientations = 6 vertices × 4 faces-around-a-vertex = 8 faces × 3 in-plane
 *                   = |octahedral rotation group| = 24 (เท่า FG_RING / 24)
 *
 * ray kind บอกโหมดเอง ไม่ต้องมี tie-break:
 *   vertex ray (center→vertex) = อยู่บนรอยต่อ → 4 หน้า (junction)
 *   face   ray (center→face)   = ตั้งฉากหน้าเดียว → 1 หน้า (clean)
 *
 * ทำไมไม่ต้อง tetrakis hexahedron: 14 ยอดของมัน = 6 ยอด octa (จุดกลางหน้า cube)
 * + 8 ทิศหน้า octa (= มุม cube) → octa มี 14 ครบแล้ว
 * ทำไมไม่ใช่ 20: 6 (octa vertices) ∪ 8 (octa faces) = 14; ถ้าไปบวก 6 "ทิศหน้า cube"
 * ซ้ำอีกจะได้ 20 ซึ่งนับซ้ำ 6 ตัว — 20 ที่ distinct จริงคือ vertex ของ dodecahedron
 *
 * Vertex index 0..5 เรียงตรงกับ MW6_DIR_* / geo_l6_orient (0=+X,1=-X,2=+Y,3=-Y,4=+Z,5=-Z)
 * เพื่อให้ L-block 6 ทิศเดิมเป็น subset ของชุดนี้ ไม่ต้องมีตารางที่สอง
 *
 * Header-only, int-only (triple ∈ {-1,0,1}), no float, no sqrt, no lookup table beyond 14 rows.
 * Depends: stdint only.
 */
#ifndef GEO_OCTA_FRAME_H
#define GEO_OCTA_FRAME_H

#include <stdint.h>

/* ═══════════════ CONSTANTS ═══════════════ */

#define OF_DIRS          14u   /* 6 vertices + 8 faces                     */
#define OF_ORIENTS       24u   /* 6 × 4 = 8 × 3 = octahedral rotation group */
#define OF_NDIR_VERTEX    6u
#define OF_NDIR_FACE      8u

#define OF_KIND_VERTEX    0u
#define OF_KIND_FACE      1u

#define OF_FACES_PER_VERTEX 4u

/* ═══════════════ ORIGIN TABLE (fix ครั้งเดียว) ═══════════════
 *
 * pos 0..5  = vertices  (+X,-X,+Y,-Y,+Z,-Z)  ← ตรง MW6_DIR_*
 * pos 6..13 = faces     (sx,sy,sz) เรียงแบบ binary 000..111 โดย 0 = +, 1 = -
 *             pos 6  = (+,+,+)   pos 7  = (+,+,-)
 *             pos 8  = (+,-,+)   pos 9  = (+,-,-)
 *             pos 10 = (-,+,+)   pos 11 = (-,+,-)
 *             pos 12 = (-,-,+)   pos 13 = (-,-,-)
 */
static const int8_t OF_DIR[OF_DIRS][3] = {
    { 1, 0, 0}, {-1, 0, 0},          /* 0 +X   1 -X   */
    { 0, 1, 0}, { 0,-1, 0},          /* 2 +Y   3 -Y   */
    { 0, 0, 1}, { 0, 0,-1},          /* 4 +Z   5 -Z   */
    { 1, 1, 1}, { 1, 1,-1},          /* 6       7     */
    { 1,-1, 1}, { 1,-1,-1},          /* 8       9     */
    {-1, 1, 1}, {-1, 1,-1},          /* 10     11     */
    {-1,-1, 1}, {-1,-1,-1}           /* 12     13     */
};

/* ═══════════════ CLASSIFY ═══════════════ */

/* 1 = face normal (ทุกแกนไม่เป็น 0), 0 = vertex · อื่น ๆ = ไม่ใช่ทิศในชุดนี้ */
static inline int of_is_face(int dx, int dy, int dz) {
    return (dx != 0) && (dy != 0) && (dz != 0);
}

static inline int of_is_vertex(int dx, int dy, int dz) {
    int nz = (dx != 0) + (dy != 0) + (dz != 0);
    return nz == 1;
}

/* ทิศ → index 0..13 หรือ 0xFF ถ้าไม่อยู่ในชุด 14
 * (ยอมรับเฉพาะ {-1,0,1}; ทิศแบบ (±1,0,±1) ไม่ใช่ octa direction) */
static inline uint32_t of_dir_of(int dx, int dy, int dz) {
    if (dx < -1 || dx > 1 || dy < -1 || dy > 1 || dz < -1 || dz > 1) return 0xFFu;
    for (uint32_t i = 0; i < OF_DIRS; i++)
        if (OF_DIR[i][0] == dx && OF_DIR[i][1] == dy && OF_DIR[i][2] == dz) return i;
    return 0xFFu;
}

static inline uint32_t of_dir_kind(uint32_t d) {
    return (d < OF_NDIR_VERTEX) ? OF_KIND_VERTEX : OF_KIND_FACE;
}

/* vertex dir → MW6_DIR_* (0..5) เพื่อให้ L-block 6 ทิศเดิม (geo_lblock6.h / mm_wang6.h)
 * ใช้เฟรมนี้ได้ตรง; face dir → 0xFF (6 ทิศของ mw6 ไม่มีหน้า)
 * เป็น identity เพราะ vertex index เรียงตรงกับ MW6_DIR_* ตามสัญญาในตาราง */
static inline uint32_t of_dir_mw6(uint32_t d) {
    return (d < OF_NDIR_VERTEX) ? d : 0xFFu;
}

/* ═══════════════ 24 ORIENTATIONS ═══════════════
 *
 * orientation(u) = vertex v = u/4, k = u%4 (k = หน้าที่ k รอบยอดนั้น)
 * 6×4 = 24 = ทุกคู่ (vertex, face ที่แตะยอดนั้น) พอดี — ไม่ซ้ำ ไม่ตก
 */
static inline uint32_t of_orient(uint32_t vertex, uint32_t k) {
    return (vertex % OF_NDIR_VERTEX) * OF_FACES_PER_VERTEX + (k % OF_FACES_PER_VERTEX);
}

static inline uint32_t of_orient_vertex(uint32_t u) { return (u % OF_ORIENTS) / OF_FACES_PER_VERTEX; }
static inline uint32_t of_orient_k(uint32_t u)      { return (u % OF_ORIENTS) % OF_FACES_PER_VERTEX; }

/* 4 หน้าที่แตะยอด v เรียงตาม k = 0..3
 * ยอด +X (1,0,0) แตะหน้า sx=+1 ทั้ง 4: (+,+,+),(+,+,-),(+,-,+),(+,-,-)
 * ลำดับ: คงแกนของยอดไว้ แล้วไล่ (sy,sz) แบบ binary 00,01,10,11 ด้วย 0=+,1=-
 * คืนจำนวนที่เขียน (4) */
static inline uint32_t of_vertex_faces(uint32_t v, uint32_t out[4]) {
    if (v >= OF_NDIR_VERTEX) return 0;
    const int8_t *ax = OF_DIR[v];          /* (±1,0,0) / (0,±1,0) / (0,0,±1) */
    static const int8_t bit[4][2] = {{1,1},{1,-1},{-1,1},{-1,-1}};
    uint32_t w = 0;
    for (uint32_t k = 0; k < 4; k++) {
        int t[3];
        if (ax[0]) { t[0] = ax[0]; t[1] = bit[k][0]; t[2] = bit[k][1]; }
        else if (ax[1]) { t[0] = bit[k][0]; t[1] = ax[1]; t[2] = bit[k][1]; }
        else { t[0] = bit[k][0]; t[1] = bit[k][1]; t[2] = ax[2]; }
        out[w++] = of_dir_of(t[0], t[1], t[2]);
    }
    return w;
}

/* ═══════════════ RAY DECODE ═══════════════
 *
 * center→(dir d) ตัดอะไร:
 *   face ray   → 1 หน้า (ตัวเอง)
 *   vertex ray → 4 หน้า (อยู่บนรอยต่อ = junction)
 * คืนจำนวนหน้า; out ต้องมี ≥ 4 ช่อง
 */
static inline uint32_t of_ray_faces(uint32_t d, uint32_t out[4]) {
    if (d >= OF_DIRS) return 0;
    if (of_dir_kind(d) == OF_KIND_FACE) { out[0] = d; return 1; }
    return of_vertex_faces(d, out);
}

/* face ray → ยอดทั้ง 3 ที่แตะหน้านั้น (ไว้ผูก orientation กลับ) */
static inline uint32_t of_face_vertices(uint32_t f, uint32_t out[3]) {
    if (f < OF_NDIR_VERTEX || f >= OF_DIRS) return 0;
    const int8_t *n = OF_DIR[f];
    uint32_t w = 0;
    for (uint32_t v = 0; v < OF_NDIR_VERTEX; v++) {
        const int8_t *ax = OF_DIR[v];
        /* ยอด v แตะหน้า f เมื่อแกนของ v ตรงกับเครื่องหมายของ n บนแกนนั้น */
        if (ax[0] && ax[0] == n[0]) out[w++] = v;
        else if (ax[1] && ax[1] == n[1]) out[w++] = v;
        else if (ax[2] && ax[2] == n[2]) out[w++] = v;
    }
    return w;   /* 3 */
}

#endif /* GEO_OCTA_FRAME_H */