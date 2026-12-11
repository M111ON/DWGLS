"""Sankaku variant that CAN depend on the Latin values: the 3 values seen as
points (i, v_i), i = 0,1,2, so doubled area = |v1 - 2 v2 + v3| (0 iff an AP).
Compare its separation power on Latin squares with Futoshiki <,>."""
import itertools


def latin(n):
    g = [[-1] * n for _ in range(n)]

    def rec(r, c):
        if r == n:
            yield [row[:] for row in g]
            return
        nr, nc = (r, c + 1) if c + 1 < n else (r + 1, 0)
        for v in range(n):
            if v in g[r][:c] or any(g[i][c] == v for i in range(r)):
                continue
            g[r][c] = v
            yield from rec(nr, nc)
            g[r][c] = -1

    yield from rec(0, 0)


for n in (3, 4):
    LS = list(latin(n))
    printed = set()
    for tag, sig in (
        ("futoshiki <,>", lambda L: tuple(
            [L[r][c] < L[r][c + 1] for r in range(n) for c in range(n) if c + 1 < n]
            + [L[r][c] < L[r + 1][c] for r in range(n) for c in range(n) if r + 1 < n])),
        ("sankaku AP", lambda L: tuple(
            abs(v[0] - 2 * v[1] + v[2])
            for t in itertools.combinations(range(n * n), 3)
            for v in [[L[x // n][x % n] for x in t]])),
    ):
        classes = {}
        for L in LS:
            classes.setdefault(sig(L), []).append(L)
        tied = sum(len(g) for g in classes.values() if len(g) > 1)
        print(f"n={n} {tag:14s}: {len(LS)} squares -> {len(classes)} signature classes, {tied} squares tied with another")
    # greedy sign count for the AP sign
    cells = list(range(n * n))
    signs = []
    for t in itertools.combinations(cells, 3):
        for A in range(0, 2 * n):
            m = 0
            for i, L in enumerate(LS):
                v = [L[x // n][x % n] for x in t]
                if abs(v[0] - 2 * v[1] + v[2]) == A:
                    m |= 1 << i
            if m and m != (1 << len(LS)) - 1:
                signs.append(m)
    full = (1 << len(LS)) - 1
    best = None
    for s in sorted(set(signs), key=lambda m: -m.bit_count())[:8]:
        cur, used = s, 1
        while cur != full and used < 15:
            nxt = max((m for m in signs if (m & cur) == cur and m != cur),
                      key=lambda m: m.bit_count(), default=None)
            if not nxt:
                break
            cur, used = nxt, used + 1
        if best is None or used < best[0]:
            best = (used, cur.bit_count())
    print(f"n={n} sankaku AP greedy: min signs {best[0]} -> {best[1]} square(s) left")
