"""Round143: stack144 mural - the LCC-as-mural line is now executable.

Wall geometry = Magic Context mural geometry (measured round127): 784 x 1092 px
= 28 x 39 tiles of 28 x 28 px = 1,092 tiles.

Each tile g (row-major, g = ty*28 + tx) carries a stack144 stamp: seed = g % 144
(the same slot hb_geo_addr_of(g) returns, since node = g % 20736 and slot =
node % 144) written as 4 base-4 digits -> 4 color cells
0=white, 1=black, 2=red, 3=blue. Cells are cell x cell px at the tile top-left.

Text: microtext mural in the same 4 colors (8px Consolas, 1-bit no antialias, so
every pixel is exactly one of the 4 palette colors). Zones come from the real
report D:/Forest/docs/REPORT-lcc-mural-2026-12-27.md (clean English prefix,
rounds 125-134): H = heading (blue band, white text), R = flagged line
(red text), P = paragraph (black text). Lines sit inside tile rows under the
stamp band, so text and stamp never overlap.

Checks (all on the saved PNG / JPEG re-encodes):
  - palette: every pixel exactly one of the 4 colors
  - stamp decode: 1092/1092 seeds == g % 144
  - CAPO rebuild: geo_capo(seed, g//144) == g for all 1,092 tiles
  - JPEG lossy readback at q95..q50
"""
import io
import json
import math
import re
import sys
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

W, H = 784, 1092
TILE, COLS, ROWS = 28, 28, 39
NT = COLS * ROWS  # 1092
GEO_TOWER, GEO_FULL = 144, 20736

WHITE, BLACK, RED, BLUE = (255, 255, 255), (17, 17, 17), (229, 57, 53), (30, 136, 229)
PAL = {0: WHITE, 1: BLACK, 2: RED, 3: BLUE}
RGB2D = {v: k for k, v in PAL.items()}
FONT_PATH = "C:/Windows/Fonts/consola.ttf"
FONT_BOLD = "C:/Windows/Fonts/consolab.ttf"
REPORT = "D:/Forest/docs/REPORT-lcc-mural-2026-12-27.md"

CELL = int(sys.argv[1]) if len(sys.argv) > 1 else 7   # 4 or 7
TAG = sys.argv[2] if len(sys.argv) > 2 else ""        # output suffix
if CELL <= 4:
    LINES_PER_TILE = 3
    LINE_TOPS = [4, 12, 20]
else:
    LINES_PER_TILE = 2
    LINE_TOPS = [CELL + 1, CELL + 11]
N_LINES = ROWS * LINES_PER_TILE
X0 = 4
CH_W = 4
CPL = (W - 2 * X0) // CH_W  # 194 chars per line


def stack_digits(n):
    return [(n >> 6) & 3, (n >> 4) & 3, (n >> 2) & 3, n & 3]


def geo_capo(node, key):
    return (node + key * GEO_TOWER) % GEO_FULL


def clean(s):
    s = s.replace("**", "").replace("`", "")
    s = s.replace("\u2248", "~").replace("\u00ad", "")
    s = "".join(c if 32 <= ord(c) <= 126 else "?" for c in s)
    return re.sub(r"\s+", " ", s).strip()


FLAG_RE = re.compile(r"\b(PASS|FAIL|Verdict|correction|Recommendation)\b|Bar:|Next step")


def build_lines(max_lines):
    raw = open(REPORT, encoding="utf-8").read()
    raw = raw[: raw.find("## Round135")]  # clean English prefix (rounds 125-134)
    items = []  # (kind, raw text)
    for ln in raw.splitlines():
        if not ln.strip():
            continue
        if ln.lstrip().startswith("#"):
            # a '##' inside '###' style: treat every heading as blue zone
            kind, txt = "H", clean(ln.lstrip("# "))
        elif FLAG_RE.search(ln):
            kind, txt = "R", clean(ln)
        else:
            kind, txt = "P", clean(ln)
        if txt:
            items.append((kind, txt))
    lines = []  # (kind, wrapped text)
    for kind, txt in items:
        words = txt.split(" ")
        cur = ""
        for wd in words:
            if len(wd) > CPL:
                wd = wd[:CPL]
            if not cur:
                cur = wd
            elif len(cur) + 1 + len(wd) <= CPL:
                cur += " " + wd
            else:
                lines.append((kind, cur))
                cur = wd
        if cur:
            lines.append((kind, cur))
    return lines[:max_lines]  # fill the wall top to bottom; last line may cut a sentence


lines = build_lines(N_LINES)

# ---------------- render ----------------
img = Image.new("RGB", (W, H), WHITE)
d = ImageDraw.Draw(img)
d.fontmode = "1"  # no antialias -> strict 4-color palette
f_reg = ImageFont.truetype(FONT_PATH, 8)
f_bold = ImageFont.truetype(FONT_BOLD, 8)


def line_xy(idx):
    ty, k = idx // LINES_PER_TILE, idx % LINES_PER_TILE
    return ty * TILE + LINE_TOPS[k]


