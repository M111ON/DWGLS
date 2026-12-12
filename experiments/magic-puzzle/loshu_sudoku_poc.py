#!/usr/bin/env python3
"""
POC: Lo Shu (3x3 magic square) x Sudoku (9x9)
Checks the claims in the document, then generates + solves a puzzle.
"""
import random, itertools, sys

# ---------- 1. Lo Shu: the 8 variants ----------
BASE = [[4, 9, 2],
        [3, 5, 7],
        [8, 1, 6]]

def rot(g):  return [list(r) for r in zip(*g[::-1])]
def flip(g): return [r[::-1] for r in g]

def variants():
    out, g = [], BASE
    for _ in range(4):
        for h in (g, flip(g)):
            if h not in out:
                out.append(h)
        g = rot(g)
    return out

LOSHU = variants()
LINES = [[(r, c) for c in range(3)] for r in range(3)] + \
        [[(r, c) for r in range(3)] for c in range(3)] + \
        [[(i, i) for i in range(3)], [(i, 2 - i) for i in range(3)]]

def is_magic(g):
    return all(sum(g[r][c] for r, c in L) == 15 for L in LINES) and \
           sorted(x for r in g for x in r) == list(range(1, 10))

def check_claims():
    print("== Claims check ==")
    all_magic = [g for g in itertools.permutations(range(1, 10))
                 if is_magic([list(g[0:3]), list(g[3:6]), list(g[6:9])])]
    print(f"Magic squares from brute force : {len(all_magic)} (expect 8)")
    print(f"Generated variants (rot/flip)  : {len(LOSHU)} (expect 8)")
    assert len(all_magic) == len(LOSHU) == 8
    assert all(is_magic(g) for g in LOSHU)
    assert all(g[1][1] == 5 for g in LOSHU)
    assert all(g[r][c] % 2 == 0 for g in LOSHU for r, c in [(0,0),(0,2),(2,0),(2,2)])
    assert all(g[r][c] % 2 == 1 for g in LOSHU for r, c in [(0,1),(1,0),(1,2),(2,1)])
    assert all(g[0][0] + g[2][2] == 10 and g[0][2] + g[2][0] == 10 and
               g[0][1] + g[2][1] == 10 and g[1][0] + g[1][2] == 10 for g in LOSHU)
    print("center=5, corners even, edges odd, opposite pairs sum 10: OK")

    # max number of Lo Shu blocks: centers must not share a row/col
    best = 0
    for k in range(1, 10):
        for blocks in itertools.combinations(itertools.product(range(3), range(3)), k):
            rows = [3 * br + 1 for br, bc in blocks]
            cols = [3 * bc + 1 for br, bc in blocks]
            if len(set(rows)) == k and len(set(cols)) == k:
                best = max(best, k)
    perms = [p for p in itertools.permutations(range(3))]
    print(f"Max Lo Shu blocks in a 9x9 Sudoku: {best}")
    print(f"Valid placements of 3 blocks      : {len(perms)} (permutation matrices, "
          f"not only the 2 diagonals)")

# ---------- 2. Sudoku solver with Lo Shu constraint ----------
def peers_of(i):
    r, c = divmod(i, 9)
    s = set()
    for k in range(9):
        s.add(r * 9 + k); s.add(k * 9 + c)
    br, bc = r // 3 * 3, c // 3 * 3
    for dr in range(3):
        for dc in range(3):
            s.add((br + dr) * 9 + bc + dc)
    s.discard(i)
    return s

PEERS = [peers_of(i) for i in range(81)]

def loshu_domain(i):
    r, c = divmod(i, 9)
    lr, lc = r % 3, c % 3
    if (lr, lc) == (1, 1):          return {5}
    if lr != 1 and lc != 1:         return {2, 4, 6, 8}
    return {1, 3, 7, 9}

