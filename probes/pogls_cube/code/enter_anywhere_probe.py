# enter anywhere: (A) มี Hamiltonian path ที่เริ่มจากเซลล์ใดก็ได้ไหมบน 4³
# (B) การสแกน 3+12: แถว 3 แกน (แกนละ 4 ปลาย + frame 3 = 15 ตัว) ระบุพิกัดได้กี่แบบ
# (C) เปลือก L1 เป็น independent set -> เกี่ยวข้องยังไงกับ enter anywhere
# ใช้: python enter_anywhere_probe.py
import itertools, sys
sys.setrecursionlimit(10000)
N = 4
cells = list(itertools.product(range(N), repeat=3))
S = set(cells)
def neigh(c): return [q for q in cells if sum(abs(c[i] - q[i]) for i in range(3)) == 1]

# ---------- A: Hamiltonian path จากจุดเริ่มที่กำหนด (Warnsdorff + backtracking) ----------
def ham(start, limit=2_000_000):
    path = [start]; seen = {start}; tries = [0]

    def go():
        if len(path) == 64: return True
        tries[0] += 1
        if tries[0] > limit: return False
        cur = path[-1]
        opts = [q for q in neigh(cur) if q not in seen]
        opts.sort(key=lambda q: len([p for p in neigh(q) if p not in seen]))
        for q in opts:
            seen.add(q); path.append(q)
            if go(): return True
            path.pop(); seen.discard(q)
        return False
    return path if go() else None

print("(A) Hamiltonian path เริ่มจากเซลล์ใดก็ได้:")
for st in [(0, 0, 0), (1, 1, 1), (0, 1, 2), (2, 2, 2), (1, 2, 3), (3, 3, 3)]:
    p = ham(st)
    if p:
        def d(a, b): return tuple(b[i] - a[i] for i in range(3))
        run = 1; mx = 1
        for i in range(2, len(p)):
            run = run + 1 if d(p[i - 1], p[i]) == d(p[i - 2], p[i - 1]) else 1
            mx = max(mx, run)
        print(f"  start {st}: พบ path 64/64, ตรงติดกันสูงสุด {mx} ก้าว")
    else:
        print(f"  start {st}: ไม่พบ (ภายในขอบเขตค้นหา)")

# ---------- B: 3+12 addressing ----------
# แถวต่อแกน: x-row = (y,z) 16 แถว x 4 เซลล์ | y-row = (x,z) | z-row = (x,y)
# แต่ละเซลล์อยู่บน 1 แถวต่อแกนพอดี
def row_of(c, ax): return tuple(c[i] for i in range(3) if i != ax)
per_axis = {(ax, row_of(c, ax)) for c in cells for ax in range(3)}
print(f"\n(B) แถวทั้งหมด: {len(per_axis)} = 3 แกน x 16 แถว x 4 เซลล์ = {len(per_axis)*4} ครั้ง (แต่ละเซลล์ถูกนับ 3 ครั้ง)")
# 2 แถว (ต่างแกน) ตัดกันกี่แบบ
valid2 = 0
for ax1, ax2 in ((0, 1), (0, 2), (1, 2)):
    rows1 = {(a, r) for a, r in per_axis if a == ax1}
    rows2 = {(a, r) for a, r in per_axis if a == ax2}
    hit = 0
    for r1 in rows1:
        for r2 in rows2:
            common = set(c for c in cells if row_of(c, ax1) == r1[1] and row_of(c, ax2) == r2[1])
            hit += (len(common) == 1)
    valid2 += hit
    print(f"  แถว axis {ax1} x แถว axis {ax2}: ตัดกัน 1 เซลล์ {hit}/{16*16} = {hit/256:.0%}")
# 3 แถว -> 1 เซลล์เสมอ?
good = 0
for c in cells:
    rs = [row_of(c, a) for a in range(3)]
    common = [q for q in cells if all(row_of(q, a) == rs[a] for a in range(3))]
    good += (len(common) == 1)
print(f"  3 แถว (แกนละ 1) ระบุ 1 เซลล์: {good}/64 เซลล์")

# ---------- C: เปลือก independent -> enter anywhere ----------
center = (1, 1, 1)
def sh(c): return sum(abs(c[i] - center[i]) for i in range(3))
print("\n(C) เปลือก L1 เป็น independent set (ไม่มีเซลล์ในชั้นเดียวกันติดกัน) ->")
print("    เดินจากเซลล์ไหนก็ได้โดยไม่ถูก 'เปลือก' บังคับทิศ: ทุกก้าวต้องเปลี่ยนชั้น (r +-1) เสมอ")
alts = {}
for c in cells:
    alts.setdefault(sh(c), []).append(len([q for q in neigh(c) if sh(q) == sh(c) + 1]))
print("    เพื่อนบ้านที่ 'ออกนอก' ชั้น (ต่อชั้น):", {r: sorted(set(v)) for r, v in sorted(alts.items())})
print("    เซลล์มุมชั้นนอกสุด (r สูงสุด) ไม่มีเพื่อนบ้านในชั้นเดียวกันเลย = เข้าได้ทุกทางแต่ไม่มีทาง 'ไปในชั้น'")
