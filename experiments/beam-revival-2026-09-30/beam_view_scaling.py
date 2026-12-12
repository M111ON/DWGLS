"""beam_view_scaling.py - does exact recovery keep rising with more views, or saturate?

Each view is a 2D linear projection (a,b,c,d,e,f): (ax+by+cz, dx+ey+dz).
Start from all 1000 cells and filter through views one by one (E is monotone decreasing,
S <= E always), recording exactness (E == S) after each view.
Tests the owner's hypothesis: 9 views -> 72.8%, would 48 views -> 96%?
"""
import struct
import sys
import random

DIM = 10
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
MAX_BLOCKS = 400

VIEWS = [
    # 3 axis pairs (cube faces)
    (1, 0, 0, 0, 1, 0), (1, 0, 0, 0, 0, 1), (0, 1, 0, 0, 0, 1),
    # 6 signed diagonals (rotated cube copies)
    (1, 1, 0, 0, 0, 1), (1, -1, 0, 0, 0, 1), (1, 0, 1, 0, 1, 0),
    (1, 0, -1, 0, 1, 0), (0, 1, 1, 1, 0, 0), (0, 1, -1, 1, 0, 0),
    # beyond the cube: mixed planes (what a tesseract / dodeca twist would add)
    (1, 1, 1, 1, -1, 0), (1, 1, 1, 0, 1, -1), (1, 1, 0, 1, 0, 1),
    (1, 0, 1, 0, 1, 1), (1, -1, 0, 0, 1, -1), (1, 0, -1, 0, 1, -1),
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


def proj_maps(S, view):
    a, b, c, d, e, g = view
    return {(a * x + b * y + c * z, d * x + e * y + g * z) for (x, y, z) in (COORDS[i] for i in S)}


def exact_curve(S):
    """first view index k at which E becomes S (or None). E filtered incrementally."""
    E = set(range(1000))
    for k, view in enumerate(VIEWS):
        if not E:
            return k
        proj = proj_maps(S, view)
        E = {i for i in E if (lambda t: (VIEWS[k][0] * t[0] + VIEWS[k][1] * t[1] + VIEWS[k][2] * t[2],
                                        VIEWS[k][3] * t[0] + VIEWS[k][4] * t[1] + VIEWS[k][5] * t[2]))(COORDS[i]) in proj}
        if len(E) == len(S):
            return k + 1
    return None


f, tensors, data_start = open_gguf(PATH)
q8 = [(n, d, o) for (n, d, t, o) in tensors if t == 8 and len(d) == 2]
rng = random.Random(20736)
w_hits, r_hits, zones = [], [], 0
for name, dims, off in q8:
    f.seek(data_start + off)
    n = min(dims[0] * dims[1], MAX_BLOCKS * 32)
    codes = []
    for _ in range(n // 32):
        raw = f.read(34)
        codes.extend(struct.unpack("<32b", raw[2:]))
    for c in range(len(codes) // 1000):
        chunk = codes[c * 1000:(c + 1) * 1000]
        zones_dict = [set() for _ in range(16)]
        for pos, code in enumerate(chunk):
            zones_dict[(code + 128) >> 4].add(pos)
        for S in zones_dict:
            if not S:
                continue
            R = set(rng.sample(range(1000), len(S)))
            w_hits.append(exact_curve(S))
            r_hits.append(exact_curve(R))
            zones += 1

print(f"zones: {zones}, views available: {len(VIEWS)}")
for k in range(1, len(VIEWS) + 1):
    we = sum(1 for h in w_hits if h is not None and h <= k) / zones
    re = sum(1 for h in r_hits if h is not None and h <= k) / zones
    print(f"  views {k:2d}: weight {we:6.1%}   random {re:6.1%}")
never_w = sum(1 for h in w_hits if h is None) / zones
never_r = sum(1 for h in r_hits if h is None) / zones
print(f"  still ambiguous after all {len(VIEWS)}: weight {never_w:.1%}  random {never_r:.1%}")
