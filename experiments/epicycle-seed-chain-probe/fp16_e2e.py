#!/usr/bin/env python3
"""FP16-true e2e (2026-12-31): real F16 tensor codes through the epicycle
chain + stride-37 container leg, peeled back and compared bit-exact.
Header twin: core/geo_epicycle_chain.h (proven by tests/test_epicycle_chain.c).
Tensor bytes are read as uint16 bit patterns of float16 values; decoded
patterns are compared, then also as float16 values.
Run: python fp16_e2e.py [gguf] [tensor] [n-codes]
"""
import sys, time
import numpy as np
sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from chain_e2e import gguf_read_tensor, Ring, encode_chain, decode_chain, decode_ring, scatter_gather_roundtrip

GGUF = sys.argv[1] if len(sys.argv) > 1 else r"D:/models/nomic-embed-text-v2-moe.f16.gguf"
TENSOR = sys.argv[2] if len(sys.argv) > 2 else "token_embd.weight"
N = int(sys.argv[3]) if len(sys.argv) > 3 else 200000

name, ty, raw = gguf_read_tensor(GGUF, TENSOR)
assert ty == 1, f"expected F16 tensor (type 1), got type {ty}"
allcodes = np.frombuffer(raw, dtype="<u2").astype(np.int32)
step = max(1, len(allcodes) // N)
codes = allcodes[::step][:N]
print(f"{name} F16 codes sampled: {len(codes)} (step {step} of {len(allcodes)})")

ok = True
def P(label, cond, extra=""):
    global ok; ok = bool(cond) and ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {label} {extra}")

# nibble rings (wgfp16 config) — the FP16-native ring layout
nib = [(codes >> (4 * i)) & 15 for i in range(4)]
rings = [Ring(i + 1, 16) for i in range(4)]
t0 = time.time(); w = encode_chain(nib, rings); t1 = time.time()

# container leg
back = scatter_gather_roundtrip(w.reshape(-1))
P("container stride-37 roundtrip", np.array_equal(back, w.reshape(-1)),
  f"{w.size} int32, {time.time()-t1:.2f}s incl scatter")

# bottom-up peel from container-recovered waveform
wrec = back.reshape(w.shape)
dec, mar = decode_chain(wrec, rings)
rec = sum(dec[i] << (4 * i) for i in range(4))
P("full peel -> original FP16 bit patterns", np.array_equal(rec, codes), f"margin={mar.min():.3f}")
f_orig = codes.astype("<u2").view("<f2"); f_rec = rec.astype("<u2").view("<f2")
# bit patterns already proven equal above; float compare must treat NaN==NaN
# (weights contain NaN payloads where IEEE == is False by definition)
feq = (f_orig == f_rec) | (np.isnan(f_orig) & np.isnan(f_rec))
P("float16 values equal (NaN-aware)", bool(np.all(feq)), f"NaNs={int(np.isnan(f_orig).sum())}")
print(f"OVERALL: {'ALL PASS' if ok else 'SOME FAIL'}")
