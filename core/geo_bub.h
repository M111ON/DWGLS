/* core/geo_bub.h — Bottom-Up container: leaf rows only; the path builds itself upward
 * ═══════════════════════════════════════════════════════════════════════════
 *
 * Port ของ `experiments/Wave-Geometric FP16 Engine/wgfp16_bub3.py`
 * (owner 2026-12-07: "ping the last (leaf) array → the whole path" — main result ของโฟลเดอร์นั้น)
 *
 * โมเดล (fan = 4, depth d row มี 4^d ช่อง; idx>>2 = parent, idx&3 = ลูกคนที่เท่าไร):
 *   L[d][i]  เก็บเฉพาะ leaf: one-hot (เลือก 1 ใน 4 ของลูก) · 0 = ไม่มีอะไร
 *   M[d][i]  มุมมองเต็ม: ถ้ามีลูก active ใด ๆ → INTERNAL, nibble = mask ของลูก (bit c = ลูก c ≠ 0)
 *                        ไม่งั้น                    → LEAF,     nibble = L[d][i]
 *   node เป็น leaf ก็ต่อเมื่อลูกทุกตัวเป็น 0 → M ตัวเดียว decode ได้ ไม่ต้องมี flag bit
 *
 * "bottom-up" คือ M ไม่ได้ถูกเก็บ: derive M จากล่างขึ้นบน (M[d] มาจาก M[d+1])
 * ดังนั้นแตะ leaf row ตัวเดียวก็ได้ path ทั้งเส้นกลับขึ้นมา
 *
 * กฎ: internal popcount อยู่ใน pop_mask (default {1,2,3}; BUB_POPS_FULL = {1,2,3,4}) · active node ห้าม 0000 · root active
 * subdivide 1/4 → 1/16: leaf (d,i,one-hot c) กลายเป็น internal, leaf ใหม่ที่ (d+1, 4i+c)
 *   และ nibble ที่ derive ของ node เดิม = one-hot เดิม → แถวบนไม่ขยับเลย
 *
 * int-only, no float, no malloc (เรียกใช้ต้องส่ง buffer เอง) — Depends: stdint เท่านั้น
 */
#ifndef GEO_BUB_H
#define GEO_BUB_H

#include <stdint.h>

#define BUB_FAN    4u
#define BUB_MAXD   6u
#define BUB_ONEHOT 0x0Fu              /* 1|2|4|8 */

/* ── allowed internal popcounts ──
 * bit k set = popcount k allowed. The PoC parameterises this
 * (wgfp16_bub3.py POP_INTERNAL, default (1,2,3)); the C port used to hard-code
 * it. Default keeps the old behaviour; BUB_POPS_FULL is the general presence
 * tree (owner 2026-12-07: use as many as needed). 0xF is never a valid leaf -
 * it is not one-hot - so allowing popcount 4 stays decodable without a flag. */
#define BUB_POPS_DEFAULT 0x0Eu        /* (1,2,3) */
#define BUB_POPS_FULL    0x1Eu        /* (1,2,3,4) */

/* 4^d */
static inline uint32_t bub_cells(uint32_t d) { return 1u << (2u * d); }
/* sum_{k=0..d-1} 4^k = (4^d - 1)/3 — offset ของแถว d ใน buffer แบน */
static inline uint32_t bub_off(uint32_t d) { return (bub_cells(d) - 1u) / 3u; }
/* จำนวนช่องทั้งหมดถึง depth D */
static inline uint32_t bub_total(uint32_t D) { return bub_off(D + 1u); }
/* ค่าคงที่สำหรับ buffer ที่ file scope (literal: (4^7-1)/3) — ตรวจด้วย test ว่าตรงกับ bub_total(BUB_MAXD) */
#define BUB_TOTAL_MAX 5461u

/* ── one-hot → index 0..3 (0xFF ถ้าไม่ใช่ one-hot) ── */
static inline uint32_t bub_hot_index(uint8_t nib) {
    switch (nib) {
        case 1u: return 0u; case 2u: return 1u; case 4u: return 2u; case 8u: return 3u;
        default: return 0xFFu;
    }
}

/* ── mask ของลูก: bit c = ลูก c ของ (d,i) active (อ่านจาก M แถว d+1) ── */
static inline uint8_t bub_child_mask(const uint8_t *M, uint32_t d, uint32_t i) {
    const uint8_t *ch = M + bub_off(d + 1u) + (i << 2);
    return (uint8_t)(((ch[0] != 0) ? 1u : 0u) | ((ch[1] != 0) ? 2u : 0u)
                   | ((ch[2] != 0) ? 4u : 0u) | ((ch[3] != 0) ? 8u : 0u));
}

/* ── derive M จาก L (bottom-up: M[d] มาจาก M[d+1]) ── */
static inline void bub_derive(const uint8_t *L, uint32_t D, uint8_t *M) {
    for (uint32_t i = 0; i < bub_cells(D); i++) M[bub_off(D) + i] = L[bub_off(D) + i];
    for (uint32_t d = D; d-- > 0u; ) {
        for (uint32_t i = 0; i < bub_cells(d); i++) {
            uint8_t l = L[bub_off(d) + i];
            M[bub_off(d) + i] = l ? l : bub_child_mask(M, d, i);
        }
    }
}

/* ── node (d,i) เป็น leaf ไหม — ตัดสินจาก M ตัวเดียว ไม่ต้องมี flag ── */
static inline int bub_is_leaf(const uint8_t *M, uint32_t D, uint32_t d, uint32_t i) {
    if (M[bub_off(d) + i] == 0) return 0;
    if (d == D) return 1;
    return bub_child_mask(M, d, i) == 0u;
}

