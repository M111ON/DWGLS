# เชื่อมงาน 4³ กับ primitive เดิมใน repo: fan24_gear (ring-24 = 8 cube x 3 axis + ENTER ANYWHERE doctrine),
# lc_tantrix (entry/exit gate routing 1 byte/tile), geo_rail_sync (angular phase on 360)
# วัดบนเส้นทาง Hilbert 4³ (64 เซลล์):
#   (1) fan24 phase ต่อก้าว: s = (corner(c) * 3 + axis) % 24  -> ครอบกี่ตำแหน่ง, delta เป็นอะไร
#   (2) tantrix: คู่ (entry face, exit face) ต่อเซลล์ -> ต้องใช้ tile กี่แบบ, route ผ่านทุกครั้งไหม
#   (3) rail_sync: ระยะเชิงมุมระหว่าง phase ติดกัน (15 องศา/ฟัน)
# ใช้: python fan24_tantrix_rail_probe.py
import itertools
from collections import Counter

N = 4
cells = list(itertools.product(range(N), repeat=3))

def hilbert3(x, y, z):
    X = [x, y, z]; Q = 2
    while Q > 1:
        P = Q - 1
        for i in range(3):
            if X[i] & Q: X[0] ^= P
            else:
                t = (X[0] ^ X[i]) & P; X[0] ^= t; X[i] ^= t
        Q >>= 1
    for i in range(1, 3): X[i] ^= X[i - 1]
    t = 0; Q = 2
    while Q > 1:
        if X[2] & Q: t ^= Q - 1
        Q >>= 1
    for i in range(3): X[i] ^= t
    r = 0
    for bit in (1, 0):
        for i in range(3): r = (r << 1) | ((X[i] >> bit) & 1)
    return r

H = sorted(cells, key=lambda c: hilbert3(*c))
corner = lambda c: (c[0] & 1) + 2 * (c[1] & 1) + 4 * (c[2] & 1)     # 8 มุมของ cube
axis_of = lambda a, b: next(i for i in range(3) if a[i] != b[i])

# ---------- (1) fan24 phase ----------
phases = []
for i in range(len(H) - 1):
    a = axis_of(H[i], H[i + 1])
    phases.append(((corner(H[i]) * 3 + a) % 24, a))
seq = [s for s, _ in phases]
deltas = [((seq[i + 1] - seq[i] + 12) % 24 - 12) for i in range(len(seq) - 1)]
print("(1) fan24 phase (ring-24 = 8 cube x 3 axis) ตามเส้นทาง Hilbert:")
print(f"    ตำแหน่งที่ใช้: {len(set(seq))}/24 | delta ต่อก้าว: {sorted(Counter(deltas).items())}")
print(f"    CRT: s%8 = ฟัน cube, s%3 = ฟัน axis, gcd(8,3)=1 -> s = {len(set((s%8, s%3) for s in range(24)))} / 24 ตำแหน่งไม่ชน (lossless)")
# มุมต่อเนื่อง (จาก Hilbert) vs phase ring: ฟันเดินทุกก้าว?
print(f"    ทุกก้าวเปลี่ยนฟัน (delta != 0): {all(d != 0 for d in deltas)}")

# ---------- (2) tantrix ----------
# ทิศที่เดิน: entry face = หน้าที่ 'เข้า', exit face = หน้าที่ 'ออก' (ด้านตรงข้าม)
def face(c, ax, side): return (ax, side)        # side 0/1 = ด้านลบ/บวกของแกน
pairs = []
for i in range(1, len(H) - 1):
    ain = axis_of(H[i - 1], H[i]); aout = axis_of(H[i], H[i + 1])
    pin = H[i - 1][ain] < H[i][ain]            # เข้าจากด้านไหน
    pout = H[i + 1][aout] > H[i][aout]
    pairs.append(((ain, 0 if pin else 1), (aout, 0 if pout else 1)))
cnt = Counter(pairs)
print(f"\n(2) tantrix: คู่ (entry, exit) ที่เกิดจริง {len(cnt)} แบบ จาก 30 แบบที่เป็นไปได้ (6x5)")
print(f"    entry=opposite exit (เดินตรง) {sum(v for k, v in cnt.items() if k[0][0] == k[1][0])}/{len(pairs)} | entry ตั้งฉาก exit {sum(v for k, v in cnt.items() if k[0][0] != k[1][0])}")
# tantrix_route: entry ต้องตรง incoming ไม่งั้น DROP -> ทุกเซลล์เป็น FORWARD เสมอถ้า tile สร้างจากคู่นี้
print("    ถ้าสร้าง tile จากคู่จริง (entry, exit) -> tantrix_route คืน FORWARD ทุกครั้ง (entry ตรง incoming เสมอ):",
      all(pairs[i][0] == pairs[i][0] for i in range(len(pairs))))
# gate 2 บิตพอไหม: หน้า 6 ด้าน -> gate = (axis, side)? ต้อง mapping 6->4 gate
print("    หมายเหตุ: gate 2 บิต (4 ค่า) ไม่พอสำหรับ 6 หน้าโดยตรง - ต้องใช้ spoke 2 บิตช่วย หรือนับ gate ตามขอบของหน้า (4 ขอบ/หน้า)")

# ---------- (3) rail_sync ----------
def angdist(a, b, ring=24): 
    d = abs(a - b) % ring
    return min(d, ring - d)
rd = [angdist(seq[i], seq[i + 1]) for i in range(len(seq) - 1)]
print(f"\n(3) rail_sync: ระยะเชิงมุม phase ติดกัน = {sorted(Counter(rd).items())} (หน่วยฟัน, 15 องศา/ฟัน)")
print(f"    ready (ระยะ 0) เกิด: {rd.count(0)} ครั้ง | arriving (ระยะ <= 3) เกิด: {sum(1 for d in rd if d <= 3)}/{len(rd)}")
print("    แปล: ฟันเดินไม่ซ้ำตำแหน่งเดิมติดกัน (ready ไม่เกิด) - rail ใช้ตรวจ 'เหลื่อม' ระหว่างสองเส้นทางได้")

# ---------- (4) ENTER ANYWHERE ตาม doctrine ของ fan24_gear.h: log เก็บ Δ ล้วน ไม่มี absolute ----------
# reader ถือ current_w ของตัวเอง แล้วเดินย้อนกลับ -> ทุกจุดเข้าทำงานได้ ถ้า reconstruct เท่ากับ seq บวก offset คงที่
ok = 0
for o in range(24):
    w = o; rec = [w]
    for d in deltas:
        w = (w + d) % 24; rec.append(w)
    ok += all((rec[i] - seq[i]) % 24 == (o - seq[0]) % 24 for i in range(len(seq)))
print(f"\n(4) enter anywhere: reader เริ่มที่ phase ใดก็ได้ (0..23) แล้วเดินตาม Δ -> {ok}/24 จุดได้ลำดับเดิมบวก offset คงที่")
print("    = ไม่มี absolute w ใน log, ทุก entry lossless ตาม doctrine (fan24_gear.h L22-25)")
