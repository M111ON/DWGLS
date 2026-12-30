"""kernel_structure_probe.py -- is the kernel content of REAL tensors structured or noise?

Question: we proved the kernel is a usable hidden channel, but never tested
whether what sits in it carries structure. If real kernels differ from random
kernels, the content is meaningful (could matter for fine-tune). If they match,
it is noise and the question is closed.

Setup
  split      : 144 x 144 axis averaging (the canonical address grid)
  kernel(A)  : A - rowmean - colmean + grandmean   (what the split cannot see)
  kernel dim : 20736 - 287 = 20449 = 143^2
  source     : GGUF tensors, f16 / f32 / q8_0 (dequantised), spread across file
  controls   : gaussian random, row-whitened, and a synthetic rank-1 sweep

Metrics per block
  1. zlib ratio of the kernel bytes vs the same for random
  2. lag-1 autocorrelation inside rows
  3. energy fraction of the top-10 singular values (raw / row-whitened)
  4. within-tensor and cross-tensor mean |cosine| between kernels

Positive control (sweep): inject a known rank-1 signal at energy fraction f
and find the f where the probe notices. Without it a flat result could just
mean the probe is blind.

Read-only: it only mmaps the GGUF.
"""
import json
import mmap
import struct
import sys
import zlib

import numpy as np

GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"I:/models/nomic-embed-text-v2-moe.f16.gguf"
SIDE = 144
N = SIDE * SIDE
NTENS = 12
GGUF_MAGIC = 0x46554747  # 'GGUF' little endian
SCALAR = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i",
          6: "<f", 7: "<B", 10: "<Q", 11: "<q", 12: "<d"}
F32, F16, Q8_0 = 0, 1, 8
QK8_0 = 32
TYPE_NAME = {F32: "f32", F16: "f16", Q8_0: "q8_0"}


def read_gguf_index(path):
    f = open(path, "rb")
    magic, ver, n_tensors, n_kv = struct.unpack("<IIQQ", f.read(24))
    if magic != GGUF_MAGIC:
        raise SystemExit("not a GGUF file: %s" % path)
    pos = 24

    def rd(n):
        nonlocal pos
        f.seek(pos)
        b = f.read(n)
        pos += n
        return b

    def rd_str():
        (l,) = struct.unpack("<Q", rd(8))
        return rd(l).decode("utf-8", "replace")

    def rd_val(t):
        if t in SCALAR:
            fmt = SCALAR[t]
            return struct.unpack(fmt, rd(struct.calcsize(fmt)))[0]
        if t == 8:
            return rd_str()
        if t == 9:
            et, cnt = struct.unpack("<IQ", rd(12))
            if et == 8:
                return [rd_str() for _ in range(cnt)]
            fmt = SCALAR[et]
            return list(struct.unpack("<%d%s" % (cnt, fmt[1:]), rd(struct.calcsize(fmt) * cnt)))
        raise SystemExit("unknown gguf value type %d" % t)

    alignment = 32
    for _ in range(n_kv):
        k = rd_str()
        (t,) = struct.unpack("<I", rd(4))
        v = rd_val(t)
        if k == "general.alignment":
            alignment = v
    tensors = []
    for _ in range(n_tensors):
        name = rd_str()
        (nd,) = struct.unpack("<I", rd(4))
        dims = struct.unpack("<%dQ" % nd, rd(8 * nd))
        (ttype,) = struct.unpack("<I", rd(4))
        (off,) = struct.unpack("<Q", rd(8))
        tensors.append((name, dims, ttype, off))
    data_start = (pos + alignment - 1) // alignment * alignment
    return f, tensors, data_start


def read_rows(mm, shape, ttype, off, data_start, nrows):
    """First nrows rows of a tensor as float32, shape (nrows, row_len)."""
    r = shape[-1]
    total_rows = int(np.prod(shape)) // r
    nrows = min(nrows, total_rows)
    if nrows <= 0:
        return None
    if ttype == F16:
        arr = np.frombuffer(mm, dtype="<f2", count=nrows * r,
                            offset=data_start + off).reshape(nrows, r)
        return arr.astype(np.float32)
    if ttype == F32:
        arr = np.frombuffer(mm, dtype="<f4", count=nrows * r,
                            offset=data_start + off).reshape(nrows, r)
        return arr.astype(np.float32)
    if ttype == Q8_0:
        if r % QK8_0:
            return None
        nb = r // QK8_0
        raw = np.frombuffer(mm, dtype=np.uint8, count=nrows * nb * 34,
                            offset=data_start + off).reshape(nrows, nb, 34)
        d = raw[:, :, 0:2].copy().view("<f2").astype(np.float32)  # (rows, nb, 1)
        q = raw[:, :, 2:].view(np.int8).astype(np.float32)        # (rows, nb, 32)
        return (d * q).reshape(nrows, r)
    return None


