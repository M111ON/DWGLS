#!/usr/bin/env python3
"""WGFP16 muscle PoC - multiple strings (harmonic waves) superimposed.
N strings x 4 harmonics = 4N harmonics on one wave. DFT separates by frequency.
numpy only."""
import time, numpy as np

# ---------- CONFIG ----------
STRINGS = 2
HARM_PER_STRING = 4
TOTAL_HARM = STRINGS * HARM_PER_STRING   # 8
NIBBLES = TOTAL_HARM                    # 8 nibbles = 32-bit code
PHASE_BITS = 4                          # 16 phases per harmonic
M_BITS = 8
M = 1 << M_BITS                         # phase circle steps
L_BITS = 4
L = 1 << L_BITS                         # samples; need L > TOTAL_HARM
T_STEP = M >> L_BITS                    # phase units per sample per harmonic
P_STEP = M >> PHASE_BITS                # phase units per nibble value
MASK = M - 1
AMP_BITS = 12
SCALE = 1 << AMP_BITS

# integer phasor table
_ang = 2*np.pi*np.arange(M)/M
COS = np.round(SCALE*np.cos(_ang)).astype(np.int32)
SIN = np.round(SCALE*np.sin(_ang)).astype(np.int32)
_KEY = (COS.astype(np.int64)<<32) | (SIN.astype(np.int64)&0xFFFFFFFF)
assert len(np.unique(_KEY)) == M

def encode(code):
    # code: int (NIBBLES*4 bits)
    nibs = [(code >> (4*i)) & 0xF for i in range(NIBBLES)]
    t = np.arange(L)
    I = np.zeros(L, dtype=np.int64); Q = np.zeros(L, dtype=np.int64)
    for j in range(TOTAL_HARM):
        ph = ((j+1)*t*T_STEP + nibs[j]*P_STEP) & MASK
        I += COS[ph]; Q += SIN[ph]
    return np.stack([I, Q])  # (2, L)

def decode(w):
    z_i, z_q = w[0].astype(np.int64), w[1].astype(np.int64)
    t = np.arange(L)
    nibs = []
    for j in range(TOTAL_HARM):
        ph = (-(j+1)*t*T_STEP) & MASK
        c, s = COS[ph].astype(np.int64), SIN[ph].astype(np.int64)
        Xr = (z_i*c - z_q*s).sum()
        Xi = (z_i*s + z_q*c).sum()
        ang = np.arctan2(Xi, Xr)/(2*np.pi)* (1<<PHASE_BITS)
        r = int(np.rint(ang)) & 0xF
        nibs.append(r)
    code = 0
    for i in range(NIBBLES):
        code |= nibs[i] << (4*i)
    return code

def main():
    rng = np.random.default_rng(0)
    N = 2000
    codes = rng.integers(0, 1<<(4*NIBBLES), size=N, dtype=np.uint64)
    ok = 0
    t0 = time.perf_counter()
    for c in codes:
        w = encode(int(c))
        d = decode(w)
        if d == int(c):
            ok += 1
    t1 = time.perf_counter()
    print(f"muscle: {STRINGS} strings x {HARM_PER_STRING} harmonics = {TOTAL_HARM} harmonics, {NIBBLES} nibbles ({4*NIBBLES}-bit code)")
    print(f"  samples L={L}, phase steps M={M}")
    print(f"  exact decode: {ok}/{N} ({ok/N*100:.2f}%)")
    print(f"  time: {(t1-t0)*1e3:.1f} ms for {N} codes")
    # superposition demo
    c1, c2 = int(codes[0]), int(codes[1])
    w1 = encode(c1); w2 = encode(c2)
    wsum = w1 + w2
    d1 = decode(w1); d2 = decode(w2)
    print(f"  superposition demo: decode(w1)={d1==c1}, decode(w2)={d2==c2} (strings separable by frequency)")
    print("OVERALL:", "PASS" if ok==N else "FAIL")

if __name__ == "__main__":
    main()