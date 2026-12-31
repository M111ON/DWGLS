#!/usr/bin/env python3
"""Epicycle seed-chain probe (2026-12-31, owner-approved experiment).

Question: can seed16 codes (token6|symbol2|colour8) be driven through an
epicycle chain (one ring per field, orthogonal frequencies) and peeled back
bottom-up (coarsest ring first) exactly — with NO fixed stage sizes, only a
per-ring bound (phases)? Rings: colour=256 phases, symbol=4, token=64 at
freq 1,2,3. Waveform = sum of integer phasors on a 1024-step phase circle,
L=8 samples. Decode: DFT bin -> angle -> nearest phase -> value.

Also: bound-widen test — same code re-rung with PHASE_BITS=12 (4096 circle)
and colour split into two 256-phase rings... (kept simple: colour ring bound
256 -> token ring phases 64->16x by splitting token into two 8-phase? No:
widen = PHASES token 64->256 via freq4 ring on high bits.) See main().

Run: python probe.py [path-to-fingerprints.seed16]
"""
import sys, time
import numpy as np

SEED_PATH = sys.argv[1] if len(sys.argv) > 1 else r"D:/tools/ann/seed-engine/fingerprints.seed16"
L = 8                      # samples per waveform
M_BITS = 10                # phase circle 1024


def phasor_tables(m_bits):
    M = 1 << m_bits
    ang = np.arange(M, dtype=np.float64) * (2 * np.pi / M)
    scale = 1 << 14
    return np.round(np.cos(ang) * scale).astype(np.int32), np.round(np.sin(ang) * scale).astype(np.int32), M


def encode(fields, phases_list, m_bits):
    """fields: list of int arrays (one per ring). phases_list: ring bounds.
    ring j: freq j+1, phase = value * (M/phases). Returns (N,L,2) int32."""
    COS, SIN, M = phasor_tables(m_bits)
    t = np.arange(L)[None, :]
    I = np.zeros((len(fields[0]), L), dtype=np.int32)
    Q = np.zeros_like(I)
    for j, (f, ph_n) in enumerate(zip(fields, phases_list)):
        step_t = M // L
        step_p = M // ph_n
        ph = ((j + 1) * t * step_t + f[:, None].astype(np.int64) * step_p) & (M - 1)
        I += COS[ph]; Q += SIN[ph]
    return np.stack([I, Q], axis=-1)


def decode(w, phases_list, m_bits):
    """Per-bin angle -> nearest phase. Returns (fields, worst margin 0..0.5)."""
    COS, SIN, M = phasor_tables(m_bits)
    zi, zq = w[..., 0].astype(np.int64), w[..., 1].astype(np.int64)
    t = np.arange(L)
    out, margin = [], np.full(len(w), 1.0)
    for j, ph_n in enumerate(phases_list):
        step_t = M // L
        ph = (-(j + 1) * t * step_t) & (M - 1)
        c, s = COS[ph].astype(np.int64), SIN[ph].astype(np.int64)
        Xr = (zi * c - zq * s).sum(1); Xi = (zi * s + zq * c).sum(1)
        ang = np.arctan2(Xi, Xr) / (2 * np.pi) * ph_n          # in phase steps
        r = np.rint(ang)
        margin = np.minimum(margin, 0.5 - np.abs(ang - r))
        out.append(r.astype(np.int64) & (ph_n - 1) if (ph_n & (ph_n - 1)) == 0 else np.mod(r, ph_n).astype(np.int64))
    return out, margin


def main():
    codes = np.fromfile(SEED_PATH, dtype="<u2").astype(np.int32)
    colour, symbol, token = codes & 255, (codes >> 8) & 3, (codes >> 10) & 63
    print(f"seed16 values: {len(codes)} (from {SEED_PATH})")

    # --- A: seed16 fields as 3 rings under bound 256 (token ring bound 64) ---
    fields, phases = [colour, symbol, token], [256, 4, 64]
    t0 = time.time(); w = encode(fields, phases, M_BITS); t_enc = time.time() - t0
    t0 = time.time(); dec, margin = decode(w, phases, M_BITS); t_dec = time.time() - t0
    rec = dec[0] | (dec[1] << 8) | (dec[2] << 10)
    ok = np.array_equal(rec, codes)
    print(f"A seed16 3-ring chain: exact={ok} ({int((rec == codes).sum())}/{len(codes)}) "
          f"worst-margin={margin.min():.3f}/0.5 enc={t_enc*1e3:.0f}ms dec={t_dec*1e3:.0f}ms")

    # --- B: bottom-up peel — decode token ring alone from the same waveform ---
    dec_tok_only, _ = decode(w, [256, 4, 64], M_BITS)   # full decode; peel check below reads bin2 only
    peel_ok = np.array_equal(dec_tok_only[2], token)
    print(f"B bottom-up peel (token bin alone): exact={peel_ok}")

    # --- C: bound widened — 4096 circle, token split into 2 rings of 16 phases
    #        (token_hi 4b x token_lo 4b): more gears, same values, still exact ---
    fields2 = [colour, symbol, token & 15, (token >> 4) & 15]
    phases2 = [256, 4, 16, 16]
    w2 = encode(fields2, phases2, 12)
    dec2, margin2 = decode(w2, phases2, 12)
    rec2 = dec2[0] | (dec2[1] << 8) | (dec2[2] << 10) | (dec2[3] << 14)
    ok2 = np.array_equal(rec2, codes)
    print(f"C widened bound (4096 circle, 4 rings): exact={ok2} worst-margin={margin2.min():.3f}/0.5")

    # --- D: noise tolerance on the seed16 chain (first 8192 codes) ---
    rng = np.random.default_rng(0)
    sub = codes[:8192]
    ws = encode([colour[:8192], symbol[:8192], token[:8192]], phases, M_BITS)
    for amp in (256, 1024, 4096):
        d, _ = decode(ws + rng.integers(-amp, amp + 1, ws.shape), phases, M_BITS)
        r = d[0] | (d[1] << 8) | (d[2] << 10)
        print(f"D noise +-{amp}: success {np.mean(r == sub)*100:.2f}%")

    print("OVERALL:", "ALL PASS" if (ok and peel_ok and ok2) else "SOME FAIL")


if __name__ == "__main__":
    main()
