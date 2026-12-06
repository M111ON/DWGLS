/* tests/test_lblock3d.c — L-Block 3D บน octa frame
 *
 * พิสูจน์ว่า "ประกอบร่าง" ต่อกันจริง: ทิศ (frame) + รูป (geo_lblock) + lifting เป็น 3D
 *   T1  ระนาบของหน้า: u × v = normal (right-handed, integer) ครบ 6 หน้า
 *   T2  coplanar: ทุก 24 placements × 4 cells อยู่บนระนาบของหน้า (dot(cell−center, n) = 0)
 *   T3  cross-check: หน้า +Z ต้องเท่ากับ geo_lb_shape 2D เป๊ะ (ไม่ใช่ทฤษฎีใหม่)
 *   T4  placements: 4 cells ไม่ซ้ำ; 4 rot ให้ 4 รูปต่างกัน; 24 = of_orient ครบ
 *   T5  สะพาน 2D→3D: rotation ของ Hilbert walk → frame vertex ตรงกับ of_dir_of
 *       และ curve n=8 ใช้ทั้ง 4 rotation จริง (k ถูกใช้ครบ)
 *
 * หลักการ: ค่าคาดหวังมาจากเรขาคณิต (cross/dot product, ของ 2D ที่ test แล้ว) ไม่ใช่จากฟังก์ชันที่ทดสอบ
 */
#include <stdio.h>
#include <stdint.h>
#include "../core/geo_lblock3d.h"

static int32_t dotn(const int32_t c[3], const int8_t n[3]) {
    return c[0] * n[0] + c[1] * n[1] + c[2] * n[2];
}

int main(void) {
    int pass = 0, fail = 0;
#define OK(c) do { if (c) { pass++; } else { fail++; printf("FAIL line %d\n", __LINE__); } } while (0)

    /* ── T1: u × v = normal ── */
    for (uint32_t n = 0; n < OF_NDIR_VERTEX; n++) {
        int8_t u[3], v[3];
        of_plane_basis(n, u, v);
        int32_t cx = (int32_t)u[1] * v[2] - (int32_t)u[2] * v[1];
        int32_t cy = (int32_t)u[2] * v[0] - (int32_t)u[0] * v[2];
        int32_t cz = (int32_t)u[0] * v[1] - (int32_t)u[1] * v[0];
        OK(cx == OF_DIR[n][0] && cy == OF_DIR[n][1] && cz == OF_DIR[n][2]);
    }

    /* ── T2 + T4: 24 placements coplanar, cells ไม่ซ้ำ, of_orient ครบ ── */
    {
        int32_t center[3] = {5, 7, 9};
        int seen_ori[24]; for (int i = 0; i < 24; i++) seen_ori[i] = 0;
        for (uint32_t n = 0; n < OF_NDIR_VERTEX; n++) {
            for (uint32_t rot = 0; rot < 4; rot++) {
                int32_t c[4][3];
                geo_l3_cells(center, n, rot, c);
                for (int i = 0; i < 4; i++) {
                    /* offset จาก center ต้องตั้งฉากกับ normal (อยู่บนระนาบหน้า) */
                    int32_t rel[3] = {c[i][0] - center[0], c[i][1] - center[1], c[i][2] - center[2]};
                    OK(dotn(rel, OF_DIR[n]) == 0);
                    /* ไม่ซ้ำในก้อนเดียว */
                    for (int j = 0; j < i; j++)
                        OK(!(c[j][0] == c[i][0] && c[j][1] == c[i][1] && c[j][2] == c[i][2]));
                }
                uint32_t u = of_orient(n, rot);
                OK(u < 24 && !seen_ori[u]);
                seen_ori[u] = 1;
                OK(of_orient_vertex(u) == n && of_orient_k(u) == rot);
            }
        }
        int c24 = 0; for (int i = 0; i < 24; i++) c24 += seen_ori[i];
        OK(c24 == 24);
    }

    /* ── T3: หน้า +Z (index 4) = geo_lb_shape 2D เป๊ะ ── */
    {
        int32_t center[3] = {3, 4, 0};
        for (uint32_t rot = 0; rot < 4; rot++) {
            int32_t c3[4][3], c2[4][2];
            geo_l3_cells(center, 4u, rot, c3);       /* +Z → u=+X, v=+Y */
            geo_lb_shape((uint32_t)center[0], (uint32_t)center[1], rot, c2);
            for (int i = 0; i < 4; i++) {
                OK(c3[i][0] == c2[i][0]);
                OK(c3[i][1] == c2[i][1]);
                OK(c3[i][2] == center[2]);           /* z คงที่ */
            }
        }
    }

    /* ── T4b: 4 rot ให้ 4 รูปต่างกัน (ไม่ collapse) ── */
    {
        int32_t center[3] = {0, 0, 0};
        for (uint32_t n = 0; n < OF_NDIR_VERTEX; n++) {
            int32_t c[4][4][3];
            for (uint32_t rot = 0; rot < 4; rot++) geo_l3_cells(center, n, rot, c[rot]);
            for (uint32_t a = 0; a < 4; a++)
                for (uint32_t b = a + 1; b < 4; b++) {
                    /* เทียบเป็น set: ทั้งก้อนมี 4 cells ไม่ซ้ำ → matched==4 แปลว่า set เดียวกัน */
                    int matched = 0;
                    for (int i = 0; i < 4; i++) {
                        int found = 0;
                        for (int j = 0; j < 4; j++)
                            if (c[a][i][0] == c[b][j][0] && c[a][i][1] == c[b][j][1]
                                && c[a][i][2] == c[b][j][2]) found = 1;
                        matched += found;
                    }
                    OK(matched < 4);
                }
        }
    }

    /* ── T5: สะพาน 2D walk → frame vertex + ใช้ k ครบ ── */
    {
        const uint32_t n = 8u;
        int rot_seen[4] = {0, 0, 0, 0};
        for (uint32_t d = 0; d < n * n; d++) {
            int32_t dx, dy;
            geo_lb_direction(d, n, &dx, &dy);
            uint32_t rot = geo_lb_rotation(dx, dy);
            rot_seen[rot & 3u] = 1;
            /* สะพาน: rot → vertex ต้องตรงกับทิศจริงของ curve (แมป x→X, y→Y) */
            OK(of_lb_rot_vertex(rot) == of_dir_of((int)dx, (int)dy, 0));
        }
        OK(rot_seen[0] && rot_seen[1] && rot_seen[2] && rot_seen[3]);  /* 4 rot ถูกใช้จริง */
        /* 4 rot → 4 vertex ต่างกัน (bijection) */
        for (uint32_t a = 0; a < 4; a++)
            for (uint32_t b = a + 1; b < 4; b++)
                OK(of_lb_rot_vertex(a) != of_lb_rot_vertex(b));
    }

    printf("lblock3d: %d PASS / %d FAIL\n", pass, fail);
    return fail ? 1 : 0;
}
