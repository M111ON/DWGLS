"""LCC mural (round144, production-hardened round145): every text character is
stored as one LCC 16-bit code (token 6b | symbol 2b | colour 8b, round111
lcc_pair16 S=4 C=256) in a coloured cell wall. Format is unchanged from
round144, so existing PNGs decode identically.

Why: text-as-microtext needs a vision model. This wall stores TEXT AS CODES:
8 base-4 digits (2 bits each) = one code16, drawn as 8 solid 3x3 px cells in
4 colours (0 white, 1 black, 2 red, 3 blue) on a grey background. A plain
script samples cell centres and decodes exact text; no vision model, no OCR.

Layout: wall 784 x 1092 px, cell 3 px, 8 cells per char = 24 px wide, 3 px
tall -> 32 chars per row, 364 rows available.
LCC fields:
  token  = 0..51 -> A-Z a-z (same POOL order as lcc_pair16)
           52..62 -> 11 most frequent non-letters (space - . , 2 ( ) 1 : 0 /)
           63     -> ESC; next token 0..19 indexes the EXTRA table
  symbol = zone: 0 body P, 1 heading H, 2 red flag R, 3 sentinel/pad
  colour = character column within its logical line (0..254; 255 reserved)
  code16 = ((token * 4) + symbol) * 256 + colour
Sentinel cell after the last character: token 0, symbol 3, colour 255.

Input text format (encode side): first line "ZONES <P/H/R string>", then one
logical line per row of text. Empty lines are rejected (they have no column 0
cell to anchor to); lines over 255 chars and characters outside the 83-char
LCC alphabet fail loud with the offending position.

Usage:
  python stack144_lcc_mural144.py                 # build round144 mural (default dataset)
  python stack144_lcc_mural144.py encode --input zones.txt --png mural.png [--x3 preview.png]
  python stack144_lcc_mural144.py decode --png mural.png [--out decoded.txt] [--manifest mural.manifest.json]

Integrity: encode writes <png stem>.manifest.json (sha256 of PNG and of the
decoded text, cell/char/line counts). decode --manifest verifies the PNG hash
before decoding, so a flipped cell or truncated file fails loud instead of
silently returning wrong text. Without a manifest, decode still validates
structure (palette, column continuity, ESC payloads, sentinel, trailing
background) but cannot prove a same-structure token swap.
"""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from PIL import Image, ImageDraw

try:
    import lcc_pair16 as L
except Exception:  # self-contained fallback: same formula, no numpy needed
    class _L:
        POOL = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

        @staticmethod
        def encode_components(token, symbol, colour, S=4, C=256):
            if not (0 <= token < 64 and 0 <= symbol < S and 0 <= colour < C):
                raise ValueError(f"component out of range: {token} {symbol} {colour}")
            return ((int(token) * S) + int(symbol)) * C + int(colour)

        @staticmethod
        def decode_components(code, S=4, C=256):
            code = int(code)
            if not 0 <= code < 64 * S * C:
                raise ValueError(f"code out of range for S={S} C={C}: {code}")
            token, rem = divmod(code, S * C)
            symbol, colour = divmod(rem, C)
            return token, symbol, colour
    L = _L()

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
MAX_LINE = 255              # colour 255 stays reserved for the sentinel

if not (len(POOL) == 52 and len(DIRECT) == 11 and len(EXTRA) == 20
        and len(set(POOL + DIRECT + EXTRA)) == 83):
    raise RuntimeError("LCC alphabet tables are inconsistent")

CHAR2TOK = {}
for _i, _ch in enumerate(POOL):
    CHAR2TOK[_ch] = [_i]
for _j, _ch in enumerate(DIRECT):
    CHAR2TOK[_ch] = [52 + _j]
for _j, _ch in enumerate(EXTRA):
    CHAR2TOK[_ch] = [ESC, _j]


def token_char(tok):
    if tok < 52:
        return POOL[tok]
    if tok < 63:
        return DIRECT[tok - 52]
    raise ValueError("ESC token has no direct char")


