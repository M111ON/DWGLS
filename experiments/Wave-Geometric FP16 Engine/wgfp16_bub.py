#!/usr/bin/env python3
"""WGFP16 PoC v0.8 - 'bottom-up binary' as understood: radix-4 tree, child 3 locked empty (3 live of 4),
leaf nibble = one-hot choice (or 0000 = inactive), every upper nibble DERIVED: bit i = (child i != 0).
Tests: (1) derivation + lock invariants, (2) storage: leaves only vs materialized uppers,
(3) single-bit-flip detection in both modes, (4) skip-reads vs full scan by activity rate. numpy only."""
import numpy as np

# ---------- CONFIG ----------
BRANCH, LIVE = 4, 3                  # 3 of 4 paths usable, path index 3 locked
D_STRUCT = 6                         # tree depth for storage / skip tests (4^6 = 4096 leaf slots)
D_FLIP, TRIALS = 3, 3000             # smaller tree for flip-injection trials
ACTIVITY = (0.01, 0.05, 0.2, 0.5, 1.0)
rng = np.random.default_rng(0)


def live_mask(depth):
    idx = np.arange(BRANCH ** depth); ok = np.ones_like(idx, bool)
    for _ in range(depth):
        ok &= (idx % BRANCH) != LIVE; idx = idx // BRANCH
    return ok

def make_leaves(depth, q):
    n = BRANCH ** depth; live = live_mask(depth)
    act = (rng.random(n) < q) & live
    one_hot = 1 << rng.integers(0, 4, n)
    return np.where(act, one_hot, 0).astype(np.int64)

def derive(leaves):                  # bottom-up activation: parent bit i = (child i != 0)
    levels = [leaves]
    while len(levels[-1]) > 1:
        c = (levels[-1] != 0).reshape(-1, BRANCH).astype(np.int64)
        levels.append((c << np.arange(BRANCH)).sum(1))
    return levels

def P(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}"); return bool(cond)


def main():
    ok = True
    print("T1 derivation + lock")
    lv = derive(make_leaves(D_STRUCT, 0.5))
    ok &= P("locked child never active at any level", all(np.all((l >> LIVE) & 1 == 0) for l in lv[1:]))
    full = derive(np.where(live_mask(2), 1, 0))                     # all live leaves active, depth 2
    ok &= P("all-active tree -> every live upper nibble = 0b0111 (the '1110' read left-to-right), locked slots stay 0",
            all(np.all(l[l != 0] == 0b0111) and np.count_nonzero(l) == LIVE ** (2 - k - 1)
                for k, l in enumerate(full[1:])))

    print("T2 storage (bits)   [leaves = 4 bit per LIVE leaf; locked slots are not stored]")
    for d in (3, 4, 6):
        live_leaf = LIVE ** d; leaf_bits = 4 * live_leaf
        upper_bits = 4 * sum(LIVE ** (d - l) for l in range(1, d + 1))
        print(f"   depth {d}: live leaves {live_leaf:5d} of {BRANCH**d:5d} slots ({live_leaf/BRANCH**d*100:5.1f}%) | "
              f"leaves {leaf_bits:6d} b | uppers if stored {upper_bits:6d} b (+{upper_bits/leaf_bits*100:.0f}%) | derived 0 b")
    print(f"   info per leaf: one-hot {np.log2(4):.2f} bit (exactly-1) or {np.log2(5):.2f} bit (with inactive) in 4 stored bits")

    print("T3 single-bit-flip detection (random bit among stored bits)")
    live = live_mask(D_FLIP)
    for mode in ("derived only", "uppers materialized"):
        det = 0
        for _ in range(TRIALS):
            leaves = make_leaves(D_FLIP, 0.5); uppers = derive(leaves)[1:]
            li = np.where(live)[0]
            slots = [("L", i) for i in li] + ([("U", (k, j)) for k, u in enumerate(uppers)
                                             for j in range(len(u)) if live_mask(D_FLIP - 1 - k)[j]] if mode != "derived only" else [])
            kind, where = slots[rng.integers(len(slots))]; b = rng.integers(4)
            lv2 = [leaves.copy()] + [u.copy() for u in uppers]
            if kind == "L": lv2[0][where] ^= 1 << b
            else: lv2[where[0] + 1][where[1]] ^= 1 << b
            bad = bool(np.any([bin(v).count("1") > 1 for v in lv2[0]]))          # leaf must be 0 or one-hot
            if mode != "derived only":
                re = derive(lv2[0])[1:]
                bad |= any(not np.array_equal(re[k], lv2[k + 1]) for k in range(len(re)))
            det += bad
        print(f"   {mode:22} detected {det/TRIALS*100:6.2f}%")

    print("T4 skip-reads: read only active nibbles (top-down via derived summary) vs scan all live leaves")
    live_leaf = LIVE ** D_STRUCT
    print(f"   {'activity':>9} {'nibble reads':>13} {'full scan':>10} {'saved':>7}")
    for q in ACTIVITY:
        lv = derive(make_leaves(D_STRUCT, q))
        reads = 1 + sum(int(np.count_nonzero(l)) for l in lv[:-1]) if lv[-1][0] else 1
        print(f"   {q:9.2f} {reads:13d} {live_leaf:10d} {(1-reads/live_leaf)*100:6.1f}%")
    print("\nOVERALL:", "ALL PASS" if ok else "SOME FAIL")

if __name__ == "__main__":
    main()
