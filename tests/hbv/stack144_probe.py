"""stack144 probe: one 144-cell layer recorded as seed=n in 4 stacked base-4 digits.

Rule (owner, 2026-12-28): seed == n (0..143); store as fixed-length 4 base-4
digits [d1][d2][d3][d4], each 0..3. Decode: n = ((d1*4+d2)*4+d3)*4+d4.
4^4 = 256 leaves; leaves with value >= 144 are unused (112 waste).
"""

def encode(n):
    assert 0 <= n < 144, n
    return [(n // (4 ** i)) % 4 for i in (3, 2, 1, 0)]

def decode(d):
    v = 0
    for x in d:
        v = v * 4 + x
    return v

# round-trip over the whole layer
assert all(decode(encode(n)) == n for n in range(144)), "round-trip failed"

# bijection onto first 144 of 256 stacked paths
paths = {tuple(encode(n)) for n in range(144)}
assert len(paths) == 144

print("seed=n, 4 stacked base-4 digits, layer=144 cells")
print("round-trip 0..143: PASS (144/144), unique paths: 144/144")
print()
print("examples (seed -> stacked digits -> binary pairs):")
for n in (0, 57, 137, 143):
    d = encode(n)
    bits = " ".join(f"{x:02b}" for x in d)
    print(f"  seed {n:3d} -> [{d[0]}][{d[1]}][{d[2]}][{d[3]}]  {bits}")

print()
print("tree, first 2 levels (each node = one base-4 digit; leaf count in 144-layer):")
for a in range(4):
    row = []
    for b in range(4):
        cnt = sum(1 for n in range(144) if encode(n)[0] == a and encode(n)[1] == b)
        row.append(f"{a}{b}:{cnt:2d}")
    print("  " + "  ".join(row))
print("leaves used 144/256, waste 112 (values >= 144)")
