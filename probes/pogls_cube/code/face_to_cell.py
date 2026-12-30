# 54 หน้า -> cell ใน Hilbert 4³
# นิยามจาก handoff: กรอบ 1³ ครอบ mini 8 ก้อน (2³) -> mini แต่ละก้อน = 2x2x2
#   หน้า mini 48 = 8 mini x 6 หน้า (แต่ละหน้า = สี่เหลี่ยม 2x2 = 4 เซลล์)
#   กรอบ 6 = หน้า 4x4 ของ 4³ ทั้งก้อน (16 เซลล์)
#   รวม 54 หน้า = 27 คู่ (หน้าคู่ตรงข้าม)
# ตรวจ: การครอบเซลล์, หารคู่ตรงข้าม, Hilbert index
# ใช้: python face_to_cell.py
import itertools

def hilbert3(x, y, z):                      # เหมือน seek.py / seek_bench.c
    X = [x, y, z]; M = 2; Q = M
    while Q > 1:
        P = Q - 1
        for i in range(3):
            if X[i] & Q: X[0] ^= P
            else:
                t = (X[0] ^ X[i]) & P; X[0] ^= t; X[i] ^= t
        Q >>= 1
    for i in range(1, 3): X[i] ^= X[i - 1]
    t = 0; Q = M
    while Q > 1:
        if X[2] & Q: t ^= Q - 1
        Q >>= 1
    for i in range(3): X[i] ^= t
    idx = 0
    for bit in (1, 0):
        for i in range(3): idx = (idx << 1) | ((X[i] >> bit) & 1)
    return idx

minis = list(itertools.product((0, 2), repeat=3))          # มุมล่างของ 8 mini ขนาด 2x2x2
faces = []                                                 # (kind, mini/None, axis, side, cells)
for mi, (ox, oy, oz) in enumerate(minis):
    for a in range(3):
        for side in (0, 1):
            cells = []
            for u in range(2):
                for v in range(2):
                    p = [ox, oy, oz]; p[a] += 2 * side; p[(a + 1) % 3] += u; p[(a + 2) % 3] += v
                    cells.append(tuple(p))
            faces.append(("mini", mi, a, side, cells))
for a in range(3):
    for side in (0, 3):
        cells = []
        for u in range(4):
            for v in range(4):
                p = [0, 0, 0]; p[a] = side; p[(a + 1) % 3] = u; p[(a + 2) % 3] = v
                cells.append(tuple(p))
        faces.append(("frame", None, a, side, cells))

print(f"faces: mini {sum(1 for f in faces if f[0]=='mini')} + frame {sum(1 for f in faces if f[0]=='frame')} = {len(faces)}  pairs = {len(faces)//2}")

# 1) Hilbert index ของแต่ละหน้า
print("\nHilbert index ต่อหน้า (ช่วง min..max, จำนวนเซลล์ไม่ซ้ำ):")
for kind, mi, a, side, cells in faces:
    idx = [hilbert3(*p) for p in cells]
    tag = f"mini{mi}" if kind == "mini" else "frame"
    print(f"  {tag:6s} axis {a} side {side} -> hilbert {min(idx):2d}..{max(idx):2d} ({len(set(idx))} เซลล์)")

# 2) การครอบ: mini ครอบทุกเซลล์กี่ครั้ง, กรอบครอบเท่าไร
from collections import Counter
cov = Counter()
for kind, mi, a, side, cells in faces:
    for p in cells: cov[p] += 1
print("\nการครอบ:", sorted(Counter(cov.values()).items()), "(จำนวนครั้ง -> จำนวนเซลล์)")

covm = Counter()
for kind, mi, a, side, cells in faces:
    if kind == "mini":
        for p in cells: covm[p] += 1
print("เฉพาะ mini:", sorted(Counter(covm.values()).items()), "| เซลล์ที่ mini ครอบ:", len(covm))

# 3) คู่ตรงข้าม: mini pair (a,0)+(a,1) = mini 8 เซลล์พอดี, frame pair = ผิว
print("\nคู่ตรงข้าม:")
mini_ok = 0
for mi in range(8):
    for a in range(3):
        c0 = set(faces[mi * 6 + 2 * a + 0][4]); c1 = set(faces[mi * 6 + 2 * a + 1][4])
        mini_ok += (len(c0 & c1) == 0 and len(c0 | c1) == 8)
print(f"  mini pair ทั้ง 24 คู่ = แบ่ง mini 8 เซลล์พอดี (disjoint 4+4): {mini_ok}/24")
for a in range(3):
    c0 = set(faces[48 + 2 * a][4]); c1 = set(faces[48 + 2 * a + 1][4])
    print(f"  frame pair axis {a}: overlap {len(c0 & c1)} | union {len(c0 | c1)} ของผิว 56")

# 4) เซลล์หนึ่งถูกอ้างโดยกี่หน้า
print("\nเซลล์มุม (0,0,0) อยู่ในหน้า:", [(k, mi, a, s) for k, mi, a, s, c in faces if (0, 0, 0) in c])
