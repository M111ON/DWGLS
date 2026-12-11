import itertools
from collections import Counter

for n in (3, 4):
    pts = [(r, c) for r in range(n) for c in range(n)]
    cnt = Counter()
    for a, b, c in itertools.combinations(pts, 3):
        d = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))
        cnt[d] += 1
    tot = sum(cnt.values())
    deg = cnt.get(0, 0)
    print(f"n={n}: points={len(pts)} triples={tot} degenerate(collinear)={deg}")
    print("  doubled-area : triples")
    for k in sorted(cnt):
        if k:
            print(f"  {k:2d} ({k/2:4.1f}) : {cnt[k]:4d}")
    # ambiguity: for each area, how many triples share it
    vals = sorted(k for k in cnt if k)
    print(f"  distinct areas = {len(vals)} ; max triples per area = {max(cnt[k] for k in vals)}")
