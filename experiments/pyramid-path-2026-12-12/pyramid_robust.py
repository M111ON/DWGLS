#!/usr/bin/env python3
"""How stable is the pyramid answer under the transcription errors?

The grid read from the image fails its own checksum (each number 1..27 must
appear exactly 14 times), so the answer is contingent. This probe repairs the
grid at random (move a count from an over-represented number to an
under-represented one, until every count is 14), then re-solves, and reports how
often the same monotone path comes back. Monotone = one cell per row, the only
kind the unique full solution used.
"""
import collections
import numpy as np
import solve_pyramid as S

SEED = 20736
TRIALS = 2000
ROWS = S.ROWS
NROW = S.NROW


def monotone_solutions(rows, cap=4000):
    sols = []

    def dfs(r, i, mask, path):
        if len(sols) >= cap:
            return
        if r == NROW - 1:
            sols.append(tuple(path))
            return
        for j in (i, i + 1):
            n = rows[r + 1][j]
            b = 1 << (n - 1)
            if not mask & b:
                dfs(r + 1, j, mask | b, path + [j])

    dfs(0, 0, 1 << (rows[0][0] - 1), [0])
    return sols


def repair(rows, rng):
    g = [r[:] for r in rows]
    cnt = collections.Counter(n for r in g for n in r)
    over = [n for n in range(1, 28) if cnt[n] > 14]
    under = [n for n in range(1, 28) if cnt[n] < 14]
    if not over and not under:
        return g
    cells_over = [(r, i) for r in range(NROW) for i in range(r + 1) if g[r][i] in over]
    pool_under = [n for n in under for _ in range(14 - cnt[n])]
    rng.shuffle(pool_under)
    rng.shuffle(cells_over)
    for (r, i), n in zip(cells_over, pool_under):
        g[r][i] = n
    return g


def main():
    rng = np.random.default_rng(SEED)
    target = monotone_solutions(ROWS)
    print(f"as-read grid: {len(target)} monotone solution(s)")
    hist = collections.Counter()
    seen = collections.Counter()
    for _ in range(TRIALS):
        g = repair(ROWS, rng)
        sols = monotone_solutions(g)
        hist[min(len(sols), 3)] += 1
        if sols == target:
            seen["same"] += 1
        elif not sols:
            seen["none"] += 1
        else:
            seen["other"] += 1
    print(f"repaired grids ({TRIALS}): solutions 0:{hist[0]} 1:{hist[1]} 2:{hist[2]} 3+:{hist[3]}")
    print(f"same path as the as-read answer: {seen['same']}  no solution: {seen['none']}  different: {seen['other']}")
    if target:
        print("path columns per row: " + ",".join(str(c + 1) for c in target[0]))


if __name__ == "__main__":
    main()
