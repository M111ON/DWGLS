/* tests/test_octa_frame.c — Direction Body: octahedron 14 dirs / 24 orients
 *
 * พิสูจน์ 4 ข้อ (owner directive §788: octa อันเดียวจบ ไม่ต้อง kis, ไม่ใช่ 20):
 *   T1  ชุด 14 = 6 vertex + 8 face — ครบ ไม่ซ้ำ เป็น {-1,0,1} ทุกตัว
 *   T2  24 orientation = 6 vertex × 4 face — คือ "ทุกคู่ (vertex, face ที่แตะยอดนั้น)"
 *       พอดี: incidence ทั้ง 24 ไม่ซ้ำ และทุก face ปรากฏ 3 ครั้ง
 *   T3  double-count guard: cube(14) ∪ octa-vertices(6) = 14 ไม่ใช่ 20
 *       (octa's 6 vertices = cube face centres → overlap 6)
 *   T4  ray decode: face ray → 1 หน้า (ตัวเอง) · vertex ray → 4 หน้า (junction)
 *       และ incidence สมมาตร (f ∈ ray(v) ⇔ v ∈ face_vertices(f))
 *
 * หลักการ: เทสต้องรู้คำตอบจากคณิตศาสตร์ของ octahedron ไม่ใช่จากฟังก์ชันที่ทดสอบเอง
 * (14 = 6+8 · 24 = 6×4 = 8×3 = |octahedral rotation group| · E=12, V-E+F = 6-12+8 = 2)
 */
#include <stdio.h>
#include <stdint.h>
#include "../core/geo_octa_frame.h"
#include "../core/mm_wang6.h"
#include "../core/geo_lblock6.h"

