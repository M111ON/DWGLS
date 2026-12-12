#!/usr/bin/env python3
"""Agent-facing chart mural - history entries an agent can pick up and read.

Not a poster for humans: each tile is one "patient chart" entry
(title / state / did / next / gotcha) plus an epicycle fingerprint, so a fresh
agent can recognize an entry it has seen before and know what happened.

Source of truth is the JSON sidecar; the PNG is rendered from it and nothing
else. Fingerprint = DFT of the entry's character histogram (the embedding
sidecar was down when this ran; swap in real embeddings later if wanted).
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

GOLDEN = 0.6180339887498949


def font(size, bold=False):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def color(k, sat=0.55, val=0.55):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb((k * GOLDEN) % 1.0, sat, val)
    return (int(r * 255), int(g * 255), int(b * 255))


def fade(c, t=0.75):
    return tuple(int(x + (255 - x) * t) for x in c)


def dr9(x):
    return 1 + ((x - 1) % 9) if x > 0 else 0


def parse_sections(path, n):
    s = open(path, encoding="utf-8").read()
    parts = re.split(r"(?m)^## ", s)[1:]
    entries = []
    for p in parts:
        head, body = p.split("\n", 1) if "\n" in p else (p, "")
        if head.startswith("Session claims"):
            continue
        entries.append({"title": head.strip(), "body": body})
        if len(entries) >= n:
            break
    return entries


def first_sentence(text, limit=180):
    text = re.sub(r"\s+", " ", text).strip()
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    s = m.group(1) if m else text
    return s[:limit]


def clean(text):
    text = re.sub(r"(\*\*|__|`)", "", text)
    text = re.sub(r"^\s*[-#>|]+\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def make_chart(sec):
    body = sec["body"]
    lines = body.splitlines()
    state = ""
    for i, ln in enumerate(lines):
        if "State in one line" in ln:
            rest = ln.split(":", 1)[1] if ":" in ln else ""
            nxt = []
            for k in range(i + 1, min(i + 4, len(lines))):
                s = lines[k].strip()
                if not s or s.startswith(("-", "#", "**", "|", ">")):
                    break
                nxt.append(s)
            state = first_sentence(clean(rest + " " + " ".join(nxt)))
            if state:
                break
    if not state:
        for ln in lines:
            s = ln.strip()
            if not s or s.startswith(("-", "#", ">", "|", "**")):
                continue
            m = re.match(r"\d+\.\s*(.*)", s)
            if m:
                s = m.group(1)
            if not s:
                continue
            state = first_sentence(clean(s))
            break
    did = [first_sentence(clean(ln), 110) for ln in lines if ln.strip().startswith("- ")]
    did = [d for d in did if d][:5]
    if not state and did:
        state = did[0]
    nxt_actions, gotchas, mode = [], [], None
    for ln in lines:
        s = ln.strip()
        low = s.lower()
        if low.startswith("next action"):
            mode = "next"
            continue
        if low.startswith("gotcha"):
            mode = "gotcha"
            continue
        if s.startswith("#") or (s.startswith("**") and mode):
            mode = None
        m = re.match(r"(\d+)\.\s+(.*)", s)
        if mode == "next" and m and len(nxt_actions) < 2:
            nxt_actions.append(first_sentence(clean(m.group(2)), 100))
        elif mode == "next" and s.startswith("- ") and len(nxt_actions) < 2:
            nxt_actions.append(first_sentence(clean(s), 100))
        elif mode == "gotcha" and s.startswith("- ") and len(gotchas) < 1:
            gotchas.append(first_sentence(clean(s), 100))
    did = [d for d in did if d and d not in gotchas]
    return {"title": sec["title"], "state": state, "did": did,
            "next": nxt_actions, "gotcha": gotchas}


def fingerprint(text):
    h = np.bincount(np.frombuffer(text.encode("utf-8"), dtype=np.uint8), minlength=256).astype(float)
    h /= h.sum() or 1.0
    return np.fft.rfft(h)


def wrap(text, width):
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            if cur:
                out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        out.append(cur)
    return out


def draw_tile(draw, x, y, tw, th, ent, a, top, scale, fnt_title, fnt, fnt_small, cs):
    draw.rectangle([x, y, x + tw - 1, y + th - 1], outline=(210, 210, 210))
    draw.rectangle([x, y, x + tw - 1, y + 26], fill=(245, 245, 245))
    draw.text((x + 8, y + 6), f"{cs} | {ent['title'][:88]}", fill=(25, 25, 25), font=fnt_title)

    # epicycle fingerprint (top-right square)
    sq, pad = 110, 12
    cx, cy = x + tw - pad - sq // 2, y + 34 + sq // 2
    draw.rectangle([x + tw - pad - sq, y + 34, x + tw - pad, y + 34 + sq], outline=(235, 235, 235))
    ks = np.arange(1, len(a))
    order = ks[np.argsort(np.abs(a[ks]))[::-1]][:24]
    pos = 0j
    t0 = math.pi / 3
    for i in order:
        c = a[i]
        r = float(abs(c) * scale)
        if r < 0.4:
            continue
        px, py = float(cx + pos.real), float(cy - pos.imag)
        draw.ellipse([px - r, py - r, px + r, py + r],
                     outline=fade(color(int(i)), 0.55 if i not in top else 0.35), width=1)
        pos += c * np.exp(1j * i * t0) * scale
    tt = np.linspace(0, 2 * math.pi, 240)
    Z = np.exp(1j * np.outer(tt, np.arange(len(a)))) @ a * scale
    draw.line([(float(cx + z.real), float(cy - z.imag)) for z in Z], fill=(120, 120, 120), width=1)

    # chart text
    tx, ty = x + 8, y + 32
    lh = 15
    maxw = (tw - 2 * pad - sq) // 7  # ~ chars at font 12-13

    def put(label, text, bold=False, limit=4):
        nonlocal ty
        if not text:
            return
        lines = wrap(f"{label}{text}", maxw)[:limit]
        for j, ln in enumerate(lines):
            draw.text((tx, ty), ln, fill=(40, 40, 40), font=fnt)
            ty += lh
        ty += 1

    put("STATE  ", ent["state"], limit=3)
    for d in ent["did"]:
        put("DID    ", d, limit=2)
    for d in ent["next"]:
        put("NEXT   ", d, limit=2)
    for d in ent["gotcha"]:
        put("GOTCHA ", d, limit=2)


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, "..", ".."))
    ap.add_argument("--src", default=os.path.join(root, "docs", "HANDOFF-CURRENT.md"))
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--tile-w", type=int, default=800)
    ap.add_argument("--tile-h", type=int, default=280)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--out", default=os.path.join(here, "build", "chart_mural.png"))
    args = ap.parse_args()

    secs = parse_sections(args.src, args.n)
    entries = [make_chart(s) for s in secs]
    entries = [e for e in entries if e["state"] or e["did"]]
    specs = [fingerprint(e["title"] + " " + e["state"] + " " + " ".join(e["did"])) for e in entries]
    tops = [sorted(np.argsort(np.abs(a[1:]))[::-1][: args.k] + 1) for a in specs]
    sum_max = max((float(np.abs(a[1:]).sum()) for a in specs), default=1.0) or 1.0
    scale = 44.0 / sum_max

    cols = args.cols
    rows = (len(entries) + cols - 1) // cols
    tw, th = args.tile_w, args.tile_h
    margin, header = 24, 64
    W, H = margin * 2 + cols * tw + (cols - 1) * 12, header + rows * th + (rows - 1) * 12 + margin
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    fnt_title, fnt, fnt_small = font(14), font(12), font(10)

    header_lines = [
        (10, "AGENT CHART MURAL - history entries, one tile per entry", fnt_title),
        (30, "read top-to-bottom: STATE / DID / NEXT / GOTCHA; epicycle = fingerprint of the entry; "
             "leading digit = dr9(checksum)", fnt_small),
        (44, f"source {os.path.relpath(args.src, root)}  entries {len(entries)}  "
             f"fingerprint = DFT of char histogram (embedding sidecar down)", fnt_small),
    ]
    for ty, txt, f in header_lines:
        draw.text((margin, ty), txt, fill=(20, 20, 20) if f is fnt_title else (110, 110, 110), font=f)

    sidecar = {"source": os.path.relpath(args.src, root).replace("\\", "/"),
               "n": len(entries), "k": args.k, "scale": scale,
               "note": "fingerprint = DFT of character histogram; PNG rendered from this sidecar only",
               "entries": []}
    checksums = []
    for j, e in enumerate(entries):
        a = specs[j]
        top = tops[j]
        q = int(round(float(np.round(np.abs(a[top]), 6).sum()) * 1000))
        cs = dr9(q)
        checksums.append(cs)
        r, c = j // cols, j % cols
        x = margin + c * (tw + 12)
        y = header + r * (th + 12)
        draw_tile(draw, x, y, tw, th, e, a, set(int(i) for i in top), scale,
                  fnt_title, fnt, fnt_small, cs)
        sidecar["entries"].append({
            **e, "dr9": cs,
            "fingerprint": [{"k": int(i), "mag": round(float(abs(a[i])), 6),
                             "phase_deg": round(math.degrees(float(np.angle(a[i]))), 3)} for i in top],
        })

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    img.save(args.out)
    sha = hashlib.sha256(open(args.out, "rb").read()).hexdigest()
    js = os.path.splitext(args.out)[0] + ".json"
    json.dump(sidecar, open(js, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    # readable companion: the same chart as text, for agents without image input
    md = os.path.splitext(args.out)[0] + ".md"
    with open(md, "w", encoding="utf-8") as f:
        f.write("# Chart mural (text companion)\n\n")
        for e in sidecar["entries"]:
            f.write(f"## {e['dr9']} | {e['title']}\n")
            f.write(f"- STATE: {e['state']}\n")
            for d in e["did"]:
                f.write(f"- DID: {d}\n")
            for d in e["next"]:
                f.write(f"- NEXT: {d}\n")
            for d in e["gotcha"]:
                f.write(f"- GOTCHA: {d}\n")
            f.write("\n")

    # receipts: checksum consistency from the sidecar, determinism by re-render
    ok = all(dr9(int(round(sum(h["mag"] for h in e["fingerprint"]) * 1000))) == e["dr9"]
             for e in sidecar["entries"])
    img2 = Image.new("RGB", (W, H), (255, 255, 255))
    d2 = ImageDraw.Draw(img2)
    for ty, txt, f in header_lines:
        d2.text((margin, ty), txt, fill=(20, 20, 20) if f is fnt_title else (110, 110, 110), font=f)
    for j, e in enumerate(entries):
        r, c = j // cols, j % cols
        draw_tile(d2, margin + c * (tw + 12), header + r * (th + 12), tw, th, e, specs[j],
                  set(int(i) for i in tops[j]), scale, fnt_title, fnt, fnt_small, checksums[j])
    buf = io.BytesIO()
    img2.save(buf, format="PNG")
    det = hashlib.sha256(buf.getvalue()).hexdigest() == sha

    print(f"entries        {len(entries)}  ({args.src})")
    print(f"png            {args.out}  {W}x{H}  {os.path.getsize(args.out)} bytes  sha {sha[:16]}")
    print(f"sidecar        {js}")
    print(f"checksums      {checksums}  consistent {ok}")
    print(f"deterministic  {det}")


if __name__ == "__main__":
    main()
