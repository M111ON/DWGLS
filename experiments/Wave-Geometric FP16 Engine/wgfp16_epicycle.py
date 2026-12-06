#!/usr/bin/env python3
"""WGFP16 PoC v0.2 - Epicycle-Nibble engine (option A). Reuses Lego modules from wgfp16.py.
Run: python wgfp16_epicycle.py   (numpy only)

Nibble j (0..3) -> epicycle ring j with frequency k=j+1 and phase = N_j * (M/16)   (16 equal phases)
z[t] = sum_j e^{ i( k_j * t * (M/L) + N_j * (M/16) ) }          t = 0..L-1, integer phasor table
Decode (the "lens"): DFT bin k -> angle -> nearest of 16 phases -> N_j. Rings are orthogonal, so exact.
Order is kept by frequency: swapping nibble positions moves energy to another bin.
"""
import time
import numpy as np
import wgfp16 as W
from wgfp16 import C, COS, SIN, m01_decode, m02_split, m02_merge_nibbles, P, tm


# ---------- CONFIG ----------
class E:
    RINGS = C.NIB_COUNT                 # 4 epicycles
    PHASES_BITS = C.NIB_BITS            # 16 phases per ring
    L_BITS = 3
    L = 1 << L_BITS                     # samples; need L > RINGS for distinct bins -> 8
    T_STEP = C.M >> L_BITS              # phase units per sample per harmonic
    P_STEP = C.M >> PHASES_BITS         # phase units per nibble value
    MASK = C.M - 1
    SCALE = 1 << C.AMP_BITS


# ---------- 06 Wave Generator: sum of epicycles ----------
def wave_encode(raw):
    x = m01_decode(raw); n, _, _ = m02_split(x)
    t = np.arange(E.L)[None, :]
    I = np.zeros((len(x), E.L), dtype=np.int32); Q = np.zeros_like(I)
    for j in range(E.RINGS):                       # one ring per nibble
        ph = ((j + 1) * t * E.T_STEP + (n[j][:, None] * E.P_STEP)) & E.MASK
        I += COS[ph]; Q += SIN[ph]
    return np.stack([I, Q], axis=-1)               # (N, L, 2) int32


# ---------- 08 Inverse Engine: integer-table DFT ("lens") ----------
def wave_decode(w):
    z_i, z_q = w[..., 0].astype(np.int64), w[..., 1].astype(np.int64)
    t = np.arange(E.L)
    nib, margin = [], np.full(len(w), 1.0)
    for j in range(E.RINGS):
        ph = (-(j + 1) * t * E.T_STEP) & E.MASK    # multiply by e^{-i k t}
        c, s = COS[ph].astype(np.int64), SIN[ph].astype(np.int64)
        Xr = (z_i * c - z_q * s).sum(1); Xi = (z_i * s + z_q * c).sum(1)
        ang = np.arctan2(Xi, Xr) / (2 * np.pi) * (1 << E.PHASES_BITS)   # in phase-steps
        r = np.rint(ang)
        margin = np.minimum(margin, 0.5 - np.abs(ang - r))              # distance to decision edge (0..0.5)
        nib.append((r.astype(np.int64)) & (E.PHASES_BITS and (1 << E.PHASES_BITS) - 1))
    return m02_merge_nibbles(nib), margin


def main():
    ALL = np.arange(C.FP16_SPACE, dtype=np.uint16); ok_all = True

    print("E1 nibble round-trip (reused module)")
    n, hi, lo = m02_split(m01_decode(ALL))
    ok_all &= P("65536/65536", np.array_equal(m02_merge_nibbles(n), ALL))

    print("E3/E4 Epicycle waveform")
    w, t_enc = tm(wave_encode, ALL)
    (dec, margin), t_dec = tm(wave_decode, w)
    ok_all &= P("exact decode 65536/65536", np.array_equal(dec, ALL))
    uniq = len(np.unique(np.ascontiguousarray(w).reshape(len(w), -1).view(f"V{E.L*8}")))
    ok_all &= P("waveform collisions = 0", uniq == 65536, f"(unique={uniq})")
    ok_all &= P("deterministic", np.array_equal(wave_encode(ALL), w))
    print(f"   worst-case margin {margin.min():.3f} (of 0.5 phase-step; larger = safer) | enc {t_enc*1e3:.1f} ms | dec {t_dec*1e3:.1f} ms")

    print("E2 Ordered relation (HI/LO swap)")
    sw = ((ALL.astype(np.int32) & 0xFF) << 8 | (ALL.astype(np.int32) >> 8)).astype(np.uint16)
    wsw = wave_encode(sw)
    differs = np.any(wsw != w, axis=(1, 2)); expect = (ALL >> 8) != (ALL & 0xFF)
    ok_all &= P("swap changes waveform iff HI!=LO", np.array_equal(differs, expect))

    print("Bonus: noise tolerance (add random integer noise to every sample; first 8192 codes)")
    rng = np.random.default_rng(0); sub = ALL[:8192]; ws = wave_encode(sub)
    for amp in (0, 256, 1024, 2048, 4096):
        noisy = ws + rng.integers(-amp, amp + 1, ws.shape) if amp else ws
        d, _ = wave_decode(noisy)
        print(f"   noise +-{amp:5d} ({amp/E.SCALE*100:5.1f}% of 1 ring amplitude): success {np.mean(d == sub)*100:6.2f}%")

    print("E5 vs direct lookup (B)")
    fwd, inv = W.build_engine_b()
    _, tb = tm(lambda r: fwd[r], ALL)
    print(f"   A-epicycle enc {t_enc*1e3:.1f}/dec {t_dec*1e3:.1f} ms | B-lookup {tb*1e3:.2f} ms | repr bytes/code A={E.L*2*4} (int32) or {E.L*2*2} (int16-packable: max |sum|=4*2^14=65536 -> needs int32 unless scaled)")

    print("\nOVERALL:", "ALL PASS" if ok_all else "SOME FAIL")

if __name__ == "__main__":
    main()
