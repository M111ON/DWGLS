#!/usr/bin/env python3
"""X5b: same as x5_reorder_codec.py but the row permutation is stored bit-packed (ceil(log2 R) bits/row)
instead of uint32/row.  Container 'WGR2'.  Reuses encode/decode (ctx codec) and greedy_order from the originals,
which must sit in the same folder.  Self-test uses SYNTHETIC clustered FP16 rows (real data lives on your F: drive).
Usage:  python x5_reorder_packed.py            (synthetic self-test)
        python x5_reorder_packed.py real       (your real gemma + ANN 1000, same as x5_reorder_codec.py)"""
import struct, sys, time
import numpy as np
from wgfp16_ctxcodec import encode, decode
from x5_reorder_codec import greedy_order, encode_reordered, decode_reordered


def perm_bits(R):
    return max(1, (R - 1).bit_length())                       # ceil(log2 R), R=1 -> 1 bit

def pack_perm(perm):
    R = len(perm); b = perm_bits(R)
    bits = ((perm.astype(np.uint64)[:, None] >> np.arange(b - 1, -1, -1, dtype=np.uint64)) & 1).astype(np.uint8)
    return np.packbits(bits.reshape(-1)).tobytes()

def unpack_perm(buf, R):
    b = perm_bits(R)
    bits = np.unpackbits(np.frombuffer(buf, np.uint8))[:R * b].reshape(R, b).astype(np.uint64)
    return (bits << np.arange(b - 1, -1, -1, dtype=np.uint64)).sum(1).astype(np.uint32)

def encode_packed(h):
    perm = greedy_order(h); blob = encode(h[perm], True); pp = pack_perm(perm)
    return struct.pack("<4sII", b"WGR2", h.shape[0], h.shape[1]) + pp + blob, perm

def decode_packed(out):
    assert out[:4] == b"WGR2"
    R, D = struct.unpack("<II", out[4:12]); n = (R * perm_bits(R) + 7) // 8
    perm = unpack_perm(out[12:12 + n], R)
    hr = decode(out[12 + n:])
    return hr[np.argsort(perm)].reshape(R, D)

def synth(R, D, clusters=8, seed=0):
    rng = np.random.default_rng(seed)
    cent = rng.normal(0, 0.05, (clusters, D)); lab = rng.integers(0, clusters, R)
    x = cent[lab] + rng.normal(0, 0.02, (R, D))
    return x.astype(np.float16).view("<u2")

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)

def run(name, h):
    n = h.size; R, D = h.shape
    t = time.time(); old, _ = encode_reordered(h), None; old = old[0]; t_old = time.time() - t
    t = time.time(); new, perm = encode_packed(h); t_new = time.time() - t
    rec = decode_packed(new); ok = np.array_equal(rec, h)
    print(f"\n== {name} {R}x{D} ==")
    print(f"  original reordered (uint32 perm): {8*len(old)/n:.4f} b/val  ({len(old)} B)")
    print(f"  packed perm ({perm_bits(R)} b/row)        : {8*len(new)/n:.4f} b/val  ({len(new)} B)  roundtrip {'EXACT' if ok else 'FAIL'}")
    saved = len(old) - len(new); exp = 4 * R - (R * perm_bits(R) + 7) // 8
    print(f"  saved {saved} B = {8*saved/n:.4f} b/val  (expected {exp} B from perm alone)")
    return ok and saved == exp

if __name__ == "__main__":
    ok = True
    print("T1 perm pack/unpack exact for odd sizes")
    rng = np.random.default_rng(1)
    for R in (1, 2, 3, 255, 256, 257, 1000, 54373):
        p = rng.permutation(R).astype(np.uint32); ok &= P(f"R={R} ({perm_bits(R)} bits/row)", np.array_equal(unpack_perm(pack_perm(p), R), p))
    print("T2 packed perm size vs uint32 (bytes) and per-value cost at the real shapes")
    for R, D in ((1000, 384), (256, 512), (54373, 384)):
        pk = (R * perm_bits(R) + 7) // 8
        print(f"   {R}x{D}: uint32 {4*R} B ({32*R/(R*D):.4f} b/val) -> packed {pk} B ({8*pk/(R*D):.4f} b/val), saves {8*(4*R-pk)/(R*D):.4f} b/val")
    if len(sys.argv) > 1 and sys.argv[1] == "real":
        from x5_reorder_codec import GEMMA, load_ann
        ok &= run("gemma", np.load(GEMMA).astype(np.float16).view("<u2"))
        ok &= run("ANN 1000", load_ann(1000))
    else:
        print("T3 full codec round-trip on synthetic data (small: the range coder is pure python)")
        ok &= run("synthetic clustered", synth(300, 48))
        ok &= run("synthetic 2 rows", synth(2, 16))
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")