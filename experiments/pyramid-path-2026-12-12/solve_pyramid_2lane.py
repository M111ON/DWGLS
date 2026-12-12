#!/usr/bin/env python3
"""Two-lane (meet-in-the-middle) solve of the pyramid, with an UNBALANCED split.

The top of the pyramid is one cell and the bottom is 27, so the two lanes do not
cost the same: lane F (from the top) is cheap per depth because a single start
prunes hard, lane B (from the bottom) is expensive because it starts from 27
cells. So give lane F the deeper half.

Lane F: DFS from the top, stop at KF cells, keep (cell, mask) -> [count, path].
Lane B: DFS from every bottom cell going up, stop at 28-KF cells, then look up the
ONE forward mask that can complete it:
    need = (ALL & ~mask_b) | bit(cell)     (union ALL, overlap exactly the meet cell)
"""
import sys
import solve_pyramid as S

ALL = (1 << 27) - 1
BIT = [1 << (n - 1) for n in S.NUM]
START = S.ID[(0, 0)]


def reach_ok(cur, mask):
    seen = {cur}
    stack = [cur]
    got = BIT[cur]
    while stack:
        c = stack.pop()
        for d in S.ADJ[c]:
            if d not in seen and not (mask & BIT[d]):
                seen.add(d)
                got |= BIT[d]
                stack.append(d)
    return (got | mask) == ALL


def forward(KF, cap=8_000_000):
    table = {}
    nodes = 0
    full = False

    def dfs(c, mask, path):
        nonlocal nodes, full
        nodes += 1
        if len(path) == KF:
            e = table.setdefault((c, mask), [0, tuple(path)])
            e[0] += 1
            return
        if not reach_ok(c, mask):
            return
        for d in S.ADJ[c]:
            if not mask & BIT[d]:
                path.append(d)
                dfs(d, mask | BIT[d], path)
                path.pop()

    dfs(START, BIT[START], [START])
    return table, nodes


def backward(table, KB):
    total = 0
    paths = set()
    nodes = 0

    def dfs(c, mask, path):
        nonlocal total, nodes
        nodes += 1
        if len(path) == KB:
            e = table.get((c, (ALL & ~mask) | BIT[c]))
            if e:
                total += e[0]
                for _ in range(e[0]):
                    paths.add(tuple(e[1])[:-1] + tuple(reversed(path)))
            return
        if not reach_ok(c, mask):
            return
        for d in S.ADJ[c]:
            if not mask & BIT[d]:
                path.append(d)
                dfs(d, mask | BIT[d], path)
                path.pop()

    for b in S.BOTTOM:
        dfs(b, BIT[b], [b])
    return total, paths, nodes


if __name__ == "__main__":
    splits = [int(a) for a in sys.argv[1:]] or [16, 18, 20, 22]
    for KF in splits:
        KB = 28 - KF
        f, nf = forward(KF)
        tot, paths, nb = backward(f, KB)
        print(f"KF={KF} KB={KB}: F states={len(f):>8} F nodes={nf:>9}  B nodes={nb:>9}  "
              f"total={nf + nb:>9}  solutions={tot}  distinct={len(paths)}")
        for p in sorted(paths)[:1]:
            print("   " + " -> ".join(str(S.NUM[c]) for c in p))
