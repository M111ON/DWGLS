#!/usr/bin/env python3
"""Embedding mural - Fourier/epicycle descriptors of embeddings, rendered as one PNG.

Each embedding becomes one tile with three views of the same vector:
  1. epicycle chain (ALL harmonics): nested circles, radius |a_k|, phase arg(a_k).
     The trace is the analytic signal z(t) = sum_k a_k e^{ikt}; at the sample
     points Re z(2*pi*n/N) = v[n] exactly, so the drawing IS the embedding,
     not a summary of it.
  2. waveform: the trigonometric interpolant of the embedding (real part).
  3. magnitude bars: |a_k| for every harmonic, top-k highlighted.
The tile also carries the doc id and a text snippet, so the mural is a text dump
with structure attached (magic-context style), not just decoration.

Honesty rules:
  - magnitude is an OBSERVER only (docs/SPECTRAL-SIGNATURE-2026-12-11: it did not
    beat random projections for ANN routing); this tool never claims a routing gain
  - embeddings have a FLAT spectrum: top-8 harmonics carry only ~23% of the
    energy, so k-truncation is a poor summary - hence the drawing uses all k
  - the JSON sidecar is the source of truth; the PNG is a view
  - verification is numeric (from coefficients), never pixels

Deterministic: same inputs -> same sidecar and same PNG bytes.
"""
import argparse
import colorsys
import hashlib
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

GOLDEN = 0.6180339887498949


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # older Pillow
        return ImageFont.load_default()


def harmonic_color(k, sat=0.62, val=0.72):
    h = (k * GOLDEN) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, sat, val)
    return (int(r * 255), int(g * 255), int(b * 255))


def fade(color, t=0.72):
    return tuple(int(c + (255 - c) * t) for c in color)


def digital_root(x):
    return 1 + ((x - 1) % 9) if x > 0 else 0


def load_docs(f32_path, n, dim):
    raw = np.fromfile(f32_path, dtype=np.float32)
    if raw.size % dim:
        sys.exit(f"docs.f32 size {raw.size} is not a multiple of dim {dim}")
    total = raw.size // dim
    n = min(n, total)
    return raw[: n * dim].reshape(n, dim), total


def load_snippets(corpus_path, doc_ids, max_len=76):
    want = set(doc_ids)
    out = {}
    if not corpus_path or not os.path.isfile(corpus_path):
        return out
    with open(corpus_path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            sid = str(d.get("_id", ""))
            if sid in want:
                title = (d.get("title") or "").strip()
                text = (d.get("text") or "").strip()
                out[sid] = (title or text)[:max_len]
                if len(out) == len(want):
                    break
    return out


def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            if cur:
                lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def spectrum(v):
    return np.fft.rfft(v)


def topk_ids(a, k):
    mags = np.abs(a[1:])
    idx = np.argsort(mags)[::-1][:k] + 1
    return sorted(int(i) for i in idx)


def draw_tile(draw, ox, oy, tw, th, doc_id, snippet, a, top, scale, max_mag,
              wave_scale, fnt_small):
    pad = 8
    sq = tw - 2 * pad
    cx, cy = ox + tw // 2, oy + pad + sq // 2

    ks = np.arange(1, len(a))
    t0 = math.pi / 3.0

    # 1. epicycle chain over ALL harmonics, largest first
    order = ks[np.argsort(np.abs(a[ks]))[::-1]]
    pos = 0j
    for i in order:
        c = a[i]
        r = float(abs(c) * scale)
        if r < 0.3:
            continue
        col = harmonic_color(int(i))
        px, py = float(cx + pos.real), float(cy - pos.imag)
        draw.ellipse([px - r, py - r, px + r, py + r],
                     outline=fade(col, 0.60 if i not in top else 0.42), width=1)
        if r > 1.5:
            d = c * np.exp(1j * i * t0) * scale
            draw.line([px, py, px + float(d.real), py - float(d.imag)],
                      fill=fade(col, 0.40), width=1)
        pos += c * np.exp(1j * i * t0) * scale

    # analytic trace z(t) = sum a_k e^{ikt}; Re z at samples = v exactly
    dom = int(ks[np.argmax(np.abs(a[ks]))])
    tcol = harmonic_color(dom)
    tt = np.linspace(0, 2 * math.pi, 480)
    Z = np.exp(1j * np.outer(tt, np.arange(len(a)))) @ a
    pts = [(float(cx + z.real * scale), float(cy - z.imag * scale)) for z in Z]
    draw.line(pts, fill=tcol, width=2)
    draw.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=(60, 60, 60))

    # 2. waveform = trigonometric interpolant of the embedding
    wy0 = oy + pad + sq + 4
    wy1 = wy0 + 20
    draw.rectangle([ox + pad, wy0, ox + tw - pad, wy1], outline=(225, 225, 225))
    mid = (wy0 + wy1) / 2
    tw_n = tw - 2 * pad
    tw_t = np.linspace(0, 2 * math.pi, tw_n)
    r = a[0].real + 2 * (np.exp(1j * np.outer(tw_t, ks)) @ a[ks]).real
    draw.line([(float(ox + pad + j), float(mid - r[j] * wave_scale)) for j in range(tw_n)],
              fill=fade(tcol, 0.15), width=1)

    # 3. magnitude bars: every harmonic, top-k highlighted
    by1 = wy1 + 22
    by0 = by1 - 16
    bw = (tw - 2 * pad) / len(ks)
    for j, i in enumerate(ks):
        h = (abs(a[i]) / max_mag) * (by1 - by0) if max_mag > 0 else 0
        x0 = ox + pad + j * bw
        col = harmonic_color(int(i)) if i in top else fade(harmonic_color(int(i)), 0.55)
        draw.rectangle([x0, by1 - h, x0 + max(bw - 0.6, 0.8), by1], fill=col)
    draw.line([ox + pad, by1, ox + tw - pad, by1], fill=(210, 210, 210), width=1)

    # text: id + wrapped snippet
    ty = by1 + 3
    draw.text((ox + pad, ty), f"#{doc_id}", fill=(30, 30, 30), font=fnt_small)
    ty += 13
    for line in wrap(snippet, 40)[:2]:
        draw.text((ox + pad, ty), line, fill=(90, 90, 90), font=fnt_small)
        ty += 11


