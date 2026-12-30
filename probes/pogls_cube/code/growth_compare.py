# เทียบโหมดการงอก Snake / Onion / Grape (= Snake+Onion) บน 4³ ด้วยตัววัดเดียวกัน
#   coverage       : เซลล์ที่เดินได้ก่อน stuck (เต็ม = 64)
#   breaks         : ข้อต่อขาด (ขั้นที่สองเซลล์ติดกันไม่ถึง - ต้องเป็น 0 ถึงจะใช้เป็น path ได้)
#   max_straight   : ก้าวตรงติดกันสูงสุด (กฎ: <= 7)
#   choices        : ทางเลือกเฉลี่ยต่อก้าว (มาก = ต้องถือ state มาก)
#   keys_needed    : หน้า-label ที่ต้องระบุต่อเซลล์ (ของจริง 3 หน้า/เซลล์: แกนละ 1 คู่)
# ใช้: python growth_compare.py
import itertools
from collections import Counter

N = 4
cells = list(itertools.product(range(N), repeat=3))
S = set(cells)
def adj(a, b): return sum(abs(a[i] - b[i]) for i in range(3)) == 1
def neigh(c): return [q for q in cells if adj(c, q)]
def runs(path):
    out = []; cur = 1
    for i in range(2, len(path)):
        d1 = tuple(path[i - 1][j] - path[i - 2][j] for j in range(3))
        d2 = tuple(path[i][j] - path[i - 1][j] for j in range(3))
        cur = cur + 1 if d1 == d2 else 1
        out.append(cur)
    return max(out) if out else 1
def metrics(path, R=7, name=""):
    cov = len(set(path))
    brk = sum(0 if adj(path[i], path[i + 1]) else 1 for i in range(len(path) - 1))
    ms = runs(path)
    ok = ms <= R
    print(f"  {name:22s} coverage {cov:2d}/64 | breaks {brk:3d} | max_straight {ms:2d} {'ok' if ok else 'VIOLATES R=7'}")
    return cov, brk, ms

# ---------- Snake: greedy ไม่ชนตัวเอง, จำกัด R ----------
def snake(start, R):
    path = [start]; seen = {start}; d = None; run = 0
    while True:
        opts = [q for q in sorted(neigh(path[-1])) if q not in seen]
        if d is not None:
            opts = [q for q in opts if not (run >= R and tuple(q[j] - path[-1][j] for j in range(3)) == d)]
        if not opts: break
        # เลือกทางแรกที่ยังไปต่อได้ ยาวสุด (lookahead 1)
        def reach(q):
            return sum(1 for p in neigh(q) if p not in seen)
        q = max(opts, key=lambda q: (reach(q), -q[0], -q[1], -q[2]))
        nd = tuple(q[j] - path[-1][j] for j in range(3))
        run = run + 1 if nd == d else 1
        d = nd; path.append(q); seen.add(q)
    return path
print("Snake (R=7, จุดเริ่มต่างๆ):")
best_snake = max((snake(c, 7) for c in cells), key=len)
for c in [(0, 0, 0), (1, 1, 1), (0, 2, 1)]:
    metrics(snake(c, 7), name=f"จาก {c}")
metrics(best_snake, name="ดีสุด")

# ---------- Onion: เปลือก L1 จากจุดกลาง, ในแต่ละเปลือกเรียงแบบ greedy ----------
center = (1, 1, 1)
def shell(c, o): return sum(abs(c[i] - o[i]) for i in range(3))
def onion_order(o, R=7, inside="greedy"):
    layers = sorted(set(shell(c, o) for c in cells))
    path = []
    for r in layers:
        ring = [c for c in cells if shell(c, o) == r]
        if not path: path.append(min(ring)); ring.remove(path[-1])
        while ring:
            q = max(ring, key=lambda q: (sum(1 for p in ring if adj(q, p)), -q[0], -q[1], -q[2]))
            path.append(q); ring.remove(q)
    return path
print("\nOnion (เปลือกจากกลาง (1,1,1)):")
metrics(onion_order(center), name="onion จากกลาง")

# ---------- Grape = Snake + Onion: หลาย snake เริ่มต่าง octant, แต่ละก้อนโตแบบ onion ----------
def grape(seeds, R=7, rmax=9):
    owned = {}
    paths = {s: [s] for s in seeds}
    owned.update({s: s for s in seeds})
    for r in range(1, rmax + 1):
        for s in seeds:
            ring = [c for c in cells if shell(c, s) == r and c not in owned]
            # onion: เอาเฉพาะที่ติดกับก้อนตัวเอง (หน้าเดียว)
            ring = [c for c in ring if any(adj(c, p) for p in paths[s])]
            ring.sort(key=lambda q: (sum(1 for p in paths[s] if adj(q, p)), q))
            for q in ring:
                if q in owned: continue
                owned[q] = s; paths[s].append(q)
    merged = []
    for s in seeds: merged.extend(paths[s])
    return merged, paths
