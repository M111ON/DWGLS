"""Fold-gap probe (2026-12-21)

Owner idea: fold A||B, refresh the average at the fold seam, and let the gap V
between the cells carry what the average drops. Carry V up the levels as
pending/log, then atomic-merge at the destination.

This probe makes the idea exact and measures it on REAL bf16 weights.

Model
  values are bf16 -> mapped to order-preserving int16 keys K (monotone in value)
  pair (A, B) -> S = A + B, main = S >> 1, p = S & 1, d = A - B   (signed, |d| < 2^17)
  reconstruct from (main, p, d_hat):
      A_hat = floor((S + d_hat) / 2), B_hat = ceil((S - d_hat) / 2)
  d_hat keeps only the top k bits of d (k = 0..17); k = 0 means the gap is
  empty (both sides collapse to the average), k = 17 is lossless.

Measured
  1. error vs k: mean / p95 / max |err| in ulp (key units), exact share, SQNR dB
  2. how many bits the delta actually needs (high-bit entropy of |d|)
  3. pairing control: adjacent pairs vs a fixed random pairing
  4. idempotency: replaying the merge twice gives the same bytes
  5. budget: bits available per pair (bf16 slack) vs bits reserved (gap + parity)
Nothing is written.
"""
import os
import sys

import numpy as np
from safetensors import safe_open

PATH = sys.argv[1] if len(sys.argv) > 1 else None
TENSOR = sys.argv[2] if len(sys.argv) > 2 else None
MAXV = int(sys.argv[3]) if len(sys.argv) > 3 else 2_000_000
SEED = 1234


def to_key(bits):
    """bf16 bit patterns (uint16) -> order-preserving int keys."""
    b = bits.astype(np.uint16)
    sign = (b >> 15) & 1
    return np.where(sign == 1, (~b) & 0xFFFF, b | 0x8000).astype(np.int32)


def from_key(key):
    k = key.astype(np.int32)
    b = np.where(k >= 0x8000, k & 0x7FFF, (~k) & 0xFFFF).astype(np.uint16)
    return b


def key_to_float(key):
    b = from_key(key).astype(np.uint32) << 16
    return b.view(np.float32)


def load(path, tensor, cap):
    if path == "--synthetic":
        rng = np.random.default_rng(SEED)
        x = (rng.standard_normal(cap) * 0.02).astype(np.float32)
        return "synthetic", (x.view(np.uint32) >> 16).astype(np.uint16)
    if path.endswith(".npy"):
        bits = np.load(path)
        return os.path.basename(path), bits[: cap - cap % 2].astype(np.uint16)
    with safe_open(path, framework="np") as f:
        names = [tensor] if tensor else list(f.keys())
        name = names[0]
        t = f.get_tensor(name)
    flat = np.asarray(t).reshape(-1)
    if flat.dtype != np.uint16:
        flat = flat.astype(np.float32).view(np.uint32) >> 16
        flat = flat.astype(np.uint16)
    if flat.size > cap:
        flat = flat[: cap - cap % 2]
    return name, flat


def sqnr_db(x, xh):
    """x, xh: float32 values."""
    num = float(np.sum(x.astype(np.float64) ** 2))
    den = float(np.sum((x.astype(np.float64) - xh.astype(np.float64)) ** 2))
    if den == 0:
        return float("inf")
    return 10.0 * np.log10(num / den)


def fold(bits, perm=None):
    k = to_key(bits)
    if perm is not None:
        k = k[perm]
    a, b = k[0::2], k[1::2]
    s = a + b
    return (s >> 1), (s & 1), (a - b), a, b


def unfold(main, p, d_hat):
    s = 2 * main + p
    a_hat = np.floor_divide(s + d_hat, 2)
    b_hat = np.ceil((s - d_hat) / 2).astype(np.int64)
    return a_hat, b_hat


def truncate(d, k):
    if k <= 0:
        return np.zeros_like(d)
    if k >= 17:
        return d
    mag = np.abs(d)
    keep = mag >> (17 - k) << (17 - k)
    return np.sign(d) * keep


def report(d, k, xa, xb, a, b, main):
    d_hat = truncate(d, k)
    a_hat, b_hat = unfold(main, (a + b) & 1, d_hat)
    ea, eb = np.abs(a_hat - a), np.abs(b_hat - b)
    e = np.concatenate([ea, eb])
    xah = key_to_float(np.clip(a_hat, 0, 65535))
    xbh = key_to_float(np.clip(b_hat, 0, 65535))
    x = np.concatenate([xa, xb])
    xh = np.concatenate([xah, xbh])
    assert x.shape == xh.shape, (x.shape, xh.shape)
    return dict(
        k=k,
        mean=float(e.mean()),
        p95=float(np.percentile(e, 95)),
        max=int(e.max()),
        exact=float((e == 0).mean()),
        sqnr=sqnr_db(x, xh),
        fdiff=float(np.nanmax(np.abs(x.astype(np.float64) - xh.astype(np.float64)))),
    )


