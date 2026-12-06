#!/usr/bin/env python3
"""WGFP16 PoC v0.3 - how small can the epicycle waveform get while staying 100% exact?
Sweeps AMP_BITS (sample amplitude) x PHASE_BITS (phase-table resolution). numpy only."""
import numpy as np

# ---------- CONFIG ----------
NIB_BITS, RINGS, L_BITS = 4, 4, 3
L = 1 << L_BITS
AMP_RANGE = range(1, 15)          # amplitude bits to test
PHASE_RANGE = range(4, 11)        # phase-table bits to test (M = 2^bits, must be >= 16)
ALL = np.arange(1 << 16, dtype=np.int32)
NIB = [(ALL >> (NIB_BITS * j)) & 0xF for j in range(RINGS)]


def run(amp_bits, phase_bits):
    M = 1 << phase_bits; mask = M - 1
    t_step, p_step = M >> L_BITS, M >> NIB_BITS
    a = 2 * np.pi * np.arange(M) / M
    cos = np.round((1 << amp_bits) * np.cos(a)).astype(np.int64)
    sin = np.round((1 << amp_bits) * np.sin(a)).astype(np.int64)
    t = np.arange(L)[None, :]
    zi = np.zeros((len(ALL), L), np.int64); zq = np.zeros_like(zi)
    for j in range(RINGS):
        ph = ((j + 1) * t * t_step + NIB[j][:, None] * p_step) & mask
        zi += cos[ph]; zq += sin[ph]
    peak = int(max(np.abs(zi).max(), np.abs(zq).max()))
    sample_bits = peak.bit_length() + 1                       # signed
    out = np.zeros(len(ALL), np.int64)
    for j in range(RINGS):
        ph = (-(j + 1) * np.arange(L) * t_step) & mask
        c, s = cos[ph], sin[ph]
        xr = (zi * c - zq * s).sum(1); xi = (zi * s + zq * c).sum(1)
        n = np.rint(np.arctan2(xi, xr) / (2 * np.pi) * 16).astype(np.int64) & 0xF
        out |= n << (NIB_BITS * j)
    exact = float(np.mean(out == ALL))
    uniq = len(np.unique(np.stack([zi, zq], -1).reshape(len(ALL), -1), axis=0))
    return exact, uniq == len(ALL), sample_bits, L * 2 * sample_bits / 8


def main():
    print("exact-decode % (rows: AMP_BITS, cols: PHASE_BITS)")
    print("amp\\ph " + "".join(f"{p:>8}" for p in PHASE_RANGE))
    best = None
    for ab in AMP_RANGE:
        row = []
        for pb in PHASE_RANGE:
            ex, inj, sb, by = run(ab, pb)
            row.append(f"{ex*100:7.2f}%")
            if ex == 1.0 and (best is None or by < best[0]):
                best = (by, ab, pb, sb)
        print(f"{ab:>6} " + "".join(f"{r:>8}" for r in row))
    by, ab, pb, sb = best
    print(f"\nsmallest 100%-exact config: AMP_BITS={ab}, PHASE_BITS={pb}, {sb} bit/sample -> {by:.0f} bytes/code "
          f"(original 2 bytes, x{by/2:.0f} expansion)")
    ex, inj, sb, by = run(ab, pb)
    print(f"check: exact={ex*100:.2f}% injective={inj}")

if __name__ == "__main__":
    main()
