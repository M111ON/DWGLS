#!/usr/bin/env python3
"""Pyramid Path Puzzle 1-27 (Sarah Carter / Math = Love, after Turkish "Sihirli Piramit").

Grid: row r (0..26) has r+1 square cells, centred. Adjacency = shared side:
(r,i) ~ (r,i+-1), (r+1,i), (r+1,i+1), (r-1,i-1), (r-1,i).
Goal: one path from the top cell to any cell of the bottom row that steps on
each number 1..27 exactly once (order free).

The transcription is self-checked: every number must appear exactly 14 times
(378 cells / 27 numbers) and the total must be 14 * (1+..+27).
"""
import sys

ROWS = [
    [14],
    [12, 5],
    [27, 20, 9],
    [16, 20, 16, 10],
    [19, 24, 12, 26, 16],
    [21, 5, 7, 11, 2, 12],
    [10, 2, 5, 8, 18, 3, 13],
    [24, 22, 5, 20, 15, 26, 16, 10],
    [22, 17, 3, 12, 13, 27, 24, 5, 11],
    [3, 23, 19, 18, 17, 23, 6, 26, 14, 18],
    [4, 18, 12, 5, 9, 21, 17, 5, 8, 13, 10],
    [23, 21, 15, 1, 24, 22, 2, 19, 3, 14, 8, 23],
    [5, 8, 6, 26, 20, 13, 1, 8, 2, 9, 13, 14, 3],
    [3, 11, 26, 1, 24, 10, 4, 25, 21, 27, 19, 17, 16, 22],
    [15, 25, 18, 4, 20, 19, 24, 11, 18, 3, 9, 6, 27, 25, 24],
    [18, 12, 15, 13, 9, 14, 6, 18, 20, 25, 23, 11, 2, 18, 4, 15],
    [22, 2, 27, 8, 6, 24, 25, 3, 17, 9, 18, 1, 26, 8, 11, 10, 15],
    [25, 19, 2, 1, 20, 11, 17, 7, 25, 10, 25, 26, 19, 21, 5, 8, 7, 1],
    [25, 10, 19, 3, 6, 25, 2, 20, 1, 26, 15, 23, 22, 5, 10, 7, 13, 12, 6],
    [19, 13, 14, 19, 13, 9, 11, 3, 8, 24, 9, 17, 7, 18, 23, 3, 27, 2, 13, 15],
    [24, 18, 1, 10, 20, 1, 7, 3, 13, 19, 2, 19, 26, 17, 10, 9, 2, 25, 26, 15, 26],
    [15, 21, 1, 6, 14, 5, 15, 20, 13, 2, 6, 17, 2, 15, 7, 11, 12, 16, 15, 17, 18, 21],
    [15, 21, 12, 11, 12, 2, 19, 3, 26, 25, 8, 5, 6, 11, 8, 9, 6, 22, 9, 11, 24, 16, 24],
    [14, 4, 12, 17, 25, 3, 7, 23, 18, 15, 25, 13, 27, 19, 18, 1, 13, 8, 3, 15, 1, 25, 23, 4],
    [12, 5, 26, 18, 15, 6, 21, 17, 20, 13, 27, 20, 17, 18, 25, 10, 2, 7, 18, 22, 23, 25, 7, 19, 20],
    [21, 10, 25, 21, 13, 23, 1, 7, 1, 16, 18, 21, 5, 17, 3, 27, 13, 6, 13, 5, 2, 22, 19, 18, 24, 8],
    [13, 8, 25, 21, 4, 18, 17, 8, 13, 7, 12, 11, 1, 23, 18, 5, 1, 22, 17, 24, 25, 20, 19, 1, 2, 15, 16],
]
NROW = len(ROWS)
CELL = [(r, i) for r in range(NROW) for i in range(r + 1)]
ID = {c: k for k, c in enumerate(CELL)}
NUM = [ROWS[r][i] for r, i in CELL]
NCELL = len(CELL)
ADJ = [[] for _ in range(NCELL)]
for k, (r, i) in enumerate(CELL):
    for c in ((r, i - 1), (r, i + 1), (r + 1, i), (r + 1, i + 1), (r - 1, i - 1), (r - 1, i)):
        if c in ID:
            ADJ[k].append(ID[c])
BOTTOM = [ID[(NROW - 1, i)] for i in range(NROW)]


def check():
    from collections import Counter
    cnt = Counter(NUM)
    bad = {n: c for n, c in cnt.items() if c != 14}
    print(f"cells={NCELL} sum={sum(NUM)} (expect {14 * sum(range(1, 28))})")
    if NCELL != 378 or bad:
        print(f"TRANSCRIPTION SUSPECT: numbers not x14: {sorted(bad.items())}  "
              f"missing numbers: {sorted(set(range(1, 28)) - set(cnt))}")
        return False
    print("transcription self-check OK: every number 1..27 appears exactly 14 times")
    return True


def solve(limit_nodes=60_000_000):
    """DFS over (cell, visited-number mask) with a reachability prune."""
    num_bit = [1 << (n - 1) for n in NUM]
    ALL = (1 << 27) - 1
    cells_of = {n: [k for k in range(NCELL) if NUM[k] == n] for n in range(1, 28)}
    sols = []
    nodes = 0
    dead = set()

    def reach_ok(cur, mask):
        """BFS from cur over cells with unvisited numbers; all remaining numbers
        must still be reachable, and so must the bottom row."""
        seen = {cur}
        stack = [cur]
        got = num_bit[cur]
        while stack:
            c = stack.pop()
            for d in ADJ[c]:
                if d not in seen and not (mask & num_bit[d]):
                    seen.add(d)
                    got |= num_bit[d]
                    stack.append(d)
        if (got | mask) != ALL:
            return False
        return any(b in seen for b in BOTTOM)

    def dfs(cur, mask, path):
        nonlocal nodes
        nodes += 1
        if nodes > limit_nodes:
            raise RuntimeError("node limit")
        if (cur, mask) in dead:
            return
        if mask == ALL:
            if cur in BOTTOM:
                sols.append(list(path))
            return
        if not reach_ok(cur, mask):
            dead.add((cur, mask))
            return
        moved = False
        for d in ADJ[cur]:
            if not (mask & num_bit[d]):
                moved = True
                path.append(d)
                dfs(d, mask | num_bit[d], path)
                path.pop()
        if not moved:
            dead.add((cur, mask))

    start = ID[(0, 0)]
    dfs(start, num_bit[start], [start])
    return sols, nodes


if __name__ == "__main__":
    ok = check()
    if not ok:
        print("WARNING: transcription failed its own checksum - answer is contingent on the grid")
    try:
        sols, nodes = solve()
    except RuntimeError as e:
        print(f"stopped: {e}")
        sys.exit(2)
    print(f"nodes={nodes}  solutions={len(sols)}")
    for s in sols[:5]:
        print("  " + " -> ".join(str(NUM[c]) for c in s))
    if sols:
        print("  cells: " + " -> ".join(f"r{CELL[c][0]+1}c{CELL[c][1]+1}" for c in sols[0]))
