#!/usr/bin/env python3
"""int16 waveform variant: can the waveform be stored as int16 (half the
bytes of int32) and still decode exactly? Amp scale is the knob:
sum of 4 rings at amp A peaks near 4A; int16 range is +-32767.
Tests A=2^13 (peak bound 32768, may clip) and A=2^12 (peak 16384, safe),
on nibble rings over all 65536 codes + seed16 file codes (3-ring config).
"""
import numpy as np, sys
sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from chain_e2e import Ring

L, M = 8, 1024

def tables(amp):
    ang = np.arange(M) * (2 * np.pi / M)
    return (np.round(np.cos(ang) * amp).astype(np.int32),
            np.round(np.sin(ang) * amp).astype(np.int32))

def encode(fields, rings, amp):
    COS, SIN = tables(amp)
    t = np.arange(L)[None, :]
    I = np.zeros((len(fields[0]), L), dtype=np.int32); Q = np.zeros_like(I)
    for f, r in zip(fields, rings):
        ph = ((r.freq * t * (M // L) + f[:, None].astype(np.int64) * (M // r.phases)) & (M - 1))
        I += COS[ph]; Q += SIN[ph]
    return np.stack([I, Q], axis=-1)

def decode(w, rings, amp):
    COS, SIN = tables(amp)
    zi, zq = w[..., 0].astype(np.int64), w[..., 1].astype(np.int64)
    t = np.arange(L); out, margin = [], np.full(len(w), 1.0)
    for r in rings:
        ph = (-r.freq * t * (M // L)) & (M - 1)
        c, s = COS[ph].astype(np.int64), SIN[ph].astype(np.int64)
        Xr = (zi * c - zq * s).sum(1); Xi = (zi * s + zq * c).sum(1)
        ang = np.arctan2(Xi, Xr) / (2 * np.pi) * r.phases
        rr = np.rint(ang)
        margin = np.minimum(margin, 0.5 - np.abs(ang - rr))
        out.append(np.mod(rr, r.phases).astype(np.int64))
    return out, margin

def run(label, codes, rings, split):
    for amp_bits in (13, 12):
        amp = 1 << amp_bits
        w = encode(split(codes), rings, amp)
        clipped = int((np.abs(w) > 32767).sum())
        w16 = w.astype("<i2")                      # storage truncation/clip wrap
        dec, mar = decode(w16.astype(np.int32), rings, amp)
        rec = sum(dec[i] << s for i, s in enumerate(split_shifts(rings)))
        ok = np.array_equal(rec, codes)
        print(f"{label} amp=2^{amp_bits}: exact={ok} clipped_samples={clipped} margin={mar.min():.3f}")

def split_shifts(rings):  # nibble rings only here
    return [4 * i for i in range(len(rings))]

ALL = np.arange(65536, dtype=np.int32)
run("nibble/all65536", ALL, [Ring(i + 1, 16) for i in range(4)],
    lambda c: [(c >> (4 * i)) & 15 for i in range(4)])

seed = np.fromfile(r"D:/tools/ann/seed-engine/fingerprints.seed16", dtype="<u2").astype(np.int32)
# seed rings decode reassembled manually below (special shifts)
for amp_bits in (13, 12):
    amp = 1 << amp_bits
    rings = [Ring(1, 256), Ring(2, 4), Ring(3, 64)]
    fields = [seed & 255, (seed >> 8) & 3, (seed >> 10) & 63]
    w = encode(fields, rings, amp)
    clipped = int((np.abs(w) > 32767).sum())
    dec, mar = decode(w.astype("<i2").astype(np.int32), rings, amp)
    rec = dec[0] | (dec[1] << 8) | (dec[2] << 10)
    print(f"seed16/amp=2^{amp_bits}: exact={np.array_equal(rec, seed)} clipped={clipped} margin={mar.min():.3f}")