def load_source(path="stack144_mural143_text.txt"):
    """Read ZONES+lines input with loud, located errors (no asserts)."""
    if not os.path.exists(path):
        alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.path.basename(path))
        if os.path.exists(alt):
            path = alt
        else:
            raise FileNotFoundError(f"input text not found: {path}")
    lines = open(path, encoding="utf-8").read().splitlines()
    if not lines or not lines[0].startswith("ZONES "):
        raise ValueError("input must start with 'ZONES <PHR...>' line")
    zones = lines[0][6:]
    text = lines[1:]
    if len(zones) != len(text):
        raise ValueError(f"ZONES has {len(zones)} entries but {len(text)} text lines")
    if not text:
        raise ValueError("input has no text lines")
    for li, (z, ln) in enumerate(zip(zones, text)):
        if z not in ZONE_SYM:
            raise ValueError(f"line {li}: bad zone {z!r} (want P, H or R)")
        if ln == "":
            raise ValueError(f"line {li}: empty lines cannot be encoded (no column-0 anchor)")
        if len(ln) > MAX_LINE:
            raise ValueError(f"line {li}: {len(ln)} chars exceeds max {MAX_LINE} (colour byte)")
        for col, ch in enumerate(ln):
            if ch not in CHAR2TOK:
                raise ValueError(
                    f"line {li} col {col}: char {ch!r} not in the 83-char LCC alphabet; "
                    f"supported = letters + {DIRECT + EXTRA!r}")
    return zones, text


def encode_records(zones, text):
    """Logical char -> 1 or 2 LCC component triples (token, symbol, colour)."""
    if len(zones) != len(text):
        raise ValueError("zones/text length mismatch")
    recs = []
    for li, (z, ln) in enumerate(zip(zones, text)):
        if z not in ZONE_SYM:
            raise ValueError(f"line {li}: bad zone {z!r}")
        if ln == "":
            raise ValueError(f"line {li}: empty line cannot be encoded")
        if len(ln) > MAX_LINE:
            raise ValueError(f"line {li}: line too long ({len(ln)} > {MAX_LINE})")
        sym = ZONE_SYM[z]
        for col, ch in enumerate(ln):
            toks = CHAR2TOK.get(ch)
            if toks is None:
                raise ValueError(f"line {li} col {col}: unsupported char {ch!r}")
            for tok in toks:
                recs.append((tok, sym, col))
    recs.append(SENTINEL)
    return recs


