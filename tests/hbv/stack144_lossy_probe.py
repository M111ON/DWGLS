"""Lossy test for stack144 pixel seeds: JPEG vs lossless, 2 scales.
Decode = nearest of the 4 seed colors at each pixel center.
"""
import io
from PIL import Image

COLORS = {0: (255, 255, 255), 1: (17, 17, 17), 2: (229, 57, 53), 3: (30, 136, 229)}

def encode(n):
    return [(n // (4 ** i)) % 4 for i in (3, 2, 1, 0)]

def render(scale):
    img = Image.new("RGB", (4 * scale, 144 * scale))
    px = img.load()
    for n in range(144):
        for j, d in enumerate(encode(n)):
            c = COLORS[d]
            for y in range(scale):
                for x in range(scale):
                    px[j * scale + x, n * scale + y] = c
    return img

def nearest(rgb):
    return min(COLORS, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, COLORS[k])))

def test(img, scale, label):
    bad_seeds = bad_px = 0
    for n in range(144):
        ok = True
        for j in range(4):
            rgb = img.getpixel((j * scale + scale // 2, n * scale + scale // 2))
            if nearest(rgb) != encode(n)[j]:
                bad_px += 1; ok = False
        if not ok:
            bad_seeds += 1
    print(f"{label}: bad_seeds={bad_seeds}/144 bad_pixels={bad_px}/576")

for scale in (20, 1):
    base = render(scale)
    test(base, scale, f"scale{scale} lossless(PNG)")
    for q in (95, 85, 75, 50):
        buf = io.BytesIO(); base.save(buf, "JPEG", quality=q)
        buf.seek(0)
        test(Image.open(buf).convert("RGB"), scale, f"scale{scale} JPEG q{q}")
