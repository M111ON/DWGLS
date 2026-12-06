#!/usr/bin/env python3
"""WGFP16 PoC v0.1 - Wave-Geometric FP16 Engine (Lego modules + E1-E6).
Run: python wgfp16.py     (needs only numpy)

Core idea (bijection by construction, all integer / bit-shift):
  FP16 -> HI,LO (byte halves) -> (s,k,p):
      s = sign(HI-LO)  (+ HI>LO, - LO>HI, 0 equal)   -> rotation direction / conic family
      k = |HI-LO|                                    -> ring layer   (size 256-k)
      p = min(HI,LO)                                 -> position on ring (binary subdivision path)
  address = RING_BASE[ring(s,k)] + p                 -> 0..65535, no gaps
  wave    = T samples of a rotating phasor (I,Q): phase0 = p, step = s*k   (CCW/CW = sign)
"""
import time, tracemalloc
import numpy as np


# ---------- CONFIG (single place for every hypothesis knob) ----------
class C:
    FP16_BITS = 16
    FP16_SPACE = 1 << FP16_BITS
    NIB_BITS, NIB_COUNT = 4, 4
    NIB_MASK = (1 << NIB_BITS) - 1
    HALF_BITS = 8                       # HI/LO = 8 bit each (2 nibbles)
    HALF_MASK = (1 << HALF_BITS) - 1
    HALF_MAX = HALF_MASK                # 255
    PHASE_BITS = 10                     # phase circle M = 1024 steps
    M = 1 << PHASE_BITS
    WAVE_LEN = 8                        # samples per waveform (>=2 needed to decode)
    AMP_BITS = 14                       # integer amplitude scale 2^14
    CONIC = {0: "circle", 1: "ellipse", 2: "parabola", 3: "hyperbola"}


# ---------- 01/02 Bit Decoder + Data Splitter ----------
def m01_decode(raw):
    return np.asarray(raw, dtype=np.uint16).astype(np.int32)

def m02_split(x):
    n = [(x >> (C.NIB_BITS * i)) & C.NIB_MASK for i in range(C.NIB_COUNT)]
    hi = (n[3] << C.NIB_BITS) | n[2]
    lo = (n[1] << C.NIB_BITS) | n[0]
    return n, hi, lo

def m02_merge(hi, lo):
    return ((hi << C.HALF_BITS) | lo).astype(np.uint16)

def m02_merge_nibbles(n):
    v = 0
    for i in range(C.NIB_COUNT):
        v = v | (n[i] << (C.NIB_BITS * i))
    return v.astype(np.uint16)


# ---------- 03 HI/LO ordered relation ----------
def m03_relation(hi, lo):
    d = hi - lo
    return np.sign(d), np.abs(d), np.minimum(hi, lo)       # s, k, p

def m03_inverse(s, k, p):
    hi = np.where(s > 0, p + k, p)
    lo = np.where(s < 0, p + k, p)
    return hi, lo


# ---------- 04 Optical Lens (relation -> conic family; label is derived, not info-carrying) ----------
def m04_lens(s, k):
    # e<1 ellipse (HI>LO), e=1 parabola (extreme HI=255,LO=0), e>1 hyperbola (LO>HI), e=0 circle
    return np.where(s == 0, 0, np.where(s > 0, np.where(k == C.HALF_MAX, 2, 1), 3))


# ---------- 05 Geometry Engine: nested rings -> integer address ----------
def _ring_tables():
    n_rings = 1 + 2 * C.HALF_MAX
    size = np.empty(n_rings, dtype=np.int64)
    size[0] = 1 << C.HALF_BITS
    k = np.arange(1, C.HALF_MAX + 1)
    size[1::2] = (1 << C.HALF_BITS) - k          # (+,k)
    size[2::2] = (1 << C.HALF_BITS) - k          # (-,k)
    base = np.concatenate(([0], np.cumsum(size)[:-1]))
    return size, base
RING_SIZE, RING_BASE = _ring_tables()

def m05_address(s, k, p):
    ring = np.where(k == 0, 0, 1 + 2 * (k - 1) + (s < 0))
    return (RING_BASE[ring] + p).astype(np.int64)

