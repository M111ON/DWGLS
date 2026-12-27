"""Round144: LCC mural - every text character is stored as one LCC 16-bit code
(token 6b | symbol 2b | colour 8b, round111 lcc_pair16) in a coloured cell wall.

Why: the round143 mural was microtext (needs a vision model to read).
This wall stores TEXT AS CODES: 8 base-4 digits (2 bits each) = one code16,
drawn as 8 solid 3x3 px cells in 4 colours (0 white, 1 black, 2 red, 3 blue)
on a grey background. A plain script samples cell centres and decodes the exact
text with lcc_pair16.decode_components; no vision model, no OCR.

Layout: wall 784 x 1092 px (same geometry as Magic Context / round143).
  cell = 3 px, 8 cells per char = 24 px wide, 3 px tall -> 32 chars per row
  364 rows available; this text needs ~311 rows.
LCC fields:
  token  = 0..51 -> A-Z a-z (same POOL order as lcc_pair16.token_label)
           52..62 -> 11 most frequent non-letters (space - . , 2 ( ) 1 : 0 /)
           63     -> ESC; next token 0..19 indexes the EXTRA table (other punct/digits)
  symbol = zone: 0 body P, 1 heading H, 2 red flag R, 3 sentinel/pad
  colour = original character column within its logical line (0..193)
  code16 = ((token * 4) + symbol) * 256 + colour   (lcc_pair16 S=4, C=256)
Sentinel cell after the last character: token 0, symbol 3, colour 255.

Text source: stack144_mural143_text.txt (ZONES line + 78 wrapped lines,
9,579 chars, rounds 125-134 prefix). The sidecar decoded file is produced by
decoding the saved PNG only, not by copying the source text.
"""
import json
import os
import re
from collections import Counter
from PIL import Image, ImageDraw

import lcc_pair16 as L

W, H = 784, 1092
CELL = 3
NCELLS = 8                  # 8 base-4 digits = 16 bits
CHAR_W = CELL * NCELLS      # 24 px
ROW_H = CELL                # 3 px
CPR = W // CHAR_W           # 32 chars per wall row
ROWS_AVAIL = H // ROW_H     # 364
BG = (208, 208, 208)
PAL = {0: (255, 255, 255), 1: (17, 17, 17), 2: (229, 57, 53), 3: (30, 136, 229)}
RGB2D = {v: k for k, v in PAL.items()}
POOL = L.POOL
DIRECT = " -.,2()1:0/"
EXTRA = "_8346|795=+;~'%>@{}<"
ZONE_SYM = {"P": 0, "H": 1, "R": 2}
SYM_ZONE = {v: k for k, v in ZONE_SYM.items()}
S, C = 4, 256
ESC = 63
SENTINEL = (0, 3, 255)

assert len(POOL) == 52 and len(DIRECT) == 11 and len(EXTRA) == 20
assert len(set(POOL + DIRECT + EXTRA)) == 83

CHAR2TOK = {}
for i, ch in enumerate(POOL):
    CHAR2TOK[ch] = [i]
for j, ch in enumerate(DIRECT):
    CHAR2TOK[ch] = [52 + j]
for j, ch in enumerate(EXTRA):
    CHAR2TOK[ch] = [ESC, j]


def token_char(tok):
    if tok < 52:
        return POOL[tok]
    if tok < 63:
        return DIRECT[tok - 52]
    raise ValueError("ESC token has no direct char")


def load_source():
    lines = open("stack144_mural143_text.txt", encoding="utf-8").read().splitlines()
    assert lines[0].startswith("ZONES ")
    zones = lines[0][6:]
    text = lines[1:]
    assert len(zones) == len(text) == 78
    for z, ln in zip(zones, text):
        assert z in ZONE_SYM and len(ln) <= 255
        for ch in ln:
            if ch not in CHAR2TOK:
                raise ValueError("char not in LCC alphabet: %r" % ch)
    return zones, text


