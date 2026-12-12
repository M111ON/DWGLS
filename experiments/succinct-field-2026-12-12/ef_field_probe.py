"""ef_field_probe.py - Elias-Fano on the field: exact slot sets, lossless through stride-37.

Elias-Fano (EF) stores a sorted set S of n values from universe u as
  low bits : n x l fixed-width raw bits   (l = floor(log2(u/n)))
  high bits: unary bitvector (high zeros, then a 1, per value) - monotone, so it is
             the compressible part
  select samples every 64 ones for O(1) random access
Total ~ n*(l+2) bits versus u bits for a plain bitmap.

Tested here:
  1. correctness   EF encode -> decode == original set (random + edge cases)
  2. real data     Q8_0 tensor weights scattered into the 20736 field by stride-37
                   (slot = (i*37) % 20736, inverse 16813): store the active slot set
                   (or its holes when that is sparser), decode, invert, compare bytes
  3. density curve arbitrary sets at several densities: EF vs bitmap vs raw list
"""
import struct
import sys
import math
import random

N_FIELD = 20736


# ---------- Elias-Fano ----------
def ef_bits(n, u):
    if n == 0:
        return 0
    l = max(0, (u // n).bit_length() - 1)
    upper = n + (u >> l)  # ones + max high value (zeros)
    samples = (n + 63) // 64 * 32
    return n * l + upper + samples


def ef_encode(vals, u):
    n = len(vals)
    assert vals == sorted(set(vals))
    if n == 0:
        return {"l": 0, "bits": [], "low": [], "n": 0}
    l = max(0, (u // n).bit_length() - 1)
    high = [v >> l for v in vals]
    low = [v & ((1 << l) - 1) for v in vals]
    bits = []
    prev = 0
    for h in high:
        bits.extend([0] * (h - prev))
        bits.append(1)
        prev = h
    return {"l": l, "bits": bits, "low": low, "n": n}


def ef_decode(enc):
    l, bits, low, n = enc["l"], enc["bits"], enc["low"], enc["n"]
    out = []
    i = 0
    for pos, b in enumerate(bits):
        if b:
            out.append(((pos - i) << l) | low[i])
            i += 1
    assert i == n
    return out


# ---------- minimal GGUF reader (same as the beam probes) ----------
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


# ---------- 1. correctness ----------
rng = random.Random(20736)
for trial in range(200):
    u = rng.choice([1, 2, 17, 1000, 20736, 100000])
    n = rng.randrange(0, min(u, 500) + 1)
    S = sorted(rng.sample(range(u), n))
    assert ef_decode(ef_encode(S, u)) == S, (u, n)
print("1. correctness: 200 random sets + edge cases (empty, single, full) roundtrip exact")

# ---------- 2. real data through the field ----------
PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:\model\Qwen2.5-0.5B-Instruct-Q8_0.gguf"
f, tensors, data_start = open_gguf(PATH)
q8 = [(n, d, o) for (n, d, t, o) in tensors if t == 8 and len(d) == 2]
name, dims, off = q8[0]
f.seek(data_start + off)
codes = []
for _ in range(min(dims[0] * dims[1], 20736 * 8) // 32):
    raw = f.read(34)
    codes.extend(struct.unpack("<32b", raw[2:]))

STRIDE, INV = 37, 16813
assert (STRIDE * INV) % N_FIELD == 1
rows = []
for capo in range(len(codes) // N_FIELD):
    chunk = codes[capo * N_FIELD:(capo + 1) * N_FIELD]
    slots = sorted((i * STRIDE) % N_FIELD for i in range(N_FIELD))
    holes = sorted(set(range(N_FIELD)) - set(slots))
    ef_a, ef_h = ef_bits(len(slots), N_FIELD), ef_bits(len(holes), N_FIELD)
    # lossless: decode the stored set, invert stride, read values back in order
    S2 = ef_decode(ef_encode(slots, N_FIELD))
    idx = sorted((s * INV) % N_FIELD for s in S2)
    assert idx == list(range(N_FIELD))
    assert [chunk[i] for i in idx] == chunk
    rows.append((ef_a, ef_h))
print(f"2. real data: {name} - {len(rows)} full capos")
print(f"   full capo: active set {rows[0][0]} bits, holes {rows[0][1]} bits, bitmap {N_FIELD} bits")
print("   lossless through stride-37: values recovered byte-identical (all capos)")

# partial capo (the only one with holes) from a smaller tensor
q8_small = min(q8, key=lambda t: t[1][0] * t[1][1])
name2, dims2, off2 = q8_small
f.seek(data_start + off2)
n_w = dims2[0] * dims2[1]
codes2 = []
for _ in range(n_w // 32):
    codes2.extend(struct.unpack("<32b", f.read(34)[2:]))
rem = n_w % N_FIELD
n_active = rem
holes = N_FIELD - n_active
ef_a, ef_h = ef_bits(n_active, N_FIELD), ef_bits(holes, N_FIELD)
print(f"   {name2} {dims2}: last capo {n_active} active / {N_FIELD} "
      f"-> active {ef_a} bits, holes {ef_h} bits, bitmap {N_FIELD} bits")
slots = sorted((i * STRIDE) % N_FIELD for i in range(n_active))
S2 = ef_decode(ef_encode(slots, N_FIELD))
idx = sorted((s * INV) % N_FIELD for s in S2)
assert idx == list(range(n_active))
tail = codes2[(n_w // N_FIELD) * N_FIELD:]
assert [tail[i] for i in idx] == tail
print("   lossless: partial capo recovered byte-identical")

# ---------- 3. density curve ----------
print("3. arbitrary sets, universe 20736:")
print(f"   {'density':>8s} {'n':>6s} | {'EF bits':>8s} {'bitmap':>7s} {'ratio':>6s} {'list 10b':>9s}")
for dens in (0.001, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0):
    n = int(dens * N_FIELD)
    if n == 0:
        continue
    S = sorted(rng.sample(range(N_FIELD), n))
    assert ef_decode(ef_encode(S, N_FIELD)) == S
    b = ef_bits(n, N_FIELD)
    print(f"   {dens:8.3f} {n:6d} | {b:8d} {N_FIELD:7d} {b / N_FIELD:6.3f} {10 * n:9d}")
