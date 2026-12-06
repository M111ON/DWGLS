#!/usr/bin/env python3
"""
torus_knot_gear_poc.py -- node96 = Z32 x Z3 torus knot (CRT) as a gear for helix_shell_poc.
Date: 2026-11-28.  Structural only, pure int addressing, no real weights.

Reuses helix_shell_poc metrics (circ_gaps, sector_discrepancy, golden_gear) on Cap=96.
Q1 bijection / CRT inverse.  Q2 gear sweep over all G coprime to 96 vs G=1, 37, golden.
Q3 torus balance of one vector's 64 dims (32 lines x 3 bands).  Q4 gear shift = one add.
"""
import json, math, sys
sys.path.insert(0, r"I:\DWGLS-native-fs\experiments\birthday_paradox-2026-11-24")
from helix_shell_poc import circ_gaps, sector_discrepancy, golden_gear

L, B, CAP, D = 32, 3, 96, 64
cell = lambda k: (k % L, k % B)
crt = lambda j, b: (j * 33 + b * 64) % CAP          # 33=3*inv(3,32), 64=32*inv(32,3)

out = {}
# Q1
out["q1_crt_bijection"] = len({cell(k) for k in range(CAP)}) == CAP and all(crt(*cell(k)) == k for k in range(CAP))

# Q2: gear sweep. position of dim k of vector v on the 96-ring = (v + k*G) mod 96
widths = [CAP // 16, CAP // 8, CAP // 4]
def score(G):
    pos = [(1234 + k * G) % CAP for k in range(D)]
    gaps = circ_gaps(pos, CAP)
    disc = sector_discrepancy(D, CAP, G, widths, [0, 17, 50])
    return dict(G=G, min_gap=min(gaps), max_gap=max(gaps), max_over_min=round(max(gaps) / max(1, min(gaps)), 3),
                worst_disc=max(disc.values()), disc=disc)
cands = [g for g in range(1, CAP) if math.gcd(g, CAP) == 1]
sweep = sorted((score(g) for g in cands), key=lambda s: (s["worst_disc"], s["max_over_min"]))
named = {"one": 1, "37": 37, "golden": golden_gear(CAP)}
out["q2_named"] = {n: score(g) for n, g in named.items()}
out["q2_best5"] = [{k: s[k] for k in ("G", "max_over_min", "worst_disc")} for s in sweep[:5]]
out["q2_worst3"] = [{k: s[k] for k in ("G", "max_over_min", "worst_disc")} for s in sweep[-3:]]
out["q2_gears_tested"] = len(cands)

# Q3: torus balance of one vector's 64 dims for each named gear (+ best)
def balance(G):
    ks = [(1234 + k * G) % CAP for k in range(D)]
    lines, bands = [0] * L, [0] * B
    for k in ks:
        j, b = cell(k); lines[j] += 1; bands[b] += 1
    return dict(G=G, lines_min_max=(min(lines), max(lines)), bands=bands)
out["q3_balance"] = {n: balance(g) for n, g in named.items()}
out["q3_balance"]["best"] = balance(sweep[0]["G"])

# Q4: gear shift is one add on both axes (no table), all k and G
out["q4_shift_is_add"] = all(cell((k + G) % CAP) == ((cell(k)[0] + G) % L, (cell(k)[1] + G) % B)
                             for k in range(CAP) for G in range(CAP))
print(json.dumps(out, indent=2))
