/* tests/test_bub.c — Bottom-Up container (leaf rows only) — port ของ wgfp16_bub3.py
 *
 * พิสูจน์:
 *   T1  tree ถูกต้อง + path round-trip + M ตัวเดียว decode กลับเป็น L ได้ (ไม่มี flag bit)
 *   T2  subdivide: แถว 0..d ไม่ขยับ · address เก่าเป็น prefix ของ address ใหม่ ·
 *       merge(subdivide(x)) == x เป๊ะ
 *   T3  capacity: เก็บ leaf row เท่านั้น vs materialize ทุกแถว
 *   T4  skip-reads: อ่านเฉพาะ nibble ที่ไม่ใช่ 0
 *
 * ค่าคาดหวัง: กฎจาก wgfp16_bub3.py (valid_L / valid_M / from_paths) ไม่ใช่จากฟังก์ชันที่ทดสอบ
 * generator เป็น LCG deterministic → rerun ได้ผลเดิม
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "../core/geo_bub.h"

static uint8_t L[BUB_TOTAL_MAX], M[BUB_TOTAL_MAX], L2[BUB_TOTAL_MAX], M2[BUB_TOTAL_MAX];
static int pass = 0, fail = 0;
#define OK(c) do { if (c) { pass++; } else { fail++; printf("FAIL line %d\n", __LINE__); } } while (0)

/* ── deterministic LCG (แทน numpy rng ของ PoC) ── */
static uint64_t R;
static uint32_t rnd(uint32_t n) { R = R * 6364136223846793005ULL + 1442695040888963407ULL;
                                  return (uint32_t)((R >> 33) % n); }
static uint32_t gD, gP;
static void build(uint32_t d, uint32_t i) {
    if (d == gD || (d > 0u && rnd(100u) < gP)) { L[bub_off(d) + i] = (uint8_t)(1u << rnd(4u)); return; }
    uint32_t k = 1u + rnd(3u);                     /* POP_INTERNAL = (1,2,3) */
    uint32_t perm[4] = {0, 1, 2, 3};
    for (uint32_t j = 0; j < 4u; j++) { uint32_t t = j + rnd(4u - j);
        uint32_t tmp = perm[j]; perm[j] = perm[t]; perm[t] = tmp; }
    for (uint32_t j = 0; j < k; j++) build(d + 1u, (i << 2) | perm[j]);
}
static void gen(uint8_t *dst, uint32_t D, uint32_t p_pct) {
    gD = D; gP = p_pct;
    memset(L, 0, bub_total(D)); build(0u, 0u);
    memcpy(dst, L, bub_total(D));
}
static void seed(uint64_t s) { R = s; }

/* path round-trip: เก็บ path ของ leaf ทุกตัว → เขียนกลับ → ต้องเท่าเดิม */
static int paths_roundtrip(const uint8_t *src, uint32_t D) {
    static uint8_t ps[BUB_TOTAL_MAX][BUB_MAXD + 1];
    static uint8_t pl[BUB_TOTAL_MAX];
    uint32_t np = 0;
    for (uint32_t d = 0; d <= D; d++)
        for (uint32_t i = 0; i < bub_cells(d); i++) {
            uint8_t v = src[bub_off(d) + i];
            if (v) { bub_path_digits(d, i, v, ps[np]); pl[np] = (uint8_t)(d + 1u); np++; }
        }
    memset(L2, 0, bub_total(D));
    for (uint32_t n = 0; n < np; n++) bub_from_path(ps[n], pl[n], L2);
    return memcmp(L2, src, bub_total(D)) == 0;
}

