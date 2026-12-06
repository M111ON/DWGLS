#!/usr/bin/env python3
"""WGFP16 PoC v0.7 - SoA (planes) + chunking on FP16 weights. numpy only (+ zlib/lzma from stdlib).
Q1: which coordinate system splits the 16 bits into planes that are close to independent?
Q2: real bytes: AoS vs SoA with zlib/lzma.
Q3: chunked Huffman on (sign,exp) plane: header cost vs chunk size, random-access cost.
Q4: value-range bucketing (sort by exponent): what does restoring the order cost?
Replace DATA with a real FP16 tensor (np.fromfile(..., dtype=np.float16)) to get real numbers."""
import heapq, lzma, math, zlib
import numpy as np

# ---------- CONFIG ----------
N = 1_000_000
SEED = 0
SCALES = (0.005, 0.02, 0.08)                 # mixture of layer scales (more realistic than 1 gaussian)
CHUNK_SIZES = (64, 256, 1024, 4096, 65536, N)
SYM_BITS = 6                                 # sign+exp symbol
LEN_BITS = 4                                 # header: 4-bit code length per symbol
OFFSET_BITS = 32                             # per-chunk offset for random access

rng = np.random.default_rng(SEED)
scale = rng.choice(SCALES, N)
DATA = (rng.normal(0, 1, N) * scale).astype(np.float16)
X = DATA.view(np.uint16).astype(np.int64)


def H(a):
    c = np.bincount(a.astype(np.int64)); c = c[c > 0] / c.sum()
    return float(-(c * np.log2(c)).sum())

def huff_cost(counts):                       # total bits for a Huffman code over a histogram
    heap = [(c, i, [i]) for i, c in enumerate(counts) if c > 0]
    if len(heap) == 1: return int(heap[0][0])
    heapq.heapify(heap); depth = {i: 0 for _, i, _ in heap}; tick = len(counts)
    while len(heap) > 1:
        c1, _, s1 = heapq.heappop(heap); c2, _, s2 = heapq.heappop(heap)
        for s in s1 + s2: depth[s] += 1
        heapq.heappush(heap, (c1 + c2, tick, s1 + s2)); tick += 1
    return int(sum(counts[s] * d for s, d in depth.items()))


def main():
    hi, lo = X >> 8, X & 0xFF
    sign, exp, mant = X >> 15, (X >> 10) & 31, X & 1023
    s_, k_, p_ = np.sign(hi - lo), np.abs(hi - lo), np.minimum(hi, lo)
    nib = [(X >> (4 * j)) & 0xF for j in range(4)]
    joint = H(X)
    print(f"Q1 sum of per-plane entropies (bit/value). joint H = {joint:.3f}  (floor for any lossless coder; raw = 16)")
    rows = {
        "nibbles N3|N2|N1|N0":        sum(H(n) for n in nib),
        "bytes HI|LO":                H(hi) + H(lo),
        "fields sign|exp|mant":       H(sign) + H(exp) + H(mant),
        "fields (sign,exp)|mant":     H(sign * 32 + exp) + H(mant),
        "geometry s|k|p (ring)":      H(s_ + 1) + H(k_) + H(p_),
    }
    for k, v in rows.items():
        print(f"   {k:26} {v:6.3f}   gap to joint {v - joint:+.3f}")

    print("Q2 real bytes (zlib-9 / lzma) on 1M values; raw = 2.00 MB")
    aos = X.astype("<u2").tobytes()
    planes_b = [hi.astype(np.uint8).tobytes(), lo.astype(np.uint8).tobytes()]
    se = (sign * 32 + exp).astype(np.uint8).tobytes()
    mant_b = mant.astype("<u2").tobytes()
    def sz(bs, f): return sum(len(f(b)) for b in bs)
    z, l = (lambda b: zlib.compress(b, 9)), (lambda b: lzma.compress(b))
    for name, bs in (("AoS interleaved", [aos]), ("SoA bytes HI|LO", planes_b), ("SoA (sign,exp)|mant", [se, mant_b])):
        print(f"   {name:22} zlib {sz(bs, z)/1e6:5.3f} MB (x{2e6/sz(bs, z):.2f})   lzma {sz(bs, l)/1e6:5.3f} MB (x{2e6/sz(bs, l):.2f})")

    print("Q3 chunked Huffman on (sign,exp) + raw 10-bit mantissa")
    se_arr = (sign * 32 + exp).astype(np.int64)
    print(f"   {'chunk':>8} {'bit/value':>10} {'ratio':>7} {'header+offset share':>20} {'worst decode (symbols)':>24}")
    for B in CHUNK_SIZES:
        bits = hdr = 0
        for i in range(0, N, B):
            c = np.bincount(se_arr[i:i + B], minlength=1 << SYM_BITS)
            bits += huff_cost(c)
            hdr += (1 << SYM_BITS) * LEN_BITS + OFFSET_BITS
        tot = bits + hdr + 10 * N
        print(f"   {B:>8} {tot/N:10.3f} {16*N/tot:6.2f}x {hdr/tot*100:19.2f}% {B:>24}")

    print("Q4 value-range bucketing (sort by sign,exp): permutation cost to restore original order")
    cnt = np.bincount(se_arr, minlength=64); cnt = cnt[cnt > 0]
    perm_bits = (math.lgamma(N + 1) - sum(math.lgamma(c + 1) for c in cnt)) / math.log(2)
    print(f"   key entropy {H(se_arr):.3f} bit/value  vs  order-restore cost {perm_bits/N:.3f} bit/value  -> no gain unless order is irrelevant")

if __name__ == "__main__":
    main()
