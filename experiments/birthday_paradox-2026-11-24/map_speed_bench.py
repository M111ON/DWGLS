#!/usr/bin/env python3
"""map_speed_bench.py -- basic map-speed benchmark (address computation) vs baseline.
Measures: scatter, pyramid level, octant digit, address formula, full chain, layout lookup.
"""
import time, random, statistics, json

N = 4_000_000
SLOTS = 20736
rng = random.Random(42)
idx = [rng.randrange(SLOTS) for _ in range(N)]

def lvl4(i):
    if i == 0: return 4
    L = 0; x = i
    while x % 4 == 0: L += 1; x //= 4
    return L

def digit_at(i, L):
    return (i >> (2 * L)) & 3

# layout tables (memory cell index for field slot = hi*81+lo, slot s -> hi=s//81, lo=s%81)
# B: lo-major outer, hi level-major inner
hl = [lvl4(i) for i in range(256)]
hi_pos = [0]*256
for p, i in enumerate(sorted(range(256), key=lambda i: (-hl[i], i))): hi_pos[i] = p

def bench(name, fn):
    # warmup
    for i in range(1000): fn(idx[i % 1000])
    t0 = time.perf_counter()
    s = 0
    for i in idx:
        s ^= fn(i)
    dt = time.perf_counter() - t0
    return dt, s

results = {}

# Baseline: identity
dt, s = bench("baseline_identity", lambda i: i)
results["baseline_identity"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# scatter only
dt, s = bench("scatter_37", lambda i: (i * 37) % SLOTS)
results["scatter_37"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# pyramid level only
dt, s = bench("pyramid_level_base4", lambda i: lvl4(i % 256))
results["pyramid_level_base4"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# octant digit (level 0)
dt, s = bench("octant_digit_L0", lambda i: digit_at(i % 256, 0))
results["octant_digit_L0"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# layout B lookup (slot -> memory cell index)
def layout_B_lookup(slot):
    hi = slot // 81; lo = slot % 81
    return lo * 256 + hi_pos[hi]
dt, s = bench("layout_B_lookup", layout_B_lookup)
results["layout_B_lookup"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# layout D lookup
off = [0]*5; a = 0
cnt = [hl.count(k) for k in range(5)]
for k in range(4, -1, -1): off[k] = a; a += 81*cnt[k]
rank = [0]*256; seen = [0]*5
for i in range(256): rank[i] = seen[hl[i]]; seen[hl[i]] += 1
def layout_D_lookup(slot):
    hi = slot // 81; lo = slot % 81
    return off[hl[hi]] + rank[hi]*81 + lo
dt, s = bench("layout_D_lookup", layout_D_lookup)
results["layout_D_lookup"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# full chain: scatter + layout B lookup
def full_chain_B(i):
    slot = (i * 37) % SLOTS
    hi = slot // 81; lo = slot % 81
    return lo * 256 + hi_pos[hi]
dt, s = bench("full_chain_scatter+layoutB", full_chain_B)
results["full_chain_scatter+layoutB"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# full chain: scatter + layout D lookup
def full_chain_D(i):
    slot = (i * 37) % SLOTS
    hi = slot // 81; lo = slot % 81
    return off[hl[hi]] + rank[hi]*81 + lo
dt, s = bench("full_chain_scatter+layoutD", full_chain_D)
results["full_chain_scatter+layoutD"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

# address formula: l*60 + viewpos (viewpos = position in 144 grid, simplified as i%144)
dt, s = bench("address_formula_l60_viewpos", lambda i: (i // 144) * 60 + (i % 144))
results["address_formula_l60_viewpos"] = {"total_s": round(dt, 4), "ns_per_op": round(dt/N*1e9, 2)}

print(json.dumps({"N": N, "results": results}, indent=1))

# Also print a summary table
print("\n--- Summary (ns/op) ---")
for k, v in results.items():
    print(f"  {k:35s}: {v['ns_per_op']:8.2f} ns/op")
baseline = results["baseline_identity"]["ns_per_op"]
print(f"\n  baseline = {baseline} ns/op")
for k, v in results.items():
    if k != "baseline_identity":
        ratio = v["ns_per_op"] / baseline
        print(f"  {k:35s}: {ratio:6.2f}x baseline")