class Solver:
    def __init__(self, grid, loshu_blocks):
        self.g = list(grid)
        self.ls = set(loshu_blocks)           # {(br, bc)}
        self.base = []
        for i in range(81):
            r, c = divmod(i, 9)
            d = set(range(1, 10))
            if (r // 3, c // 3) in self.ls:
                d &= loshu_domain(i)
            self.base.append(d)

    def cands(self, i):
        r, c = divmod(i, 9)
        d = {v for v in self.base[i] if all(self.g[p] != v for p in PEERS[i])}
        if (r // 3, c // 3) in self.ls and d:
            br, bc = r // 3 * 3, c // 3 * 3
            lr, lc = r - br, c - bc
            ok = set()
            for v in d:
                good = True
                for L in LINES:
                    if (lr, lc) not in L:
                        continue
                    vals = [v if (a, b) == (lr, lc) else self.g[(br + a) * 9 + bc + b]
                            for a, b in L]
                    filled = [x for x in vals if x]
                    if len(filled) == 3 and sum(filled) != 15: good = False
                    if len(filled) == 2 and not 1 <= 15 - sum(filled) <= 9: good = False
                    if not good: break
                if good: ok.add(v)
            d = ok
        return d

    def solve(self, limit=2):
        sols = []
        def rec():
            if len(sols) >= limit: return
            best, bd = None, None
            for i in range(81):
                if self.g[i] == 0:
                    d = self.cands(i)
                    if not d: return
                    if bd is None or len(d) < len(bd):
                        best, bd = i, d
                        if len(d) == 1: break
            if best is None:
                sols.append(list(self.g)); return
            vs = list(bd); random.shuffle(vs)
            for v in vs:
                self.g[best] = v
                rec()
                self.g[best] = 0
                if len(sols) >= limit: return
        rec()
        return sols

# ---------- 3. Generate + puzzle ----------
def make_full(ls):
    return Solver([0] * 81, ls).solve(limit=1)[0]

def make_puzzle(sol, ls, target_clues=28):
    p = list(sol)
    idx = list(range(81)); random.shuffle(idx)
    clues = 81
    for i in idx:
        if clues <= target_clues: break
        keep = p[i]; p[i] = 0
        if len(Solver(p, ls).solve(limit=2)) != 1:
            p[i] = keep
        else:
            clues -= 1
    return p

def show(g, ls=()):
    for r in range(9):
        if r % 3 == 0 and r: print("------+-------+------")
        row = []
        for c in range(9):
            if c % 3 == 0 and c: row.append("|")
            row.append(str(g[r * 9 + c]) if g[r * 9 + c] else ".")
        print(" ".join(row))

def valid_sudoku(g):
    u = set(range(1, 10))
    return all({g[r*9+c] for c in range(9)} == u for r in range(9)) and \
           all({g[r*9+c] for r in range(9)} == u for c in range(9)) and \
           all({g[(br*3+r)*9+bc*3+c] for r in range(3) for c in range(3)} == u
               for br in range(3) for bc in range(3))

def main():
    random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
    check_claims()

    perm = random.choice(list(itertools.permutations(range(3))))
    ls = [(i, perm[i]) for i in range(3)]
    print(f"\n== Lo Shu blocks at (blockRow, blockCol): {ls} ==")

    sol = make_full(ls)
    assert valid_sudoku(sol)
    for br, bc in ls:
        blk = [[sol[(br*3+r)*9 + bc*3+c] for c in range(3)] for r in range(3)]
        assert is_magic(blk)
    print("Full grid (3 Lo Shu blocks, all magic + valid Sudoku):")
    show(sol)

    puz = make_puzzle(sol, ls)
    print(f"\nPuzzle ({sum(1 for x in puz if x)} clues, unique solution):")
    show(puz)

    res = Solver(puz, ls).solve(limit=2)
    assert len(res) == 1 and res[0] == sol
    print("\nSolver result: unique solution, matches. OK")

    # contrast: same clues WITHOUT the Lo Shu rule -> many solutions
    n = len(Solver(puz, []).solve(limit=50))
    print(f"Same clues without Lo Shu rule: {n}{'+' if n >= 50 else ''} solutions "
          f"(the Lo Shu constraint is what makes it unique)")

if __name__ == "__main__":
    main()