/* ── L จาก M (leaf เท่านั้นที่เก็บค่า) ── */
static inline void bub_L_from_M(const uint8_t *M, uint32_t D, uint8_t *L) {
    for (uint32_t d = 0; d <= D; d++)
        for (uint32_t i = 0; i < bub_cells(d); i++) {
            uint8_t m = M[bub_off(d) + i];
            L[bub_off(d) + i] =
                (m && (d == D || bub_child_mask(M, d, i) == 0u)) ? m : 0u;
        }
}

/* ── ตรวจ L: root active · leaf เป็น one-hot · leaf ห้ามมีลูก · internal popcount ∈ pop_mask ── */
static inline int bub_valid_L_pops(const uint8_t *L, uint32_t D, uint8_t pop_mask) {
    uint8_t M[BUB_TOTAL_MAX];
    if (D > BUB_MAXD) return 0;
    bub_derive(L, D, M);
    if (M[bub_off(0)] == 0) return 0;
    for (uint32_t d = 0; d <= D; d++) {
        for (uint32_t i = 0; i < bub_cells(d); i++) {
            uint8_t l = L[bub_off(d) + i];
            if (l && bub_hot_index(l) == 0xFFu) return 0;
            if (d == D) continue;
            uint8_t mask = bub_child_mask(M, d, i);
            if (l && mask) return 0;                       /* leaf ที่มีลูก = invalid */
            if (!l && M[bub_off(d) + i]) {                 /* internal */
                int pc = ((mask & 1u) != 0) + ((mask & 2u) != 0)
                       + ((mask & 4u) != 0) + ((mask & 8u) != 0);
                if (!(pop_mask & (1u << pc))) return 0;
            }
        }
    }
    return 1;
}
static inline int bub_valid_L(const uint8_t *L, uint32_t D) {
    return bub_valid_L_pops(L, D, BUB_POPS_DEFAULT);
}

/* ── ตรวจ M ที่ materialize แล้วโดยไม่มี flag bit ── */
static inline int bub_valid_M_pops(const uint8_t *M, uint32_t D, uint8_t pop_mask) {
    if (D > BUB_MAXD || M[bub_off(0)] == 0u) return 0;
    for (uint32_t d = 0; d <= D; d++)
        for (uint32_t i = 0; i < bub_cells(d); i++) {
            uint8_t m = M[bub_off(d) + i];
            if (m == 0u) continue;
            if (d == D) { if (bub_hot_index(m) == 0xFFu) return 0; continue; }
            uint8_t mask = bub_child_mask(M, d, i);
            if (mask) {                                    /* internal: ต้องเท่า mask เป๊ะ */
                if (m != mask) return 0;
                int pc = ((mask & 1u) != 0) + ((mask & 2u) != 0)
                       + ((mask & 4u) != 0) + ((mask & 8u) != 0);
                if (!(pop_mask & (1u << pc))) return 0;
            } else if (bub_hot_index(m) == 0xFFu) return 0; /* leaf: ต้อง one-hot */
        }
    return 1;
}
static inline int bub_valid_M(const uint8_t *M, uint32_t D) {
    return bub_valid_M_pops(M, D, BUB_POPS_DEFAULT);
}

/* ── path ของ leaf (d,i): d หลักจาก index + หลักสุดท้าย = one-hot ──
 * คืนจำนวนหลัก (d+1) · out ต้องมี ≥ BUB_MAXD+1 ช่อง */
static inline uint32_t bub_path_digits(uint32_t d, uint32_t i, uint8_t one_hot,
                                       uint8_t *out) {
    for (uint32_t j = 0; j < d; j++) out[j] = (uint8_t)((i >> (2u * (d - 1u - j))) & 3u);
    out[d] = (uint8_t)bub_hot_index(one_hot);
    return d + 1u;
}

/* ── เขียน leaf กลับจาก path ── */
static inline void bub_from_path(const uint8_t *p, uint32_t len, uint8_t *L) {
    uint32_t d = len - 1u, i = 0;
    for (uint32_t j = 0; j < d; j++) i = (i << 2) | p[j];
    L[bub_off(d) + i] = (uint8_t)(1u << p[d]);
}

/* ── subdivide: leaf (d,i) → internal, leaf ใหม่ที่ (d+1, 4i+c) ── */
static inline void bub_subdivide(uint8_t *L, uint32_t d, uint32_t i, uint32_t new_c) {
    uint8_t c = (uint8_t)bub_hot_index(L[bub_off(d) + i]);
    L[bub_off(d) + i] = 0u;
    L[bub_off(d + 1u) + (i << 2) + c] = (uint8_t)(1u << new_c);
}

/* ── merge: กลับจาก subdivide (ลูก active เดียว) ── */
static inline int bub_merge(uint8_t *L, uint32_t d, uint32_t i) {
    int found = -1;
    for (uint32_t c = 0; c < 4u; c++)
        if (L[bub_off(d + 1u) + (i << 2) + c]) { if (found >= 0) return 0; found = (int)c; }
    if (found < 0) return 0;
    uint32_t ch = (i << 2) + (uint32_t)found;
    L[bub_off(d) + i] = (uint8_t)(1u << (ch & 3u));
    L[bub_off(d + 1u) + ch] = 0u;
    return 1;
}

/* ── นับช่องที่ต้องอ่านจริง (nonzero ใน M) — ตัววัด skip-reads ── */
static inline uint32_t bub_nz(const uint8_t *M, uint32_t D) {
    uint32_t n = 0;
    for (uint32_t i = 0; i < bub_total(D); i++) if (M[i]) n++;
    return n;
}

#endif /* GEO_BUB_H */