def m05_inverse(addr):
    ring = np.searchsorted(RING_BASE, addr, side="right") - 1
    p = addr - RING_BASE[ring]
    k = np.where(ring == 0, 0, (ring - 1) // 2 + 1)
    s = np.where(ring == 0, 0, np.where((ring - 1) % 2 == 0, 1, -1))
    return s, k, p


# ---------- 06 Wave Generator (geometry -> integer phasor waveform) ----------
_ang = 2 * np.pi * np.arange(C.M) / C.M
COS = np.round((1 << C.AMP_BITS) * np.cos(_ang)).astype(np.int16)
SIN = np.round((1 << C.AMP_BITS) * np.sin(_ang)).astype(np.int16)
_KEY = (COS.astype(np.int64) << 16) | (SIN.astype(np.int64) & 0xFFFF)
assert len(np.unique(_KEY)) == C.M, "phase table must be collision-free"
_ORDER = np.argsort(_KEY); _SKEY = _KEY[_ORDER]

def m06_wave(s, k, p):
    t = np.arange(C.WAVE_LEN)
    ph = (p[:, None] + t[None, :] * (s * k)[:, None]) & (C.M - 1)
    return np.stack([COS[ph], SIN[ph]], axis=-1)            # (N,T,2) int16

def _phase_of(i, q):
    key = (i.astype(np.int64) << 16) | (q.astype(np.int64) & 0xFFFF)
    j = np.searchsorted(_SKEY, key).clip(0, C.M - 1)
    ok = _SKEY[j] == key
    return _ORDER[j], ok


# ---------- 07/08 Representation + Inverse Engine ----------
def m08_inverse_wave(w):
    ph0, ok0 = _phase_of(w[:, 0, 0], w[:, 0, 1])
    ph1, ok1 = _phase_of(w[:, 1, 0], w[:, 1, 1])
    d = (ph1 - ph0) & (C.M - 1)
    half = C.M >> 1
    s = np.where(d == 0, 0, np.where(d < half, 1, -1))
    k = np.where(d == 0, 0, np.where(d < half, d, C.M - d))
    p = ph0
    ok = ok0 & ok1 & (p + k <= C.HALF_MAX)                   # ring bound
    ok &= np.all(m06_wave(s, k, p) == w, axis=(1, 2))        # all T samples must regenerate
    return s, k, p, ok


# ---------- full pipeline A (wave) / B (direct lookup) ----------
def engine_a_encode(raw):
    x = m01_decode(raw); _, hi, lo = m02_split(x)
    s, k, p = m03_relation(hi, lo)
    return m06_wave(s, k, p)

def engine_a_decode(w):
    s, k, p, ok = m08_inverse_wave(w)
    hi, lo = m03_inverse(s, k, p)
    return m02_merge(hi, lo), ok

def build_engine_b():
    """independent pure-python enumeration of the same ring order (cross-check + baseline)"""
    fwd = np.zeros(C.FP16_SPACE, dtype=np.uint16); inv = np.zeros(C.FP16_SPACE, dtype=np.uint16)
    a = 0
    for k in range(0, C.HALF_MAX + 1):
        for s in ((0,) if k == 0 else (1, -1)):
            for p in range(0, (1 << C.HALF_BITS) - k):
                hi, lo = (p, p) if s == 0 else ((p + k, p) if s > 0 else (p, p + k))
                code = (hi << C.HALF_BITS) | lo
                fwd[code] = a; inv[a] = code; a += 1
    return fwd, inv


# ---------- helpers ----------
def tm(f, *a, rep=5):
    best = 1e9
    for _ in range(rep):
        t0 = time.perf_counter(); r = f(*a); best = min(best, time.perf_counter() - t0)
    return r, best

def entropy(codes):
    c = np.bincount(codes.astype(np.int64)); c = c[c > 0] / c.sum()
    return float(-(c * np.log2(c)).sum())

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    return cond


# ---------- EXPERIMENTS ----------
def main():
    ALL = np.arange(C.FP16_SPACE, dtype=np.uint16)
    ok_all = True
    print("E1 Raw round-trip (nibbles)")
    x = m01_decode(ALL); n, hi, lo = m02_split(x)
    back = m02_merge_nibbles(n)
    ok_all &= P("65536/65536 bit-exact", np.array_equal(back, ALL))
    special = np.array([0x0000, 0x8000, 0x7C00, 0xFC00, 0x7E00, 0x7C01, 0xFE55], dtype=np.uint16)
    sp, _ = None, None
    _, h, l = m02_split(m01_decode(special))
    ok_all &= P("signed-zero / inf / NaN payload kept", np.array_equal(m02_merge(h, l), special))
    ok_all &= P("float16 view preserves bits", np.array_equal(ALL.view(np.float16).view(np.uint16), ALL))

    print("E2 Ordered relation (all 256x256 pairs)")
    H, L = np.meshgrid(np.arange(256), np.arange(256), indexing="ij"); H, L = H.ravel(), L.ravel()
    s, k, p = m03_relation(H, L); a = m05_address(s, k, p)
    s2, k2, p2 = m03_relation(L, H); a2 = m05_address(s2, k2, p2)           # swapped
    ok_all &= P("swap changes address iff HI!=LO", np.array_equal(a != a2, H != L))
    ok_all &= P("pos/neg/zero counts", (np.sum(s > 0), np.sum(s < 0), np.sum(s == 0)) == (32640, 32640, 256),
                f"{np.sum(s>0)}/{np.sum(s<0)}/{np.sum(s==0)}")
    hh, ll = m03_inverse(s, k, p)
    ok_all &= P("relation inverse exact", np.array_equal(hh, H) and np.array_equal(ll, L))
    ok_all &= P("addr collisions = 0", len(np.unique(a)) == 65536)

    print("E3 Geometry coverage")
    x = m01_decode(ALL); _, hi, lo = m02_split(x); s, k, p = m03_relation(hi, lo)
    addr = m05_address(s, k, p)
    ok_all &= P("unique addresses 65536, dense 0..65535", np.array_equal(np.sort(addr), np.arange(65536)))
    rings = len(np.unique(np.where(k == 0, 0, 1 + 2 * (k - 1) + (s < 0))))
    cls = m04_lens(s, k)
    print("   rings:", rings, "| conic counts:", {C.CONIC[i]: int(np.sum(cls == i)) for i in range(4)})
    s3, k3, p3 = m05_inverse(addr)
    ok_all &= P("address inverse exact", np.array_equal(s3, s) and np.array_equal(k3, k) and np.array_equal(p3, p))

    print("E4 Waveform")
    w, t_enc = tm(engine_a_encode, ALL)
    (dec, ok), t_dec = tm(engine_a_decode, w)
    ok_all &= P("inverse success 65536/65536", bool(ok.all()) and np.array_equal(dec, ALL))
    uniq = len(np.unique(np.ascontiguousarray(w).reshape(len(w), -1).view(f"V{w.shape[1]*4}")))
    ok_all &= P("waveform collisions = 0", uniq == 65536, f"(unique={uniq})")
    ok_all &= P("deterministic (2nd run identical)", np.array_equal(engine_a_encode(ALL), w))
    wt = w.copy(); wt[1234, 5, 0] += 1                                          # tamper 1 LSB of 1 sample
    _, okt = engine_a_decode(wt)
    ok_all &= P("tamper detected by validator", (not okt[1234]) and okt.sum() == 65535)
    print(f"   encode {t_enc*1e3:.2f} ms | decode {t_dec*1e3:.2f} ms  (65536 codes, numpy batch)")

    print("E5 Dual A/B (A=wave, B=direct lookup)")
    (fwd, inv), t_build = tm(build_engine_b, rep=1)
    ok_all &= P("B address == A address (independent build)", np.array_equal(fwd[ALL].astype(np.int64), addr))
    _, tb_e = tm(lambda r: fwd[r], ALL); _, tb_d = tm(lambda a_: inv[a_], addr)
    tracemalloc.start(); _w = engine_a_encode(ALL); _, pk = tracemalloc.get_traced_memory(); tracemalloc.stop()
    print(f"   {'':10}{'enc ms':>9}{'dec ms':>9}{'repr bytes/code':>17}{'table bytes':>13}")
    print(f"   {'A wave':10}{t_enc*1e3:9.2f}{t_dec*1e3:9.2f}{w.shape[1]*2*2:17d}{(COS.nbytes+SIN.nbytes+RING_BASE.nbytes):13d}")
    print(f"   {'B lookup':10}{tb_e*1e3:9.2f}{tb_d*1e3:9.2f}{2:17d}{fwd.nbytes+inv.nbytes:13d}")

    print("E6 Storage accounting (synthetic Gaussian FP16 weights, 1M values)")
    wts = np.random.default_rng(0).normal(0, 0.02, 1_000_000).astype(np.float16)
    raw = wts.view(np.uint16); ad = m05_address(*m03_relation(*m02_split(m01_decode(raw))[1:]))
    wv = engine_a_encode(raw)
    orig = raw.nbytes
    print(f"   original {orig/1e6:.2f} MB | address-only {ad.size*2/1e6:.2f} MB (x{orig/(ad.size*2):.2f})"
          f" | waveform {wv.nbytes/1e6:.2f} MB (x{orig/wv.nbytes:.3f}) | tables {(COS.nbytes*2+RING_BASE.nbytes)/1e3:.1f} KB")
    print(f"   entropy raw {entropy(raw):.3f} bit | entropy address {entropy(ad):.3f} bit (bijection -> equal)")
    print("\nOVERALL:", "ALL PASS" if ok_all else "SOME FAIL")

if __name__ == "__main__":
    main()
