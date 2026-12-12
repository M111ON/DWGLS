#!/usr/bin/env python3
"""
Construct + independently verify most-perfect magic squares (orders 4,12,36,144).
"""
from __future__ import annotations
import csv
import sys
from pathlib import Path
from typing import List

Grid = List[List[int]]


def magic_constant(n: int) -> int:
    return n * (n * n + 1) // 2


def two_by_two_torus_sum_target(n: int) -> int:
    return 2 * (n * n + 1)


def construct_most_perfect_example_n4() -> Grid:
    return [
        [1, 8, 13, 12],
        [14, 11, 2, 7],
        [4, 5, 16, 9],
        [15, 10, 3, 6],
    ]


def construct_attempt_v1(n: int) -> Grid:
    # Attempt A (known-bad in general?) - try anyway, verifier decides
    if n % 4 != 0:
        raise ValueError("n must be divisible by 4")
    M = [[0] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            val = 1 + n * (r % 4) + (c % 4) + (n * n // 4) * (((r // 4) + (c // 4)) % 2)
            M[r][c] = val
    return M


def verify_most_perfect(grid: Grid) -> dict:
    n = len(grid)
    if n == 0 or any(len(row) != n for row in grid):
        return {"ok": False, "error": "not_square"}
    M = magic_constant(n)
    t2 = two_by_two_torus_sum_target(n)
    expected_set = set(range(1, n * n + 1))

    report = {
        "n": n,
        "M": M,
        "two_by_two_target": t2,
        "values_ok": False,
        "rows_ok": False,
        "cols_ok": False,
        "bdiag_ok": False,
        "bdiag_slope2_ok": False,
        "blocks2x2_ok": False,
        "antipodal_all_equal_to_n2plus1": None,
        "counts": {},
        "failures": [],
    }

    # 1) values
    flat = []
    for i in range(n):
        for j in range(n):
            flat.append(grid[i][j])
    if set(flat) != expected_set:
        missing = sorted(list(expected_set - set(flat)))
        report["failures"].append("values_not_permutation_1..n^2")
        report["values_ok"] = False
        report["counts"]["missing_count"] = len(missing)
    else:
        report["values_ok"] = True

    # 2) rows
    row_bad = 0
    for i in range(n):
        ssum = sum(grid[i][j] for j in range(n))
        if ssum != M:
            row_bad += 1
            if len(report["failures"]) < 20:
                report["failures"].append(f"row{i}:sum={ssum}!=M")
    report["counts"]["rows_checked"] = n
    report["counts"]["rows_bad"] = row_bad
    report["rows_ok"] = row_bad == 0

    # 3) cols
    col_bad = 0
    for j in range(n):
        ssum = sum(grid[i][j] for i in range(n))
        if ssum != M:
            col_bad += 1
            if len(report["failures"]) < 20:
                report["failures"].append(f"col{j}:sum={ssum}!=M")
    report["counts"]["cols_checked"] = n
    report["counts"]["cols_bad"] = col_bad
    report["cols_ok"] = col_bad == 0

    # 4a) broken diagonals slope -1: (d-k)%n,k
    b1_bad = 0
    for d in range(n):
        ssum = 0
        for k in range(n):
            ssum += grid[(d - k) % n][k]
        if ssum != M:
            b1_bad += 1
            if len(report["failures"]) < 20:
                report["failures"].append(f"bdiag_slope-1_d{d}:sum={ssum}!=M")
    report["counts"]["bdiag_slope_minus1_checked"] = n
    report["counts"]["bdiag_slope_minus1_bad"] = b1_bad
    report["bdiag_ok"] = b1_bad == 0

    # 4b) slope +1: (d+k)%n,k
    b2_bad = 0
    for d in range(n):
        ssum = 0
        for k in range(n):
            ssum += grid[(d + k) % n][k]
        if ssum != M:
            b2_bad += 1
            if len(report["failures"]) < 20:
                report["failures"].append(f"bdiag_slope+1_d{d}:sum={ssum}!=M")
    report["counts"]["bdiag_slope_plus1_checked"] = n
    report["counts"]["bdiag_slope_plus1_bad"] = b2_bad
    report["bdiag_slope2_ok"] = b2_bad == 0

    # 5) torus 2x2 blocks
    b2x2_bad = 0
    blocks_checked = n * n
    for r in range(n):
        for c in range(n):
            ssum = (
                grid[r % n][c % n]
                + grid[r % n][(c + 1) % n]
                + grid[(r + 1) % n][c % n]
                + grid[(r + 1) % n][(c + 1) % n]
            )
            if ssum != t2:
                b2x2_bad += 1
                if len(report["failures"]) < 20:
                    report["failures"].append(f"2x2({r},{c}):sum={ssum}!=T2")
    report["counts"]["torus_2x2_blocks_checked"] = blocks_checked
    report["counts"]["torus_2x2_blocks_bad"] = b2x2_bad
    report["blocks2x2_ok"] = b2x2_bad == 0

    # 6) antipodal pairs
    antip_target = n * n + 1
    seen = set()
    antip_bad = 0
    antip_vals = set()
    for r in range(n):
        for c in range(n):
            rr = n - 1 - r
            cc = n - 1 - c
            key = tuple(sorted([(r, c), (rr, cc)]))
            if key in seen:
                continue
            seen.add(key)
            ssum = grid[r][c] + grid[rr][cc]
            antip_vals.add(ssum)
            if ssum != antip_target:
                antip_bad += 1
    report["counts"]["antipodal_pairs_checked"] = len(seen)
    report["counts"]["antipodal_pairs_bad"] = antip_bad
    report["antipodal_all_equal_to_n2plus1"] = antip_bad == 0
    report["antipodal_distinct_sums_sample"] = sorted(list(antip_vals))[:10]

    report["ok"] = (
        report["values_ok"]
        and report["rows_ok"]
        and report["cols_ok"]
        and report["bdiag_ok"]
        and report["bdiag_slope2_ok"]
        and report["blocks2x2_ok"]
    )
    return report


def save_csv(grid: Grid, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for row in grid:
            w.writerow(row)


def main():
    out_dir = Path(__file__).resolve().parent
    results = []
    for n in [4, 12, 36, 144]:
        print("=" * 70)
        print(f"n = {n}")
        M_exp = magic_constant(n)
        T2_exp = two_by_two_torus_sum_target(n)
        print(f"Expected (computed by verifier targets later, shown here for reference): M={M_exp}, 2x2 torus sum target={T2_exp}")
        if n == 4:
            grid = construct_most_perfect_example_n4()
            cname = "construct_most_perfect_example_n4 (known example)"
        else:
            grid = construct_attempt_v1(n)
            cname = "construct_attempt_v1"
        rep = verify_most_perfect(grid)
        rep["constructor"] = cname
        results.append((n, cname, rep))
        print(f"Constructor: {cname}")
        print(f"Verifier ok: {rep['ok']}")
        print(f"  values_ok={rep['values_ok']} rows_ok={rep['rows_ok']} cols_ok={rep['cols_ok']} "
              f"bdiag_slope-1_ok={rep['bdiag_ok']} bdiag_slope+1_ok={rep['bdiag_slope2_ok']} blocks2x2_ok={rep['blocks2x2_ok']}")
        print(f"  counts: {rep['counts']}")
        print(f"  M (from verifier)={rep['M']}  two_by_two_target(from verifier)={rep['two_by_two_target']}")
        print(f"  antipodal_all_equal_to_n2plus1={rep['antipodal_all_equal_to_n2plus1']} "
              f"(distinct sums sample={rep.get('antipodal_distinct_sums_sample')})")
        if rep["failures"]:
            print(f"  failures (up to 20 shown): {rep['failures']}")
        if n == 144 and rep["ok"]:
            csv_path = out_dir / "most_perfect_n144.csv"
            save_csv(grid, csv_path)
            print(f"Saved CSV: {csv_path}")
        elif n == 144 and not rep["ok"]:
            print("NOT saving n=144 CSV because verification failed.")
    print("=" * 70)
    print("SUMMARY:")
    for n, cname, rep in results:
        status = "PASS" if rep["ok"] else "FAIL"
        print(f"  n={n}: {status} (constructor={cname})")
    if any(not rep["ok"] for _, _, rep in results):
        sys.exit(2)


if __name__ == "__main__":
    main()