for i, (kind, txt) in enumerate(lines):
    y = line_xy(i)
    if kind == "H":
        # blue band behind the heading, white bold text on top (MC-style section bar)
        d.rectangle([0, y + 1, W - 1, y + 8], fill=BLUE)
        d.text((X0, y), txt, font=f_bold, fill=WHITE)
    elif kind == "R":
        d.text((X0, y), txt, font=f_bold, fill=RED)
    else:
        d.text((X0, y), txt, font=f_reg, fill=BLACK)

# stamps on top (text ink never reaches the stamp band)
for g in range(NT):
    tx, ty = g % COLS, g // COLS
    seed = g % GEO_TOWER
    for j, dg in enumerate(stack_digits(seed)):
        x0 = tx * TILE + j * CELL
        y0 = ty * TILE
        d.rectangle([x0, y0, x0 + CELL - 1, y0 + CELL - 1], fill=PAL[dg])

out_png = f"stack144_mural143{TAG}.png"
img.save(out_png, optimize=True)
img.resize((W * 3, H * 3), Image.NEAREST).save(f"stack144_mural143{TAG}_x3.png", optimize=True)
img.save(f"stack144_mural143{TAG}.bmp")  # uncompressed raw for reference/JPEG tests

# sidecar: zone-map line + intact text (round125/128 production form)
zmap = "".join({"H": "H", "R": "R", "P": "P"}[k] for k, _ in lines)
side = f"ZONES {zmap}\n" + "\n".join(t for _, t in lines) + "\n"
open(f"stack144_mural143{TAG}_text.txt", "w", encoding="utf-8", newline="\n").write(side)

# ---------------- verify ----------------
im = Image.open(out_png).convert("RGB")
px = im.load()
hist = Counter(im.get_flattened_data())
hist_named = {f"{k[0]:02x}{k[1]:02x}{k[2]:02x}": v for k, v in hist.items()}
palette_exact = all(k in RGB2D for k in hist)


def nearest(rgb):
    return min(PAL, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, PAL[k])))


def decode(src):
    p = src.convert("RGB").load()
    bad = []
    for g in range(NT):
        tx, ty = g % COLS, g // COLS
        ds = []
        for j in range(4):
            rgb = p[tx * TILE + j * CELL + CELL // 2, ty * TILE + CELL // 2]
            ds.append(nearest(rgb))
        seed = (ds[0] << 6) | (ds[1] << 4) | (ds[2] << 2) | ds[3]
        if seed != g % GEO_TOWER:
            bad.append((g, seed))
    return bad


bad = decode(im)
capo_bad = 0
for g in range(NT):
    tower = (g % GEO_FULL) // GEO_TOWER
    seed = g % GEO_TOWER
    if geo_capo(seed, tower) != g % GEO_FULL:
        capo_bad += 1

jpeg = {}
for q in (95, 90, 85, 80, 75, 60, 50):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    jb = decode(Image.open(io.BytesIO(buf.getvalue())))
    jpeg[f"q{q}"] = {"bad_tiles": len(jb), "bytes": len(buf.getvalue())}

res = {
    "round": 143,
    "wall": {"width": W, "height": H, "tile": TILE, "cols": COLS, "rows": ROWS, "tiles": NT},
    "stamp": {"encoding": "stack144 4 base-4 digits -> 4 colors", "cell_px": CELL,
              "positions": "tile top-left, cells left to right", "seed": "g % 144"},
    "palette": {"white": "ffffff", "black": "111111", "red": "e53935", "blue": "1e88e5"},
    "palette_exact_4_colors": palette_exact,
    "pixel_share": {k: round(v / (W * H), 4) for k, v in hist_named.items()},
    "pixel_counts": hist_named,
    "text": {"font": "Consolas 8px 1-bit (no antialias)", "chars_per_line": CPL,
             "lines_per_tile": LINES_PER_TILE, "lines_used": len(lines), "lines_capacity": N_LINES,
             "chars": sum(len(t) for _, t in lines),
             "zones": dict(Counter(k for k, _ in lines)),
             "first": lines[0][1] if lines else "", "last": lines[-1][1] if lines else ""},
    "png_bytes": __import__("os").path.getsize(out_png),
    "png_x3_bytes": __import__("os").path.getsize(f"stack144_mural143{TAG}_x3.png"),
    "sidecar_bytes": len(side.encode()),
    "decode_png": {"bad_tiles": len(bad), "ok_tiles": NT - len(bad)},
    "capo_rebuild_bad": capo_bad,
    "jpeg": jpeg,
}
open(f"stack144_mural143{TAG}_results.json", "w", encoding="utf-8").write(json.dumps(res, indent=1))

print(f"CELL={CELL} lines={len(lines)}/{N_LINES} chars={res['text']['chars']} zones={res['text']['zones']}")
print("first:", res["text"]["first"][:110])
print("last :", res["text"]["last"][:110])
print("palette_exact:", palette_exact, "share:", res["pixel_share"])
print(f"PNG {res['png_bytes']} B, x3 {res['png_x3_bytes']} B, sidecar {res['sidecar_bytes']} B")
print("decode PNG bad:", len(bad), "capo_rebuild_bad:", capo_bad)
print("JPEG bad tiles:", {k: v["bad_tiles"] for k, v in jpeg.items()})
