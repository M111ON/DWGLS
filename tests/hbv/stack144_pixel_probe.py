"""stack144 as 4-color pixels: seed=n (0..143) -> 4 base-4 digits -> 4 pixels.
Digit -> color: 0=white, 1=black, 2=red, 3=blue.
Renders one row per seed, then decodes by reading the pixel colors back.
4 pixels x 4 colors = 256 patterns; valid seeds use 144 of them.
"""
from PIL import Image

COLORS = {0: (255, 255, 255), 1: (17, 17, 17), 2: (229, 57, 53), 3: (30, 136, 229)}
REV = {v: k for k, v in COLORS.items()}
SCALE = 20

def encode(n):
    return [(n // (4 ** i)) % 4 for i in (3, 2, 1, 0)]

img = Image.new("RGB", (4 * SCALE, 144 * SCALE), (255, 255, 255))
px = img.load()
for n in range(144):
    for j, d in enumerate(encode(n)):
        c = COLORS[d]
        for y in range(SCALE):
            for x in range(SCALE):
                px[j * SCALE + x, n * SCALE + y] = c
img.save("stack144_seeds.png")

# decode back purely from pixel colors (center pixel of each cell)
bad = 0
for n in range(144):
    digits = []
    for j in range(4):
        rgb = img.getpixel((j * SCALE + SCALE // 2, n * SCALE + SCALE // 2))
        digits.append(REV[rgb])
    v = 0
    for d in digits:
        v = v * 4 + d
    if v != n:
        bad += 1
print(f"seeds rendered: 144 rows x 4 pixels (4 colors)")
print(f"decode-from-colors mismatches: {bad}")
print(f"patterns total 4^4=256, valid seeds 144, unused patterns {256-144}")
for n in (57, 137, 143):
    d = encode(n)
    names = ["white", "black", "red", "blue"]
    print(f"seed {n}: digits {d} -> pixels {[names[x] for x in d]}")
print("saved: stack144_seeds.png")
