import itertools
import struct

import numpy as np

p = r"I:\tools\ann\data\memcore\kv_anchors.bin"
b = open(p, "rb").read()
magic, K, dim, ntr, ck = struct.unpack("<5I", b[:20])
payload = b[20:20 + K * dim * 4]
h = 2166136261
for x in payload:
    h = ((h ^ x) * 16777619) & 0xFFFFFFFF
C = np.frombuffer(payload, dtype=np.float32).reshape(K, dim).astype(np.float64)
print(f"K={K} dim={dim} ntrained={ntr} magic=0x{magic:08x} cksum_ok={h == ck}")

tri = list(itertools.combinations(range(K), 3))
ia = np.array([t[0] for t in tri]); ib = np.array([t[1] for t in tri]); ic = np.array([t[2] for t in tri])
print(f"anchor triples = {len(tri)}")

print(" dim | distinct S (6 sig) | max bucket | min rel-gap | median rel-gap")
for k in (2, 4, 8, 16, 32, 64, 128, 256, 768):
    X = C[:, :k]
    u = X[ib] - X[ia]; v = X[ic] - X[ia]
    S = (u * u).sum(1) * (v * v).sum(1) - (u * v).sum(1) ** 2
    order = np.sort(S)
    vals, counts = np.unique(np.round(order / max(order[-1], 1e-300), 6), return_counts=True)
    gaps = np.diff(order) / max(order[-1], 1e-300)
    gaps = gaps[gaps > 0]
    print(f"{k:4d} | {len(vals):18d} | {counts.max():10d} | {gaps.min():11.2e} | {np.median(gaps):11.2e}")