print("\nGrape (Snake+Onion, หลาย seed):")
for seeds in [[(0, 0, 0), (3, 3, 3)], [(0, 0, 0), (3, 0, 0)], [(0, 0, 0), (3, 3, 0), (0, 3, 3), (3, 0, 3)]]:
    m, ps = grape(seeds)
    cov = len(set(m))
    brk = sum(1 for s in seeds for i in range(len(ps[s]) - 1) if not adj(ps[s][i], ps[s][i + 1]))
    ms = max(runs(ps[s]) for s in seeds)
    print(f"  seeds {len(seeds)}: coverage {cov:2d}/64 | breaks {brk:3d} | max_straight {ms:2d} | ต่อ seed {[len(ps[s]) for s in seeds]}")

# ---------- หน้า/คีย์: กี่หน้า-label ต้องระบุต่อขั้น ----------
def face_labels(path):
    # ขั้นที่ติดกัน: หน้าที่ใช้ร่วม = แกนที่ต่าง (1 หน้า = 1 คู่) -> 1 label ต่อขั้น
    return sum(1 for i in range(len(path) - 1) if adj(path[i], path[i + 1]))
print("\nหน้า-label ที่ใช้ต่อเส้นทาง (1 ต่อขั้นที่ติดกัน):")
for name, p in [("snake", best_snake), ("onion", onion_order(center))]:
    print(f"  {name:8s} {face_labels(p)} labels สำหรับ {len(p)} เซลล์")

# ---------- ทำไม onion เป็น path ไม่ได้: เปลือกนอกสุด = 8 มุม = independent set ----------
print("\nเปลือกแต่ละชั้น: เส้นเชื่อมภายในชั้น (ถ้า 0 = เป็น path ไม่ได้ ต้องพึ่งชั้นใน)")
for r in sorted(set(shell(c, center) for c in cells)):
    ring = [c for c in cells if shell(c, center) == r]
    internal = sum(1 for i, a in enumerate(ring) for b in ring[i + 1:] if adj(a, b))
    deg = min(len([b for b in ring if adj(a, b)]) for a in ring)
    print(f"  r={r}: {len(ring):2d} เซลล์ | เส้นภายใน {internal:2d} | องศาต่ำสุด {deg} {'<- ติดกันไม่ได้เลย' if deg == 0 else ''}")

# ---------- hybrid: onion เลือก 'ชุด' ส่วน snake/Hilbert เรียง 'ลำดับ' ภายในชุด ----------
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
S = sorted(cells, key=lambda c: (shell(c, center), hilbert3(*c)))
print("\nHybrid (เรียงตามเปลือก, ภายในเปลือกตาม Hilbert):")
metrics(S, name="(shell, hilbert)")
print("Hilbert ล้วน (baseline ที่เป็น path จริง):")
metrics(H, name="hilbert")

# ---------- hybrid แบบใช้งานได้: snake เป็นตัวเรียง (path) + onion เป็นตัวเลือกเป้าหมาย ----------
def snake_onion(start, R=7):
    path = [start]; seen = {start}; d = None; run = 0
    while True:
        opts = [q for q in sorted(neigh(path[-1])) if q not in seen]
        if d is not None:
            opts = [q for q in opts if not (run >= R and tuple(q[j] - path[-1][j] for j in range(3)) == d)]
        if not opts: break
        # onion เป็น priority: เลือกเซลล์ในเปลือกที่ยังมีช่องว่างน้อยสุด (หุ้มให้เต็มทีละชั้น)
        def frontier_priority(q):
            r = shell(q, center)
            left = sum(1 for c in cells if shell(c, center) == r and c not in seen)
            return (r, left, -sum(1 for p in neigh(q) if p not in seen))
        q = min(opts, key=frontier_priority)
        nd = tuple(q[j] - path[-1][j] for j in range(3))
        run = run + 1 if nd == d else 1
        d = nd; path.append(q); seen.add(q)
    return path
print("\nHybrid แบบอัลกอริทึม (snake เรียง + onion เลือกเป้า, R=7):")
best = max((snake_onion(c) for c in cells), key=len)
metrics(best, name="snake+onion ดีสุด")
for c in [(0, 0, 0), (1, 1, 1)]:
    metrics(snake_onion(c), name=f"snake+onion จาก {c}")

