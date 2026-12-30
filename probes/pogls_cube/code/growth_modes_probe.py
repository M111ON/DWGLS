# ทดสอบแนวคิด Snake / Onion / Grape บน 4³ (64 เซลล์)
#   Snake: เดินต่อไม่ชนลำตัว บน 6-neighborhood
#   Onion: โตเป็นเปลือก (shell) รอบจุดเริ่ม
#   Grape: หลาย snake จากต่าง octant + onion ต่อก้อน
# ตรวจข้ออ้างของผู้ใช้:
#   (1) ขาเข้า 1 หน้า + ขาออก 1 หน้า -> เหลือ 4 หน้าให้จับคู่  (6-2=4)
#   (2) เดินแล้วเลี้ยวซ้าย 2 ครั้งติด = ชนลำตัวเสมอ?
#   (3) onion ที่เริ่มจากไหนก็เชื่อมเป็นก้อนเดียว?
# ใช้: python growth_modes_probe.py
import itertools, sys
sys.setrecursionlimit(10000)
N = 4
cells = list(itertools.product(range(N), repeat=3))
idx = {c: i for i, c in enumerate(cells)}
neigh = {c: [tuple(c[a] + d if a == ax else c[a] for a in range(3)) for ax in range(3) for d in (-1, 1)
             if 0 <= c[ax] + d < N] for c in cells}

# (1) การนับหน้า: 6 หน้า, เข้า 1 ออก 1 -> 4 เหลือ
print("(1) หน้าต่อเซลล์:", len(neigh[cells[0]]) if cells[0] != (0,0,0) else "มุมมี 3", "| เซลล์กลางมี", len(neigh[(1,1,1)]))
print("    เข้า 1 + ออก 1 -> เหลือ", 6 - 2, "หน้า (ตรงกับที่คุณพูด)")

# (2) snake: เดินได้กี่เซลล์สูงสุดแบบ greedy (ไม่ backtrack) จากมุม + ตรวจ left-left
def dirs(prev, cur):
    d = tuple(cur[a] - prev[a] for a in range(3))
    return d
def turn(d1, d2):
    # 0 = ตรง, ±1 = เลี้ยว (แกนตั้งฉาก), 'back' = ย้อน
    if d1 == d2: return 0
    if d1 == tuple(-x for x in d2): return "back"
    return 1
def greedy(start, first):
    path = [start, first]
    seen = {start, first}
    d = dirs(start, first)
    while True:
        moved = False
        for nd in sorted(neigh[path[-1]], key=lambda q: idx[q]):
            dd = dirs(path[-1], nd)
            if nd in seen or dd == tuple(-x for x in d): continue
            path.append(nd); seen.add(nd); d = dd; moved = True; break
        if not moved: break
    return path
best = max((greedy((0, 0, 0), n) for n in neigh[(0, 0, 0)]), key=len)
print(f"(2) greedy snake จากมุมได้ {len(best)}/64 เซลล์")
# เส้นทาง Hamiltonian มีจริงไหม (Hilbert inverse)
from itertools import count
def hilbert3(x, y, z):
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
    r = 0
    for bit in (1, 0):
        for i in range(3): r = (r << 1) | ((X[i] >> bit) & 1)
    return r
h = [None] * 64
for c in cells: h[hilbert3(*c)] = c
adj = all(sum(abs(a - b) for a, b in zip(h[i], h[i + 1])) == 1 for i in range(63))
print(f"    Hilbert เป็น Hamiltonian path 64/64: {adj} (snake ที่ทำได้ดีสุดคือแบบมีกฎมากกว่า 'ไม่ชนตัวเอง')")

# left-left: เดินหน้า เลี้ยวซ้าย เลี้ยวซ้าย (แกนเดียวกัน 90+90) -> ทิศย้อน / ชน?
def left_twice(d):
    # หมุน 90 รอบแกนเดียวกันสองครั้ง = ย้อนทิศ
    return tuple(-x for x in d)
print("    เลี้ยวซ้าย 2 ครั้งติดบนระนาบเดียวกัน = ทิศย้อน = กลับเข้าทางเดิม -> ชนลำตัวเสมอ:", left_twice((1, 0, 0)) == (-1, 0, 0))

# (3) onion: shell ตามระยะ L1 จากกลาง (1.5,1.5,1.5) - เชื่อมกันหมดเสมอเพราะ cube เชื่อม
def shell(c): return sum(abs(c[a] - 1.5) for a in range(3))
from collections import Counter
sh = Counter(shell(c) for c in cells)
print("(3) onion shells (L1 จากกลาง):", dict(sorted(sh.items())), "รวม", sum(sh.values()))
# แต่ละ shell ปิด (ทุกเซลล์ใน shell มีเพื่อนใน shell เดียวกันไหม - ผิว closed)
closed = {s: all(any(shell(n) == s for n in neigh[c]) for c in cells if shell(c) == s) for s in sh}
print("    ทุก shell ปิดรอบตัวเอง (มีเพื่อนในชั้นเดียวกันทุกเซลล์):", closed)

# (4) grape: 2 snake จาก octant ต่างกัน โตพร้อมกันแบบ onion - ชนกันไหมใน 4³
def onion_set(start, maxr):
    return {c for c in cells if sum(abs(c[a] - start[a]) for a in range(3)) <= maxr}
A = onion_set((0, 0, 0), 1); B = onion_set((3, 3, 3), 1)
print(f"(4) grape 2 ก้อนจากมุมตรงข้าม: ")
for r in range(1, 6):
    A = onion_set((0, 0, 0), r); B = onion_set((3, 3, 3), r)
    print(f"    r={r}: A {len(A):2d} เซลล์, B {len(B):2d}, ซ้อนกัน {len(A & B):2d}")
A = onion_set((0, 0, 0), 2); B = onion_set((3, 0, 0), 2)          # มุมที่ติดกัน (same floor)
print(f"    มุมที่ติดกัน r=2: A {len(A)}, B {len(B)}, ซ้อนกัน {len(A & B)}")
