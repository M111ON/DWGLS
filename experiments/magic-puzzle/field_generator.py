#!/usr/bin/env python3
"""
Generate + verify the three designs for the 20736 field:
  A: Sudoku order-12      144x144, symbols 1..144, 12x12 blocks
  B: A + antipodal rule   cell (r,c) and (143-r,143-c) hold symbols summing to 145
  C: Latin rectangle      128x162, symbols 1..162, each row uses all 162
Usage: python3 field_generator.py [seed]
Writes: sudoku144_A.csv, sudoku144_B_antipodal.csv, latin128x162_C.csv
"""
import random, sys, csv

M = 12
N = M * M  # 144


# ---------- verification ----------
def check_sudoku(g, m=M):
    n = m * m
    u = set(range(1, n + 1))
    ok_rows = all(set(g[r]) == u for r in range(n))
    ok_cols = all({g[r][c] for r in range(n)} == u for c in range(n))
    ok_blks = all({g[br * m + i][bc * m + j] for i in range(m) for j in range(m)} == u
                  for br in range(m) for bc in range(m))
    return ok_rows, ok_cols, ok_blks


def check_antipodal(g, total=N + 1):
    n = len(g)
    return all(g[r][c] + g[n - 1 - r][n - 1 - c] == total
               for r in range(n) for c in range(n))


def check_latin_rect(g, n_sym):
    u = set(range(1, n_sym + 1))
    rows_ok = all(set(row) == u for row in g)
    cols_ok = all(len({g[r][c] for r in range(len(g))}) == len(g)
                  for c in range(len(g[0])))
    return rows_ok, cols_ok


# ---------- A: Sudoku order 12 ----------
def build_A(rng):
    # base pattern: symbol = 12*(r%12) + r//12 + c  (mod 144)
    g = [[(M * (r % M) + r // M + c) % N for c in range(N)] for r in range(N)]
    # Sudoku-preserving shuffles: bands, rows-in-band, stacks, cols-in-stack, symbols
    def perm_idx():
        bands = list(range(M)); rng.shuffle(bands)
        out = []
        for b in bands:
            inner = list(range(M)); rng.shuffle(inner)
            out += [b * M + i for i in inner]
        return out
    rp, cp = perm_idx(), perm_idx()
    sp = list(range(1, N + 1)); rng.shuffle(sp)
    return [[sp[g[rp[r]][cp[c]]] for c in range(N)] for r in range(N)]


# ---------- B: Sudoku + antipodal (complement) rule ----------
def build_B(rng):
    # digits: r=12*r1+r2, c=12*c1+c2 ; symbol digits a=(r2+c1+c2)%12, b=(r1+c2)%12
    base = [[0] * N for _ in range(N)]
    for r in range(N):
        r1, r2 = divmod(r, M)
        for c in range(N):
            c1, c2 = divmod(c, M)
            a = (r2 + c1 + c2) % M
            b = (r1 + c2) % M
            base[r][c] = M * a + b
    # antipodal map on symbols: (a,b) -> (9-a, 10-b)  (no fixed points: 9 is odd)
    def anti(s):
        a, b = divmod(s, M)
        return M * ((9 - a) % M) + (10 - b) % M
    assert all(anti(s) != s for s in range(N))
    # relabel so antipodal pairs become (p, 145-p) in 1..144
    label, pairs = {}, []
    for s in range(N):
        if s not in label:
            pairs.append((s, anti(s)))
            label[s] = None
            label[anti(s)] = None
    rng.shuffle(pairs)
    for p, (s, t) in enumerate(pairs, start=1):
        if rng.random() < 0.5:
            s, t = t, s
        label[s], label[t] = p, N + 1 - p
    return [[label[base[r][c]] for c in range(N)] for r in range(N)]


# ---------- C: Latin rectangle 128 x 162 ----------
def build_C(rng, rows=128, n_sym=162):
    cyc = [[(r + c) % n_sym for c in range(n_sym)] for r in range(n_sym)]
    pick = rng.sample(range(n_sym), rows)          # any 128 of the 162 cyclic rows
    cp = list(range(n_sym)); rng.shuffle(cp)
    sp = list(range(1, n_sym + 1)); rng.shuffle(sp)
    return [[sp[cyc[r][cp[c]]] for c in range(n_sym)] for r in pick]


def save(g, name):
    with open(name, "w", newline="") as f:
        csv.writer(f).writerows(g)


def corner(g, k=12):
    return "\n".join(" ".join(f"{x:3d}" for x in row[:k]) for row in g[:k])


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 20736
    rng = random.Random(seed)

    A = build_A(rng)
    rA, cA, bA = check_sudoku(A)
    print(f"[A] 144x144 Sudoku   rows={rA} cols={cA} blocks={bA}  antipodal={check_antipodal(A)}")
    assert rA and cA and bA
    save(A, "sudoku144_A.csv")

    B = build_B(rng)
    rB, cB, bB = check_sudoku(B)
    anti = check_antipodal(B)
    print(f"[B] 144x144 + antipodal  rows={rB} cols={cB} blocks={bB}  antipodal(sum=145)={anti}")
    assert rB and cB and bB and anti
    save(B, "sudoku144_B_antipodal.csv")

    C = build_C(rng)
    rC, cC = check_latin_rect(C, 162)
    print(f"[C] {len(C)}x{len(C[0])} Latin rectangle  rows_have_all_162={rC} cols_distinct={cC}")
    assert rC and cC
    save(C, "latin128x162_C.csv")

    print("\nA corner (12x12):\n" + corner(A))
    print("\nB corner (12x12):\n" + corner(B))
    print("\nC corner (12x12):\n" + corner(C))
    print("\nB check: cell(0,0) + cell(143,143) =", B[0][0] + B[143][143])


if __name__ == "__main__":
    main()
