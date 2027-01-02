"""WP6 epicycle engine probe (Engine1 wavelet forms + Engine2 timeline).

Implements EPICYCLE-SPEC.md: LCC registration check, coarse ring
estimation by bottom-up peel, dual-line actual pass (normal /
peak-tamed / scaled-int16), Engine2 gear-coordinate timeline.
Serialized records are self-describing; decode is standalone.

Probe only; no production consumer.
"""
import importlib.util
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))  # engine1_codec (crc64, pack)
from engine1_codec import _pack_codes, _unpack_codes, crc64  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "shape_framework",
    os.path.join(HERE, "..", "..", "research-shapes", "shape_framework.py"))
sf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sf)

MAGIC = b"SRE2"
VERSION = 1
LCC_FORMULA_ID = 1
TOTAL_SLOTS = 20736
LC_INNER = 864
HEADER = struct.Struct("<4sIIIIIIII If i".replace(" ", ""))  # 48 B
SHAPE_IDS = {"circle": 0, "polygon4": 1, "polygon6": 2,
             "lissajous_3_2": 3, "spline_catmull": 4,
             "spiral_tree": 5, "grid_basis": 6}
LINE_NORMAL, LINE_TAMED, LINE_SCALED16 = 0, 1, 2
TAME_PCT = 90.0


class CorruptError(ValueError):
    pass


# --- LCC registration (mirror of core/tess_lettercube.h:123-145) ---
def lc_flat_to_key(flat):
    box = flat // TOTAL_SLOTS
    rem = flat % TOTAL_SLOTS
    return box, rem // LC_INNER, rem % LC_INNER


def lc_key_to_flat(box, pair, inner):
    return box * TOTAL_SLOTS + pair * LC_INNER + inner


def lc_register(n_positions):
    """Return number of distinct keys over n_positions (0 collisions
    iff == n_positions). Keys are derived, never stored."""
    keys = set()
    for flat in range(n_positions):
        keys.add(lc_flat_to_key(flat))
    return len(keys)


# --- coarse pass: bottom-up peel residual ---
def coarse_estimate_rings(codes, shape_name, sample=512):
    codes = np.asarray(codes)[:sample]
    shapes = sf.make_shape_set(shape_name)
    wave_full = sf.encode(codes, shapes).astype(np.int64)
    for r_try in range(1, len(shapes) + 1):
        wave_r = sf.encode(codes[:, :r_try], shapes[:r_try]).astype(np.int64)
        if int(np.abs(wave_full - wave_r).max()) == 0:
            return r_try
    return len(shapes)


# --- actual pass helpers ---
def tame(wave):
    """Peak-taming: excess above T scaled by alpha. Returns
    (tamed int32 wave, flags bool array, alpha, T_int)."""
    w = wave.astype(np.float64)
    a = np.abs(w)
    T = float(np.percentile(a, TAME_PCT)) if a.size else 0.0
    mx = float(a.max()) if a.size else 0.0
    alpha = (T / mx) if mx > 0 else 1.0
    alpha = max(alpha, 1e-6)
    flags = a > T
    excess = np.sign(w) * (a - T)
    tamed = np.where(flags, np.sign(w) * T + excess * alpha, w)
    return np.rint(tamed).astype(np.int32), flags, float(alpha), int(round(T))


def untame(wave, flags, alpha, T):
    w = wave.astype(np.float64)
    a = np.abs(w)
    restored = np.where(flags, np.sign(w) * (T + (a - T) / alpha), w)
    return np.rint(restored).astype(np.int32)


