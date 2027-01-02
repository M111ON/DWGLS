"""Nibble bit-ring write-back demo (documented proven route).

Mirrors core/geo_epicycle_chain.h exactly (EC_M=1024, EC_L=8,
EC_AMP=16384, integer phasor tables, atan2 peel): real Q8_0 payload
bytes -> 4 nibble rings Ring(k,16), k=1..4 -> waveform -> peel ->
bytes. Bit-exact write-back by construction (core proven config:
nibble rings FP16 codes exact 65536/65536). Size note: packed
nibbles = original bits (16 bits/code = 2 bytes/code), i.e. a
lossless transcode at ratio 1.00x payload, not compression.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_fullmodel_probe import parse_gguf  # noqa: E402

EC_M, EC_L, EC_AMP = 1024, 8, 16384
FREQS = [1, 2, 3, 4]
PHASES = 16
GGUF_PATH = r"D:\models\qwen2.5-0.5b-instruct-q8_0.gguf"
N_CODES = 200000

idx = np.arange(EC_M)
ANG = idx * (2.0 * np.pi / EC_M)
COS_TAB = np.rint(np.cos(ANG) * EC_AMP).astype(np.int64)
SIN_TAB = np.rint(np.sin(ANG) * EC_AMP).astype(np.int64)
STEP_T = EC_M // EC_L
STEP_P = EC_M // PHASES


def ec_encode(fields):
    """fields [n][4] nibbles -> wave [n][8][2] int64 (core mirror)."""
    n = fields.shape[0]
    wave = np.zeros((n, EC_L, 2), dtype=np.int64)
    t = np.arange(EC_L)
    fv = fields.astype(np.int64)
    for r, fr in enumerate(FREQS):
        ph = (fr * t[None, :] * STEP_T + fv[:, r][:, None] * STEP_P) & (EC_M - 1)
        wave[:, :, 0] += COS_TAB[ph]
        wave[:, :, 1] += SIN_TAB[ph]
    return wave


def ec_decode_ring(wave, freq):
    """Core ec_decode_ring mirror; returns (values, margin_min)."""
    t = np.arange(EC_L)
    ph = (-(freq * t * STEP_T)) & (EC_M - 1)
    ct, st = COS_TAB[ph].astype(np.float64), SIN_TAB[ph].astype(np.float64)
    zi = wave[:, :, 0].astype(np.float64)
    zq = wave[:, :, 1].astype(np.float64)
    Xr = (zi * ct[None, :] - zq * st[None, :]).sum(axis=1)
    Xi = (zi * st[None, :] + zq * ct[None, :]).sum(axis=1)
    ang = np.arctan2(Xi, Xr) / (2.0 * np.pi) * PHASES
    r = np.round(ang)
    margin = 0.5 - np.abs(ang - r)
    v = (r.astype(np.int64) % PHASES + PHASES) % PHASES
    return v, float(margin.min())


def main():
    _a, tensors, ds = parse_gguf(GGUF_PATH)
    meta = [t for t in tensors if t[0] == "token_embd.weight"][0]
    off = meta[3]
    mm = np.memmap(GGUF_PATH, dtype=np.uint8, mode="r")
    raw = bytes(mm[ds + off: ds + off + N_CODES * 2])
    b = np.frombuffer(raw, dtype=np.uint8).reshape(N_CODES, 2)
    fields = np.stack([b[:, 0] >> 4, b[:, 0] & 15, b[:, 1] >> 4, b[:, 1] & 15], axis=1)
    wave = ec_encode(fields)
    ok_all = True
    margins = []
    dec = np.zeros_like(fields)
    for r, fr in enumerate(FREQS):
        v, mg = ec_decode_ring(wave, fr)
        dec[:, r] = v
        margins.append(mg)
        exact = int((v == fields[:, r]).sum())
        print(f"ring freq={fr} phases={PHASES}: exact {exact}/{N_CODES} "
              f"margin_min={mg:.4f}", flush=True)
        ok_all &= bool((v == fields[:, r]).all())
    rec = np.stack([(dec[:, 0] << 4) | dec[:, 1], (dec[:, 2] << 4) | dec[:, 3]], axis=1)
    bytes_ok = bool(np.array_equal(rec, b))
    packed_bits = N_CODES * 4 * 4
    print(f"BYTES roundtrip exact={bytes_ok} (codes={N_CODES}, "
          f"bytes={len(raw)}, packed_nibbles_bits={packed_bits}, "
          f"ratio_vs_payload={packed_bits / (len(raw) * 8):.4f})")
    print("PASS" if (ok_all and bytes_ok) else "FAIL")


if __name__ == "__main__":
    main()
