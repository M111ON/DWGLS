#!/usr/bin/env python3
"""WGFP16 ctxcodec v1.0 - adaptive range coder, lossless on FP16 matrices. numpy only.
Row-major matrix R x D of FP16 bit patterns (u16).  HI byte = bits 15..8, LO byte = bits 7..0.
HI : 8 binary decisions (bit-tree, 255 nodes) under context  ctx = (HI_prev_row[d] >> 2) * 2 + SIGN[d]
     HI_prev_row>>2 = sign+exponent (6 b) of the same dim in the previous row; SIGN[d] = sign of column mean (1 b/dim, in header)
LO : raw 8 bits (measured ~incompressible, 7.998 b)
Models are ADAPTIVE (counts, KT estimator): no table is stored.  Range coder: 64-bit, carry via cache (LZMA style)."""
import struct, sys, time
import numpy as np

# ---------- CONFIG ----------
MAGIC = b"WGC1"
P_BITS = 16                      # probability precision
P_MIN = 64                       # clamp so no symbol is ever impossible
CNT_LIMIT = 4096                 # halve counts above this (adaptation window)
TOP = 1 << 56                    # normalize when range < TOP
M64 = (1 << 64) - 1
CTX_PREV_SHIFT = 2               # HI_prev >> 2 = sign+exp (6 bits)
N_CTX = 128                      # 64 * 2 (prev sign+exp) x (column-mean sign)
PATH = "F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16"
NV, DIM = 54373, 384


class Enc:
    def __init__(s): s.low = 0; s.rng = M64; s.cache = 0; s.csz = 1; s.out = bytearray()
    def _shift(s):
        low = s.low
        if (low & M64) < (0xFF << 56) or (low >> 64):
            c = low >> 64; o = s.out; o.append((s.cache + c) & 255)
            for _ in range(s.csz - 1): o.append((0xFF + c) & 255)
            s.csz = 0; s.cache = (low >> 56) & 255
        s.csz += 1; s.low = (low & (TOP - 1)) << 8
    def bit(s, p0, b):
        bound = (s.rng >> P_BITS) * p0
        if b: s.low += bound; s.rng -= bound
        else: s.rng = bound
        while s.rng < TOP: s.rng = (s.rng << 8) & M64; s._shift()
    def direct8(s, v):
        s.rng >>= 8; s.low += s.rng * v
        while s.rng < TOP: s.rng = (s.rng << 8) & M64; s._shift()
    def finish(s):
        for _ in range(9): s._shift()
        return bytes(s.out[1:])


class Dec:
    def __init__(s, buf):
        s.buf = buf; s.pos = 8; s.rng = M64; s.code = int.from_bytes(buf[:8].ljust(8, b"\0"), "big")
    def _next(s):
        b = s.buf[s.pos] if s.pos < len(s.buf) else 0; s.pos += 1; return b
    def bit(s, p0):
        bound = (s.rng >> P_BITS) * p0
        if s.code < bound: s.rng = bound; b = 0
        else: s.code -= bound; s.rng -= bound; b = 1
        while s.rng < TOP: s.rng = (s.rng << 8) & M64; s.code = ((s.code << 8) | s._next()) & M64
        return b
    def direct8(s):
        s.rng >>= 8; v = s.code // s.rng; s.code -= v * s.rng
        while s.rng < TOP: s.rng = (s.rng << 8) & M64; s.code = ((s.code << 8) | s._next()) & M64
        return v


def _p0(a, b):                   # KT estimate of P(bit=0), integer only (enc/dec identical)
    p = (((a << 1) + 1) << P_BITS) // (((a + b) << 1) + 2)
    return P_MIN if p < P_MIN else (65536 - P_MIN if p > 65536 - P_MIN else p)

def _upd(c0, c1, i, b):
    if b: c1[i] += 1
    else: c0[i] += 1
    if c0[i] + c1[i] > CNT_LIMIT: c0[i] = (c0[i] + 1) >> 1; c1[i] = (c1[i] + 1) >> 1


