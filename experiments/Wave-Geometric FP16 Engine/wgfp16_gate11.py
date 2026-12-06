#!/usr/bin/env python3
"""WGFP16 gate-11 PoC: slots A|S|C|B = digit 0|1|2|3. Rule: slots 1 and 2 never open together (11 valid masks).
A node whose mask violates the rule is SPLIT (subdivide): two sub-masks, M1 = mask minus slot 2, M2 = {slot 2}.
Occupancy structure of a SET of 16-bit values (like wgfp16_rooms). numpy only."""
import math
import numpy as np

# ---- CONFIG ----
DEPTH = 8                       # 8 digits x 2 bit
BAD = 0b0110                    # slots 1 and 2 together = forbidden
SPLIT_OUT = 0b0100              # slot 2 moved to the second sub-node
PATH = 'F:/nomic-migration-2026-11-14/ann-data-memcore/ann_index.jsonl.f16'
NV, DIM = 54373, 384
CHUNK, NCHUNK = 1024, 400
rng = np.random.default_rng(0)

def layer_masks(v, l):
    u = np.unique(v >> (14 - 2 * l)); par, dig = u >> 2, u & 3
    keys, inv = np.unique(par, return_inverse=True); m = np.zeros(len(keys), np.int64)
    np.bitwise_or.at(m, inv, 1 << dig); return keys, m

def encode(v):
    """-> per layer list of (key, [sub-masks]); a violating node is split into 2 valid sub-masks"""
    out = []
    for l in range(DEPTH):
        keys, m = layer_masks(v, l); nodes = []
        for k, mk in zip(keys.tolist(), m.tolist()):
            nodes.append((k, [mk & ~SPLIT_OUT, mk & SPLIT_OUT] if mk & BAD == BAD else [mk]))
        out.append(nodes)
    return out

def decode(enc):
    vals = [0]
    for l in range(DEPTH):
        masks = {k: 0 for k, _ in enc[l]}
        for k, subs in enc[l]:
            for s in subs: masks[k] |= s
        vals = [(p << 2) | d for p in vals for d in range(4) if masks[p] >> d & 1]
    return vals

def P(n, c, e=""): print(f"  [{'PASS' if c else 'FAIL'}] {n} {e}"); return bool(c)
def H(c): c = c[c > 0] / c.sum(); return float(-(c * np.log2(c)).sum())
def log2_comb(n, k): return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)) / math.log(2)

def measure(name, sets):
    hist = np.zeros((DEPTH, 16)); K = 0
    for S in sets:
        K += len(S)
        for l in range(DEPTH):
            _, m = layer_masks(S, l); hist[l] += np.bincount(m, minlength=16)
    nodes = hist.sum(1); split = hist[:, [m for m in range(16) if m & BAD == BAD]].sum(1)
    print(f"  {name}: {len(sets)} sets, {K/len(sets):.0f} unique values/set")
    print("   layer: nodes/set, % split | " + " ".join(f"L{l}:{nodes[l]/len(sets):6.1f},{100*split[l]/nodes[l]:4.0f}%" for l in range(DEPTH)))
    N = nodes.sum() / K
    raw = 4 * N; f15 = math.log2(15) * N
    ent = sum(nodes[l] * H(hist[l]) for l in range(DEPTH)) / K
    k = K / len(sets); ideal = log2_comb(1 << 16, round(k)) / k
    print(f"   bits/value: raw-nibble {raw:6.2f} | 15-state fixed {f15:6.2f} | entropy/layer {ent:6.2f} | raw list 16.00 | ideal(unstructured) {ideal:6.2f}")

def main():
    ok = True
    print("T1 rule: 11 valid masks, 4 split-coded"); valid = [m for m in range(1, 16) if m & BAD != BAD]
    ok &= P("11 valid, 4 violating", len(valid) == 11 and 15 - len(valid) == 4)
    print("T2 encode -> decode exact (split nodes recombine)")
    b = open(PATH, 'rb').read(); v = np.frombuffer(b, dtype='<u2', offset=len(b) - NV * DIM * 2).astype(np.int64)
    good = 0
    for S in [np.unique(rng.integers(0, 65536, int(n))) for n in (1, 2, 5, 50, 500, 5000)] + [np.unique(v[i:i + CHUNK]) for i in rng.integers(0, v.size - CHUNK, 5)]:
        good += decode(encode(S)) == S.tolist()
    ok &= P("11 sets (uniform + real) round-trip", good == 11, f"{good}/11")
    ok &= P("every emitted sub-mask is valid", all(m & BAD != BAD for l in encode(np.unique(v[:CHUNK])) for _, ss in l for m in ss))
    print("T3 size of the occupancy structure")
    real = [np.unique(v[i:i + CHUNK]) for i in rng.integers(0, v.size - CHUNK, NCHUNK)]
    measure("REAL vectors", real)
    k = int(np.mean([len(S) for S in real])); measure("random sets (same k)", [np.unique(rng.integers(0, 65536, CHUNK)) for _ in range(NCHUNK)])
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__": main()
