"""beam_reverse_probe.py - how well can the 3 projections recover a real cube?

Reuses the original scheme from collection/beam_addressing/beam_field_measure.c:
every 1000 weights fill one 10x10x10 cube; zone = (code+128)>>4 (16 zones) where
code is the int8 weight code; each zone is a binary set S in the cube. Measure per zone:
  |S|                     active cells
  |E3|                    cells passing all 3 projections (xy, xz, yz)
  |E4|                    same with the 4th diagonal view (x+y, z)
  ghost = |E|-|S|        over-reconstruction (E == S proves unique recovery)
Aggregate by tensor family: share of zones with ghost==0, ghost per active cell.
Compression-trap check: same numbers on uniform random sets of equal size.

Reads Q8_0 (int8 codes as stored) and F16 (quantized per 32 like Q8_0 first).
"""
import struct
import sys
import random
from collections import defaultdict

DIM = 10
N_CELLS = DIM * DIM * DIM
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
MAX_BLOCKS = 3200  # per tensor


# ---- minimal GGUF reader -------------------------------------------------
def _rd(f, fmt):
    return struct.unpack(fmt, f.read(struct.calcsize(fmt)))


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
    """cells passing every projection of S (3 pair views; 4th = diagonal)."""
    Pxy, Pxz, Pyz, Pd = set(), set(), set(), set()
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
    return len(extended(S, views)) - len(S)


# ---- tensor -> zone codes ------------------------------------------------
def _q8_codes(f, n_weights):
    out = []
    for _ in range(min(n_weights, MAX_BLOCKS * 32) // 32):
        raw = f.read(34)  # f16 d + 32 int8
        out.extend(struct.unpack("<32b", raw[2:]))
    return out


def _f16_codes(f, n_weights):
    """quantize F16 to int8 per 32 like llama's Q8_0 (d = amax/127)."""
    out = []
    n = min(n_weights, MAX_BLOCKS * 32)
    vals = struct.unpack(f"<{n}h", f.read(2 * n))
    for b in range(0, n, 32):
        block = vals[b:b + 32]
        amax = max(abs(v) for v in block) or 1
        d = amax / 127.0
        for v in block:
            q = round(v / d)
            out.append(max(-127, min(127, q)))
    return out


def family(name):
    if "token_embd" in name:
        return "token_embd"
    if "output" in name:
        return "output"
    if "_exps" in name or "expert" in name and "shexp" not in name:
        return "expert"
    if "shexp" in name:
        return "shared_expert"
    if "attn" in name:
        return "attn"
    if "ffn" in name:
        return "ffn_other"
    return "other"


# ---- main ---------------------------------------------------------------
f, tensors, data_start = open_gguf(PATH)
rng = random.Random(20736)
agg = defaultdict(lambda: {"w3": [], "w4": [], "r3": [], "r4": []})

for name, dims, tt, off in tensors:
    if tt not in (8, 1) or len(dims) < 2:
        continue
    n_weights = 1
    for d in dims:
        n_weights *= d
    f.seek(data_start + off)
    codes = _q8_codes(f, n_weights) if tt == 8 else _f16_codes(f, n_weights)
    fam = agg[family(name)]
    for c in range(len(codes) // N_CELLS):
        chunk = codes[c * N_CELLS:(c + 1) * N_CELLS]
        zones = [set() for _ in range(16)]
        for pos, code in enumerate(chunk):
            zones[(code + 128) >> 4].add(pos)
        for S in zones:
            if not S:
                continue
            fam["w3"].append((len(S), measure(S, 3)))
            fam["w4"].append((len(S), measure(S, 4)))
            R = set(rng.sample(range(N_CELLS), len(S)))
            fam["r3"].append((len(S), measure(R, 3)))
            fam["r4"].append((len(S), measure(R, 4)))

print(f"{'family':14s} {'zones':>6s} | {'w3 exact':>8s} {'ghost':>6s} | {'w4 exact':>8s} {'ghost':>6s} | "
      f"{'rand3 exact':>11s} {'ghost':>6s} | {'rand4 exact':>11s} {'ghost':>6s}")
for fam, st in sorted(agg.items()):
    v3, v4, r3, r4 = st["w3"], st["w4"], st["r3"], st["r4"]
    if not v3:
        continue

    def stats(v):
        exact = sum(1 for _, g in v if g == 0) / len(v)
        ghost = sum(g for _, g in v) / max(1, sum(s for s, _ in v))
        return exact, ghost

    e3, g3 = stats(v3)
    e4, g4 = stats(v4)
    f3, h3 = stats(r3)
    f4, h4 = stats(r4)
    print(f"{fam:14s} {len(v3):6d} | {e3:8.1%} {g3:6.2f} | {e4:8.1%} {g4:6.2f} | "
          f"{f3:11.1%} {h3:6.2f} | {f4:11.1%} {h4:6.2f}")
