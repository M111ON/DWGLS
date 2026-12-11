"""3 orthogonal projections of a 10x10x10 set: how ambiguous is the reverse?
Sample random k-point sets, group by their (xy, xz, yz) projections, and by
(xy, xz, yz, diagonal (x+y,z)) - a redundant 4th view."""
import random
from collections import defaultdict

rng = random.Random(20736)
GRID = [(x, y, z) for x in range(10) for y in range(10) for z in range(10)]


def views(S, extra):
    sig = [frozenset((p[0], p[1]) for p in S),
           frozenset((p[0], p[2]) for p in S),
           frozenset((p[1], p[2]) for p in S)]
    if extra:
        sig.append(frozenset((p[0] + p[1], p[2]) for p in S))
    return tuple(sig)


print(" k  | 3 views: sets sharing a signature | 4 views (diag): sharing")
for k in (3, 10, 30, 100):
    g3, g4 = defaultdict(int), defaultdict(int)
    for _ in range(2000):
        S = rng.sample(GRID, k)
        g3[views(S, False)] += 1
        g4[views(S, True)] += 1
    amb3 = 1 - len(g3) / 2000
    amb4 = 1 - len(g4) / 2000
    print(f"{k:3d} | {amb3:34.3f} | {amb4:.3f}")

# explicit switching component: the two parity classes of a 2x2x2 box
A = {(0, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 0)}
B = {(1, 1, 1), (1, 0, 0), (0, 1, 0), (0, 0, 1)}
print("\nswitching example A vs B (2x2x2 parity classes):")
print("  A != B:", A != B)
print("  3 projections equal:", views(A, False) == views(B, False))
print("  4th diagonal view separates:", views(A, True) != views(B, True))
