#!/usr/bin/env python3
"""Extra invariant checks."""
import itertools

def antipodal_ok(M):
    n = len(M)
    target = n * n + 1
    for r in range(n):
        for c in range(n):
            if M[r][c] + M[(n-1-r)][(n-1-c)] != target:
                return False, (r,c,M[r][c],M[(n-1-r)][(n-1-c)],target)
    return True, "ok"


def sudoku_block_ok(M, b1, b2):
    """Each b1xb2 block (tiled, non-overlapping, covering grid) contains all numbers 1..(b1*b2)? 
    Interpretation A: contains all values {1..n_block} where n_block=b1*b2 — i.e. forms a set {1..n_block} in that block.
    But M is permutation of 1..n^2. So probably means contains each of {1..b1*b2} exactly once? No, placed once total.
    Alternative interpretation B (common in some puzzles): the block is a 'region' and must contain all symbols 1..(b1*b2) — impossible if from 1..n^2.
    Alternative interpretation C: check Latin-square-like by value classes? Or perhaps the task means the block has all n 'symbol slots' filled with the n symbols of that block set — maybe each block contains exactly the numbers {k*n_block+1 .. (k+1)*n_block} for some k? Let's test carefully.
    But let's also try: 'contains all n symbols' where symbols are 1..n (the order). So each block of n cells has a permutation of 1..n? No.
    I'll try a few interpretations and document."""
    n = len(M)
    if n % b1 != 0 or n % b2 != 0:
        return False, "grid not divisible by block"
    nblock = b1 * b2
    # Interpretation 1: in each block, the multiset of values is exactly {1..nblock} in some order? i.e. the block contains numbers 1..nblock
    for br in range(0, n, b1):
        for bc in range(0, n, b2):
            vals = []
            for i in range(b1):
                for j in range(b2):
                    vals.append(M[br+i][bc+j])
            if set(vals) != set(range(1, nblock+1)):
                return False, ("interp1", br, bc, sorted(vals)[:10])
    return True, "interp1: each block is exactly {1..n_block}"


def lo_shu_local_ok(M):
    """Every 3x3 torus window is a magic square: all 8 lines (3 rows,3 cols,2 diags) same sum."""
    n = len(M)
    for r0 in range(n):
        for c0 in range(n):
            # 3x3 window starting at (r0,c0) torus
            vals = [[M[(r0+i)%n][(c0+j)%n] for j in range(3)] for i in range(3)]
            # compute sums
            rs = [sum(vals[i][j] for j in range(3)) for i in range(3)]
            cs = [sum(vals[i][j] for i in range(3)) for j in range(3)]
            d1 = sum(vals[i][i] for i in range(3))
            d2 = sum(vals[i][2-i] for i in range(3))
            alls = rs + cs + [d1, d2]
            if len(set(alls)) != 1:
                return False, (r0,c0,alls)
    return True, "ok"