def render(recs, out_png):
    rows_needed = (len(recs) + CPR - 1) // CPR
    if rows_needed > ROWS_AVAIL:
        raise ValueError(
            f"{len(recs)} LCC cells need {rows_needed} rows, wall holds {ROWS_AVAIL}")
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
    """Backward-compatible tuple API: (img, n_cells_or_-1, recs, err_or_None)."""
    try:
        img = Image.open(png).convert("RGB")
    except Exception as e:
        return None, None, [], ("unreadable image", str(e))
    if img.size != (W, H):
        return img, -1, [], ("wrong image size", img.size, (W, H))
    px = img.load()
    recs = []
    total = CPR * ROWS_AVAIL
    for i in range(total):
        cx = (i % CPR) * CHAR_W
        cy = (i // CPR) * ROW_H
        code16 = 0
        for k in range(NCELLS):
            rgb = px[cx + k * CELL + CELL // 2, cy + CELL // 2]
            if rgb not in RGB2D:
                return img, None, recs, ("non-palette pixel", i, rgb)
            code16 = (code16 << 2) | RGB2D[rgb]
        tok, sym, col = L.decode_components(code16, S=S, C=C)
        if (tok, sym, col) == SENTINEL:
            # everything after the sentinel must be untouched background
            for j in range(i + 1, total):
                cx2 = (j % CPR) * CHAR_W
                cy2 = (j // CPR) * ROW_H
                if px[cx2, cy2] != BG:
                    return img, None, recs, ("trailing non-background after sentinel", j, px[cx2, cy2])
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
                raise ValueError("dangling ESC at end of stream")
            idx, sym2, col2 = recs[i + 1]
            if sym2 != sym or col2 != col or idx >= len(EXTRA):
                raise ValueError(f"bad ESC payload at record {i}")
            chars.append((EXTRA[idx], sym, col))
            i += 2
        else:
            if tok > 63 or sym not in SYM_ZONE:
                raise ValueError(f"bad record at {i}: token={tok} symbol={sym}")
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
                raise ValueError("line does not start at col 0 (corrupt stream)")
        else:
            if col != prev_col + 1 or sym != cur_sym:
                raise ValueError("broken column/zone continuity (corrupt stream)")
        cur.append(ch)
        prev_col = col
    if cur:
        lines.append("".join(cur))
        zones.append(SYM_ZONE[cur_sym])
    return "".join(zones), lines


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def decode_file(png, manifest=None):
    """Strict decode: optional manifest hash check, then structure validation.

    Returns (zones, lines, recs). Raises ValueError on any problem."""
    if manifest:
        man = json.load(open(manifest, encoding="utf-8"))
        want = man.get("png_sha256")
        got = sha256_file(png)
        if want and want != got:
            raise ValueError(f"PNG sha256 mismatch vs manifest: got {got}, want {want}")
    img, n_dec, recs, err = decode_png(png)
    if err is not None:
        raise ValueError(f"decode failed at cell {err[1] if len(err) > 1 else '?'}: {err[0]} {err[1:] if len(err) > 1 else ''}")
    zones, lines = records_to_text(recs)
    return zones, lines, recs


def write_text_file(path, zones, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("ZONES " + zones + "\n" + "\n".join(lines) + "\n")
    return sha256_file(path)


def schema_text():
    return (
        "LCC mural decoding sheet (round144 format, round145 hardened tool)\n"
        "wall 784x1092 px; cell 3x3 px; 8 cells per char (24 px wide); 32 chars per wall row; each wall row 3 px tall\n"
        "one char: 8 base-4 digits MSB first (2 bits each) -> code16 -> token=(code16//1024), symbol=(code16//256)%4, colour=code16%256\n"
        "digit = colour: 0 white (255,255,255), 1 black (17,17,17), 2 red (229,57,53), 3 blue (30,136,229); background grey (208,208,208)\n"
        "sample cell centre: x = (char_index % 32)*24 + k*3 + 1, y = (char_index // 32)*3 + 1, k=0..7\n"
        "symbol = zone: 0 body P, 1 heading H, 2 red flag R; 3 with colour 255 = end sentinel\n"
        "colour = character column in its logical line (0..254); a new line starts when colour resets to 0\n"
        "token 0..51 = A-Z a-z; 52..62 = space - . , 2 ( ) 1 : 0 /; 63 = ESC (next token 0..19 indexes EXTRA)\n"
        "token alphabet table: " + json.dumps({"pool": POOL, "direct52": DIRECT, "esc": EXTRA}) + "\n"
        "integrity: decode with --manifest <png>.manifest.json to verify sha256 before trusting the text\n"
    )


def build(input_path, png_path, x3_path=None, decoded_path=None, results_path=None,
          schema_path=None, manifest_path=None):
    zones, text = load_source(input_path)
    recs = encode_records(zones, text)
    rows_needed = (len(recs) + CPR - 1) // CPR
    if rows_needed > ROWS_AVAIL:
        raise ValueError(f"text needs {rows_needed} rows, wall holds {ROWS_AVAIL}")
    render(recs, png_path)
    if x3_path:
        Image.open(png_path).resize((W * 3, H * 3), Image.NEAREST).save(x3_path, optimize=True)

    # readback purely from the saved PNG
    im2, n_dec, got, err = decode_png(png_path)
    if err is not None:
        raise ValueError(f"self-check decode failed: {err}")
    if n_dec != len(recs) - 1:
        raise ValueError(f"self-check cell count {n_dec} != {len(recs) - 1}")
    z2, l2 = records_to_text(got)
    if z2 != zones or l2 != text:
        raise ValueError("self-check text mismatch after PNG round-trip")
    mism = 0
    for a, b in zip(l2, text):
        mism += sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
    code_bad = sum(1 for t, s, c in recs[:-1]
                   if L.decode_components(L.encode_components(t, s, c, S=S, C=C), S=S, C=C) != (t, s, c))

    n_chars = sum(len(x) for x in text)
    decoded_sha = None
    if decoded_path:
        decoded_sha = write_text_file(decoded_path, z2, l2)
    if schema_path:
        open(schema_path, "w", encoding="utf-8", newline="\n").write(schema_text())

    manifest = {
        "format": "stack144_lcc_mural", "version": 1,
        "png": os.path.basename(png_path),
        "png_bytes": os.path.getsize(png_path),
        "png_sha256": sha256_file(png_path),
        "decoded_sha256": decoded_sha,
        "lcc_cells": len(recs) - 1, "chars": n_chars,
        "lines": len(text), "zones": zones,
        "codec": "lcc_pair16 S=4 C=256; code16=((token*4)+symbol)*256+colour",
    }
    if manifest_path:
        json.dump(manifest, open(manifest_path, "w", encoding="utf-8"), indent=1)

    hist = Counter(im2.get_flattened_data())
    res = {
        "round": 145,
        "format_version": 1,
        "wall": {"width": W, "height": H, "cell_px": CELL, "cells_per_char": NCELLS,
                 "char_w": CHAR_W, "row_h": ROW_H, "chars_per_row": CPR, "rows_available": ROWS_AVAIL},
        "codec": manifest["codec"],
        "source_chars": n_chars, "lcc_cells": len(recs) - 1,
        "esc_extra_cells": len(recs) - 1 - n_chars,
        "rows_used": rows_needed, "chars_logical_lines": len(text),
        "png_bytes": manifest["png_bytes"], "png_sha256": manifest["png_sha256"],
        "decoded_sha256": decoded_sha,
        "decoded_chars": sum(len(x) for x in l2),
        "zones_match": z2 == zones, "lines_match": l2 == text, "char_mismatches": mism,
        "code16_roundtrip_bad": code_bad,
        "pixel_colors": {"%02x%02x%02x" % k: v for k, v in hist.items()},
        "text_only_reading": "decoded file was produced by decoding the PNG cells; no vision/OCR used",
        "integrity": "decode --manifest <png>.manifest.json verifies png_sha256 before trusting text",
    }
    if results_path:
        json.dump(res, open(results_path, "w", encoding="utf-8"), indent=1)
    return res, manifest


def cmd_build_default():
    here = os.path.dirname(os.path.abspath(__file__))
    src = "stack144_mural143_text.txt" if os.path.exists("stack144_mural143_text.txt") \
        else os.path.join(here, "stack144_mural143_text.txt")
    res, _man = build(
        src, "stack144_lcc_mural144.png",
        x3_path="stack144_lcc_mural144_x3.png",
        decoded_path="stack144_lcc_mural144_decoded.txt",
        results_path="stack144_lcc_mural144_results.json",
        schema_path="stack144_lcc_mural144_schema.txt",
        manifest_path="stack144_lcc_mural144.manifest.json")
    print(json.dumps(res, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="LCC mural encode/decode (round144 format)")
    sub = ap.add_subparsers(dest="cmd")
    pe = sub.add_parser("encode", help="ZONES text -> LCC mural PNG (+manifest)")
    pe.add_argument("--input", required=True)
    pe.add_argument("--png", required=True)
    pe.add_argument("--x3", help="optional 3x preview PNG path")
    pe.add_argument("--decoded", help="optional decoded-text output (self-checked)")
    pe.add_argument("--results", help="optional results JSON path")
    pe.add_argument("--manifest", help="manifest JSON path (default: <png stem>.manifest.json)")
    pd = sub.add_parser("decode", help="LCC mural PNG -> ZONES text (strict)")
    pd.add_argument("--png", required=True)
    pd.add_argument("--out", help="output text path (default: stdout)")
    pd.add_argument("--manifest", help="verify PNG sha256 against manifest first")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "encode":
            man = args.manifest or (os.path.splitext(args.png)[0] + ".manifest.json")
            res, manifest = build(args.input, args.png, x3_path=args.x3,
                                  decoded_path=args.decoded, results_path=args.results,
                                  manifest_path=man)
            print(json.dumps({"ok": True, "png": args.png, "chars": res["source_chars"],
                              "cells": res["lcc_cells"], "lines": res["chars_logical_lines"],
                              "png_sha256": res["png_sha256"], "manifest": man}, indent=1))
            return 0
        if args.cmd == "decode":
            zones, lines, recs = decode_file(args.png, manifest=args.manifest)
            text_out = "ZONES " + zones + "\n" + "\n".join(lines) + "\n"
            if args.out:
                open(args.out, "w", encoding="utf-8", newline="\n").write(text_out)
                print(f"decoded {len(recs)} cells -> {sum(len(x) for x in lines)} chars, "
                      f"{len(lines)} lines -> {args.out}", file=sys.stderr)
            else:
                sys.stdout.write(text_out)
            return 0
        return cmd_build_default()
    except (ValueError, FileNotFoundError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