ST_DT = {"F32": "<f4", "F16": "<f2", "BF16": "<u2", "F64": "<f8",
         "I8": "<i1", "U8": "<u1", "I16": "<i2", "I32": "<i4", "I64": "<i8"}


def read_st_index(mm):
    """safetensors: u64 header length, JSON header, then raw data."""
    (n,) = struct.unpack("<Q", mm[:8])
    hdr = json.loads(mm[8:8 + n].decode("utf-8"))
    base = 8 + n
    out = []
    for name, meta in hdr.items():
        if name == "__metadata__":
            continue
        b, e = meta["data_offsets"]
        out.append((name, meta["shape"], base + b, meta["dtype"], e - b))
    return out


def read_rows_st(mm, off, nbytes, row_len, nrows, dtype):
    dt = np.dtype(ST_DT[dtype])
    total_rows = nbytes // (row_len * dt.itemsize)
    nrows = min(nrows, total_rows)
    if nrows <= 0:
        return None
    a = np.frombuffer(mm, dtype=dt, count=nrows * row_len, offset=off).reshape(nrows, row_len)
    if dtype == "BF16":
        return (a.astype(np.uint32) << 16).view(np.float32)
    return a.astype(np.float32)


def kernel_part(a):
    return a - a.mean(axis=1, keepdims=True) - a.mean(axis=0, keepdims=True) + a.mean()


def cos_k(a, b):
    x = kernel_part(a).ravel().astype(np.float64)
    y = kernel_part(b).ravel().astype(np.float64)
    x -= x.mean()
    y -= y.mean()
    nx, ny = np.linalg.norm(x), np.linalg.norm(y)
    return float(abs(x @ y) / (nx * ny)) if nx and ny else 0.0


def lag1(a):
    x = a[:, :-1].ravel()
    y = a[:, 1:].ravel()
    if x.std() == 0 or y.std() == 0:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def top_energy(a, k=10):
    s = np.linalg.svd(a, compute_uv=False)
    return float((s[:k] ** 2).sum() / (s ** 2).sum())


def zratio(a):
    raw = a.astype(np.float16).tobytes()
    return len(zlib.compress(raw, 9)) / len(raw)


def sweep():
    """Positive control: inject a known rank-1 signal and see when the probe notices."""
    rng = np.random.default_rng(1)
    print("\npositive control - known rank-1 signal at energy fraction f")
    print("%8s %8s %8s %8s" % ("f", "top10", "cos2", "lag1"))
    for f in (0.0, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3):
        u = rng.standard_normal(SIDE)
        v = rng.standard_normal(SIDE)
        u /= np.linalg.norm(u)
        v /= np.linalg.norm(v)
        scale = np.sqrt(f / (1 - f) * N)
        s = scale * np.outer(u, v)
        a1 = (rng.standard_normal((SIDE, SIDE)) + s).astype(np.float32)
        a2 = (rng.standard_normal((SIDE, SIDE)) + s).astype(np.float32)
        print("%8.4f %8.3f %8.4f %8.3f" % (f, top_energy(kernel_part(a1)), cos_k(a1, a2),
                                           lag1(kernel_part(a1))))


