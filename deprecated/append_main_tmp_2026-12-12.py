import pathlib

p = pathlib.Path(r'I:\DWGLS-native-fs\experiments\magic-square-2026-12-12\construct\make_most_perfect.py')
s = p.read_text(encoding='utf-8')
main_code = r"""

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
"""
p.write_text(s + main_code, encoding='utf-8')
print('done')
