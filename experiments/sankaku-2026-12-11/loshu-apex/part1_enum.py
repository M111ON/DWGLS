#!/usr/bin/env python3
"""
Part 1: enumerate all 4x4 Latin squares, compute geometric area spectrum (over all 560 cell triples),
group by identical spectrum. Report counts.
"""
from collections import Counter, defaultdict
import itertools
import sys

# 4x4 grid points (x=col 0..3, y=row 0..3)
pts = [(x, y) for y in range(4) for x in range(4)]  # 16 points

def doubled_area(a, b, c):
    x1, y1 = a; x2, y2 = b; x3, y3 = c
    return abs(x1*(y2 - y3) + x2*(y3 - y1) + x3*(y1 - y2))

# Precompute doubled area for every triple of point indices
TRIPLES = list(itertools.combinations(range(16), 3))
DA = [doubled_area(pts[i], pts[j], pts[k]) for (i, j, k) in TRIPLES]
# global histogram (position-only)
global_hist = Counter(DA)
print("=== Geometric doubled-area histogram over all 560 triples (position-only) ===")
for d in sorted(global_hist):
    print(f"  D={d}: {global_hist[d]}")
print(f"  values present: {sorted(global_hist.keys())}")
print()

# Generate all Latin squares of order 4
# Method: backtracking
def gen_latin4():
    # grid 4x4 filled with 0..3 (internally)
    grid = [[-1]*4 for _ in range(4)]
    results = []
    used_col = [set() for _ in range(4)]  # used values in each column

    def backtrack(r):
        if r == 4:
            # copy
            results.append([row[:] for row in grid])
            return
        # try all permutations? easier: try values not used in this row and not used in cols
        for perm in itertools.permutations(range(4)):
            ok = True
            for c in range(4):
                if perm[c] in used_col[c]:
                    ok = False
                    break
            if not ok:
                continue
            # place
            for c in range(4):
                grid[r][c] = perm[c]
                used_col[c].add(perm[c])
            backtrack(r+1)
            for c in range(4):
                used_col[c].remove(grid[r][c])
    backtrack(0)
    return results

squares = gen_latin4()
print(f"=== Latin squares of order 4 ===")
print(f"Total count: {len(squares)} (expected 576)")
assert len(squares) == 576, f"Count mismatch: {len(squares)}"

# Compute area spectrum for each Latin square: here "area spectrum" means
# the histogram of doubled areas over all 560 cell triples (positional) — same for all.
# But the task says "compute its \"area spectrum\": the histogram of doubled areas over all 560 cell triples..."
# So for the square, this is that histogram (geometric). It's the same set for every square.
spectra = []
for idx, sq in enumerate(squares):
    # spectrum is global_hist (independent of symbol assignment) — but we compute to be explicit
    spec = tuple(sorted(global_hist.items()))  # same for all
    spectra.append(spec)

# group by spectrum
groups = defaultdict(list)
for i, spec in enumerate(spectra):
    groups[spec].append(i)

print(f"\nNumber of distinct spectra: {len(groups)}")
for gi, (spec, members) in enumerate(groups.items()):
    print(f"  Group {gi}: size={len(members)} (all Latin squares share this spectrum)")
    # print the spectrum
    print(f"    spectrum: {{d:count}} = {{{', '.join(f'{d}:{c}' for d,c in spec)}}}")

# Also show reduced form count check
# Reduced: first row [0,1,2,3], first col [0,1,2,3]^T in our 0..3 encoding
reduced = []
for i, sq in enumerate(squares):
    if sq[0] == [0,1,2,3] and sq[1][0] == 1 and sq[2][0] == 2 and sq[3][0] == 3:
        reduced.append(i)
# better check proper reduced: first row is (0,1,2,3) in order? standard reduced: first row 1..n, first col 1..n
reduced2 = []
for i, sq in enumerate(squares):
    if sq[0] == [0,1,2,3] and [sq[r][0] for r in range(4)] == [0,1,2,3]:
        reduced2.append(i)
print(f"\nReduced Latin squares (first row [0,1,2,3], first col [0,1,2,3]): count = {len(reduced2)}")

# Save a small sample
print("\nDone part1.")