def main_run():
    if not PATH:
        print("usage: fold_gap_probe.py FILE.safetensors [TENSOR] [MAX_VALUES]")
        return
    name, bits = load(PATH, TENSOR, MAXV)
    n = bits.size - bits.size % 2
    bits = bits[:n]
    print(f"tensor {name}: {n} bf16 values ({n // 2} pairs) from {PATH}")

    main, p, d, a, b = fold(bits)
    xa = key_to_float(a)
    xb = key_to_float(b)

    print("\n1) error vs gap width k (d truncated to top k bits, parity kept)")
    print(f"  {'k':>3} {'mean ulp':>9} {'p95':>6} {'max':>6} {'exact':>7} {'SQNR dB':>8}")
    rows = []
    for k in list(range(0, 18)):
        r = report(d, k, xa, xb, a, b, main)
        rows.append(r)
        print(f"  {k:3d} {r['mean']:9.3f} {r['p95']:6.1f} {r['max']:6d} "
              f"{r['exact']:7.3f} {r['sqnr']:8.2f}  fmax {r['fdiff']:.3g}")

    print("\n2) how many bits the delta needs (top bits of |d|)")
    mag = np.abs(d).astype(np.int64)
    nbits = np.where(mag > 0, np.floor(np.log2(np.maximum(mag, 1))) + 1, 0).astype(int)
    for q in (1, 3, 8, 17):
        print(f"  pairs needing > {q:2d} bits: {float((nbits > q).mean()):.4f}")
    print(f"  mean bits {nbits.mean():.2f}  p95 {np.percentile(nbits, 95):.0f}  max {nbits.max()}")
    h = np.bincount(nbits, minlength=18) / nbits.size
    ent = -float(np.sum(h[h > 0] * np.log2(h[h > 0])))
    print(f"  entropy of the bit-width {ent:.2f} bits, so a variable k saves "
          f"{17 - ent:.2f} bits/pair over a fixed 17")
    print("  spill rate (share of pairs that do not fit) per k:")
    print("   " + "  ".join(f"k={k}:{float((nbits > k).mean()):.3f}" for k in (4, 6, 8, 10, 12, 14, 16)))

    print("\n2b) pairing headroom: sort by key, then pair (best any pairing could do)")
    order = np.argsort(to_key(bits), kind="stable")
    srt = bits[order]
    m3, p3, d3, a3, b3 = fold(srt)
    xa3, xb3 = key_to_float(a3), key_to_float(b3)
    mag3 = np.abs(d3).astype(np.int64)
    nb3 = np.where(mag3 > 0, np.floor(np.log2(np.maximum(mag3, 1))) + 1, 0)
    print(f"  mean bits {nb3.mean():.2f} (adjacent {nbits.mean():.2f})")
    print(f"  {'k':>3} {'mean ulp':>9} {'exact':>7} {'SQNR dB':>8}")
    for k in (4, 8, 12, 16, 17):
        r = report(d3, k, xa3, xb3, a3, b3, m3)
        print(f"  {k:3d} {r['mean']:9.3f} {r['exact']:7.3f} {r['sqnr']:8.2f}")

    print("\n3) pairing control (same k sweep, fixed random pairing)")
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(n)
    m2, p2, d2, a2, b2 = fold(bits, perm)
    xa2, xb2 = key_to_float(a2), key_to_float(b2)
    print(f"  {'k':>3} {'mean ulp':>9} {'exact':>7} {'SQNR dB':>8}")
    for k in (4, 8, 12, 16, 17):
        r = report(d2, k, xa2, xb2, a2, b2, m2)
        print(f"  {k:3d} {r['mean']:9.3f} {r['exact']:7.3f} {r['sqnr']:8.2f}")

    print("\n4) idempotency (merge replayed twice must give the same bytes)")
    d_hat = truncate(d, 16)
    m1 = np.stack(unfold(main, p, d_hat), axis=1).reshape(-1)
    m2b = np.stack(unfold(main, p, d_hat), axis=1).reshape(-1)
    print(f"  replay identical: {bool(np.array_equal(m1, m2b))}  "
          f"(pairs {m1.size // 2})")

    print("\n5) budget per pair")
    avail = 2 * 16 * 0.34
    print(f"  bf16 slack ~0.34*32 = {avail:.1f} bits/pair available")
    print(f"  reserved: parity 1 + gap k; with key 2*1.92 = 3.84 and "
          f"scratch 2*1.875 = 3.75, gap budget = {avail - 1 - 3.84 - 3.75:.1f} "
          f"bits (no scratch: {avail - 1 - 3.84:.1f})")
    for k in (4, 8, 12, 16):
        need = 1 + k + 3.84
        print(f"  k={k:2d}: {need:.1f} bits with key -> "
              f"{'fits' if need <= avail else 'OVER'} the slack")


main_run()
