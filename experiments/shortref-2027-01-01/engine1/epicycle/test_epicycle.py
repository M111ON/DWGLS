"""WP6 epicycle engine tests. Oracles: the input codes themselves,
the LCKey formulas restated in this file from the spec
(core/tess_lettercube.h:123-145), and WP10's documented generator
parameters (make_fixtures N=20000, R=3, K=64). Run: python test_epicycle.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import epicycle_engine as ee

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name}")


# --- LCC registration: spec formulas restated independently ---
def spec_key(flat):
    return flat // 20736, (flat % 20736) // 864, (flat % 20736) % 864


def spec_flat(box, pair, inner):
    return box * 20736 + pair * 864 + inner


ok = True
for flat in range(20736):
    k = spec_key(flat)
    if ee.lc_flat_to_key(flat) != k or ee.lc_key_to_flat(*k) != spec_flat(*k):
        ok = False
        break
check("LCKey matches spec formulas over one box (20736)", ok)
check("LCKey bijection: engine==spec, 20736 distinct keys",
      ee.lc_register(20736) == 20736)


rng = np.random.default_rng(7)
codes = rng.integers(0, 64, size=(512, 3)).astype(np.int64)

# --- coarse pass estimates the generator's ring count ---
check("coarse pass estimates R=3 (circle)", ee.coarse_estimate_rings(codes, "circle") == 3)
check("coarse pass estimates R=3 (polygon6)", ee.coarse_estimate_rings(codes, "polygon6") == 3)
check("coarse pass estimates R=3 (grid_basis)", ee.coarse_estimate_rings(codes, "grid_basis") == 3)

# --- Engine1 line 0 (normal waveform): exact roundtrip ---
rec = ee.encode_engine1(codes, "circle", ee.LINE_NORMAL)
dec, h = ee.decode_engine1(rec)
check("Engine1 normal decodes to input codes exactly",
      bool(np.array_equal(dec, codes)))
check("Engine1 header carries ring_count=3", h["rings"] == 3)

# --- Engine1 line 1 (peak-tamed dual line): exact after untame ---
rec = ee.encode_engine1(codes, "circle", ee.LINE_TAMED)
dec, h = ee.decode_engine1(rec)
check("Engine1 tamed decodes to input codes exactly",
      bool(np.array_equal(dec, codes)))

# --- Engine1 line 2 (scaled int16): near-exact on circle margins ---
rec = ee.encode_engine1(codes, "circle", ee.LINE_SCALED16)
dec, h = ee.decode_engine1(rec)
exact_rate = float(np.mean(np.all(dec == codes, axis=1)))
check(f"Engine1 int16 exact rate >= 99% (got {exact_rate:.4f})", exact_rate >= 0.99)

# --- Engine2 timeline: lossless roundtrip, smaller than Engine1 ---
rec2 = ee.encode_engine2(codes, "circle")
dec2, h2 = ee.decode_engine2(rec2)
check("Engine2 timeline roundtrip == input codes exactly",
      bool(np.array_equal(dec2, codes)))
check("Engine2 record smaller than Engine1 normal record",
      len(rec2) < len(ee.encode_engine1(codes, "circle", ee.LINE_NORMAL)))
redrawn = ee.redraw_wavelet(dec2, "circle")
check("Engine2 setting+timeline redraws wavelet to same codes",
      bool(np.array_equal(redrawn, codes)))

# --- tamed record is no smaller than normal (flags cost) ---
check("Engine1 tamed >= normal size (flags are additive)",
      len(ee.encode_engine1(codes, "circle", ee.LINE_TAMED))
      >= len(ee.encode_engine1(codes, "circle", ee.LINE_NORMAL)))

# --- determinism + corruption ---
check("Engine2 encode deterministic",
      ee.encode_engine2(codes, "circle") == ee.encode_engine2(codes, "circle"))
bad = bytearray(rec2)
bad[len(bad) // 2] ^= 0xFF
try:
    ee.decode_engine2(bytes(bad))
    caught = False
except ee.CorruptError:
    caught = True
check("mutated Engine2 byte -> CorruptError (CRC trailer)", caught)
try:
    ee.decode_engine1(rec2)
    caught = False
except ee.CorruptError:
    caught = True
check("cross-engine record rejected (engine_id check)", caught)
try:
    ee.decode_engine2(rec2[:-20])
    caught = False
except (ee.CorruptError, struct.error):
    caught = True
check("truncated Engine2 record -> error", caught)

# --- Engine2 reverse walk: reset 0, backward peel to residual 0 ---
sub = codes[:256]
for shape in ("circle", "polygon6"):
    rec_s = ee.encode_engine2(sub, shape)
    dec_r, rep_r = ee.decode_engine2_reverse(rec_s)
    dec_f, _ = ee.decode_engine2(rec_s)
    check(f"reverse walk ({shape}) == input codes",
          bool(np.array_equal(dec_r, sub)))
    check(f"reverse walk ({shape}) == forward decode",
          bool(np.array_equal(dec_r, dec_f)))
    check(f"reverse walk ({shape}) residual returns to 0",
          rep_r["residual_max"] == 0)

# lissajous has coincident shape points (WP10 margin_min=0): a code on
# the higher duplicate index renders identically, so the reverse peel
# must disagree with the timeline and raise instead of trusting it.
pts = ee.sf.make_shape_set("lissajous_3_2")[0].points
seen, dup = {}, None
for j, p in enumerate(pts):
    key = (int(p[0]), int(p[1]))
    if key in seen:
        dup = (seen[key], j)
        break
    seen[key] = j
check("lissajous duplicate shape point exists (test precondition)", dup is not None)
if dup is not None:
    bad_codes = np.zeros((4, 3), dtype=np.int64)
    bad_codes[:, 0] = dup[1]
    rec_bad = ee.encode_engine2(bad_codes, "lissajous_3_2")
    try:
        ee.decode_engine2_reverse(rec_bad)
        caught = False
    except ee.CorruptError:
        caught = True
    check("reverse walk mismatch on collided point -> CorruptError", caught)

# --- batched reverse == per-code reference ---
for shape in ("circle", "polygon6"):
    rec_s = ee.encode_engine2(codes[:512], shape)
    dec_b, rep_b = ee.decode_engine2_reverse_batched(rec_s, chunk=128)
    dec_p, _ = ee.decode_engine2_reverse(rec_s)
    check(f"batched reverse ({shape}) == per-code reverse",
          bool(np.array_equal(dec_b, dec_p)))
    check(f"batched reverse ({shape}) == input, residual 0",
          bool(np.array_equal(dec_b, codes[:512])) and rep_b["residual_max"] == 0)

print(f"\n{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)
