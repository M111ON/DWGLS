"""beam_views_probe.py - does the full 36-cube rotation group pin the reverse identity?

The 36 overlapping cubes (6 face origins x 6 face-aligned rotations) yield, up to
symmetry, 9 distinct projections of a 10x10x10 set S:
  3 axis pairs     xy, xz, yz
  6 signed diags   (x+y,z), (x-y,z), (x+z,y), (x-z,y), (y+z,x), (y-z,x)
Measure E = cells passing every selected projection (E == S proves unique recovery)
for 3 views, 4 views (3 + one diagonal) and all 9 - on real Q8_0 weights vs random
sets of equal size.
"""
import struct
import sys
import random

DIM = 10
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
MAX_BLOCKS = 1000
VIEWS = ["xy", "xz", "yz", "pz", "mz", "py", "my", "px", "mx"]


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


def coords(c):
    return c // (DIM * DIM), (c // DIM) % DIM, c % DIM


def proj_key(x, y, z, v):
    if v == "xy":
        return (x, y)
    if v == "xz":
        return (x, z)
    if v == "yz":
        return (y, z)
    if v == "pz":
        return (x + y, z)
    if v == "mz":
        return (x - y + DIM, z)
    if v == "py":
        return (x + z, y)
    if v == "my":
        return (x - z + DIM, y)
    if v == "px":
        return (y + z, x)
    return (y - z + DIM, x)  # mx


def extended(S, views):
    projs = {v: set() for v in views}
    for c in S:
        x, y, z = coords(c)
        for v in views:
            projs[v].add(proj_key(x, y, z, v))
    E = set()
    for x in range(DIM):
        for y in range(DIM):
            for z in range(DIM):
                c = x * DIM * DIM + y * DIM + z
                if all(proj_key(x, y, z, v) in projs[v] for v in views):
                    E.add(c)
    return E


f, tensors, data_start = open_gguf(PATH)
q8 = [(n, d, o) for (n, d, t, o) in tensors if t == 8 and len(d) == 2]
rng = random.Random(20736)
configs = {"3 pairs": VIEWS[:3], "3 + 1 diag": VIEWS[:4], "all 9 (36 cubes)": VIEWS}
acc = {k: {"w": [], "r": []} for k in configs}

for name, dims, off in q8:
    f.seek(data_start + off)
    n = min(dims[0] * dims[1], MAX_BLOCKS * 32)
    codes = []
    for _ in range(n // 32):
        raw = f.read(34)
        codes.extend(struct.unpack("<32b", raw[2:]))
    for c in range(len(codes) // 1000):
        chunk = codes[c * 1000:(c + 1) * 1000]
        zones = [set() for _ in range(16)]
        for pos, code in enumerate(chunk):
            zones[(code + 128) >> 4].add(pos)
        for S in zones:
            if not S:
                continue
            R = set(rng.sample(range(1000), len(S)))
            for k, views in configs.items():
                acc[k]["w"].append((len(S), len(extended(S, views)) - len(S)))
                acc[k]["r"].append((len(S), len(extended(R, views)) - len(S)))

for k in configs:
    row = []
    for side in ("w", "r"):
        v = acc[k][side]
        exact = sum(1 for _, g in v if g == 0) / len(v)
        ghost = sum(g for _, g in v) / max(1, sum(s for s, _ in v))
        row.append(f"{side}: exact {exact:6.1%}  ghost {ghost:6.2f}")
    print(f"{k:18s} | " + " | ".join(row))
