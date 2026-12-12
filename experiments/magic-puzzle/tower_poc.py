#!/usr/bin/env python3
"""
POC: 144x144 Latin "tower" with mixed-radix levels 4 -> 12 -> 24 -> 72 -> 144
(i.e. divide 144 by 2,3,2,3 going down from the bottom).

Construction: coordinates are mixed-radix digits (4,3,2,3,2), top digit first.
Symbol digit i = L_i(row digit i, col digit i), L_i = random Latin square of order radix[i].
=> the whole grid is a Latin square (product of Latin squares),
=> the first k symbol digits are constant on each footprint, so every level's coarse grid
   is itself a valid Latin square, and its value pins the true symbol to a window of 144/side.

Usage: python3 tower_poc.py [seed]
"""
import random, sys, csv

RADIX = [4, 3, 2, 3, 2]
N = 144
W = []                      # weight of each digit (top-first)
for i in range(len(RADIX)):
    w = 1
    for x in RADIX[i + 1:]:
        w *= x
    W.append(w)             # [36, 12, 6, 2, 1]
CUM = []
p = 1
for x in RADIX:
    p *= x
    CUM.append(p)           # [4, 12, 24, 72, 144]


def digits(x):
    return [(x // w) % r for w, r in zip(W, RADIX)]


def rand_latin(n, rng):
    rp, cp, sp = (rng.sample(range(n), n) for _ in range(3))
    return [[sp[(rp[a] + cp[b]) % n] for b in range(n)] for a in range(n)]


def build(rng):
    Ls = [rand_latin(n, rng) for n in RADIX]
    g = [[0] * N for _ in range(N)]
    for r in range(N):
        dr = digits(r)
        for c in range(N):
            dc = digits(c)
            v = 0
            for i in range(len(RADIX)):
                v += Ls[i][dr[i]][dc[i]] * W[i]
            g[r][c] = v
    return g


def is_latin(g, n):
    u = set(range(n))
    return all(set(row) == u for row in g) and \
           all({g[r][c] for r in range(len(g))} == u for c in range(len(g[0])))


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 20736
    g = build(random.Random(seed))
    print(f"Bottom 144x144 is Latin: {is_latin(g, N)}")

    print("\nlevel | side | footprint | window | coarse Latin | const-on-footprint | MAE(mid) | max err | signs decided")
    pairs_total = 2 * N * (N - 1)
    for k, side in enumerate(CUM):
        f = N // side
        coarse = [[g[R * f][C * f] // f for C in range(side)] for R in range(side)]
        const_ok = all(g[r][c] // f == coarse[r // f][c // f] for r in range(N) for c in range(N))
        latin_ok = is_latin(coarse, side)
        errs = []
        for r in range(N):
            for c in range(N):
                guess = coarse[r // f][c // f] * f + (f - 1) / 2
                errs.append(abs(g[r][c] - guess))
        mae, mx = sum(errs) / len(errs), max(errs)
        decided = wrong = 0
        for r in range(N):
            for c in range(N):
                for dr, dc in ((0, 1), (1, 0)):
                    r2, c2 = r + dr, c + dc
                    if r2 < N and c2 < N:
                        a, b = coarse[r // f][c // f], coarse[r2 // f][c2 // f]
                        if a != b:
                            decided += 1
                            if (a < b) != (g[r][c] < g[r2][c2]):
                                wrong += 1
        print(f"  {k+1}   | {side:3d}  | {f:3d}x{f:<3d}   | {f:3d}    | {latin_ok!s:5}        | {const_ok!s:5}              "
              f"| {mae:6.2f}   | {mx:5.1f}   | {100*decided/pairs_total:5.1f}% (wrong {wrong})")

    top = [[g[R * 36][C * 36] // 36 + 1 for C in range(4)] for R in range(4)]
    print("\nTop 4x4 (coarse symbols 1..4, each row/col once):")
    for row in top:
        print("  " + " ".join(str(x) for x in row))

    r, c = 100, 57
    print(f"\nAddress example: cell ({r},{c}) -> row digits {digits(r)}, col digits {digits(c)} "
          f"-> symbol digits {digits(g[r][c])} -> value {g[r][c] + 1}")
    for k, side in enumerate(CUM):
        f = N // side
        lo = (g[r][c] // f) * f + 1
        print(f"  level {k+1} (side {side}): symbol in [{lo}, {lo + f - 1}]")

    blk = {g[i][j] for i in range(12) for j in range(12)}
    print(f"\nSudoku check: a 12x12 block holds {len(blk)} distinct symbols (Sudoku needs 144) -> this is Latin, not Sudoku")

    with open("tower144_bottom.csv", "w", newline="") as fh:
        csv.writer(fh).writerows([[v + 1 for v in row] for row in g])


if __name__ == "__main__":
    main()
