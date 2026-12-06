/* core/geo_moore.h — Moore (closed-loop) curve: the walk that matches the torus
 * ═══════════════════════════════════════════════════════════════════════════
 *
 * ทำไม Moore ไม่ใช่ Hilbert (เหตุผลมาจาก torus ไม่ใช่รสนิยม):
 *   field เป็น torus + seam-free (tests/test_tess_torus.c) → ต้องการ curve ที่ "ปิดวง"
 *     Moore   : ก้าว d = n²−1 → 0 เป็น unit step (1 ช่อง) — เดินวนได้ไม่ตกขอบ
 *     Hilbert : ก้าวเดียวกันห่าง n−1 ช่อง (เปิด) = seam jump
 *   วัดจริง n = 2,4,8,16,32: Moore closure = 1 ทุก n · Hilbert gap = n−1
 *
 * ที่มา — ไม่ได้เดา: experiments/moore-derive-2026-12-07/moore_derive.py ค้นหา
 * (quad order × rotations) ที่ทำให้ 4 Hilbert(n/2) ต่อกันเป็นวงจริง (unit ทุกก้าว
 * รวมปิดวง, coverage ครบ, ไม่มีก้าวทะแยง)
 *   พบชุดเดียวใช้ได้ทุก power of 2:  quad_order = (0,2,3,1) · rots = (1,1,3,3)
 *   ยืนยัน coverage + closed + axial ครบ n = 2..32 (สคริปต์เดียวกัน ส่วน verify)
 *
 * โครงสร้าง: Moore(n) = 4 × Hilbert(n/2) เรียงเป็นวง — reuse geo_lb_d2xy (ไม่เขียน Hilbert ซ้ำ)
 *
 * Dependencies: stdint + geo_lblock.h
 */
#ifndef GEO_MOORE_H
#define GEO_MOORE_H

#include <stdint.h>
#include "geo_lblock.h"

/* ค่าคงที่ที่ derive ได้ (ดูหัวไฟล์) */
static const uint8_t MOORE_QPERM[4] = {0u, 2u, 3u, 1u};   /* quadrant ลำดับรอบวง */
static const uint8_t MOORE_ROT[4]   = {1u, 1u, 3u, 3u};   /* rotation ต่อ quadrant */
static const uint8_t MOORE_QX[4]    = {0u, 1u, 0u, 1u};   /* origin (× m) */
static const uint8_t MOORE_QY[4]    = {0u, 0u, 1u, 1u};

/* ── หมุน (x,y) ในบล็อก m×m ตาม r (0..3) ── */
static inline void geo_moore_rot(uint32_t x, uint32_t y, uint32_t m, uint32_t r,
                                 uint32_t *ox, uint32_t *oy) {
    switch (r & 3u) {
        case 1u: *ox = m - 1u - y; *oy = x;            break;
        case 2u: *ox = m - 1u - x; *oy = m - 1u - y;   break;
        case 3u: *ox = y;          *oy = m - 1u - x;   break;
        default: *ox = x;          *oy = y;            break;
    }
}

/* ── order n (power of 2, n ≥ 2): d → (x,y) บน Moore closed curve ── */
static inline void geo_moore_d2xy(uint32_t d, uint32_t n, uint32_t *x, uint32_t *y) {
    uint32_t m = n >> 1;
    uint32_t sub = m * m;
    uint32_t qi = (d / sub) & 3u;
    uint32_t local = d % sub;
    uint32_t q = MOORE_QPERM[qi];
    uint32_t lx, ly, rx, ry;
    geo_lb_d2xy(local, m, &lx, &ly);
    geo_moore_rot(lx, ly, m, MOORE_ROT[qi], &rx, &ry);
    *x = (uint32_t)MOORE_QX[q] * m + rx;
    *y = (uint32_t)MOORE_QY[q] * m + ry;
}

/* ── ทิศเข้า d (wrap ปิดวง n²−1 → 0) — คืนหนึ่งใน 4 ทิศหลัก ── */
static inline void geo_moore_direction(uint32_t d, uint32_t n,
                                       int32_t *dx, int32_t *dy) {
    uint32_t nn = n * n;
    uint32_t dp = (d + nn - 1u) % nn;
    uint32_t xp, yp, x, y;
    geo_moore_d2xy(dp, n, &xp, &yp);
    geo_moore_d2xy(d, n, &x, &y);
    int32_t vx = (int32_t)x - (int32_t)xp;
    int32_t vy = (int32_t)y - (int32_t)yp;
    if (vx > 1) vx = -1;
    if (vx < -1) vx = 1;
    if (vy > 1) vy = -1;
    if (vy < -1) vy = 1;
    *dx = vx; *dy = vy;
}

#endif /* GEO_MOORE_H */