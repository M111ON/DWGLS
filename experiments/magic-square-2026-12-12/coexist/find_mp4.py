#!/usr/bin/env python3
from check_mp import check_most_perfect
from check_extra import antipodal_ok


def main():
    examples = [
        # Example 1
        [[1, 8, 13, 12], [14, 11, 2, 7], [4, 5, 16, 9], [15, 10, 3, 6]],
        # Example 2 (try a common associative pandiagonal? maybe not most-perfect)
        [[1, 15, 14, 4], [12, 6, 7, 9], [8, 10, 11, 5], [13, 3, 2, 16]],
    ]
    for i, M in enumerate(examples):
        ok, msg = check_most_perfect(M)
        print(f"=== ex{i} mp={ok} {msg} ===")
        ap, apmsg = antipodal_ok(M)
        print("antipodal:", ap)


if __name__ == "__main__":
    main()
