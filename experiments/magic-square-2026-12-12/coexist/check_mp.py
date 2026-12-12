#!/usr/bin/env python3
"""
Most-perfect + invariant checks (torus). Definitions per task:
- most-perfect (n%4==0): permutation of 1..n^2, all torus rows/cols/broken diagonals sum to M=n(n^2+1)/2,
  and all torus 2x2 blocks sum to 2*(n^2+1).
"""
import random

def magic_const(n: int) -> int:
    return n * (n * n + 1) // 2


def is_permutation_1_to_n2(M):
    n = len(M)
    if any(len(row) != n for row in M):
        return False
    seen = set()
    for r in range(n):
        for c in range(n):
            v = M[r][c]
            if v < 1 or v > n * n:
                return False
            seen.add(v)
    return len(seen) == n * n


def check_most_perfect(M):
    n = len(M)
    if n % 4 != 0:
        return False, "n not divisible by 4"
    if not is_permutation_1_to_n2(M):
        return False, "not permutation of 1..n^2"
    mc = magic_const(n)
    # rows
    for r in range(n):
        if sum(M[r][c] for c in range(n)) != mc:
            return False, f"row {r} bad sum {sum(M[r][c] for c in range(n))} != {mc}"
    # cols
    for c in range(n):
        if sum(M[r][c] for r in range(n)) != mc:
            return False, f"col {c} bad sum {sum(M[r][c] for r in range(n))} != {mc}"
    # broken diagonals dir1: (r, (r+d)%n)
    for d in range(n):
        s = sum(M[r][(r + d) % n] for r in range(n))
        if s != mc:
            return False, f"broken diag +d={d} bad sum {s} != {mc}"
    # broken diagonals dir2: (r, (d-r)%n)
    for d in range(n):
        s = sum(M[r][(d - r) % n] for r in range(n))
        if s != mc:
            return False, f"broken diag -d={d} bad sum {s} != {mc}"
    # torus 2x2
    target2 = 2 * (n * n + 1)
    for r in range(n):
        for c in range(n):
            s = (
                M[r][c]
                + M[r][(c + 1) % n]
                + M[(r + 1) % n][c]
                + M[(r + 1) % n][(c + 1) % n]
            )
            if s != target2:
                return False, f"2x2 top-left? no: cell ({r},{c}) gives sum {s} != {target2}"
    return True, "ok"
