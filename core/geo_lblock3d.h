/* core/geo_lblock3d.h — L-Block ยกขึ้น 3D: วางบนหน้า cube ด้วย octa frame
 * ═══════════════════════════════════════════════════════════════════════════
 *
 * ต่อ geo_octa_frame.h (ทิศ) เข้ากับ geo_lblock.h (shape) — ชิ้นงานเดียวกัน
 * ไม่ประดิษฐ์รูปใหม่:
 *
 *   - รูป L 4 ช่อง มาจาก geo_lb_shape (2D, test แล้ว) ตาม rotation 0..3
 *   - วางบนหน้า cube = map ลงระนาบ (u,v) ของหน้านั้น: cell = center + x·u + y·v
 *   - 24 placements = 6 face normals × 4 in-plane rotations = of_orient (0..23)
 *     (face normal = ยอดของ octa = จุดกลางหน้าของ cube — ชุดเดียวกัน)
 *
 * ระนาบของหน้าเป็น integer ล้วน ไม่มีตาราง:
 *   normal index → axis a = i/2, sign s = (i&1) ? -1 : +1
 *   u = e_(a+1 mod 3),  v = s · e_(a+2 mod 3)   ⇒  u × v = normal (right-handed)
 *
 * Dependencies: stdint + geo_octa_frame.h + geo_lblock.h
 */
#ifndef GEO_LBLOCK3D_H
#define GEO_LBLOCK3D_H

#include <stdint.h>
#include "geo_octa_frame.h"
#include "geo_lblock.h"

/* ── ระนาบของหน้า: (u,v) ตั้งฉากกัน, u×v = normal ── */
static inline void of_plane_basis(uint32_t normal, int8_t u[3], int8_t v[3]) {
    uint32_t a = (normal % OF_NDIR_VERTEX) / 2u;      /* 0=x 1=y 2=z */
    int8_t s = (normal & 1u) ? (int8_t)-1 : (int8_t)1;
    int8_t uu[3] = {0, 0, 0}, vv[3] = {0, 0, 0};
    uu[(a + 1u) % 3u] = (int8_t)1;
    vv[(a + 2u) % 3u] = s;
    for (int k = 0; k < 3; k++) { u[k] = uu[k]; v[k] = vv[k]; }
}

/* ── L-block 3D: 4 cells บนระนาบของหน้า `normal` หมุนในระนาบตาม `rot` ── */
static inline void geo_l3_cells(const int32_t center[3], uint32_t normal,
                                uint32_t rot, int32_t cells[4][3]) {
    int32_t c2[4][2];
    int8_t u[3], v[3];
    of_plane_basis(normal, u, v);
    geo_lb_shape(0u, 0u, rot, c2);                    /* offset ในระนาบ */
    for (int i = 0; i < 4; i++)
        for (int k = 0; k < 3; k++)
            cells[i][k] = center[k] + c2[i][0] * (int32_t)u[k]
                                    + c2[i][1] * (int32_t)v[k];
}

/* ── rotation ของ 2D walk (R→0 D→1 L→2 U→3) → frame vertex (±X,+Y) ──
 * R=+X=0 · D=+Y=2 · L=-X=1 · U=-Y=3  → swap 2 บิต ไม่ต้องมีตาราง */
static inline uint32_t of_lb_rot_vertex(uint32_t rot) {
    return (((rot & 1u) << 1) | (rot >> 1)) % OF_NDIR_VERTEX;
}

#endif /* GEO_LBLOCK3D_H */