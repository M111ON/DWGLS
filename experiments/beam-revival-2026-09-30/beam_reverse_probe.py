"""beam_reverse_probe.py - how well can the 3 projections recover a real cube?

Reuses the original scheme from collection/beam_addressing/beam_field_measure.c:
every 1000 Q8_0 weights fill one 10x10x10 cube; zone = (w+128)>>4 (16 zones);
each zone is a binary set S in the cube. Measure per zone:
  |S|                     active cells
  |E3|                    cells passing all 3 projections (xy, xz, yz)
  |E4|                    same with the 4th diagonal view (x+y, z)
  ghost3 = |E3|-|S|       over-reconstruction (E3 == S proves unique recovery)
  ghost4 = |E4|-|S|
Aggregate: share of zones with ghost==0, mean ghost per active cell.
Compression-trap check: same numbers on uniform random sets of equal size.
"""
import struct
import sys
import random

DIM = 10
N_CELLS = DIM * DIM * DIM
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
MAX_BLOCKS = 3200  # 100 cubes


# ---- minimal GGUF reader -------------------------------------------------
def _rd(f, fmt):
    sz = struct.calcsize(fmt)
    return struct.unpack(fmt, f.read(sz))


def _string(f):
    (n,) = _rd(f, "<Q")
    return f.read(n)


_SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 8: None, 10: 8, 11: 8, 12: 8}


def _value(f, t):
    if t == 8:
        return _string(f)
    if t == 9:
        (it,) = _rd(f, "<I")
        (n,) = _rd(f, "<Q")
        return [_value(f, it) for _ in range(n)]
    f.read(_SIZES[t])
    return None


def open_gguf(path):
    f = open(path, "rb")
    magic, version = _rd(f, "<II")
    assert magic == 0x46554747, "not a GGUF"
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
    data_start = (pos + align - 1) // align * align
    return f, tensors, data_start


# ---- cube math -----------------------------------------------------------
def idx(x, y, z):
    return x * DIM * DIM + y * DIM + z


def coords(c):
    return c // (DIM * DIM), (c // DIM) % DIM, c % DIM


def extended(S, views):
    """cells passing every projection of S (2 or 3 pair views; 4th = diagonal)."""
    Pxy, Pxz, Pyz = set(), set(), set()
    Pd = set()
    for c in S:
        x, y, z = coords(c)
        Pxy.add((x, y))
        Pxz.add((x, z))
        Pyz.add((y, z))
        Pd.add((x + y, z))
    E = set()
    for x in range(DIM):
        for y in range(DIM):
            if (x, y) not in Pxy:
                continue
            for z in range(DIM):
                if (x, z) in Pxz and (y, z) in Pyz:
                    if views == 3 or (x + y, z) in Pd:
                        E.add(idx(x, y, z))
    return E


def measure(S, views):
    E = extended(S, views)
    return len(E) - len(S)


# ---- main ---------------------------------------------------------------
f, tensors, data_start = open_gguf(PATH)
q8 = [(n, d, o) for (n, d, t, o) in tensors if t == 8 and len(d) == 2]

BLOCK = 34  # f16 d + 32 int8
stats = {"w3": [], "w4": [], "rand3": [], "rand4": []}
rng = random.Random(20736)
for name, dims, off in q8:
    f.seek(data_start + off)
    n_blocks = min(MAX_BLOCKS, dims[0] * dims[1] // 32)
    cells = []
    for _ in range(n_blocks):
        raw = f.read(BLOCK)
        w = struct.unpack("<32b", raw[2:])
        cells.extend((v + 128) >> 4 for v in w)

    cubes = len(cells) // N_CELLS
    for c in range(cubes):
        chunk = cells[c * N_CELLS:(c + 1) * N_CELLS]
        zones = [set() for _ in range(16)]
        for pos, zone in enumerate(chunk):
            zones[zone].add(pos)  # pos is already a 10^3 cell index
        for S in zones:
            if not S:
                continue
            stats["w3"].append((len(S), measure(S, 3)))
            stats["w4"].append((len(S), measure(S, 4)))
            R = set(rng.sample(range(N_CELLS), len(S)))
            stats["rand3"].append((len(S), measure(R, 3)))
            stats["rand4"].append((len(S), measure(R, 4)))
    print(f"tensor: {name} {dims} cubes so far: {cubes}")

print(f"zones measured: {len(stats['w3'])}")
for key, label in (("w3", "weights 3 views"), ("w4", "weights +diag"),
                   ("rand3", "random 3 views"), ("rand4", "random +diag")):
    v = stats[key]
    exact = sum(1 for _, g in v if g == 0)
    tot_s = sum(s for s, _ in v)
    tot_g = sum(g for _, g in v)
    print(f"  {label:16s}: exact {exact / len(v):6.1%}  ghost/active {tot_g / tot_s:6.3f}")