def main():
    is_st = GGUF_PATH.lower().endswith(".safetensors")
    if is_st:
        f = open(GGUF_PATH, "rb")
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        entries = read_st_index(mm)
        hist = {}
        for e in entries:
            hist[e[3]] = hist.get(e[3], 0) + 1
        usable = [(n, tuple(s), o, nb, d) for (n, s, o, d, nb) in entries
                  if len(s) >= 2 and s[-1] >= SIDE and d in ST_DT]
        total = len(entries)
        print("file      :", GGUF_PATH)
        print("tensor dtypes:", dict(sorted(hist.items())))
    else:
        f, tensors, data_start = read_gguf_index(GGUF_PATH)
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        hist = {}
        for _, _, t, _ in tensors:
            hist[t] = hist.get(t, 0) + 1
        usable = []
        for name, dims, ttype, off in tensors:
            if ttype not in (F32, F16, Q8_0) or len(dims) < 2:
                continue
            shape = tuple(reversed(dims))
            if shape[-1] < SIDE:
                continue
            usable.append((name, shape, off, ttype))
        total = len(tensors)
        print("file      :", GGUF_PATH)
        print("tensor types (ggml id: count):", dict(sorted(hist.items())))
    print("usable    : %d of %d tensors" % (len(usable), total))
    if not usable:
        raise SystemExit("no usable tensors")

    picks = sorted({int(i) for i in np.linspace(0, len(usable) - 1, NTENS)})
    blocks, seconds = [], []
    for i in picks:
        if is_st:
            name, shape, off, nbytes, kind = usable[i]
            rows = read_rows_st(mm, off, nbytes, shape[-1], 2 * SIDE, kind)
            tname = kind
        else:
            name, shape, off, kind = usable[i]
            rows = read_rows(mm, shape, kind, off, data_start, 2 * SIDE)
            tname = TYPE_NAME[kind]
        if rows is None or rows.shape[0] < SIDE:
            continue
        label = "%s %s %s" % (name, "x".join(map(str, shape)), tname)
        blocks.append((label, np.ascontiguousarray(rows[:SIDE, :SIDE])))
        seconds.append((label, np.ascontiguousarray(rows[SIDE:2 * SIDE, :SIDE])
                        if rows.shape[0] >= 2 * SIDE else None))
    if not blocks:
        raise SystemExit("no block could be read")

    rng = np.random.default_rng(0)
    rand = rng.standard_normal((SIDE, SIDE)).astype(np.float32)

    print("\n%-48s %8s %8s %8s %8s %8s" % ("tensor", "z(K)", "z(raw)", "lag1(K)", "top10", "top10w"))
    ks = []
    for name, a in blocks:
        k = kernel_part(a)
        ks.append(k)
        sw = a.std(axis=1, keepdims=True)
        sw[sw == 0] = 1
        aw = (a - a.mean(axis=1, keepdims=True)) / sw
        print("%-48s %8.3f %8.3f %8.3f %8.3f %8.3f" % (name[:48], zratio(k), zratio(a), lag1(k),
                                                      top_energy(k), top_energy(kernel_part(aw))))
    kr = kernel_part(rand)
    print("%-48s %8.3f %8.3f %8.3f %8.3f %8.3f" % ("[control] gaussian random", zratio(kr), zratio(rand),
                                                   lag1(kr), top_energy(kr), top_energy(kr)))

    wi = [cos_k(a, b) for (_, a), (_, b) in zip(blocks, seconds) if b is not None]
    v = np.array([k.ravel() for k in ks], dtype=np.float64)
    v = (v - v.mean(axis=1, keepdims=True)) / v.std(axis=1, keepdims=True)
    c = v @ v.T / v.shape[1]
    off = np.abs(c[~np.eye(len(c), dtype=bool)])
    vr = np.array([kernel_part(rng.standard_normal((SIDE, SIDE)).astype(np.float32)).ravel()
                   for _ in range(len(ks))], dtype=np.float64)
    vr = (vr - vr.mean(axis=1, keepdims=True)) / vr.std(axis=1, keepdims=True)
    cr = vr @ vr.T / vr.shape[1]
    offr = np.abs(cr[~np.eye(len(cr), dtype=bool)])

    print("\nwithin-tensor |cos|  real: mean %.4f max %.4f  (n=%d)" % (np.mean(wi), np.max(wi), len(wi)))
    print("cross-tensor  |cos|  real: mean %.4f max %.4f" % (off.mean(), off.max()))
    print("cross-tensor  |cos| random: mean %.4f max %.4f" % (offr.mean(), offr.max()))
    print("noise floor 1/sqrt(N)     : %.4f" % (1 / np.sqrt(N)))
    print("kernel dim = %d = %d^2" % (N - 2 * SIDE + 1, SIDE - 1))
    if "--sweep" in sys.argv:
        sweep()


if __name__ == "__main__":
    main()
