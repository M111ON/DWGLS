#!/usr/bin/env python3
"""
helix_shell_poc.py  --  DWGLS shell-per-dim + gear-helix, structural POC
Date: 2026-11-27

Question set (all structural, NO real weights, NO value access):
  A. Zone-scaled shells: deeper shells hold g dims each (not 1:1). Does the
     slot arithmetic stay a bijection (vector, dim) -> (shell, slot)?
  B. Gear helix: slot(v, j, shell k) = (v*g + j + k*G) mod Cap_k.
     Compare gear G = 1, 37 (existing stride), nearest-coprime N/phi.
     Metric: angular spread of ONE vector's dims around the shell circle
     (three-distance gaps) and sector-sampling discrepancy.
  C. 3/4-active quad address: rank in base-3 -> 4-ary path skipping the
     inactive child at each depth. Bijection + capacity cost.
  D. Page-touch cost: row read / row-block read / column read, shell layout
     vs plain row-major. fp16, 4096 B pages.

Pure integer arithmetic for addressing. Floats only for reporting ratios.
"""
import json, math, sys

PAGE = 4096
ELEM = 2  # fp16 bytes

# ---------------------------------------------------------------- A. zones
def build_zones(plan):
    """plan = [(n_shells, g_dims_per_shell), ...] in depth order.
    returns shells: list of dict(k, zone, g, first_dim)"""
    shells, dim = [], 0
    for z, (n, g) in enumerate(plan):
        for _ in range(n):
            shells.append(dict(k=len(shells), zone=z, g=g, first_dim=dim))
            dim += g
    return shells, dim

def cap_levels(n_needed):
    """smallest L with 3^L >= n_needed (3/4-active quad tree levels)."""
    L = 0
    while 3 ** L < n_needed:
        L += 1
    return L

# ---------------------------------------------------------------- C. 3/4 quad
def inactive_child(depth):
    return depth % 4          # fixed by address (depth only): deterministic

def rank_to_addr(rank, L):
    """rank in [0,3^L) -> 4-ary address (int) over L digits, skipping the
    inactive child at each depth."""
    digs = []
    for _ in range(L):
        digs.append(rank % 3)
        rank //= 3
    digs.reverse()            # most significant first
    addr = 0
    for t, r in enumerate(digs):
        ina = inactive_child(t)
        c = r if r < ina else r + 1
        addr = addr * 4 + c
    return addr

def addr_to_rank(addr, L):
    digs = []
    for _ in range(L):
        digs.append(addr % 4)
        addr //= 4
    digs.reverse()
    rank = 0
    for t, c in enumerate(digs):
        ina = inactive_child(t)
        if c == ina:
            return None       # inactive node
        r = c if c < ina else c - 1
        rank = rank * 3 + r
    return rank

# ---------------------------------------------------------------- B. gears
def golden_gear(cap):
    """nearest odd-ish integer to cap/phi that is coprime to cap."""
    phi = (1 + 5 ** 0.5) / 2
    g0 = int(round(cap / phi))
    for d in range(0, cap):
        for g in (g0 - d, g0 + d):
            if 1 <= g < cap and math.gcd(g, cap) == 1:
                return g
    return 1

def circ_gaps(positions, cap):
    p = sorted(positions)
    gaps = [(p[(i + 1) % len(p)] - p[i]) % cap or cap for i in range(len(p))]
    return gaps

def sector_discrepancy(D, cap, G, widths, vecs):
    """worst |count - expected| of one vector's dims inside an arc, over all
    arc starts, for several arc widths. dims at pos_k = (v + k*G) mod cap."""
    worst = {}
    for w in widths:
        wmax = 0.0
        for v in vecs:
            pos = sorted((v + k * G) % cap for k in range(D))
            # count in [s, s+w) for s at each position (extreme starts)
            for s in pos:
                c = 0
                for q in pos:
                    if (q - s) % cap < w:
                        c += 1
                wmax = max(wmax, abs(c - D * w / cap))
        worst[w] = round(wmax, 3)
    return worst

# ---------------------------------------------------------------- build map
def build_map(N, plan, G_mode):
    shells, D = build_zones(plan)
    info = []
    base = 0
    for s in shells:
        need = N * s["g"]
        L = cap_levels(need)
        cap = 3 ** L
        if G_mode == "one":
            G = 1
        elif G_mode == "37":
            G = 37 if math.gcd(37, cap) == 1 else 1
        else:
            G = golden_gear(cap)
        info.append(dict(k=s["k"], zone=s["zone"], g=s["g"], first_dim=s["first_dim"],
                         need=need, L=L, cap=cap, G=G, base=base))
        base += 4 ** L * 0 + cap * ELEM   # physical = active slots only (rank space)
    return info, D

def locate(v, d, info, plan_dims):
    """(vector, dim) -> (shell k, rank)"""
    # find shell by dim (linear scan is fine for POC)
    for s in info:
        if s["first_dim"] <= d < s["first_dim"] + s["g"]:
            j = d - s["first_dim"]
            rank = (v * s["g"] + j + s["k"] * s["G"]) % s["cap"]
            return s["k"], rank
    raise ValueError("dim out of range")