def encode_records(zones, text):
    """Logical char -> 1 or 2 LCC component triples (token, symbol, colour)."""
    recs = []
    for z, ln in zip(zones, text):
        sym = ZONE_SYM[z]
        for col, ch in enumerate(ln):
            for tok in CHAR2TOK[ch]:
                recs.append((tok, sym, col))
    recs.append(SENTINEL)
    return recs


def render(recs, out_png):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for i, (tok, sym, col) in enumerate(recs):
        code16 = L.encode_components(tok, sym, col, S=S, C=C)
        cx = (i % CPR) * CHAR_W
        cy = (i // CPR) * ROW_H
        for k in range(NCELLS):  # MSB digit first
            dg = (code16 >> (2 * (NCELLS - 1 - k))) & 3
            x0 = cx + k * CELL
            d.rectangle([x0, cy, x0 + CELL - 1, cy + CELL - 1], fill=PAL[dg])
    img.save(out_png, optimize=True)
    return img


def decode_png(png):
    img = Image.open(png).convert("RGB")
    px = img.load()
    recs = []
    for i in range(CPR * ROWS_AVAIL):
        cx = (i % CPR) * CHAR_W
        cy = (i // CPR) * ROW_H
        code16 = 0
        for k in range(NCELLS):
            rgb = px[cx + k * CELL + CELL // 2, cy + CELL // 2]
            if rgb not in RGB2D:
                return None, None, recs, ("non-palette pixel", i, rgb)
            code16 = (code16 << 2) | RGB2D[rgb]
        tok, sym, col = L.decode_components(code16, S=S, C=C)
        if (tok, sym, col) == SENTINEL:
            return img, len(recs), recs, None
        recs.append((tok, sym, col))
    return img, -1, recs, ("no sentinel found",)


def records_to_text(recs):
    """Parse token records -> zones + lines; ESC token consumes the next record."""
    chars = []  # (ch, symbol, colour)
    i = 0
    while i < len(recs):
        tok, sym, col = recs[i]
        if tok == ESC:
            if i + 1 >= len(recs):
                raise ValueError("dangling ESC")
            idx, sym2, col2 = recs[i + 1]
            if sym2 != sym or col2 != col or idx >= len(EXTRA):
                raise ValueError("bad ESC payload")
            chars.append((EXTRA[idx], sym, col))
            i += 2
        else:
            if tok > 63:
                raise ValueError("token out of range")
            chars.append((token_char(tok), sym, col))
            i += 1
    lines, zones = [], []
    cur, cur_sym, prev_col = [], None, None
    for ch, sym, col in chars:
        if prev_col is None or col <= prev_col:  # new logical line (col resets to 0)
            if cur:
                lines.append("".join(cur))
                zones.append(SYM_ZONE[cur_sym])
            cur, cur_sym = [], sym
            if col != 0:
                raise ValueError("line does not start at col 0")
        else:
            if col != prev_col + 1 or sym != cur_sym:
                raise ValueError("broken column/zone continuity")
        cur.append(ch)
        prev_col = col
    if cur:
        lines.append("".join(cur))
        zones.append(SYM_ZONE[cur_sym])
    return "".join(zones), lines


def main():
    zones, text = load_source()
    recs = encode_records(zones, text)
    n_cells = len(recs)
    rows_needed = (n_cells + CPR - 1) // CPR
    assert rows_needed <= ROWS_AVAIL, (rows_needed, ROWS_AVAIL)

    out_png = "stack144_lcc_mural144.png"
    img = render(recs, out_png)
    img.resize((W * 3, H * 3), Image.NEAREST).save("stack144_lcc_mural144_x3.png", optimize=True)

    # ---- readback purely from the saved PNG ----
    im2, n_dec, got, err = decode_png(out_png)
    assert err is None, err
    assert n_dec == n_cells - 1, (n_dec, n_cells - 1)
    z2, l2 = records_to_text(got)
    zones_ok = (z2 == zones)
    lines_ok = (l2 == text)
    # per-character mismatches and colour/zone check
    mism = 0
    if len(l2) == len(text):
        for a, b in zip(l2, text):
            mism += sum(1 for x, y in zip(a, b) if x != y)
            mism += abs(len(a) - len(b))
    else:
        mism = -1
    n_chars = sum(len(x) for x in text)
    n_esc = n_cells - 1 - n_chars
    # cell-level code16 roundtrip
    code_bad = 0
    for tok, sym, col in recs[:-1]:
        c16 = L.encode_components(tok, sym, col, S=S, C=C)
        if L.decode_components(c16, S=S, C=C) != (tok, sym, col):
            code_bad += 1

    # sidecar decoded from the PNG only (model-facing text form)
    with open("stack144_lcc_mural144_decoded.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write("ZONES " + z2 + "\n" + "\n".join(l2) + "\n")
    schema = (
        "LCC mural round144 decoding sheet\n"
        "wall 784x1092 px; cell 3x3 px; 8 cells per char (24 px wide); 32 chars per wall row; each wall row 3 px tall\n"
        "one char: 8 base-4 digits MSB first (2 bits each) -> code16 -> token=(code16//1024), symbol=(code16//256)%4, colour=code16%256\n"
        "digit = colour: 0 white (255,255,255), 1 black (17,17,17), 2 red (229,57,53), 3 blue (30,136,229); background grey (208,208,208)\n"
        "sample cell centre: x = (char_index % 32)*24 + k*3 + 1, y = (char_index // 32)*3 + 1, k=0..7\n"
        "symbol = zone: 0 body P, 1 heading H, 2 red flag R; 3 with colour 255 = end sentinel\n"
        "colour = character column in its logical line (0..193); a new line starts when colour resets to 0\n"
        "token 0..51 = A-Z a-z; 52..62 = space - . , 2 ( ) 1 : 0 /; 63 = ESC (next token 0..19 = EXTRA table (see alphabet line))\n"
        "token alphabet table: " + json.dumps({"pool": POOL, "direct52": DIRECT, "esc": EXTRA}) + "\n"
    )
    open("stack144_lcc_mural144_schema.txt", "w", encoding="utf-8", newline="\n").write(schema)

    hist = Counter(im2.get_flattened_data())
    res = {
        "round": 144,
        "wall": {"width": W, "height": H, "cell_px": CELL, "cells_per_char": NCELLS,
                 "char_w": CHAR_W, "row_h": ROW_H, "chars_per_row": CPR, "rows_available": ROWS_AVAIL},
        "codec": "lcc_pair16 S=4 C=256; code16=((token*4)+symbol)*256+colour",
        "source_chars": n_chars, "lcc_cells": n_cells - 1, "esc_extra_cells": n_esc,
        "rows_used": rows_needed, "chars_logical_lines": len(text),
        "png_bytes": os.path.getsize(out_png),
        "png_x3_bytes": os.path.getsize("stack144_lcc_mural144_x3.png"),
        "decoded_chars": sum(len(x) for x in l2),
        "zones_match": zones_ok, "lines_match": lines_ok, "char_mismatches": mism,
        "code16_roundtrip_bad": code_bad,
        "pixel_colors": {"%02x%02x%02x" % k: v for k, v in hist.items()},
        "decoded_file_bytes": os.path.getsize("stack144_lcc_mural144_decoded.txt"),
        "schema_file_bytes": os.path.getsize("stack144_lcc_mural144_schema.txt"),
        "text_only_reading": "stack144_lcc_mural144_decoded.txt was produced by decoding the PNG cells; no vision/OCR used",
    }
    open("stack144_lcc_mural144_results.json", "w", encoding="utf-8").write(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    assert zones_ok and lines_ok and mism == 0 and code_bad == 0


if __name__ == "__main__":
    main()