int main(void) {
    OK(bub_total(BUB_MAXD) == BUB_TOTAL_MAX);   /* literal ตรงกับสูตร */
    seed(0x9E3779B97F4A7C15ULL);                /* seed ครั้งเดียว → แต่ละ tree ต่างกันจริง */

    /* ── T1 ── */
    const uint32_t PL[3] = {20u, 50u, 80u};
    uint32_t trees = 0, ok_valid = 0, ok_path = 0, ok_M = 0, ok_validM = 0;
    for (int t = 0; t < 3; t++)
        for (int it = 0; it < 300; it++) {
            gen(L, 5u, PL[t]); trees++;
            if (bub_valid_L(L, 5u)) ok_valid++;
            if (paths_roundtrip(L, 5u)) ok_path++;
            bub_derive(L, 5u, M);
            bub_L_from_M(M, 5u, L2);
            if (memcmp(L2, L, bub_total(5u)) == 0) ok_M++;
            if (bub_valid_M(M, 5u)) ok_validM++;
        }
    printf("T1 trees=%u  valid_L=%u  path_roundtrip=%u  M->L=%u  valid_M=%u\n",
           trees, ok_valid, ok_path, ok_M, ok_validM);
    OK(ok_valid == trees);
    OK(ok_path == trees);
    OK(ok_M == trees);
    OK(ok_validM == trees);

    /* ── T2 ── */
    uint32_t cnt = 0, rows_same = 0, prefix_ok = 0, mrg_ok = 0, sub_valid = 0;
    for (int it = 0; it < 400; it++) {
        gen(L, 5u, 50u);
        bub_derive(L, 5u, M);
        /* หา leaf ที่ depth 1..4 */
        uint32_t cd = 0, ci = 0, found = 0;
        for (uint32_t d = 1; d <= 4u && !found; d++)
            for (uint32_t i = 0; i < bub_cells(d); i++)
                if (L[bub_off(d) + i]) { cd = d; ci = i; found = 1; break; }
        if (!found) continue;
        cnt++;
        uint8_t old_dig[BUB_MAXD + 1], new_dig[BUB_MAXD + 1];
        uint32_t old_len = bub_path_digits(cd, ci, L[bub_off(cd) + ci], old_dig);
        memcpy(L2, L, bub_total(5u));
        uint32_t nc = rnd(4u);
        bub_subdivide(L2, cd, ci, nc);
        bub_derive(L2, 5u, M2);
        /* แถว 0..cd ต้องไม่ขยับ */
        if (memcmp(M, M2, (bub_off(cd + 1u)) * sizeof(uint8_t)) == 0) rows_same++;
        if (bub_valid_L(L2, 5u)) sub_valid++;
        /* prefix: leaf ใหม่ที่ (cd+1, 4ci+c) ต้องมี path ที่ขึ้นต้นด้วย old_dig */
        uint8_t c = (uint8_t)bub_hot_index(L[bub_off(cd) + ci]);
        uint32_t nl = bub_path_digits(cd + 1u, (ci << 2) + c, L2[bub_off(cd + 1u) + (ci << 2) + c], new_dig);
        if (nl == old_len + 1u && memcmp(old_dig, new_dig, old_len) == 0) prefix_ok++;
        if (bub_merge(L2, cd, ci) && memcmp(L2, L, bub_total(5u)) == 0) mrg_ok++;
    }
    printf("T2 trials=%u  rows_unchanged=%u  prefix=%u  merge_inverse=%u\n", cnt, rows_same, prefix_ok, mrg_ok);
    OK(cnt > 300u);
    OK(rows_same == cnt);
    OK(prefix_ok == cnt);
    OK(mrg_ok == cnt);
    OK(sub_valid == cnt);

    /* ── T3: capacity — bottom-up เก็บทุกแถว: จ่าย slot เพิ่ม 1.33x แต่ T4 อ่านน้อยกว่า 98-99% ── */
    printf("T3 depth 6: rows 0..6 vs leaf row alone (slots)\n");
    for (uint32_t h = 1; h <= 6u; h++) {
        uint32_t rows = bub_total(h);            /* แถว 0..h */
        uint32_t leafrow = bub_cells(h);         /* แถว leaf เดียว */
        printf("   h=%u  rows0..h=%u  leaf_row=%u  ratio=%.2fx\n",
               h, rows, leafrow, (double)rows / (double)leafrow);
    }
    OK(bub_total(6u) == 5461u);
    OK(bub_cells(6u) == 4096u);
    OK(bub_total(6u) > bub_cells(6u));           /* จ่าย slot เพิ่ม (1.33x) */
    OK(bub_total(6u) * 4u == 21844u);            /* = 4 × slots (นับเป็น bytes ที่ 1 B/slot) */

    /* ── T4: skip-reads ── */
    const uint32_t QL[3] = {10u, 40u, 80u};
    for (int t = 0; t < 3; t++) {
        uint32_t mn = 0xFFFFFFFFu, mx = 0, sum = 0;
        for (int it = 0; it < 200; it++) {
            gen(L, 6u, QL[t]);
            bub_derive(L, 6u, M);
            uint32_t nz = bub_nz(M, 6u);
            if (nz < mn) mn = nz;
            if (nz > mx) mx = nz;
            sum += nz;
        }
        uint32_t tot = bub_total(6u);
        printf("T4 p_leaf=%u%%: mean reads %.1f  max %u  vs all-slots %u -> saved %.1f%%\n",
               QL[t], (double)sum / 200.0, mx, tot, (1.0 - ((double)sum / 200.0) / (double)tot) * 100.0);
        OK(mx < tot);
        OK(mn > 0u);
    }

    /* ── T5: pop set คือ parameter (owner 2026-12-07) ──
     * tree ที่ root มีลูกครบ 4 (mask 1111): default (1,2,3) ต้องปฏิเสธ,
     * full (1,2,3,4) ต้องรับ · leaf 0xF ยังต้อง invalid เสมอ */
    {
        const uint32_t D = 2u;
        memset(L, 0, bub_total(D));
        L[bub_off(1u) + 0u] = 1u;
        L[bub_off(1u) + 1u] = 2u;
        L[bub_off(1u) + 2u] = 4u;
        L[bub_off(1u) + 3u] = 8u;
        bub_derive(L, D, M);
        OK(M[bub_off(0)] == 0xFu);                       /* full mask */
        OK(bub_child_mask(M, 0u, 0u) == 0xFu);
        OK(bub_is_leaf(M, D, 0u, 0u) == 0);              /* ไม่ใช่ leaf แม้ mask จะเต็ม */
        OK(bub_valid_L(L, D) == 0);                      /* default ปฏิเสธ 1111 */
        OK(bub_valid_M(M, D) == 0);
        OK(bub_valid_L_pops(L, D, BUB_POPS_FULL) == 1);  /* full รับ */
        OK(bub_valid_M_pops(M, D, BUB_POPS_FULL) == 1);
        bub_L_from_M(M, D, L2);
        OK(memcmp(L2, L, bub_total(D)) == 0);            /* M ตัวเดียว decode กลับได้ */
        OK(paths_roundtrip(L, D));
        L[bub_off(2u) + 0u] = 0xFu;                      /* leaf 0xF = ไม่ one-hot */
        OK(bub_valid_L_pops(L, D, BUB_POPS_FULL) == 0);
        OK(bub_valid_L_pops(L, D, BUB_POPS_DEFAULT) == 0);
    }

    printf("bub: %d PASS / %d FAIL\n", pass, fail);
    return fail ? 1 : 0;
}
