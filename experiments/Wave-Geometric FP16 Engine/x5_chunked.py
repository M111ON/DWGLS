#!/usr/bin/env python3
"""X5c: reorder + chunked ctx codec with random row access.  Container 'WGC2' (all little-endian):
  header  <4s I I I I>  magic, R, D, chunk_rows, nchunks
  inv     bit-packed ceil(log2 R) bits/row: original row i -> stored position (O(1) read of one entry)
  lens    nchunks x u32: byte length of each chunk blob (prefix sum = offset table)
  blobs   each chunk = independent ctx-codec stream (model restarts per chunk)
Reuses encode/decode (wgfp16_ctxcodec.py), greedy_order (x5_reorder_codec.py), pack_perm/perm_bits (x5_reorder_packed.py).
Put all four files in one folder.
Usage:  python x5_chunked.py                 synthetic self-test (small)
        python x5_chunked.py real [rows]     your ANN rows (default 1000) with chunk sizes 64/256/1024"""
import struct, sys, time
import numpy as np
from wgfp16_ctxcodec import encode, decode
from x5_reorder_codec import greedy_order
from x5_reorder_packed import perm_bits, pack_perm, unpack_perm

HDR = struct.Struct("<4sIIII")


def encode_chunked(h, chunk_rows, perm):
    R, D = h.shape; hr = h[perm]; inv = np.argsort(perm).astype(np.uint32)
    blobs = [encode(hr[s:s + chunk_rows], True) for s in range(0, R, chunk_rows)]
    lens = np.array([len(b) for b in blobs], "<u4")
    return HDR.pack(b"WGC2", R, D, chunk_rows, len(blobs)) + pack_perm(inv) + lens.tobytes() + b"".join(blobs)


class Reader:
    def __init__(self, buf):
        self.buf = buf; magic, self.R, self.D, self.cr, self.nc = HDR.unpack_from(buf, 0); assert magic == b"WGC2"
        self.b = perm_bits(self.R); self.inv_off = HDR.size; inv_len = (self.R * self.b + 7) // 8
        lo = self.inv_off + inv_len; self.lens = np.frombuffer(buf, "<u4", self.nc, lo)
        self.base = lo + 4 * self.nc
        self.starts = (self.base + np.concatenate([[0], np.cumsum(self.lens.astype(np.int64))[:-1]])).astype(np.int64)
        self.lens = self.lens.astype(np.int64)
        self.cache_id, self.cache = -1, None

    def pos_of(self, i):                                    # O(1): read bits [i*b, (i+1)*b)
        a = i * self.b; byte0, sh = divmod(a, 8); nb = (sh + self.b + 7) // 8
        v = int.from_bytes(self.buf[self.inv_off + byte0: self.inv_off + byte0 + nb], "big")
        return (v >> (nb * 8 - sh - self.b)) & ((1 << self.b) - 1)

    def chunk(self, c, use_cache=False):
        if use_cache and c == self.cache_id: return self.cache
        rows = decode(bytes(self.buf[self.starts[c]: self.starts[c] + self.lens[c]]))
        if use_cache: self.cache_id, self.cache = c, rows
        return rows

    def row(self, i, use_cache=False):
        p = self.pos_of(i); c = p // self.cr
        return self.chunk(c, use_cache)[p - c * self.cr]

    def all(self):
        hr = np.concatenate([self.chunk(c) for c in range(self.nc)])
        inv = unpack_perm(self.buf[self.inv_off: self.inv_off + (self.R * self.b + 7) // 8], self.R)
        return hr[inv]


def synth(R, D, clusters=8, seed=0):
    rng = np.random.default_rng(seed)
    cent = rng.normal(0, 0.05, (clusters, D)); lab = rng.integers(0, clusters, R)
    return (cent[lab] + rng.normal(0, 0.02, (R, D))).astype(np.float16).view("<u2")

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def bench(name, h, chunk_list, k_rows=12, seed=0):
    R, D = h.shape; n = h.size; rng = np.random.default_rng(seed); ok = True
    t = time.time(); perm_r = greedy_order(h); print(f"\n== {name} {R}x{D}  (greedy order {time.time()-t:.1f}s) ==")
    ids = rng.choice(R, min(k_rows, R), replace=False)
    print(f"  {'mode':10} {'chunk':>6} {'chunks':>6} {'b/val':>8} {'vs 1 chunk':>11} {'perm B':>7} {'idx B':>6} {'enc s':>6} {'full dec s':>10} {'row cold s':>10} {'row cached s':>12}")
    for mode, perm in (("reorder", perm_r), ("no reorder", np.arange(R, dtype=np.uint32))):
        ref = None
        for cr in [R] + chunk_list:                         # single chunk first = sequential reference
            t = time.time(); blob = encode_chunked(h, cr, perm); te = time.time() - t
            rd = Reader(blob)
            t = time.time(); full = rd.all(); tf = time.time() - t
            ok &= bool(np.array_equal(full, h))
            t = time.time(); good = all(np.array_equal(rd.row(int(i)), h[i]) for i in ids); tr = (time.time() - t) / len(ids); ok &= good
            rc = Reader(blob); rc.row(int(ids[0]), True); p0 = rc.pos_of(int(ids[0])); same = [i for i in range(R) if rc.pos_of(i) // cr == p0 // cr][:6]
            t = time.time(); [rc.row(i, True) for i in same]; trc = (time.time() - t) / max(1, len(same))
            bv = 8 * len(blob) / n; ref = bv if cr == R else ref
            pb = (R * perm_bits(R) + 7) // 8
            lab = cr if cr < R else f"{R}(all)"
            ov = f"{bv - ref:+.4f}"
            print(f"  {mode:10} {str(lab):>6} {rd.nc:6d} {bv:8.4f} {ov:>11} {pb:7d} {4*rd.nc:6d} {te:6.1f} {tf:10.2f} {tr:10.3f} {trc:12.4f}")
        # second pass to print overhead vs single chunk (last row of this mode)
    print("  note: 'no reorder' still stores an (identity) perm so the container stays the same; subtract 'perm B' to compare with plain X0.")
    print("  row cold = decode its whole chunk from scratch; row cached = other rows of an already-decoded chunk.")
    return P("all configs: full decode EXACT and sampled rows EXACT", ok)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "real":
        from x5_reorder_codec import load_ann
        nrows = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
        ok = bench(f"ANN {nrows}", load_ann(nrows), [64, 256, 1024])
    else:
        print("T1 container round-trip + random access on synthetic clustered rows")
        ok = bench("synthetic", synth(400, 32), [32, 100])
        h = synth(50, 16); perm = greedy_order(h); rd = Reader(encode_chunked(h, 7, perm))
        ok &= P("odd chunk size (7 rows, 50 rows, last chunk short): every row exact", all(np.array_equal(rd.row(i), h[i]) for i in range(50)))
        ok &= P("single entry read of inv equals argsort(perm) for every row", all(rd.pos_of(i) == int(np.argsort(perm)[i]) for i in range(50)))
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")