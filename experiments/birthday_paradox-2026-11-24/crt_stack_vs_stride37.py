#!/usr/bin/env python3
"""
crt_stack_vs_stride37.py -- does the knot/gear stack improve on tesspack stride-37?   2026-11-28
Facts taken from DWGLS_GEOMETRIC_STRUCTURES_REFERENCE.md:
  tesspack: cell = (slot * 37) % 20736, gcd(37,20736)=1.   20736 = 2^8 * 3^4 = 256 x 81 (coprime).
So the existing stride IS a torus knot on Z256 x Z81 with gear G=37 on both axes.
Question: over ALL 6912 gears G coprime to 20736, how evenly does a batch of consecutive slots
spread over the two axes (256 columns, 81 rows)?  Structural only, no values.
Metric: worst |count - expected| of a batch's positions inside an arc of width M/16, M/8, M/4.
"""
import json, math
import numpy as np

W, MA, MB = 20736, 256, 81
PHI = (1 + 5 ** 0.5) / 2
BATCHES = (48, 144, 576)

def disc(G, M, B):
    p = np.sort((G * np.arange(B, dtype=np.int64)) % M)
    p2 = np.concatenate([p, p + M])
    worst = 0.0
    for w in (M // 16, M // 8, M // 4):
        if w < 1: continue
        c = np.searchsorted(p2, p + w, "left") - np.searchsorted(p2, p, "left")
        worst = max(worst, float(np.abs(c - B * w / M).max()))
    return worst

def case_scores(G):
    return {"%s_B%d" % (n, B): disc(G, M, B) for B in BATCHES for n, M in (("a256", MA), ("b81", MB))}

def crt2(a, b):                      # x = a mod 256, x = b mod 81
    for k in range(MB):
        x = a + MA * k
        if x % MB == b: return x
    raise ValueError

def nearest_coprime(target, M):
    t = int(round(target))
    for d in range(M):
        for g in (t - d, t + d):
            if 0 < g < M and math.gcd(g, M) == 1: return g

def main():
    gears = [g for g in range(1, W) if math.gcd(g, W) == 1]
    scored = []
    for g in gears:
        cs = case_scores(g)
        scored.append((sum(cs.values()), g, cs))
    scored.sort(key=lambda t: (t[0], t[1]))
    rank = {g: i + 1 for i, (_, g, _) in enumerate(scored)}
    g_gold = crt2(nearest_coprime(MA / PHI, MA), nearest_coprime(MB / PHI, MB))
    named = {"stride37 (tesspack)": 37, "golden-CRT": g_gold, "best of sweep": scored[0][1],
             "worst of sweep": scored[-1][1]}
    out = {"gears_tested": len(gears), "named": {}}
    for n, g in named.items():
        cs = case_scores(g)
        out["named"][n] = dict(G=g, G_mod_256=g % MA, G_mod_81=g % MB, total=round(sum(cs.values()), 1),
                               rank=rank[g], cases={k: round(v, 1) for k, v in cs.items()},
                               inverse_ok=(g * pow(g, -1, W)) % W == 1)
    tot = [s for s, _, _ in scored]
    out["total_median"] = float(np.median(tot))
    out["total_best"] = tot[0]
    out["top5"] = [(g, round(s, 1)) for s, g, _ in scored[:5]]
    # level consistency: same G, projections of the 20736 ring onto lower levels (reductions mod 2^a, 3^b)
    lv = {"144=16x9": (16, 9), "576=64x9": (64, 9), "6912=256x27": (256, 27)}
    out["levels_B144"] = {n: {str(M): round(disc(g % M if g % M else 1, M, 144), 1) for M in lvl}
                          for n, g in named.items() if n != "worst of sweep" for _, lvl in lv.items()
                          for lvl in [lvl]}
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