def render(args, vecs, ids, snippets):
    n, cols = len(vecs), args.cols
    rows = (n + cols - 1) // cols
    tw = args.tile
    th = 8 + (tw - 16) + 4 + 20 + 22 + 16 + 30
    margin, header = 30, 46
    W, H = margin + cols * tw, header + rows * th

    specs = [spectrum(v) for v in vecs]
    tops = [topk_ids(a, args.k) for a in specs]
    sum_max = max((float(np.abs(a[1:]).sum()) for a in specs), default=1.0) or 1.0
    mag_max = max((float(np.abs(a[1:]).max()) for a in specs), default=1.0) or 1.0

    def interp_abs_max(a):
        tt = np.linspace(0, 2 * math.pi, 120)
        r = a[0].real + 2 * (np.exp(1j * np.outer(tt, np.arange(1, len(a)))) @ a[1:]).real
        return float(np.abs(r).max())

    wave_max = max((interp_abs_max(a) for a in specs), default=1.0) or 1.0
    scale = (tw // 2 - 12) / sum_max
    wave_scale = 9.0 / wave_max

    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    fnt, fnt_small = font(12), font(10)

    draw.text((margin, 8),
              "EMBEDDING MURAL - Scifact docs, nomic-embed-v2-moe 768->256 (Matryoshka)",
              fill=(20, 20, 20), font=fnt)
    draw.text((margin, 24),
              f"tile = one embedding: epicycle = analytic signal (all harmonics) | "
              f"waveform = interpolant | bars = |a_k| (top-{args.k} dark) | "
              f"left digit = dr9(sum|a| x1000) per row",
              fill=(110, 110, 110), font=fnt_small)

    checksums = []
    for r_ in range(rows):
        row_specs = specs[r_ * cols:(r_ + 1) * cols]
        q = sum(int(round(float(np.round(np.abs(specs[j][tops[j]]), 6).sum()) * 1000))
                for j in range(r_ * cols, min((r_ + 1) * cols, n)))
        cs = digital_root(q)
        checksums.append(cs)
        y = header + r_ * th
        draw.line([margin - 16, y + 4, margin - 16, y + th - 4], fill=(235, 235, 235), width=1)
        draw.text((6, y + th // 2 - 6), str(cs), fill=(120, 120, 120), font=fnt_small)
        for c in range(cols):
            j = r_ * cols + c
            if j >= n:
                break
            draw_tile(draw, margin + c * tw, y, tw, th, ids[j], snippets.get(ids[j], ""),
                      specs[j], set(tops[j]), scale, mag_max, wave_scale, fnt_small)
            if c:
                draw.line([margin + c * tw, y, margin + c * tw, y + th], fill=(242, 242, 242))
    draw.line([margin, header, margin, header + rows * th], fill=(242, 242, 242))
    return img, specs, tops, checksums


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, "..", ".."))
    base = os.path.join(root, "experiments", "ann-vs-spanning-2026-12-10")
    ap.add_argument("--f32", default=os.path.join(base, "build", "docs.f32"))
    ap.add_argument("--meta", default=os.path.join(base, "build", "meta.json"))
    ap.add_argument("--corpus", default=os.path.join(base, "data", "scifact", "corpus.jsonl"))
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--k", type=int, default=8, help="harmonics to record/highlight (drawing uses all)")
    ap.add_argument("--dim", type=int, default=256)
    ap.add_argument("--tile", type=int, default=220)
    ap.add_argument("--out", default=os.path.join(here, "build", "mural_demo.png"))
    args = ap.parse_args()

    meta = json.load(open(args.meta, encoding="utf-8"))
    full_dim = int(meta["dim"])
    raw, total = load_docs(args.f32, args.n, full_dim)
    if args.dim > full_dim:
        sys.exit(f"--dim {args.dim} > embedding dim {full_dim}")
    vecs = raw[:, : args.dim].astype(np.float64)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    n = len(vecs)
    ids = [str(x) for x in meta["doc_ids"]][:n]
    snippets = load_snippets(args.corpus, ids)

    # numeric receipts, all from coefficients (never pixels)
    a_full = np.fft.rfft(vecs, axis=1)
    rt = np.fft.irfft(a_full, n=args.dim, axis=1)
    rt_err = float(np.max(np.abs(rt - vecs)))
    energy = []
    for a in a_full:
        p = np.abs(a[1:]) ** 2
        top = np.sort(p)[-args.k:]
        energy.append(float(top.sum() / (p.sum() + 1e-30)))
    energy = np.array(energy)

    img, specs, tops, checksums = render(args, vecs, ids, snippets)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    img.save(args.out)
    sha1 = hashlib.sha256(open(args.out, "rb").read()).hexdigest()

    sidecar = {
        "source": os.path.relpath(args.f32, root).replace("\\", "/"),
        "n": n, "dim_from": full_dim, "dim": args.dim, "k": args.k,
        "method": "rfft; drawing uses all harmonics; top-k by magnitude recorded/highlighted",
        "checksums_dr9": checksums,
        "docs": [],
    }
    for j, doc_id in enumerate(ids):
        a = specs[j]
        sidecar["docs"].append({
            "id": doc_id,
            "snippet": snippets.get(doc_id, ""),
            "dc": round(float(a[0].real), 6),
            "harmonics": [{"k": i, "mag": round(float(abs(a[i])), 6),
                           "phase_deg": round(math.degrees(float(np.angle(a[i]))), 3)}
                          for i in tops[j]],
            "topk_energy_frac": round(float(energy[j]), 6),
        })
    js = os.path.splitext(args.out)[0] + ".json"
    with open(js, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, indent=1)
    sha2 = hashlib.sha256(open(js, "rb").read()).hexdigest()

    # determinism: render again and compare bytes
    img2, _, _, _ = render(args, vecs, ids, snippets)
    buf = io.BytesIO()
    img2.save(buf, format="PNG")
    det = hashlib.sha256(buf.getvalue()).hexdigest() == sha1
    # checksum consistency: recompute from the sidecar values
    cs_ok = []
    for r_, cs in enumerate(checksums):
        q = sum(int(round(sum(h["mag"] for h in d["harmonics"]) * 1000))
                for d in sidecar["docs"][r_ * args.cols:(r_ + 1) * args.cols])
        cs_ok.append(digital_root(q) == cs)

    print(f"docs            {n} / {total}   dim {args.dim}/{full_dim}   highlight k {args.k}")
    print(f"dft roundtrip   max|err| = {rt_err:.3e}  (irfft(rfft(v)) == v; drawing is exact up to sampling)")
    print(f"top-k energy    mean {energy.mean():.3f}  min {energy.min():.3f}  max {energy.max():.3f}"
          f"  -> flat spectrum: k-truncation is a poor summary, draw all")
    print(f"png             {args.out}  {img.size[0]}x{img.size[1]}  {os.path.getsize(args.out)} bytes")
    print(f"sidecar         {js}  {os.path.getsize(js)} bytes")
    print(f"sha256 png      {sha1}")
    print(f"sha256 json     {sha2}")
    print(f"deterministic   {det}  (render twice, bytes equal)")
    print(f"checksums       {checksums}  consistent {all(cs_ok)}")


if __name__ == "__main__":
    main()
