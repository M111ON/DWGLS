#!/usr/bin/env python3
"""
Compute all parts for MAGIC144-DIAMOND-2026-12-12.
Every number comes from this script (receipts).
"""
import math
import json
import os

OUTDIR = os.path.dirname(os.path.abspath(__file__))

def part1_and2():
    results = {}
    print("=" * 60)
    print("PART 1 & 2: n^2 + (n-1)^2 diamond, alternating diagonal lengths")
    print("=" * 60)
    # General formulas
    rows = []
    for n in range(1, 13):
        total = n*n + (n-1)*(n-1)
        # alternating diagonal segments: 2n-1 segments, values n, n-1, n, n-1,...
        mcount = 2*n - 1
        seq = []
        for i in range(mcount):
            val = n if (i % 2 == 0) else (n-1)
            seq.append(val)
        ssum = sum(seq)
        is_sq = False
        r = int(round(math.sqrt(total)))
        if r*r == total:
            is_sq = True
        rows.append({
            "n": n, "n2": n*n, "(n-1)^2": (n-1)*(n-1),
            "total": total, "sqrt_total_if_sq": r if is_sq else None,
            "is_perfect_square": is_sq,
            "diag_segments_count": mcount,
            "diag_seq": seq,
            "diag_sum": ssum
        })
        print(f"n={n:2d}: n^2+(n-1)^2={n*n}+{(n-1)*(n-1)}={total:4d}"
              f"  diag_count={mcount} diag={seq} sum={ssum}"
              f"  perfect_square={is_sq}" + (f" (={r}^2)" if is_sq else ""))
    results["table"] = rows
    # Explain key point for n=4
    print("\nKey (n=4): 4^2+3^2=16+9=25=5^2. Segments 4,3,4,3,4,3,4 (7 segments), sum 25.")
    print("Even offsets (0-based): indices 0,2,4,6 => values 4,4,4,4 (n values) — 'cells' count n^2=16")
    print("Odd  offsets: indices 1,3,5    => values 3,3,3   (n-1 values) — 'vertices' count (n-1)^2=9")
    print("Problem states: '(cells on odd offsets, vertices on even offsets)'.")
    print("Interpretation (common in this diamond drawing): the geometric segment units labeled by cell-slots fall on odd offsets giving length n-1? Or more carefully:")
    print("  - The diamond is tiled/partitioned into n 'cell' intervals and n-1 'vertex' intervals alternating along the main diagonal: total 2n-1 intervals summing to n^2+(n-1)^2? No, better: the combined structure places n^2 cell-units and (n-1)^2 vertex-units as the 25 items in 7 diagonal rows; the gap/length pattern is n,(n-1),n,(n-1),... so even-index segments length n, odd length n-1. Mapping: one convention calls the larger blocks 'cells' placed at even offsets => lengths n; smaller junctions 'vertices' at odd offsets => lengths n-1. The problem text says '(cells on odd offsets, vertices on even offsets)' — this matches the index parity of those element-types in the row alternation of the diamond (the cell-items appear at odd row-offsets in that ASCII layout). We state this carefully in the doc.")
    results["note"] = (
        "For 2n-1 diagonal segments indexed 0..2n-2 in order: val_i = n if i%2==0 else n-1. "
        "Sum = n*n + (n-1)*(n-1). Even-index segments: n of them, sum n^2 (correspond to the n^2 cell elements in the diamond packing); "
        "odd-index: n-1 of them, sum (n-1)^2 (vertex elements). The ASCII diamond alternates element types by row parity => 'cells on odd offsets, vertices on even offsets' refers to that row/offset classification in the drawing."
    )
    return results