def col_sign(h):
    return (h.view(np.float16).astype(np.float32).mean(0) > 0).astype(np.int64)

def row_ctx(hprev, sg, use_ctx):
    return ((hprev >> CTX_PREV_SHIFT) * 2 + sg) * 256 if use_ctx else np.zeros_like(hprev)

def encode(h, use_ctx=True):
    R, D = h.shape; sg = col_sign(h) if use_ctx else np.zeros(D, np.int64)
    c0 = [0] * (N_CTX * 256); c1 = [0] * (N_CTX * 256)
    e = Enc(); hi = (h >> 8).astype(np.int64); lo = (h & 255).astype(np.int64); hprev = np.zeros(D, np.int64)
    for r in range(R):
        cb = row_ctx(hprev, sg, use_ctx).tolist(); hr = hi[r].tolist(); lr = lo[r].tolist()
        for j in range(D):
            base = cb[j]; v = hr[j]; node = 1
            for sh in range(7, -1, -1):
                b = (v >> sh) & 1; i = base + node
                e.bit(_p0(c0[i], c1[i]), b); _upd(c0, c1, i, b); node = (node << 1) | b
            e.direct8(lr[j])
        hprev = hi[r]
    head = struct.pack("<4sIHB", MAGIC, R, D, int(use_ctx)) + np.packbits(sg.astype(np.uint8)).tobytes()
    return head + e.finish()

def decode(blob):
    magic, R, D, uc = struct.unpack("<4sIHB", blob[:11]); assert magic == MAGIC; use_ctx = bool(uc)
    nb = (D + 7) // 8; sg = np.unpackbits(np.frombuffer(blob[11:11 + nb], np.uint8))[:D].astype(np.int64)
    d = Dec(blob[11 + nb:]); c0 = [0] * (N_CTX * 256); c1 = [0] * (N_CTX * 256)
    out = np.zeros((R, D), np.uint16); hprev = np.zeros(D, np.int64)
    for r in range(R):
        cb = row_ctx(hprev, sg, use_ctx).tolist(); hr = [0] * D; lr = [0] * D
        for j in range(D):
            base = cb[j]; node = 1
            for _ in range(8):
                i = base + node; b = d.bit(_p0(c0[i], c1[i])); _upd(c0, c1, i, b); node = (node << 1) | b
            hr[j] = node & 255; lr[j] = d.direct8()
        hprev = np.array(hr, np.int64); out[r] = (hprev << 8 | np.array(lr, np.int64)).astype(np.uint16)
    return out

def load_ann():
    b = open(PATH, "rb").read(); return np.frombuffer(b, dtype="<u2", offset=len(b) - NV * DIM * 2).reshape(NV, DIM)

def test(name, h, dec_ctx=True):
    n = h.size; print(f"\n== {name}  {h.shape[0]}x{h.shape[1]} = {n} values, raw {2*n} B")
    for uc in (False, True):
        t = time.time(); blob = encode(h, uc); te = time.time() - t
        msg = f"  {'ctx  ' if uc else 'plain'} {len(blob):9d} B  {8*len(blob)/n:6.3f} b/value  ({len(blob)/(2*n)*100:5.1f}% of raw)  enc {te:5.1f}s"
        if uc == dec_ctx or uc is False:
            t = time.time(); ok = np.array_equal(decode(blob), h); msg += f"  dec {time.time()-t:5.1f}s roundtrip {'EXACT' if ok else 'FAIL'}"
            if not ok: print(msg); return False
        print(msg)
    return True

if __name__ == "__main__":
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    ok = test("gemma", np.load("F:/nomic-reembed-2026-11-14/out_both/gemma_256x512.npy").astype(np.float16).view("<u2"))
    ok &= test(f"ANN first {rows} rows", load_ann()[:rows])
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")
