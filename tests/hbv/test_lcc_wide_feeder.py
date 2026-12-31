"""test_lcc_wide_feeder: LAB item2 — wide (>16-bit) gear feeder wiring.

Exercises the composed feeder API (feed_wide/read_wide) as a real consumer:
exhaustive round-trips at cuts the 16-bit pair refuses, token-layer anchor
against pair16, and a round-trip over real bytes from the LFM tesspack.
Run: python tests/hbv/test_lcc_wide_feeder.py  (exit 0 = PASS)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import lcc_pair16 as L

fails = 0


def ck(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


# 1. beyond pair16: S=8,C=256 = 131072 codes, 3-byte feeder, exhaustive
for (S, C, W) in [(8, 256, 3), (4, 4096, 3), (16, 1024, 3)]:
    n = 64 * S * C
    codes = np.arange(n, dtype=np.int64)
    t, s, c = L.split_wide(codes, S, C, W)
    stream = L.feed_wide(t, s, c, S, C, W)
    t2, s2, c2 = L.read_wide(stream, S, C, W)
    ck(len(stream) == n * W and np.array_equal(t2, t) and np.array_equal(s2, s)
       and np.array_equal(c2, c), f"feeder S={S} C={C} W={W}: {n} codes exact via stream")

# 2. pair16 still refuses those cuts (old path untouched)
try:
    L.encode_components(0, 0, 0, S=8, C=256)
    ck(False, "pair16 refuses S=8")
except ValueError:
    ck(True, "pair16 refuses S=8 (feeder is the wide path)")

# 3. token anchor: codes fitting both read the same token layer
tok = np.arange(64)
for (S, C, W) in [(4, 256, 2), (8, 256, 3), (4, 4096, 3)]:
    stream = L.feed_wide(tok, np.zeros(64, int), np.full(64, C - 1), S, C, W)
    t2, _, _ = L.read_wide(stream, S, C, W)
    ck(bool(np.array_equal(t2, tok)), f"token anchor S={S} C={C} W={W}")

# 4. real bytes: LFM pack payload treated as (token,symbol,colour) at the
#    wide cut S=8,C=256,W=3 — feeder round-trip must be byte-exact.
pack = r"D:\models\lfm25-fixed155.tesspack"
if os.path.exists(pack):
    raw = np.fromfile(pack, dtype=np.uint8, count=3 * 262144, offset=4096)
    comp = raw.reshape(-1, 3).astype(np.int64)
    t, s, c = comp[:, 0] % 64, comp[:, 1] % 8, comp[:, 2]
    stream = L.feed_wide(t, s, c, 8, 256, 3)
    t2, s2, c2 = L.read_wide(stream, 8, 256, 3)
    ck(np.array_equal(t2, t) and np.array_equal(s2, s) and np.array_equal(c2, c)
       and len(stream) == len(raw),
       f"real LFM pack bytes ({len(raw)}B) exact via wide feeder")
else:
    print("SKIP real-pack check (pack not found)")

print("test_lcc_wide_feeder:", "ALL PASS" if not fails else f"{fails} FAIL")
sys.exit(1 if fails else 0)
