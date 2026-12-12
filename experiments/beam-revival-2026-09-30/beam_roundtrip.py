"""beam_roundtrip.py - assemble the beam codec and prove encode->decode == original.

Scheme (faithful to the original digit-pile design):
  weight code c (Q8_0 int8 code, 0..255) -> 3 decimal digits (hundreds, tens, ones).
  Per cube (1000 cells) and digit position: 10 piles k=0..9, pile 0 dropped.
  For each pile k>=1: S_k = cells holding digit k.
    stored: n_k, 9 view planes (100 bits each), residual E\\S as a sorted list.
  Decode: E = cells passing all 9 projections, S = E minus residual, check |S| = n_k.
  Value at cell = sum of k over every pile containing it.
Bit cost = counts + planes + residual, compared against raw 8-bit codes.
"""
import struct
import sys
from collections import defaultdict

DIM = 10
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
N_CUBES = 20

VIEWS = [
    (1, 0, 0, 0, 1, 0), (1, 0, 0, 0, 0, 1), (0, 1, 0, 0, 0, 1),
    (1, 1, 0, 0, 0, 1), (1, -1, 0, 0, 0, 1), (1, 0, 1, 0, 1, 0),
    (1, 0, -1, 0, 1, 0), (0, 1, 1, 1, 0, 0), (0, 1, -1, 1, 0, 0),
]


def _rd(f, fmt):
    return struct.unpack(fmt, f.read(struct.calcsize(fmt)))


def _string(f):
    (n,) = _rd(f, "<Q")
    return f.read(n)


SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def _value(f, t):
    if t == 8:
        return _string(f)
    if t == 9:
        (it,) = _rd(f, "<I")
        (n,) = _rd(f, "<Q")
        for _ in range(n):
            _value(f, it)
        return None
    f.read(SZ[t])
    return None


def open_gguf(path):
    f = open(path, "rb")
    magic, _ = _rd(f, "<II")
    assert magic == 0x46554747
    n_tensors, n_kv = _rd(f, "<QQ")
    align = 32
    for _ in range(n_kv):
        key = _string(f).decode()
        (t,) = _rd(f, "<I")
        v = _value(f, t)
        if key == "general.alignment":
            align = v
    tensors = []
    for _ in range(n_tensors):
        name = _string(f).decode()
        (nd,) = _rd(f, "<I")
        dims = [_rd(f, "<Q")[0] for _ in range(nd)]
        (tt,) = _rd(f, "<I")
        (off,) = _rd(f, "<Q")
        tensors.append((name, dims, tt, off))
    pos = f.tell()
    return f, tensors, (pos + align - 1) // align * align


COORDS = [(x, y, z) for x in range(DIM) for y in range(DIM) for z in range(DIM)]


def view_key(i, v):
    x, y, z = COORDS[i]
    a, b, c, d, e, g = v
    return (a * x + b * y + c * z, d * x + e * y + g * z)


def forced_superset(projs):
    E = set()
    for i in range(1000):
        if all(view_key(i, v) in projs[k] for k, v in enumerate(VIEWS)):
            E.add(i)
    return E


def encode_pile(S):
    projs = [frozenset(view_key(i, v) for i in S) for v in VIEWS]
    E = forced_superset(projs)
    assert S <= E
    return projs, sorted(E - S)


def decode_pile(projs, residual):
    return forced_superset(projs) - set(residual)


def bits_for(residual, projs):
    # n_k + per-view min(bitmap 100b, position list 6b count + 10b each) + residual count + cells
    plane_bits = sum(min(100, 6 + 10 * len(p)) for p in projs)
    return 10 + plane_bits + 7 + len(residual) * 10


f, tensors, data_start = open_gguf(PATH)
q8 = [(n, d, o) for (n, d, t, o) in tensors if t == 8 and len(d) == 2]
name, dims, off = q8[0]
f.seek(data_start + off)
codes = []
for _ in range(N_CUBES * 1000 // 32):
    raw = f.read(34)
    codes.extend(struct.unpack("<32b", raw[2:]))
codes = [c + 128 for c in codes]  # 0..255

def measure_cube(chunk):
    """encode+decode one cube, return (bits, mismatches).

    Per digit position: the 9 nonzero piles are disjoint, so store ONE union
    map (9 views) plus a per-cell digit label instead of one map per pile.
    """
    bits = 0
    fails = 0
    digits = [[(c // 100) % 10 for c in chunk],
              [(c // 10) % 10 for c in chunk],
              [c % 10 for c in chunk]]
    for pos in range(3):
        U = {cell for cell, d in enumerate(digits[pos]) if d}
        labels = {cell: digits[pos][cell] for cell in U}
        projs, residual = encode_pile(U)
        # label cost: 1 bit for the hundreds digit (only 1 or 2), 4 bits otherwise
        label_bits = sum(1 if pos == 0 else 4 for _ in labels)
        bits += bits_for(residual, projs) + label_bits
        # decode
        U2 = decode_pile(projs, residual)
        if len(U2) != len(U):
            fails += 1
        dec = [0] * 1000
        for cell in U2:
            dec[cell] = labels.get(cell, 0)
            if cell not in labels:
                fails += 1
        for cell in range(1000):
            if dec[cell] != digits[pos][cell]:
                fails += 1
    return bits, fails


total_bits = 0
raw_bits = len(codes) * 8
fails = 0
for cube in range(N_CUBES):
    b, e = measure_cube(codes[cube * 1000:(cube + 1) * 1000])
    total_bits += b
    fails += e

print(f"tensor: {name}, cubes: {N_CUBES}")
print(f"roundtrip mismatches: {fails}")
print(f"bits: beam {total_bits}  raw 8-bit {raw_bits}  ratio {total_bits / raw_bits:.3f}")
print(f"bits/weight: beam {total_bits / len(codes):.2f}  raw {raw_bits / len(codes):.2f}")

# control: when does the scheme win? synthetic cubes with a given nonzero density
import random
rng = random.Random(20736)
for density in (0.005, 0.01, 0.02, 0.05, 0.1, 0.3, 1.0):
    tb = 0
    te = 0
    for _ in range(10):
        chunk = [rng.randrange(256) if rng.random() < density else 0 for _ in range(1000)]
        b, e = measure_cube(chunk)
        tb += b
        te += e
    print(f"  uniform {density:5.3f}: beam/raw = {tb / 80000:.3f}  mismatches {te}")

# structured sparse: same density, but concentrated (the shape real sparse data has)
for shape in ("clustered (one octant)", "planar (x band)", "diagonal line"):
    density = 0.02
    tb = te = 0
    for _ in range(10):
        chunk = [0] * 1000
        n = int(density * 1000)
        if shape.startswith("clustered"):
            ox, oy, oz = rng.randrange(5), rng.randrange(5), rng.randrange(5)
            pool = [x * 100 + y * 10 + z for x in range(ox, ox + 5) for y in range(oy, oy + 5)
                    for z in range(oz, oz + 5)]
        elif shape.startswith("planar"):
            pool = [x * 100 + y * 10 + z for x in range(10) for y in range(10) for z in range(10)
                    if 3 <= x <= 4]
        else:
            pool = [(i * 100 + i * 10 + i) for i in range(10)] + [(i * 100 + (i + 5) % 10 * 10 + i) for i in range(10)]
        for c in rng.sample(pool, min(n, len(pool))):
            chunk[c] = rng.randrange(1, 256)
        b, e = measure_cube(chunk)
        tb += b
        te += e
    print(f"  {shape:24s} @2%: beam/raw = {tb / 80000:.3f}  mismatches {te}")
