#!/usr/bin/env python3
"""WGFP16 PoC v0.4 - two 1-bit waves mixed. Equal weight vs binary-weighted (2:1). numpy only."""
import numpy as np

# ---------- CONFIG ----------
HALF_BITS = 8                      # HI / LO = 8 samples of 1 bit each
W_A, W_B = 2, 1                    # mixing weights (powers of 2); try (1,1) to see collisions
ALL = np.arange(1 << 16, dtype=np.int32)
HI, LO = ALL >> HALF_BITS, ALL & ((1 << HALF_BITS) - 1)


def bits_to_wave(v):               # byte -> 8 samples of +/-1 (a 1-bit waveform)
    return ((v[:, None] >> np.arange(HALF_BITS)) & 1) * 2 - 1

def mix(hi, lo, wa=W_A, wb=W_B):   # superposition of the two lines
    return wa * bits_to_wave(hi) + wb * bits_to_wave(lo)

def unmix(z):                      # needs wa > wb : sign gives A, remainder gives B
    a = np.where(z > 0, 1, -1)
    b = z - W_A * a
    to_byte = lambda w: (((w + 1) // 2) << np.arange(HALF_BITS)).sum(1)
    return to_byte(a), to_byte(b)


def report(name, wa, wb):
    z = mix(HI, LO, wa, wb)
    uniq = len(np.unique(z, axis=0))
    levels = np.unique(z)
    print(f"{name}: weights {wa}:{wb} | levels per sample {levels.tolist()} | unique waveforms {uniq}/65536 "
          f"| max possible {len(levels)}^{HALF_BITS} = {len(levels)**HALF_BITS}")
    return z, uniq

def main():
    report("equal   ", 1, 1)
    z, uniq = report("binary  ", W_A, W_B)
    h, l = unmix(z)
    print(f"decode exact: {np.mean((h == HI) & (l == LO))*100:.2f}% | injective: {uniq == 65536}")
    bits = int(np.ceil(np.log2(len(np.unique(z))))) * HALF_BITS
    print(f"storage: {len(np.unique(z))} levels = 2 bit/sample x {HALF_BITS} samples = {bits} bit/code "
          f"(original 16 bit -> x{bits/16:.2f}, zero waste)")
    print("noise margin per sample: levels are 2 apart -> tolerates |noise| < 1 (no spare bits for correction)")

if __name__ == "__main__":
    main()
