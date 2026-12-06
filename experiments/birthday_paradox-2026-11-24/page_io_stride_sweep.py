#!/usr/bin/env python3
"""
page_io_stride_sweep.py -- page/IO cost of the scatter stride vs batch spread.   2026-11-28
Real layout from core/tess_resolver.h:  cell = (slot * G) % 20736 ;  ptr = base + cell * cell_size
  TESS_CELL_Q8 = 34 B,  one cube = 20736 cells (705,024 B), mmap zero-copy, 4 KB pages.
A "batch" = B consecutive slots read together (e.g. one Q8_0 matvec row of 4096 dims = 128 cells).
Trade-off measured over ALL 6912 gears G coprime to 20736:
  pages  = distinct 4 KB pages one batch touches (lower = better locality / fewer faults)
  spread = worst |count-expected| of the batch's cells in ring arcs W/16, W/8, W/4, divided by B
           (lower = batch spread more evenly over the cube)
Structural: addresses only, no values, no real disk timings.
"""
import json, math
import numpy as np

W, CELL, PAGE = 20736, 34, 4096
STARTS = (0, 3001, 7777, 12345, 17000, 20500)       # wrap-around included
BATCHES = (48, 128, 144, 576)

def pages(G, B, cell=CELL):
    ps = []
    for s in STARTS:
        cells = (G * (s + np.arange(B, dtype=np.int64))) % W
        ps.append(len(np.unique(cells * cell // PAGE)))
    return float(np.mean(ps))

def spread(G, B):
    p = np.sort((G * np.arange(B, dtype=np.int64)) % W)
    p2 = np.concatenate([p, p + W])
    worst = 0.0
    for w in (W // 16, W // 8, W // 4):
        c = np.searchsorted(p2, p + w, "left") - np.searchsorted(p2, p, "left")
        worst = max(worst, float(np.abs(c - B * w / W).max()))
    return worst / B

def crt_golden():
    PHI = (1 + 5 ** 0.5) / 2
    def nc(t, M):
        t = int(round(t))
        for d in range(M):
            for g in (t - d, t + d):
                if 0 < g < M and math.gcd(g, M) == 1: return g
    a, b = nc(256 / PHI, 256), nc(81 / PHI, 81)
    return next(a + 256 * k for k in range(81) if (a + 256 * k) % 81 == b)

def main():
    gears = [g for g in range(1, W) if math.gcd(g, W) == 1]
    B0 = 128                                           # one Q8_0 row of 4096 dims
    pts = [(g, pages(g, B0), spread(g, B0)) for g in gears]
    P = {g: (p, s) for g, p, s in pts}
    named = {"G=1 (no scatter)": 1, "stride37 (tesspack)": 37, "golden-CRT": crt_golden(),
             "best-spread gear": min(pts, key=lambda t: (t[2], t[1]))[0]}
    out = {"cell_bytes": CELL, "page_bytes": PAGE, "cube_bytes": W * CELL, "cube_pages": W * CELL / PAGE,
           "cells_per_page": PAGE / CELL, "named": {}}
    for n, g in named.items():
        out["named"][n] = {"G": g, **{"pages_B%d" % B: round(pages(g, B), 1) for B in BATCHES},
                           "spread_B128": round(P[g][1], 4)}
        out["named"][n]["pages_B128_by_cell_bytes"] = {str(c): round(pages(g, 128, c), 1) for c in (2, 18, 34)}
    p37, s37 = P[37]
    dom = [g for g, p, s in pts if p <= p37 and s <= s37 and (p < p37 or s < s37)]
    out["gears_dominating_37"] = len(dom)
    out["dominating_examples"] = [(g, round(P[g][0], 1), round(P[g][1], 4)) for g in sorted(dom, key=lambda g: P[g])[:5]]
    front, best_s = [], 9e9
    for g, p, s in sorted(pts, key=lambda t: (t[1], t[2])):
        if s < best_s - 1e-12: front.append((g, round(p, 1), round(s, 4))); best_s = s
    out["pareto_front_size"] = len(front)
    out["pareto_front"] = front[:14]
    out["pages_median_all_gears_B128"] = float(np.median([p for _, p, _ in pts]))
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
