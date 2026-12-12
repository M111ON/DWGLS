#!/usr/bin/env python3
"""Exhaustive search for most-perfect 4x4 squares and check invariants."""
from check_mp import check_most_perfect
from check_extra import antipodal_ok, lo_shu_local_ok, sudoku_block_ok


def print_mat(M):
    for r in range(len(M)):
        print(" ".join(f"{M[r][c]:2d}" for c in range(len(M))))
    print()


if __name__ == "__main__":
    # Known example
    M = [
        [1, 8, 13, 12],
        [14, 11, 2, 7],
        [4, 5, 16, 9],
        [15, 10, 3, 6],
    ]
    ok, msg = check_most_perfect(M)
    print("example ok?", ok, msg)
    print_mat(M)
    print("antipodal:", antipodal_ok(M))
    print("lo_shu_local_3x3 (torus windows):", lo_shu_local_ok(M))
    print("sudoku block 2x2 (b1*b2=4), interp1={1..4} per block?:", sudoku_block_ok(M, 2, 2))
    print("sudoku block 1x4:", sudoku_block_ok(M, 1, 4))
    print("sudoku block 4x1:", sudoku_block_ok(M, 4, 1))
