# ข้อจำกัดการเดิน: ห้ามเดินทิศเดิมติดกันเกิน R ก้าว (straight run limit)
# วัดบน 4³: Hilbert path, greedy snake, และ R ที่ยังครอบได้เต็ม
# ใช้: python straight_limit_probe.py
import itertools

N = 4
cells = list(itertools.product(range(N), repeat=3))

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

def d(a, b): return tuple(b[i] - a[i] for i in range(3))

def runs(path):
    out = []; cur = 1
    for i in range(2, len(path)):
        if d(path[i - 1], path[i]) == d(path[i - 2], path[i - 1]): cur += 1
        else: out.append(cur); cur = 1
    out.append(cur)
    return out

h = [None] * 64
for c in cells: h[hilbert3(*c)] = c
hr = runs(h)
print(f"Hilbert 4³: run ยาวสุด {max(hr)} ก้าว (run ทั้งหมด: {sorted(set(hr))})")

neigh = {c: [tuple(c[a] + dd if a == ax else c[a] for a in range(3)) for ax in range(3) for dd in (-1, 1)
             if 0 <= c[ax] + dd < N] for c in cells}
idx = {c: i for i, c in enumerate(cells)}

def greedy(start, first, R):
    path = [start, first]; seen = {start, first}; dv = d(start, first); run = 1
    while True:
        moved = False
        for nd in sorted(neigh[path[-1]], key=lambda q: idx[q]):
            dd = d(path[-1], nd)
            if nd in seen or dd == tuple(-x for x in dv): continue
            if dd == dv and run >= R: continue
            run = run + 1 if dd == dv else 1
            path.append(nd); seen.add(nd); dv = dd; moved = True; break
        if not moved: break
    return path

print("\nR (ก้าวตรงติดกันสูงสุด) | greedy snake ยาวสุด (จากมุม, ทุกทางแรก)")
for R in (1, 2, 3, 4, 7, 100):
    best = max((greedy((0, 0, 0), n, R) for n in neigh[(0, 0, 0)]), key=len)
    print(f"  {R:3d}  | {len(best)}/64 เซลล์")

# หลายระดับ: Hilbert แบบ 3D มาตรฐานมี run ยาวสุดเท่าไรเมื่อ N โต (R=7 จะมีผลไหม)
def hilbert3_bits(x, y, z, bits):
    X = [x, y, z]; Q = 1 << (bits - 1)
    while Q > 1:
        P = Q - 1
        for i in range(3):
            if X[i] & Q: X[0] ^= P
            else:
                t = (X[0] ^ X[i]) & P; X[0] ^= t; X[i] ^= t
        Q >>= 1
    for i in range(1, 3): X[i] ^= X[i - 1]
    t = 0; Q = 1 << (bits - 1)
    while Q > 1:
        if X[2] & Q: t ^= Q - 1
        Q >>= 1
    for i in range(3): X[i] ^= t
    r = 0
    for bit in range(bits - 1, -1, -1):
        for i in range(3): r = (r << 1) | ((X[i] >> bit) & 1)
    return r

print("\nrun ยาวสุดของ Hilbert ตามระดับ:")
for bits in (2, 3, 4, 5):
    N2 = 1 << bits
    hh = [None] * (N2 ** 3)
    for x in range(N2):
        for y in range(N2):
            for z in range(N2): hh[hilbert3_bits(x, y, z, bits)] = (x, y, z)
    rr = runs(hh)
    print(f"  {N2}³: {max(rr)} ก้าว (ติดกันสูงสุด {max(rr)+1} เซลล์) - R=7 {'ไม่มีผล' if max(rr) <= 7 else 'ตัด'}")

# ข้อจำกัดข้ามก้อน: ในหนึ่ง 4³ ตรงได้สูงสุด 3 ก้าว (4 เซลล์)
# ข้ามก้อนที่ระดับ n: ตามแกนมี 4n เซลล์ -> ตรงได้สูงสุด 4n-1 ก้าว
print("\nข้ามก้อน: ตามแกนมี 4n เซลล์ -> ตรงติดกันสูงสุด 4n-1 ก้าว")
for n in (1, 2, 3, 4):
    print(f"  n={n} ({4*n}³): ตรงได้สูงสุด {4*n-1} ก้าว - R=7 {'พอดี 2 ก้อน' if 4*n-1 == 7 else ('ไม่ตัด' if 4*n-1 < 7 else f'ตัดที่ {7+1} เซลล์ = {7//4+1} ก้อน')}")

