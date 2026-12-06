#!/usr/bin/env python3
"""Chunked ctx codec: random access to any row via chunk offset table.
Each chunk resets the adaptive model (counts + range coder) -> independent decode.
Reuses encode/decode from wgfp16_ctxcodec.  numpy only."""
import struct, sys, time
import numpy as np
from wgfp16_ctxcodec import encode, decode

CHUNK = 256

def encode_chunked(h, chunk=CHUNK):
    R, D = h.shape
    n_chunks = (R + chunk - 1) // chunk
    blobs = []
    for c in range(n_chunks):
        sl = h[c*chunk:(c+1)*chunk]
        blobs.append(encode(sl, True))
    # offset table (uint64 per chunk) + concatenated blobs
    off = 0
    offs = []
    for b in blobs:
        offs.append(off); off += len(b)
    table = np.array(offs, dtype=np.uint64).tobytes()
    body = b"".join(blobs)
    head = struct.pack("<4sIII", b"WGC2", R, D, chunk)
    return head + table + body, offs

def decode_chunked_full(out):
    R, D, chunk = struct.unpack("<III", out[4:16])
    n_chunks = (R + chunk - 1) // chunk
    table = np.frombuffer(out[16:16+n_chunks*8], dtype="<u8")
    body = out[16+n_chunks*8:]
    rows = []
    for c in range(n_chunks):
        sl = body[table[c]:table[c]+(table[c+1]-table[c] if c+1<n_chunks else len(body)-table[c])]
        # simpler: find end
        end = table[c+1] if c+1 < n_chunks else len(body)
        sl = body[table[c]:end]
        rows.append(decode(sl))
    return np.vstack(rows).reshape(R, D)

def decode_row(out, i):
    R, D, chunk = struct.unpack("<III", out[4:16])
    n_chunks = (R + chunk - 1) // chunk
    table = np.frombuffer(out[16:16+n_chunks*8], dtype="<u8")
    body = out[16+n_chunks*8:]
    c = i // chunk; local = i % chunk
    end = table[c+1] if c+1 < n_chunks else len(body)
    sl = body[table[c]:end]
    rows = decode(sl)
    return rows[local]

def run(name, h):
    n = h.size; R, D = h.shape
    # sequential baseline
    t = time.time(); base = encode(h, True); tb = time.time()-t
    # chunked
    t = time.time(); chunked, offs = encode_chunked(h); tc = time.time()-t
    # full decode
    t = time.time(); rec_full = decode_chunked_full(chunked); td_full = time.time()-t
    ok_full = np.array_equal(rec_full, h)
    # random access test: 50 random rows
    rng = np.random.default_rng(0)
    idx = rng.choice(R, size=min(50, R), replace=False)
    ok_ra = True
    t0 = time.time()
    for i in idx:
        row = decode_row(chunked, int(i))
        if not np.array_equal(row, h[int(i)]):
            ok_ra = False; break
    t_ra = (time.time()-t0)/len(idx)
    print(f"\n== {name} {R}x{D} (chunk={CHUNK}) ==")
    print(f"  sequential  : {8*len(base)/n:.4f} b/val  ({len(base)} B)  enc {tb:.1f}s")
    print(f"  chunked     : {8*len(chunked)/n:.4f} b/val  ({len(chunked)} B)  enc {tc:.1f}s  full-dec {td_full:.1f}s")
    print(f"  overhead    : {8*(len(chunked)-len(base))/n:+.4f} b/val  ({len(chunked)-len(base):+d} B)")
    print(f"  random access: {len(idx)} rows, {'EXACT' if ok_ra else 'FAIL'}, avg {t_ra*1e3:.2f} ms/row")
    return ok_full and ok_ra

if __name__ == "__main__":
    import sys
    # gemma
    g = np.load("F:/nomic-reembed-2026-11-14/out_both/gemma_256x512.npy").astype(np.float16).view("<u2")
    ok = run("gemma", g)
    # ANN 1000
    b = open("F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16","rb").read()
    a = np.frombuffer(b, dtype="<u2", offset=len(b)-54373*384*2).reshape(54373,384)[:1000].copy()
    ok &= run("ANN 1000", a)
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")