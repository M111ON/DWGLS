#!/usr/bin/env python3
"""step3_model_poc.py -- Step 3 combined model verification (structural only).

hi side: 256 slots, base-4, 1:4 pyramid (level = trailing base-4 zeros).
lo side: 81 slots, base-3, 1:3 pyramid (level = trailing base-3 zeros).
node = hi*81 + lo (bijective by construction, 20736).
Active cube corner per hi position: per-position bits (placeholder mapping noted).
Sign/side: encoded in corner/axis, indices stay non-negative.
"""
import json

S, Z = 256, 81
assert S * Z == 20736

def lvl4(i):
    # trailing zeros in base 4
    if i == 0:
        return 4  # root (all levels promoted) -- convention from pyramid41
    L = 0
    x = i
    while x % 4 == 0:
        L += 1
        x //= 4
    return L

def lvl3(i):
    if i == 0:
        return 4
    L = 0
    x = i
    while x % 3 == 0:
        L += 1
        x //= 3
    return L

hl = [lvl4(i) for i in range(S)]
ll = [lvl3(i) for i in range(Z)]

def counts(levels, maxL):
    c = [0] * (maxL + 1)
    for L in levels:
        c[L] += 1
    return c

hi_counts = counts(hl, 4)
lo_counts = counts(ll, 4)

# bijectivity of node = hi*81+lo
nodes = set()
for hi in range(S):
    for lo in range(Z):
        nodes.add(hi * Z + lo)
bij_ok = len(nodes) == S * Z

# combined level = max(hi_level, lo_level) (a node is "as deep as its deeper side)
from collections import Counter
combined = Counter(max(hl[hi], ll[lo]) for hi in range(S) for lo in range(Z))

# per-level octant: at level L the active corner is selected by the L-th base-4 digit
# of i (digit L). digit 0 = promoted slot (corner 0, absent from usable set at that level).
# Active set = tetrahedron with even parity (4 corners, no antipodal pair); digit 0..3 -> corner.
def digit_at(i, L):
    return (i >> (2 * L)) & 3
corner_by_level = {}
for L in range(5):
    idxs = [i for i in range(S) if hl[i] == L]
    corners = Counter(digit_at(i, L) for i in idxs)
    corner_by_level[L] = dict(corners)

# page-touch model for a combined layout: hi level-major (existing B) + lo level-major inside
# lo level-major ordering: sort lo by (-level, lo) so levels contiguous
lo_order = sorted(range(Z), key=lambda i: (-ll[i], i))
lo_pos = [0] * Z
for p, i in enumerate(lo_order):
    lo_pos[i] = p
# hi level-major ordering (existing)
hi_order = sorted(range(S), key=lambda i: (-hl[i], i))
hi_pos = [0] * S
for p, i in enumerate(hi_order):
    hi_pos[i] = p

# Layout B2: lo-major outer, hi level-major mid, lo level-major inner
# address = (lo_major_group * (S*?)) ... model as 2D: for each lo (outer), for each hi (inner by level)
# page touch for PATH (descent): fixed lo, all hi in a level group -> contiguous in hi_pos -> 1 page per level group
# page touch for LO (one hi across lo): for fixed hi, vary lo -> lo_pos scattered by level -> levels+1 pages
pages_path = len(set(hl))  # one contiguous block per hi level = number of distinct levels
pages_lo = len(set(ll))     # one block per lo level

out = {
    "hi_counts_1_4": hi_counts,
    "lo_counts_1_3": lo_counts,
    "bijective_node": bij_ok,
    "combined_level_counts": dict(sorted(combined.items())),
    "corner_by_level_placeholder": corner_by_level,
    "lo_level_major_order_first10": lo_order[:10],
    "page_touch_model": {
        "PATH_hi_level_major": "1 page per distinct hi level (contiguous)",
        "LO_lo_level_major": "1 page per distinct lo level (contiguous) -- better than B's 81 pages",
        "distinct_hi_levels": len(set(hl)),
        "distinct_lo_levels": len(set(ll)),
    },
    "note": "octant mapping (which 4 of 8 corners active) is a placeholder (digit 0..3). Owner to confirm the 4 active corners and their sign. Indices stay non-negative; sign encoded in corner."
}
print(json.dumps(out, indent=1))