import itertools

D = [[16, 3, 2, 13],
     [5, 10, 11, 8],
     [9, 6, 7, 12],
     [4, 15, 14, 1]]
cells = [(r, c) for r in range(4) for c in range(4)]
val = {p: D[p[0]][p[1]] for p in cells}

quads = [q for q in itertools.combinations(cells, 4) if sum(val[p] for p in q) == 34]
print(f"4-cell subsets summing to 34: {len(quads)} of C(16,4)={len(list(itertools.combinations(cells,4)))}")

# the three schemas the owner quoted
ex = {
    "schema 1 blue (corners)": [(0, 0), (0, 3), (3, 0), (3, 3)],
    "schema 1 red (centre 2x2)": [(1, 1), (1, 2), (2, 1), (2, 2)],
    "schema 7 blue": None, "schema 7 red": None,
    "schema 16 blue": None, "schema 16 red": None,
}
# locate quoted value sets instead of coordinates
quoted = {
    "schema 1 blue": {16, 13, 1, 4},
    "schema 1 red": {10, 11, 7, 6},
    "schema 7 blue": {3, 12, 14, 5},
    "schema 7 red": {2, 8, 15, 9},
    "schema 16 blue": {3, 8, 14, 9},
    "schema 16 red": {2, 12, 15, 5},
}
for name, s in quoted.items():
    pos = {p for p, v in val.items() if v in s}
    print(f"{name}: values {sorted(s)} -> sum {sum(s)}; cells {sorted(pos)}; all values exist: {sorted(val[p] for p in pos) == sorted(s)}")