def verify_bijection(N, info, D):
    seen = set()
    for v in range(N):
        for d in range(D):
            k, r = locate(v, d, info, D)
            key = (k, r)
            if key in seen:
                return False, key
            seen.add(key)
    return True, len(seen)

def verify_quad(info):
    out = []
    for s in info:
        L, cap = s["L"], s["cap"]
        ok = True
        for r in range(0, cap, max(1, cap // 4096)):
            a = rank_to_addr(r, L)
            if addr_to_rank(a, L) != r:
                ok = False
                break
        out.append((s["k"], L, cap, 4 ** L, ok))
    return out

# ---------------------------------------------------------------- D. pages
def pages(addrs):
    return len({a // PAGE for a in addrs})

def addr_shell(info, k, rank):
    return info[k]["base"] + rank * ELEM

def cost_report(N, info, D):
    rows = {}
    blk = 256
    v0 = 1000 % N
    # shell layout
    row_a = [addr_shell(info, *locate(v0, d, info, D)) for d in range(D)]
    blk_a = [addr_shell(info, *locate(v, d, info, D))
             for v in range(v0, min(N, v0 + blk)) for d in range(D)]
    col_a = [addr_shell(info, *locate(v, 7, info, D))
             for v in range(v0, min(N, v0 + blk))]
    # row-major baseline
    rm = lambda v, d: (v * D + d) * ELEM
    row_b = [rm(v0, d) for d in range(D)]
    blk_b = [rm(v, d) for v in range(v0, min(N, v0 + blk)) for d in range(D)]
    col_b = [rm(v, 7) for v in range(v0, min(N, v0 + blk))]
    rows["one_row"] = (pages(row_a), pages(row_b))
    rows["256_row_block_all_dims"] = (pages(blk_a), pages(blk_b))
    rows["one_dim_column_256_rows"] = (pages(col_a), pages(col_b))
    return rows

# ---------------------------------------------------------------- main
def main():
    N = 4096
    plan = [(16, 1), (8, 2), (4, 4), (2, 8)]   # 30 shells covering D=64 dims
    out = dict(N=N, plan=plan)

    # zones table
    info, D = build_map(N, plan, "golden")
    out["D"] = D
    out["zones"] = []
    for z in range(len(plan)):
        zs = [s for s in info if s["zone"] == z]
        s0 = zs[0]
        out["zones"].append(dict(zone=z, shells=len(zs), dims_per_shell=s0["g"],
                                 slots_needed=s0["need"], L=s0["L"], active_cap=s0["cap"],
                                 quad_addr_space=4 ** s0["L"],
                                 utilization=round(s0["need"] / s0["cap"], 4),
                                 active_over_addr=round(s0["cap"] / 4 ** s0["L"], 4)))

    # A+B: bijection per gear mode, gear values
    out["gears"] = {}
    for mode in ("one", "37", "golden"):
        inf, D = build_map(N, plan, mode)
        ok, n = verify_bijection(N, inf, D)
        out["gears"][mode] = dict(bijection=ok, distinct_cells=n if ok else None,
                                  G_by_zone=[next(s["G"] for s in inf if s["zone"] == z)
                                             for z in range(len(plan))])

    # B: gap spread for one vector across 64 shells with equal cap (zone 0 style)
    cap0 = 3 ** cap_levels(N)
    spread = {}
    for name, G in (("one", 1), ("37", 37 if math.gcd(37, cap0) == 1 else 1),
                    ("golden", golden_gear(cap0))):
        pos = [(1234 + k * G) % cap0 for k in range(64)]
        gaps = circ_gaps(pos, cap0)
        spread[name] = dict(G=G, cap=cap0, min_gap=min(gaps), max_gap=max(gaps),
                            max_over_min=round(max(gaps) / max(1, min(gaps)), 3),
                            ideal_gap=round(cap0 / 64, 2))
    out["angular_spread_64dims_one_vector"] = spread
    widths = [cap0 // 16, cap0 // 8, cap0 // 4]
    out["sector_discrepancy_worst"] = {
        name: sector_discrepancy(64, cap0, s["G"], widths, [0, 1234, 4000])
        for name, s in spread.items()}
    out["sector_widths"] = widths

    # C: quad 3/4
    q = verify_quad(info)
    out["quad_check"] = [dict(shell=k, L=L, active=c, addr_space=a, ok=ok) for k, L, c, a, ok in q[:3]] + \
                        [dict(shell=k, L=L, active=c, addr_space=a, ok=ok) for k, L, c, a, ok in q[-2:]]
    out["quad_all_ok"] = all(x[4] for x in q)

    # D: cost
    out["page_cost_shell_vs_rowmajor"] = {
        mode: cost_report(N, build_map(N, plan, mode)[0], D) for mode in ("golden",)}
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
