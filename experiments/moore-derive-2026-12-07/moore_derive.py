"""moore_derive.py — ที่มาของค่าคงที่ใน core/geo_moore.h (รันได้จริง, ไม่เดา)

Moore(n) = 4 × Hilbert(n/2) เรียงเป็นวงปิด
สคริปต์นี้ (1) ค้นหา (quad order × rotations) ที่ทำให้เป็นวงจริง แล้ว
(2) ยืนยันชุดค่าคงที่ที่ใช้ใน C ครบ n = 2..32

เกณฑ์ "เป็นวงจริง": ครอบทุกช่อง n² · ทุกก้าวติดกัน unit Manhattan
                 · รวมก้าวปิดวง (n²−1 → 0) · ไม่มีก้าวทะแยง

รัน:  python experiments/moore-derive-2026-12-07/moore_derive.py
ผลลัพธ์ที่ C ใช้:  QUAD_ORDER = (0,2,3,1) · ROTS = (1,1,3,3)
"""
import itertools

QUAD = [(0, 0), (1, 0), (0, 1), (1, 1)]          # quadrant origin (× m)


def hilbert(d, n):
    """มาตรฐาน inverse Hilbert — ตัวเดียวกับ core/geo_lblock.h:geo_lb_d2xy"""
    x = y = 0; s = 1
    while s < n:
        rx = (d >> 1) & 1; ry = (d ^ rx) & 1
        if ry == 0:
            if rx == 1:
                x = s - 1 - x; y = s - 1 - y
            x, y = y, x
        x += rx * s; y += ry * s
        d >>= 2; s <<= 1
    return x, y


def rot_block(x, y, m, r):
    if r == 0: return x, y
    if r == 1: return m - 1 - y, x
    if r == 2: return m - 1 - x, m - 1 - y
    return y, m - 1 - x


def subcurve(q, r, m):
    ox, oy = QUAD[q][0] * m, QUAD[q][1] * m
    out = []
    for d in range(m * m):
        x, y = hilbert(d, m)
        rx, ry = rot_block(x, y, m, r)
        out.append((ox + rx, oy + ry))
    return out


def is_closed(path, n):
    if len(set(path)) != n * n:
        return False
    for i in range(len(path)):
        ax, ay = path[i]; bx, by = path[(i + 1) % len(path)]
        if abs(ax - bx) + abs(ay - by) != 1:
            return False
    return True


def build(perm, rots, n):
    m = n // 2
    p = []
    for i, q in enumerate(perm):
        p += subcurve(q, rots[i], m)
    return p


def search(n):
    """ค้นหาชุดแรก (lexicographic) ที่ปิดวงจริง — deterministic"""
    for perm in itertools.permutations(range(4)):
        for rots in itertools.product(range(4), repeat=4):
            if is_closed(build(perm, rots, n), n):
                return perm, rots
    return None


if __name__ == "__main__":
    for n in (2, 4, 8):
        perm, rots = search(n)
        print(f"search n={n}: quad_order={perm} rots={rots}")

    PERM, ROTS = (0, 2, 3, 1), (1, 1, 3, 3)          # ← ค่าที่ hardcode ใน C
    print(f"\nverify fixed QUAD_ORDER={PERM} ROTS={ROTS}")
    for n in (2, 4, 8, 16, 32):
        p = build(PERM, ROTS, n)
        ok = is_closed(p, n)
        axial = all(not (p[i][0] != p[(i+1) % len(p)][0] and
                         p[i][1] != p[(i+1) % len(p)][1]) for i in range(len(p)))
        h0, hL = hilbert(0, n), hilbert(n * n - 1, n)
        gap = abs(h0[0] - hL[0]) + abs(h0[1] - hL[1])
        print(f"  n={n:3d} cells={n*n:5d} closed={ok} axial={axial} "
              f"first={p[0]} last={p[-1]} hilbert_seam_gap={gap}")
