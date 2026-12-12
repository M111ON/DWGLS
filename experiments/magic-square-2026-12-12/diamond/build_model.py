#!/usr/bin/env python3
"""
Build the 45-degree (diamond) embedding model for the 4x4 cells + 9 interior vertices
from the 24x24 mesh with alternating band widths 3,4,3,4,3,4,3.
All numbers computed by this script (receipts). No external data.
"""
import math
import json
import os

# --- Part A: original axis-aligned mesh ---
bands = [3,4,3,4,3,4,3]
assert sum(bands) == 24
assert len(bands) == 7

xs = [0]
for b in bands:
    xs.append(xs[-1] + b)
assert xs == [0,3,7,10,14,17,21,24]

cells_rect = []
for i in range(7):
    for j in range(7):
        x0,x1 = xs[i], xs[i+1]
        y0,y1 = xs[j], xs[j+1]
        w,h = x1-x0, y1-y0
        cx,cy = (x0+x1)/2.0, (y0+y1)/2.0
        cells_rect.append({
            "ij": (i,j),
            "x0": x0, "x1": x1, "y0": y0, "y1": y1,
            "w": w, "h": h, "area": w*h,
            "center": (cx,cy)
        })

print("=== Part A: 24x24 mesh ===")
print(f"bands={bands}, sum={sum(bands)}")
print(f"gridlines xs={xs}")
print(f"total rect cells = {len(cells_rect)} (7x7)")

# rotate point (x,y) by 45 degrees about center (12,12)
cx0, cy0 = 12.0, 12.0

def rot45(x, y):
    dx, dy = x - cx0, y - cy0
    c = math.cos(math.radians(45))
    s = math.sin(math.radians(45))
    X = cx0 + dx*c - dy*s
    Y = cy0 + dx*s + dy*c
    return (X, Y)

grid_pts = []
for i, x in enumerate(xs):
    for j, y in enumerate(xs):
        X, Y = rot45(x, y)
        grid_pts.append({"ix": i, "iy": j, "x": x, "y": y, "X": X, "Y": Y})

print("\n=== Part B: rotated 8x8 grid intersection points (about center 12,12) ===")
for gp in grid_pts:
    print(f" (ix={gp['ix']},iy={gp['iy']}) orig=({gp['x']},{gp['y']}) -> rot=({gp['X']:.6f},{gp['Y']:.6f})")

Xs = [gp["X"] for gp in grid_pts]
Ys = [gp["Y"] for gp in grid_pts]
print(f"\nrotated X range: [{min(Xs):.6f}, {max(Xs):.6f}]")
print(f"rotated Y range: [{min(Ys):.6f}, {max(Ys):.6f}]")

print("\n=== Part C: try diamond (u,v) params u=i+j, v=i-j (grid indices) ===")
for gp in grid_pts:
    i, j = gp["ix"], gp["iy"]
    u = i + j
    v = i - j
    print(f" (ix,iy)=({i},{j}) -> (u,v)=({u},{v}) orig=({gp['x']},{gp['y']})")

os.makedirs("experiments/magic-square-2026-12-12/diamond", exist_ok=True)
with open("experiments/magic-square-2026-12-12/diamond/model_partA.json", "w", encoding="utf-8") as f:
    json.dump({"bands": bands, "xs": xs, "rect_cells_count": len(cells_rect)}, f, indent=2)
print("\nSaved model_partA.json")
