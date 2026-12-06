/* tests/test_moore.c — Moore closed-loop curve (เดินที่เข้ากับ torus)
 *
 * พิสูจน์:
 *   T1  space-filling: ครอบทุกช่อง n² ไม่ซ้ำ · ทุกก้าว (รวมปิดวง) unit+axial
 *       และ cell set = full grid (เป็น re-order ของช่องเดิม ไม่ใช่ space ใหม่)
 *   T2  closure: Moore ก้าว n²−1→0 ห่าง 1 ช่อง · Hilbert ห่าง n−1 (seam jump)
 *   T3  ทิศทุกก้าวใช้ได้ (|dx|+|dy|=1) + map เข้า octa frame ได้ + ใช้ 4 rot ครบ
 *       + pin จุดเริ่ม/จบ ตามที่ derive ไว้ (first=(n/2−1,0) last=(n/2,0))
 *   T4  2 รอบติดกัน: ทุกก้าวยัง unit (วนได้จริงบน torus ไม่มี seam jump)
 *
 * ค่าคาดหวังมาจากเรขาคณิต (unit step, bijection) + derivation ใน tmp/ ไม่ใช่จากฟังก์ชันที่ทดสอบ
 */
#include <stdio.h>
#include <stdint.h>
#include "../core/geo_moore.h"
#include "../core/geo_octa_frame.h"

static int dst(uint32_t x0, uint32_t y0, uint32_t x1, uint32_t y1) {
    int dx = (int)x1 - (int)x0, dy = (int)y1 - (int)y0;
    return (dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy);
}

int main(void) {
    int pass = 0, fail = 0;
#define OK(c) do { if (c) { pass++; } else { fail++; printf("FAIL line %d\n", __LINE__); } } while (0)
    const uint32_t N[4] = {2u, 4u, 8u, 16u};

    /* ── T1 + T3 + T4 ── */
    for (int t = 0; t < 4; t++) {
        uint32_t n = N[t], nn = n * n;
        static uint8_t seen[16][16];
        for (uint32_t i = 0; i < n; i++) for (uint32_t j = 0; j < n; j++) seen[i][j] = 0;

        uint32_t x, y, xp, yp, x0, y0, xl, yl;
        int rot_seen[4] = {0, 0, 0, 0};
        uint32_t cover = 0, bad_unit = 0, bad_axial = 0, bad_frame = 0;

        geo_moore_d2xy(0u, n, &x0, &y0);
        geo_moore_d2xy(nn - 1u, n, &xl, &yl);
        OK(x0 == n / 2u - 1u && y0 == 0u);         /* pin ตาม derivation */
        OK(xl == n / 2u     && yl == 0u);
        OK(dst(xl, yl, x0, y0) == 1);              /* closure = unit step */

        for (uint32_t d = 0; d < nn; d++) {
            geo_moore_d2xy(d, n, &x, &y);
            if (x < n && y < n && !seen[x][y]) { seen[x][y] = 1; cover++; }
            uint32_t dp = (d + nn - 1u) % nn;
            geo_moore_d2xy(dp, n, &xp, &yp);
            if (dst(x, y, xp, yp) != 1) bad_unit++;
            if (x != xp && y != yp) bad_axial++;
            int32_t dx, dy;
            geo_moore_direction(d, n, &dx, &dy);
            OK((dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy) == 1);
            if (of_dir_of((int)dx, (int)dy, 0) == 0xFFu) bad_frame++;
            rot_seen[geo_lb_rotation(dx, dy) & 3u] = 1;
        }
        OK(cover == nn);                            /* space-filling */
        OK(bad_unit == 0);                          /* ทุกก้าว unit (รวมปิดวง) */
        OK(bad_axial == 0);                         /* ไม่มีก้าวทะแยง */
        OK(bad_frame == 0);                         /* map เข้า frame ได้ทุกก้าว */
        OK(rot_seen[0] && rot_seen[1] && rot_seen[2] && rot_seen[3]);
        for (uint32_t i = 0; i < n; i++) for (uint32_t j = 0; j < n; j++) OK(seen[i][j]);

        /* T2: closure contrast กับ Hilbert (เปิด) */
        uint32_t hx0, hy0, hx1, hy1;
        geo_lb_d2xy(0u, n, &hx0, &hy0);
        geo_lb_d2xy(nn - 1u, n, &hx1, &hy1);
        OK(dst(hx1, hy1, hx0, hy0) == (int)(n - 1u));   /* Hilbert seam gap = n−1 */
        printf("  n=%2u  cells=%4u  Moore closure=1  Hilbert gap=%u\n",
               n, nn, (unsigned)dst(hx1, hy1, hx0, hy0));

        /* T4: 2 รอบ */
        uint32_t bad2 = 0;
        for (uint32_t lap = 0; lap < 2; lap++)
            for (uint32_t d = 0; d < nn; d++) {
                uint32_t d1 = (d + 1u) % nn;
                geo_moore_d2xy(d, n, &x, &y);
                geo_moore_d2xy(d1, n, &xp, &yp);
                if (dst(x, y, xp, yp) != 1) bad2++;
            }
        OK(bad2 == 0);
    }

    printf("moore: %d PASS / %d FAIL\n", pass, fail);
    return fail ? 1 : 0;
}
