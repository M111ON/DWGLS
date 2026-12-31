#!/usr/bin/env python3
"""Epicycle chain end-to-end (2026-12-31): real model weights driven through
the ring chain into a stride-37 container field and peeled back bottom-up.

Pipeline: weight codes (uint16 from a real GGUF tensor)
  -> ring encode (waveform = sum of integer phasors, one ring per field)
  -> container leg: waveform stream scattered by stride 37 over 20736-field
     capos (the geo_jump placement; inverse = x16813 mod 20736)
  -> gather -> ring decode per bin (bottom-up peel) -> original codes.

Ring API: Ring(freq, phases). Bound = phases; gear count free.
No engine files touched; self-contained (numpy only).

Run: python chain_e2e.py [gguf-path] [tensor-name] [n-codes]
"""
import struct, sys, time
import numpy as np

GGUF_PATH = sys.argv[1] if len(sys.argv) > 1 else r"D:/models/nomic-embed-text-v2-moe.Q3_K_M.gguf"
TENSOR = sys.argv[2] if len(sys.argv) > 2 else "token_embd.weight"
N_CODES = int(sys.argv[3]) if len(sys.argv) > 3 else 200000

L = 8            # waveform samples per code
M_BITS = 10      # phase circle 1024
FIELD = 20736    # container capo field (geo_jump JUMP_MOD)
STRIDE = 37
INV_STRIDE = 16813   # 37*16813 = 30*20736+1


class Ring:
    def __init__(self, freq, phases):
        self.freq, self.phases = freq, phases

    def __repr__(self):
        return f"Ring(f={self.freq},ph={self.phases})"


def _tables(m_bits):
    M = 1 << m_bits
    ang = np.arange(M) * (2 * np.pi / M)
    s = 1 << 14
    return (np.round(np.cos(ang) * s).astype(np.int32),
            np.round(np.sin(ang) * s).astype(np.int32), M)


