#!/usr/bin/env python3
"""
Futoshiki view of the 4->12->24->72->144 tower.

Key fact (proved by the structure of the tower): going from one level to the next by a factor k,
every footprint (k x k cells under one parent cell) must hold a k x k Latin square of digits,
independently of all other footprints. So a level-to-level "puzzle" is just many tiny Futoshiki
puzzles of order k = 2 or 3 (and the top is a 4x4 Futoshiki, like the picture).

This script:
  1. finds the minimum number of inequality signs that make a Latin square of order 2/3/4 unique
  2. prints the top 4x4 as a Futoshiki puzzle (no starting digits) and checks it has 1 solution
  3. totals the hints for the whole tower and counts how many grids the tower family contains
"""
import itertools, math, random

# ---------- Latin squares + adjacent-pair signatures ----------
def latin_squares(n):
    perms = list(itertools.permutations(range(n)))
    out = []
    def rec(rows):
        if len(rows) == n:
            out.append(tuple(rows)); return
        for p in perms:
            if all(p[j] != r[j] for r in rows for j in range(n)):
                rec(rows + [p])
    rec([])
    return out

def pairs(n):
    ps = []
    for i in range(n):
        for j in range(n):
            if j + 1 < n: ps.append(((i, j), (i, j + 1)))
            if i + 1 < n: ps.append(((i, j), (i + 1, j)))
    return ps

def sig(T, ps):
    s = 0
    for k, (a, b) in enumerate(ps):
        if T[a[0]][a[1]] < T[b[0]][b[1]]:
            s |= 1 << k
    return s

def minimal_masks(masks):
    masks = sorted(set(masks), key=lambda x: bin(x).count("1"))
    keep = []
    for m in masks:
        if not any(k & m == k for k in keep):
            keep.append(m)
    return keep

def min_hitting_set(masks):
    best = [None]
    def rec(left, chosen):
        if best[0] is not None and len(chosen) >= len(best[0]): return
        if not left:
            best[0] = list(chosen); return
        m = min(left, key=lambda x: bin(x).count("1"))
        k = 0
        while m >> k:
            if m >> k & 1:
                rec([x for x in left if not x >> k & 1], chosen + [k])
            k += 1
    rec(masks, [])
    return best[0]

def min_hints(T, squares, ps):
    sT = sig(T, ps)
    masks = minimal_masks([sT ^ sig(U, ps) for U in squares if U != T])
    if 0 in masks:
        return None          # another square has exactly the same signs everywhere
    return min_hitting_set(masks)

def hint_stats(n):
    sq, ps = latin_squares(n), pairs(n)
    res = [min_hints(T, sq, ps) for T in sq]
    counts = [len(h) for h in res if h is not None]
    bad = sum(1 for h in res if h is None)
    return len(sq), min(counts), max(counts), sum(counts) / len(counts), bad

# ---------- ASCII Futoshiki ----------
def show_puzzle(T, hints, ps):
    n = len(T)
    chosen = {ps[k] for k in hints}
    for i in range(n):
        line = ""
        for j in range(n):
            line += "[ ]"
            if j + 1 < n:
                p = ((i, j), (i, j + 1))
                line += (" > " if T[i][j] > T[i][j + 1] else " < ") if p in chosen else "   "
        print(line)
        if i + 1 < n:
            line = ""
            for j in range(n):
                p = ((i, j), (i + 1, j))
                mark = ("v" if T[i][j] > T[i + 1][j] else "^") if p in chosen else " "
                line += f" {mark} " + "   "
            print(line)

def count_solutions(hints, T, squares, ps):
    sT = sig(T, ps)
    m = 0
    for k in hints: m |= 1 << k
    return sum(1 for U in squares if (sig(U, ps) ^ sT) & m == 0)

def main():
    print("== minimum signs to make a Latin square unique (no given digits) ==")
    stats = {}
    for n in (2, 3, 4):
        cnt, lo, hi, avg, bad = hint_stats(n)
        stats[n] = (lo, hi, avg)
        print(f"order {n}: {cnt:3d} Latin squares, adjacent pairs={len(pairs(n)):2d}, "
              f"min signs needed: best={lo}, worst={hi}, average={avg:.2f}, "
              f"not identifiable by signs alone: {bad}")

    top = [[0, 1, 2, 3], [2, 3, 0, 1], [3, 0, 1, 2], [1, 2, 3, 0]]   # top 4x4 from tower_poc.py
    sq, ps = latin_squares(4), pairs(4)
    hs = min_hints(tuple(map(tuple, top)), sq, ps)
    if hs is None:
        print("\nTop 4x4 cannot be pinned down by signs alone (another square has identical signs)")
        return
    print(f"\n== Top 4x4 as Futoshiki (uses {len(hs)} signs; all digits blank) ==")
    show_puzzle(top, hs, ps)
    print("legend: '>' left bigger | '<' left smaller | 'v' upper bigger | '^' upper smaller")
    print("solutions:", count_solutions(hs, tuple(map(tuple, top)), sq, ps), "(1 = unique)")
    print("answer:")
    for r in top: print("  " + " ".join(str(x + 1) for x in r))

    # ---------- whole tower ----------
    fp2 = 144 + 5184          # footprints needing an order-2 Latin (levels 24 and 144)
    fp3 = 16 + 576            # footprints needing an order-3 Latin (levels 12 and 72)
    total_pairs = 2 * 144 * 143
    lo = stats[4][0] + fp3 * stats[3][0] + fp2 * stats[2][0]
    hi = stats[4][1] + fp3 * stats[3][1] + fp2 * stats[2][1]
    print("\n== Whole tower ==")
    print(f"order-2 footprints: {fp2}, order-3 footprints: {fp3}, plus the 4x4 top")
    print(f"signs needed in total: {lo} .. {hi}   (all adjacent pairs at the bottom: {total_pairs})")
    print(f"  -> {100*lo/total_pairs:.1f}% .. {100*hi/total_pairs:.1f}% of the bottom's signs")

    log10 = (math.log10(576) + fp3 * math.log10(12) + fp2 * math.log10(2))
    print(f"grids in the tower family (each footprint chooses its own Latin square): 10^{log10:.0f}")
    print("(plain 144x144 Latin squares: about 10^27,000)")

if __name__ == "__main__":
    main()