def _pack_flags(flags):
    bits = []
    flat = np.asarray(flags).ravel()
    out = bytearray((flat.size + 7) // 8)
    for i, f in enumerate(flat):
        if f:
            out[i // 8] |= 1 << (i % 8)
    return bytes(out)


def _unpack_flags(data, count):
    out = np.zeros(count, dtype=bool)
    for i in range(count):
        out[i] = bool((data[i // 8] >> (i % 8)) & 1)
    return out


def _shapes(shape_name, ring_count):
    return sf.make_shape_set(shape_name)[:ring_count]


# --- Engine1: wavelet form ---
def encode_engine1(codes, shape_name, line_id=LINE_NORMAL):
    codes = np.asarray(codes)
    n, r_true = codes.shape
    shapes = sf.make_shape_set(shape_name)
    wave = sf.encode(codes, shapes)
    flags_bytes = b""
    alpha, thresh = 1.0, 0
    if line_id == LINE_TAMED:
        wave, flags, alpha, thresh = tame(wave)
        flags_bytes = _pack_flags(flags)
        payload = wave.astype("<i4").tobytes()
    elif line_id == LINE_SCALED16:
        mx = float(np.abs(wave.astype(np.float64)).max()) or 1.0
        alpha = mx / 32767.0
        q = np.rint(wave.astype(np.float64) / alpha)
        payload = np.clip(q, -32768, 32767).astype("<i2").tobytes()
    else:
        payload = wave.astype("<i4").tobytes()
    header = HEADER.pack(
        MAGIC, VERSION, 1, line_id, SHAPE_IDS[shape_name],
        n, r_true, sf.K, sf.L, LCC_FORMULA_ID, float(alpha), int(thresh))
    body = header + flags_bytes + payload
    return body + struct.pack("<Q", crc64(body))


def _parse_header(data):
    if len(data) < HEADER.size + 8:
        raise CorruptError("record truncated")
    payload, trailer = data[:-8], struct.unpack("<Q", data[-8:])[0]
    if crc64(payload) != trailer:
        raise CorruptError("CRC-64 trailer mismatch")
    fields = HEADER.unpack_from(payload, 0)
    (magic, ver, engine_id, line_id, shape_id, n, rings, K, L,
     lcc_id, alpha, thresh) = fields
    if magic != MAGIC:
        raise CorruptError("bad magic")
    if ver != VERSION or lcc_id != LCC_FORMULA_ID:
        raise CorruptError("version/lcc mismatch")
    shape_name = {v: k for k, v in SHAPE_IDS.items()}.get(shape_id)
    if shape_name is None:
        raise CorruptError("bad shape_id")
    return payload, shape_name, dict(
        engine_id=engine_id, line_id=line_id, n=n, rings=rings, K=K, L=L,
        alpha=alpha, thresh=thresh)


def decode_engine1(data):
    """Standalone: serialized record -> codes (numpy int64 [N,R])."""
    payload, shape_name, h = _parse_header(data)
    if h["engine_id"] != 1:
        raise CorruptError("not an Engine1 record")
    pos = HEADER.size
    n, L = h["n"], h["L"]
    count = n * L * 2
    if h["line_id"] == LINE_TAMED:
        nb = (count + 7) // 8
        flags = _unpack_flags(payload[pos:pos + nb], count).reshape(n, L, 2)
        pos += nb
        wave = np.frombuffer(payload[pos:pos + count * 4],
                             dtype="<i4").reshape(n, L, 2)
        if wave.size != count:
            raise CorruptError("waveform truncated")
        wave = untame(wave, flags, h["alpha"], h["thresh"])
    elif h["line_id"] == LINE_SCALED16:
        q = np.frombuffer(payload[pos:pos + count * 2], dtype="<i2")
        if q.size != count:
            raise CorruptError("waveform truncated")
        wave = np.rint(q.reshape(n, L, 2).astype(np.float64)
                       * h["alpha"]).astype(np.int32)
    elif h["line_id"] == LINE_NORMAL:
        wave = np.frombuffer(payload[pos:pos + count * 4],
                             dtype="<i4").reshape(n, L, 2)
        if wave.size != count:
            raise CorruptError("waveform truncated")
    else:
        raise CorruptError("bad line_id")
    shapes = _shapes(shape_name, h["rings"])
    codes, _margins, _dist = sf.decode(wave, shapes)
    return codes, h


# --- Engine2: gear-coordinate timeline ---
def encode_engine2(codes, shape_name):
    codes = np.asarray(codes)
    n, r_true = codes.shape
    K = sf.K
    bits = max(1, (K - 1).bit_length())
    flat = [int(v) for v in codes.ravel()]
    if flat and (min(flat) < 0 or max(flat) >= K):
        raise ValueError("code out of ring bound")
    header = HEADER.pack(
        MAGIC, VERSION, 2, 0, SHAPE_IDS[shape_name],
        n, r_true, K, sf.L, LCC_FORMULA_ID, 1.0, 0)
    body = header + _pack_codes(flat, bits)
    return body + struct.pack("<Q", crc64(body))


def decode_engine2(data):
    """Standalone: setting + timeline -> gear coordinates (codes)."""
    payload, shape_name, h = _parse_header(data)
    if h["engine_id"] != 2:
        raise CorruptError("not an Engine2 record")
    bits = max(1, (h["K"] - 1).bit_length())
    total = h["n"] * h["rings"]
    nbytes = (total * bits + 7) // 8
    timeline = payload[HEADER.size:HEADER.size + nbytes]
    if len(timeline) < nbytes:
        raise CorruptError("timeline truncated")
    codes = _unpack_codes(timeline, bits, total)
    if codes and max(codes) >= h["K"]:
        raise CorruptError("timeline code out of ring bound")
    return np.asarray(codes, dtype=np.int64).reshape(h["n"], h["rings"]), h


def _ring_wave(points, val, freq, L):
    """One ring's contribution: rotate(shape_point[val], freq*t).
    Mirrors shape_framework.encode's per-ring rounding exactly.
    (A zero code is NOT an absent ring — it still draws a phasor.)"""
    base = np.asarray(points[val], dtype=np.float64)
    t = np.arange(L)
    ang = freq * t * (2.0 * np.pi / L)
    ca, sa = np.cos(ang), np.sin(ang)
    xr = base[0] * ca - base[1] * sa
    yr = base[0] * sa + base[1] * ca
    return np.column_stack([np.rint(xr), np.rint(yr)]).astype(np.int64)


def decode_engine2_reverse(data):
    """Engine2 reverse walk (owner rule): reset to 0, then walk the
    timeline BACKWARD. Per code (last -> first) the rendered wavelet
    segment is peeled ring-by-ring in reverse order (subtract each
    ring's contribution after its DFT decode) until the residual
    returns to exactly 0. Any disagreement with the timeline codes,
    or a nonzero residual, raises CorruptError — a reverse result is
    never trusted without the residual check.

    Returns (codes, report) with report['residual_max'] (must be 0).
    """
    timeline_codes, h = decode_engine2(data)
    shape_name = _parse_header(data)[1]
    shapes = _shapes(shape_name, h["rings"])
    n, rings = timeline_codes.shape
    out = np.zeros_like(timeline_codes)
    residual_max = 0
    for idx in range(n - 1, -1, -1):
        # forward render of this frame starts from a zero buffer
        seg = sf.encode(timeline_codes[idx:idx + 1], shapes)[0].astype(np.int64)
        decoded = np.zeros(rings, dtype=np.int64)
        for r in range(rings - 1, -1, -1):
            all_dec, _m, _d = sf.decode(seg[None, :, :].astype(np.int32), shapes)
            val = int(all_dec[0, r])
            decoded[r] = val
            seg = seg - _ring_wave(shapes[r].points, val, sf.FREQS[r], sf.L)
        residual_max = max(residual_max, int(np.abs(seg).max()))
        if not np.array_equal(decoded, timeline_codes[idx]):
            raise CorruptError(
                f"reverse walk mismatch at code {idx}: peeled {decoded} "
                f"!= timeline {timeline_codes[idx]}")
        out[idx] = decoded
    if residual_max != 0:
        raise CorruptError(f"reverse walk residual_max={residual_max} != 0")
    return out, {"residual_max": residual_max, "codes": n,
                 "walk": "backward(last->first), rings reversed, reset-0"}


def _ring_wave_batch(points, vals, freq, L):
    base = np.asarray(points, dtype=np.float64)[vals]
    t = np.arange(L)
    ang = freq * t * (2.0 * np.pi / L)
    ca, sa = np.cos(ang), np.sin(ang)
    xr = base[:, 0:1] * ca[None, :] - base[:, 1:2] * sa[None, :]
    yr = base[:, 0:1] * sa[None, :] + base[:, 1:2] * ca[None, :]
    return np.stack([np.rint(xr), np.rint(yr)], axis=-1).astype(np.int64)


def _decode_one_ring(seg, points, freq, L):
    """Single DFT-bin nearest-point decode; mirrors shape_framework
    .decode's per-ring step exactly (rings are independent bins)."""
    wc = seg[:, :, 0].astype(np.float64) + 1j * seg[:, :, 1].astype(np.float64)
    t = np.arange(L)
    rot = np.exp(-1j * freq * t * (2.0 * np.pi / L))
    X = (wc * rot[None, :]).sum(axis=1) / float(L)
    pts_c = points[:, 0].astype(np.float64) + 1j * points[:, 1].astype(np.float64)
    dist = np.abs(X[:, None] - pts_c[None, :])
    return np.argmin(dist, axis=1).astype(np.int64)


def decode_engine2_reverse_batched(data, chunk=262144):
    """Batched twin of decode_engine2_reverse: identical rules
    (reset-0 render, rings peeled in reverse order, residual must
    return to exactly 0, mismatch -> CorruptError), vectorized over
    codes in chunks. Verified equal to the per-code reference."""
    timeline_codes, h = decode_engine2(data)
    shape_name = _parse_header(data)[1]
    shapes = _shapes(shape_name, h["rings"])
    rings = h["rings"]
    L = sf.L
    out = np.empty_like(timeline_codes)
    residual_max = 0
    for s in range(0, len(timeline_codes), chunk):
        e = min(s + chunk, len(timeline_codes))
        tl = timeline_codes[s:e]
        seg = sf.encode(tl, shapes).astype(np.int64)
        dec = np.zeros((e - s, rings), dtype=np.int64)
        for r in range(rings - 1, -1, -1):
            vals = _decode_one_ring(seg, shapes[r].points, sf.FREQS[r], L)
            dec[:, r] = vals
            seg = seg - _ring_wave_batch(shapes[r].points, vals, sf.FREQS[r], L)
        residual_max = max(residual_max, int(np.abs(seg).max()))
        bad = np.nonzero(np.any(dec != tl, axis=1))[0]
        if len(bad):
            b = int(bad[0])
            raise CorruptError(
                f"reverse walk mismatch at code {s + b}: peeled {dec[b]} "
                f"!= timeline {tl[b]}")
        out[s:e] = dec
    if residual_max != 0:
        raise CorruptError(f"reverse walk residual_max={residual_max} != 0")
    return out, {"residual_max": residual_max, "codes": len(timeline_codes),
                 "walk": "backward rings reversed (batched), reset-0"}


def redraw_wavelet(codes, shape_name):
    """Renderer check: codes -> wavelet -> codes (WP10 pair)."""
    shapes = _shapes(shape_name, codes.shape[1])
    wave = sf.encode(codes, shapes)
    back, _m, _d = sf.decode(wave, shapes)
    return back