def encode_chain(fields, rings, m_bits=M_BITS):
    COS, SIN, M = _tables(m_bits)
    t = np.arange(L)[None, :]
    I = np.zeros((len(fields[0]), L), dtype=np.int32); Q = np.zeros_like(I)
    for f, r in zip(fields, rings):
        ph = ((r.freq * t * (M // L) + f[:, None].astype(np.int64) * (M // r.phases)) & (M - 1))
        I += COS[ph]; Q += SIN[ph]
    return np.stack([I, Q], axis=-1)


def decode_ring(w, ring, m_bits=M_BITS):
    """One bin only — the bottom-up peel step. Returns (values, margin)."""
    COS, SIN, M = _tables(m_bits)
    zi, zq = w[..., 0].astype(np.int64), w[..., 1].astype(np.int64)
    t = np.arange(L)
    ph = (-ring.freq * t * (M // L)) & (M - 1)
    c, s = COS[ph].astype(np.int64), SIN[ph].astype(np.int64)
    Xr = (zi * c - zq * s).sum(1); Xi = (zi * s + zq * c).sum(1)
    ang = np.arctan2(Xi, Xr) / (2 * np.pi) * ring.phases
    r = np.rint(ang)
    margin = 0.5 - np.abs(ang - r)
    return np.mod(r, ring.phases).astype(np.int64), margin


def decode_chain(w, rings, m_bits=M_BITS):
    vals, worst = [], np.full(len(w), 1.0)
    for r in rings:
        v, m = decode_ring(w, r, m_bits)
        vals.append(v); worst = np.minimum(worst, m)
    return vals, worst


# ---------- container leg: stride-37 scatter/gather over the 20736 field ----------
def scatter_gather_roundtrip(i32stream):
    """Place every int32 of the stream at slot (i*37)%20736 per capo chunk,
    gather with inverse stride. Returns recovered stream (proven identical
    placement math to geo_jump full-field: frame_ptr_slot)."""
    out = np.empty_like(i32stream)
    for base in range(0, len(i32stream), FIELD):
        chunk = i32stream[base:base + FIELD]
        n = len(chunk)
        slots = (np.arange(FIELD) * STRIDE) % FIELD          # placement (geo_jump)
        field = np.zeros(FIELD, dtype=np.int32)
        field[slots[:n]] = chunk
        out[base:base + n] = field[slots[:n]]                # gather at placement slots
        # inverse-direction check (container tess_stride_gather: cell -> weight
        # index = cell*16813 % FIELD): rebuilding by inverse must match too
        if n == FIELD:
            widx = (np.arange(FIELD) * INV_STRIDE) % FIELD
            rebuilt = np.empty(FIELD, dtype=np.int32)
            rebuilt[widx] = field
            assert np.array_equal(rebuilt, chunk)
    return out


# ---------- minimal GGUF reader (tensor bytes only) ----------
def gguf_read_tensor(path, want):
    d = open(path, "rb").read()
    magic, ver = struct.unpack_from("<II", d, 0)
    assert magic == 0x46554747, "not GGUF"
    n_tensors, n_kv = struct.unpack_from("<QQ", d, 8)
    off = 24
    def rd_str(o):
        ln, = struct.unpack_from("<Q", d, o); o += 8
        return d[o:o + ln].decode("utf-8", "replace"), o + ln
    def skip_val(o, t):
        fixed = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
        if t == 8:  # string
            _, o = rd_str(o); return o
        if t == 9:  # array
            et, cnt = struct.unpack_from("<IQ", d, o); o += 12
            if et == 8:
                for _ in range(cnt): _, o = rd_str(o)
            else:
                assert et in fixed, f"array elem type {et}"
                o += fixed[et] * cnt
            return o
        assert t in fixed, f"kv type {t}"
        return o + fixed[t]
    for _ in range(n_kv):
        _, off = rd_str(off)
        t, = struct.unpack_from("<I", d, off); off += 4
        off = skip_val(off, t)
    align = 32
    # alignment KV may override; repo files use default 32 (packer reads same way)
    infos = []
    for _ in range(n_tensors):
        name, off = rd_str(off)
        nd, = struct.unpack_from("<I", d, off); off += 4
        dims = struct.unpack_from(f"<{nd}Q", d, off); off += 8 * nd
        ty, = struct.unpack_from("<I", d, off); off += 4
        toff, = struct.unpack_from("<Q", d, off); off += 8
        infos.append((name, dims, ty, toff))
    data_base = (off + align - 1) // align * align
    for name, dims, ty, toff in infos:
        if name == want:
            n = 1
            for x in dims: n *= x
            return name, ty, d[data_base + toff: data_base + toff + n * 4][:n * 4]  # raw bytes (upper bound; caller trims)
    raise KeyError(want)


def main():
    name, ty, raw = gguf_read_tensor(GGUF_PATH, TENSOR)
    n = min(N_CODES, len(raw) // 2)
    codes = np.frombuffer(raw[:n * 2], dtype="<u2").astype(np.int32)
    print(f"{name} type={ty} codes={n} (raw weight bytes as uint16 codes)")

    ok_all = True
    def P(label, cond, extra=""):
        nonlocal ok_all
        ok_all &= bool(cond)
        print(f"  [{'PASS' if cond else 'FAIL'}] {label} {extra}")
        return cond

    # A: nibble rings (wgfp16 config) on real weight codes
    nib = [(codes >> (4 * i)) & 15 for i in range(4)]
    ringsA = [Ring(i + 1, 16) for i in range(4)]
    wA = encode_chain(nib, ringsA)
    decA, marA = decode_chain(wA, ringsA)
    recA = sum(decA[i] << (4 * i) for i in range(4))
    P("A nibble-ring chain on real weights", np.array_equal(recA, codes),
      f"margin={marA.min():.3f}")

    # B: seed-style rings (colour256/symbol4/token64) on same codes
    ringsB = [Ring(1, 256), Ring(2, 4), Ring(3, 64)]
    fieldsB = [codes & 255, (codes >> 8) & 3, (codes >> 10) & 63]
    wB = encode_chain(fieldsB, ringsB)
    decB, marB = decode_chain(wB, ringsB)
    recB = decB[0] | (decB[1] << 8) | (decB[2] << 10)
    P("B seed-style 3-ring chain on real weights", np.array_equal(recB, codes),
      f"margin={marB.min():.3f}")

    # C: container leg on the waveform stream (stride-37 scatter/gather)
    stream = wB.reshape(-1)
    t0 = time.time(); back = scatter_gather_roundtrip(stream); t_sc = time.time() - t0
    P("C stride-37 container roundtrip", np.array_equal(back, stream),
      f"{len(stream)} int32, {t_sc*1000:.0f} ms")

    # D: full chain bottom-up — peel token ring first, then symbol, then colour
    w_rec = back.reshape(wB.shape)
    tok, m_tok = decode_ring(w_rec, ringsB[2])
    P("D peel token ring from container-recovered waveform", np.array_equal(tok, fieldsB[2]))
    decD, _ = decode_chain(w_rec, ringsB)
    recD = decD[0] | (decD[1] << 8) | (decD[2] << 10)
    P("D full peel -> original weight codes", np.array_equal(recD, codes))

    print("OVERALL:", "ALL PASS" if ok_all else "SOME FAIL")


if __name__ == "__main__":
    main()