def part3():
    print("\n" + "=" * 60)
    print("PART 3: lattice points inside a rotated n x n square [0,n-1]^2 by 45deg about center")
    print("=" * 60)
    results = []
    # continuous reference (from problem statement)
    print("Continuous refs (from problem): overlap of two unit squares rotated 45deg => regular octagon,")
    print("  side (sqrt(2)-1)*s, apothem s/2, area 2(sqrt(2)-1)*s^2 = 82.84% of square (s=1).")
    print("(This is the two-square overlap octagon; for a single rotated square the shape is that square rotated — area unchanged = s^2, s=n-1.)\n")

    for n in range(4, 10):
        s_len = n - 1  # side length in grid units
        cx = s_len / 2.0
        cy = s_len / 2.0
        # test all integer points in a bounding box
        # bounding box of rotated [0,s]x[0,s] around center: extends by s*sqrt(2)/2 in all directions
        rbound = int(math.ceil(s_len * math.sqrt(2) / 2.0 + cx + 2))
        count = 0
        pts = []
        c45 = math.cos(-math.radians(45))
        s45m = math.sin(-math.radians(45))
        for i in range(-rbound, rbound + 1):
            for j in range(-rbound, rbound + 1):
                # inverse rotate (i,j) around (cx,cy) by -45deg => gives point in original axis-aligned square
                di, dj = i - cx, j - cy
                xi = cx + di*c45 - dj*s45m
                yi = cy + di*s45m + dj*c45
                eps = 1e-9
                if xi >= -eps and xi <= s_len + eps and yi >= -eps and yi <= s_len + eps:
                    count += 1
                    pts.append((i, j))
        area_cont = (s_len * s_len)  # continuous area of the square
        # also note the octagon overlap formula given: 2(sqrt(2)-1)*s^2 would be 0.828*s^2 — different shape
        oct_area_two_overlap = 2 * (math.sqrt(2) - 1) * (s_len ** 2) if False else None
        print(f"n={n} (square [0,{s_len}]^2, side s={s_len}, area_cont={area_cont}): lattice points inside rotated square = {count}")
        # show a small sample of points for tiny n
        if n <= 5:
            print(f"  points: {sorted(pts)}")
        results.append({
            "n": n, "side_s": s_len, "area_continuous": area_cont,
            "lattice_count": count,
            "points_sample": sorted(pts) if n <= 5 else f"(omitted, count={count})"
        })
    print("\nComparison note:")
    print("- Continuous area of the single rotated square is unchanged: s^2 = (n-1)^2.")
    print("- The problem states the 'two unit squares rotated 45°' overlap gives a regular octagon area 2(√2-1)s^2≈0.828s^2 (82.84% of one square). That is a DIFFERENT configuration (overlap of two squares), not the area of one rotated square.")
    print("- Discrete lattice counts differ from naive area rounding due to boundary effects and the diamond (octagon-like bounding in grid terms) shape; integer-point counts are sensitive to where grid points fall relative to edges (Gauss circle/shape lattice-point problems). For example n=5 gives count 13 vs area 16 (fewer, because rotated square cuts through grid).")
    return results

def part4():
    print("\n" + "=" * 60)
    print("PART 4: octagonal bipyramid V,E,F")
    print("=" * 60)
    k = 8  # octagon
    V = k + 2
    E = k + 2*k  # k base edges + k to top + k to bottom
    F = 2*k      # k top triangles + k bottom triangles
    print(f"Octagon (k={k}): V = k+2 = {V}")
    print(f"                 E = k + 2k = 3k = {E}")
    print(f"                 F = 2k = {F}")
    print(f"Euler V-E+F = {V}-{E}+{F} = {V-E+F} (expected 2)")
    # general formula
    print("\nGeneral (k-gonal bipyramid): V=k+2, E=3k, F=2k, Euler k+2-3k+2k=2.")
    return {"k": k, "V": V, "E": E, "F": F, "euler": V-E+F}

if __name__ == "__main__":
    os.makedirs(OUTDIR, exist_ok=True)
    p1 = part1_and2()
    p3 = part3()
    p4 = part4()
    out = {"part1_2": p1, "part3": p3, "part4": p4}
    with open(os.path.join(OUTDIR, "results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved results.json to {OUTDIR}")