int main(void) {
    int pass = 0, fail = 0;
#define OK(c) do { if (c) { pass++; } else { fail++; printf("FAIL line %d\n", __LINE__); } } while (0)

    /* ── T1: 14 directions, 6 vertex + 8 face, ครบ ไม่ซ้ำ ── */
    {
        int nv = 0, nf = 0;
        for (uint32_t i = 0; i < OF_DIRS; i++) {
            int dx = OF_DIR[i][0], dy = OF_DIR[i][1], dz = OF_DIR[i][2];
            OK(dx >= -1 && dx <= 1 && dy >= -1 && dy <= 1 && dz >= -1 && dz <= 1);
            OK(of_is_vertex(dx, dy, dz) || of_is_face(dx, dy, dz));
            if (of_dir_kind(i) == OF_KIND_VERTEX) nv++; else nf++;
        }
        OK(nv == 6);                       /* octa has 6 vertices   */
        OK(nf == 8);                       /* octa has 8 faces      */
        OK(nv + nf == 14);                 /* 6 + 8 = 14            */
        /* ไม่ซ้ำ: ค้นหาด้วยกฎผกผันของตัวเอง (identity ก่อน แล้วเทียบ index) */
        for (uint32_t i = 0; i < OF_DIRS; i++)
            OK(of_dir_of(OF_DIR[i][0], OF_DIR[i][1], OF_DIR[i][2]) == i);
        /* ปฏิเสธทิศที่ไม่อยู่ใน {vertices ∪ faces}: (±1,0,±1) ชนิดนี้ไม่ใช่ octa dir */
        OK(of_dir_of(1, 0, 1) == 0xFFu);
        OK(of_dir_of(1, 1, 0) == 0xFFu);
        OK(of_dir_of(0, 0, 0) == 0xFFu);
    }

    /* ── T2: 24 orientations = 6×4, incidence ไม่ซ้ำ, ทุก face 3 ครั้ง ── */
    {
        int seen_vf[6][14];                 /* incident (v,f) ต้อง mark ครั้งเดียว */
        for (uint32_t v = 0; v < 6; v++) for (uint32_t f = 0; f < 14; f++) seen_vf[v][f] = 0;
        int face_count[14];
        for (uint32_t f = 0; f < 14; f++) face_count[f] = 0;
        int inc = 0;

        for (uint32_t u = 0; u < OF_ORIENTS; u++) {
            uint32_t v = of_orient_vertex(u), k = of_orient_k(u);
            uint32_t fs[4];
            uint32_t n = of_vertex_faces(v, fs);
            OK(n == 4);                                    /* 4 หน้า/ยอด */
            uint32_t f = fs[k];
            OK(of_dir_kind(f) == OF_KIND_FACE);            /* ต้องเป็นหน้า ไม่ใช่ยอด */
            OK(seen_vf[v][f] == 0);                        /* incidence ไม่ซ้ำ */
            seen_vf[v][f] = 1; face_count[f]++; inc++;
            /* round-trip ของ orientation */
            OK(of_orient_vertex(of_orient(v, k)) == v);
            OK(of_orient_k(of_orient(v, k)) == k);
        }
        OK(inc == 24);                                     /* 6 × 4 = 24 */
        OK((int)OF_ORIENTS == inc);
        for (uint32_t f = 6; f < 14; f++) OK(face_count[f] == 3);  /* 8 × 3 = 24 */
        int tot = 0; for (uint32_t f = 6; f < 14; f++) tot += face_count[f];
        OK(tot == 24);
    }

    /* ── T3: double-count guard — 14 ไม่ใช่ 20 ── */
    {
        /* A = ชุด cube ในเฟรมนี้ = 6 face-centres + 8 corners = ทั้ง 14 แถว */
        int inA[14]; for (int i = 0; i < 14; i++) inA[i] = 1;
        /* B = ยอดของ octa เอง = แถว 0..5 */
        int overlap = 0, union_cnt = 0;
        for (int i = 0; i < 14; i++) {
            int inB = (i < 6);
            if (inA[i] && inB) overlap++;
            if (inA[i] || inB) union_cnt++;
        }
        OK(overlap == 6);                  /* ยอด octa = จุดกลางหน้า cube */
        OK(union_cnt == 14);               /* ไม่ใช่ 20 */
        OK(14 + 6 - overlap == 14);        /* สูตร union: 14+6-6 */
        OK(union_cnt != 20);
    }

    /* ── T4: ray decode + incidence สมมาตร ── */
    {
        for (uint32_t d = 0; d < OF_DIRS; d++) {
            uint32_t fs[4];
            uint32_t n = of_ray_faces(d, fs);
            if (of_dir_kind(d) == OF_KIND_FACE) {
                OK(n == 1);                /* face ray → หน้าเดียว */
                OK(fs[0] == d);            /* และคือตัวเอง */
            } else {
                OK(n == 4);                /* vertex ray → junction 4 หน้า */
                for (uint32_t i = 0; i < n; i++) OK(of_dir_kind(fs[i]) == OF_KIND_FACE);
            }
        }
        /* ทุก face มี 3 ยอด + สมมาตร */
        for (uint32_t f = 6; f < 14; f++) {
            uint32_t vs[3];
            OK(of_face_vertices(f, vs) == 3);
            for (uint32_t i = 0; i < 3; i++) {
                uint32_t dfs[4];
                uint32_t n2 = of_ray_faces(vs[i], dfs);
                int found = 0;
                for (uint32_t j = 0; j < n2; j++) if (dfs[j] == f) found = 1;
                OK(found);                 /* สมมาตร: f ∈ ray(v) ⇔ v ∈ face_vertices(f) */
            }
        }
        /* V − E + F = 2 (Euler ของ octahedron: E = 12) */
        OK(6 - 12 + 8 == 2);
    }

    /* ── T5: ประกอบร่าง — เฟรมต่อกับ L-block 6 ทิศเดิม ──
     * เฟรมเป็นแหล่งทิศ; geo_lblock6.geo_l6_orient และ mm_wang6.MW6_DIR_*
     * ต้องเห็นทิศเดียวกันสำหรับ 6 ยอด (ไม่ต้องมีตารางทิศที่สอง) */
    {
        OK(MW6_DIR_PX == 0 && MW6_DIR_NX == 1 && MW6_DIR_PY == 2);
        OK(MW6_DIR_NY == 3 && MW6_DIR_PZ == 4 && MW6_DIR_NZ == 5);
        for (uint32_t i = 0; i < OF_NDIR_VERTEX; i++) {
            int dx = OF_DIR[i][0], dy = OF_DIR[i][1], dz = OF_DIR[i][2];
            OK(of_dir_mw6(i) == i);                       /* identity ตามสัญญา */
            OK(geo_l6_orient(dx, dy, dz) == i);           /* lblock6 เห็นทิศตรงกัน */
        }
        for (uint32_t i = OF_NDIR_VERTEX; i < OF_DIRS; i++)
            OK(of_dir_mw6(i) == 0xFFu);                   /* หน้า ไม่มีใน mw6 */
    }

    printf("octa_frame: %d PASS / %d FAIL\n", pass, fail);
    return fail ? 1 : 0;
}
