#!/usr/bin/env python3
from check_mp import check_most_perfect


def kis_affine(n, a, b):
    # M[r][c] = ((r*n + c)*a + b) mod (n*n) + 1
    M = [[0] * n for _ in range(n)]
    total = n * n
    for r in range(n):
        for c in range(n):
            x = r * n + c
            v = ((x * a + b) % total) + 1
            M[r][c] = v
    return M


if __name__ == "__main__":
    for n in [4, 8, 12]:
        # try a=37,b=0
        M = kis_affine(n, 37, 0)
        ok, msg = check_most_perfect(M)
        flat = [M[r][c] for r in range(n) for c in range(n)]
        isperm = len(set(flat)) == n * n and min(flat) == 1 and max(flat) == n * n
        print(f"n={n} a=37,b=0 mp={ok} {msg}")
        print(f"  is permutation 1..n^2? {isperm}")
        if isperm and not ok:
            print("  (so permutation but not most-perfect)")
