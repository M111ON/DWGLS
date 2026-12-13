#!/usr/bin/env python3
"""epic-sphere probe -- stage 1 (pure math, no runtime integration).

Question: can a 2-epicycle rotation map serve as a lossless address map on S^2?

Model (intrinsic, "rotate about the centre only"):
    p(a, b) = R_x(b) . R_y(a) . p0
1 gear  = 1 angle = a curve on the sphere (height h = cos is swept fully).
2 gears = 2 angles = a surface map (torus -> S^2).

We measure, on the real address space 20736 = 144 x 144 equal-area cells:
  [1] discrete rotation count  (CRT condition gcd(n1,n2)=1)
  [2] orbit closure for a gear ratio
  [3] coverage / uniformity for 1 dof, 2 dof free, 2 dof meshed
  [4] injectivity (covering degree) -- catches a double cover before storage
  [5] height sweep

Run:  python epic_sphere_probe.py
Out:  epic_sphere_report.txt, epic_sphere.svg
"""
import math
import numpy as np

TAU = 2.0 * math.pi
N_LAT = 144
N_LON = 144
N_CELL = N_LAT * N_LON          # 20736, the real address space
P0 = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------- geometry
def sphere_points(a, b, p0=P0):
    """p = R_x(b) . R_y(a) . p0, vectorised over arrays a, b."""
    ca, sa = np.cos(a), np.sin(a)
    cb, sb = np.cos(b), np.sin(b)
    x0, y0, z0 = p0
    x1 = ca * x0 + sa * z0
    y1 = y0
    z1 = -sa * x0 + ca * z0
    x2 = x1
    y2 = cb * y1 - sb * z1
    z2 = sb * y1 + cb * z1
    return np.stack(np.broadcast_arrays(x2, y2, z2), axis=-1)


def hopf_points(alpha, delta):
    """Rotate z-hat about the xy-axis (cos d, sin d) by 2*alpha -- the Hopf form.

    p = (sin2a cos d, sin2a sin d, cos2a): z depends on alpha only, and
    alpha is uniform => equal-area on the sphere, no pole squeeze.
    """
    s = np.sin(2.0 * alpha)
    x, y, z = s * np.cos(delta), s * np.sin(delta), np.cos(2.0 * alpha)
    return np.stack(np.broadcast_arrays(x, y, z), axis=-1)


def cells(p):
    """Equal-area lat/long binning: (1-z)/2 is uniform on the sphere."""
    z = np.clip(p[..., 2], -1.0, 1.0)
    lat = np.clip(np.floor((1.0 - z) / 2.0 * N_LAT).astype(int), 0, N_LAT - 1)
    lon = np.floor((np.arctan2(p[..., 1], p[..., 0]) + math.pi) / TAU * N_LON)
    lon = lon.astype(int) % N_LON
    return lat * N_LON + lon


def occupancy(idx):
    idx = np.asarray(idx).ravel()
    counts = np.bincount(idx, minlength=N_CELL)
    hit = counts[counts > 0]
    n = counts.sum()
    prob = hit / n
    return dict(
        samples=int(n),
        hit=int(hit.size),
        coverage=hit.size / N_CELL,
        max=int(hit.max()),
        mean=float(hit.mean()),
        entropy=float(-(prob * np.log2(prob)).sum()),
    )


# ---------------------------------------------------------------- [1] CRT
def q_axis_angle(axis, theta):
    axis = np.asarray(axis, float)
    axis /= np.linalg.norm(axis)
    h = theta / 2.0
    return np.array([math.cos(h), *(math.sin(h) * axis)])


def q_mul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ])


def q_pow(q, n):
    r = np.array([1.0, 0.0, 0.0, 0.0])
    for _ in range(n):
        r = q_mul(r, q)
    return r


def distinct_rotations(n1, n2, u1=(0, 1, 0), u2=(1, 0, 0)):
    q1 = q_axis_angle(u1, TAU / n1)
    q2 = q_axis_angle(u2, TAU / n2)
    seen = set()
    for a in range(n1):
        qa = q_pow(q1, a)
        for b in range(n2):
            q = q_mul(qa, q_pow(q2, b))
            for c in q:                    # canonical: w=0 at 180deg, so use
                if abs(c) > 1e-9:          # the first non-zero component
                    if c < 0:
                        q = -q
                    break
            seen.add(tuple(np.round(q, 10)))
    return len(seen)


# ---------------------------------------------------------------- [4] area
def cover_area_ratio(n=240):
    """(1/4pi) * integral |J| over the full torus = covering degree."""
    g = np.linspace(0.0, TAU, n, endpoint=False)
    A, B = np.meshgrid(g, g, indexing="ij")
    d = TAU / n
    dp1 = (sphere_points(A + d, B) - sphere_points(A - d, B)) / (2 * d)
    dp2 = (sphere_points(A, B + d) - sphere_points(A, B - d)) / (2 * d)
    jac = np.linalg.norm(np.cross(dp1.reshape(-1, 3), dp2.reshape(-1, 3)), axis=1)
    return jac.sum() * d * d / (4 * math.pi)


# ---------------------------------------------------------------- svg
def hsv_hex(h, s, v):
    c = v * s
    hp = (h % 360) / 60.0
    x = c * (1 - abs(hp % 2 - 1))
    r, g, b = [(c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x)][int(hp) % 6]
    m = v - c
    return "#%02x%02x%02x" % tuple(int(round((q + m) * 255)) for q in (r, g, b))


def write_svg(points, path):
    """Three orthographic views, coloured by height z."""
    idx = np.linspace(0, len(points) - 1, min(3500, len(points))).astype(int)
    pts = points[idx]
    W, H, R = 3 * 340, 380, 130
    views = [(0, 1, "view along Z", "x", "y"),
             (0, 2, "view along Y", "x", "z"),
             (1, 2, "view along X", "y", "z")]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}">',
           f'<rect width="100%" height="100%" fill="#0d1117"/>']
    for i, (ia, ib, title, la, lb) in enumerate(views):
        cx, cy = 170 + 340 * i, 210
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" '
                   f'stroke="#30363d" stroke-width="1"/>')
        out.append(f'<text x="{cx}" y="40" fill="#c9d1d9" font-family="monospace" '
                   f'font-size="13" text-anchor="middle">{title}</text>')
        out.append(f'<text x="{cx}" y="60" fill="#8b949e" font-family="monospace" '
                   f'font-size="11" text-anchor="middle">colour = height z</text>')
        for p in pts:
            z = float(p[2])
            col = hsv_hex(240 * (1 - (z + 1) / 2), 0.85, 0.95)
            out.append(f'<circle cx="{cx + p[ia] * R:.1f}" cy="{cy - p[ib] * R:.1f}" '
                       f'r="1.3" fill="{col}" fill-opacity="0.55"/>')
        out.append(f'<text x="{cx}" y="{H - 8}" fill="#8b949e" font-family="monospace" '
                   f'font-size="11" text-anchor="middle">{la} / {lb}</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


# ---------------------------------------------------------------- main
def main():
    log = []

    def say(s=""):
        print(s)
        log.append(s)

    say("epic-sphere probe -- stage 1")
    say(f"address space = {N_CELL} = {N_LAT} x {N_LON} equal-area cells")
    say()

    # [1] discrete rotation count
    say("[1] distinct rotation pairs  |{q1^a q2^b}|")
    say("    independent axes -> always n1*n2 (CRT is NOT the condition here)")
    for n1, n2 in [(8, 3), (8, 4), (3, 3), (12, 2)]:
        got = distinct_rotations(n1, n2)
        say(f"  ({n1:2d},{n2:2d}) indep   got={got:3d}  n1*n2={n1 * n2:3d}  "
            f"{'PASS' if got == n1 * n2 else 'FAIL'}")
    say("    same axis -> collapses to lcm(n1,n2):")
    for n1, n2 in [(8, 3), (8, 4)]:
        got = distinct_rotations(n1, n2, u2=(0, 1, 0))
        exp = math.lcm(n1, n2)
        say(f"  ({n1:2d},{n2:2d}) same    got={got:3d}  lcm={exp:3d}  "
            f"{'PASS' if got == exp else 'FAIL'}")
    assert distinct_rotations(8, 4) == 32
    assert distinct_rotations(8, 4, u2=(0, 1, 0)) == 8 != 32
    say("  mutation: force same axis turns 32 -> 8 : TEST CAN FAIL  PASS")
    say()

    # [2] orbit closure for a ratio k1:k2
    say("[2] orbit closure: |p(2pi) - p(0)|")
    for k1, k2, tag in [(3, 1, "rational"), (8, 3, "rational"),
                        (math.sqrt(2), 1.0, "irrational")]:
        p0 = sphere_points(np.array(0.0), np.array(0.0))
        p1 = sphere_points(np.array(TAU * k1), np.array(TAU * k2))
        err = float(np.linalg.norm(p1 - p0))
        say(f"  k={k1:.4f}:{k2:.1f} {tag:10s} closure error={err:.6f}  "
            f"{'closed' if err < 1e-9 else 'dense (never closes)'}")
    say("  a closed ratio is a 1-D curve on the sphere, not a surface")
    say()

    # [3] coverage / uniformity
    say("[3] coverage on 20736 cells")
    t = np.linspace(0, TAU, 200000, endpoint=False)

    p = sphere_points(t, 0 * t)                     # one gear
    o = occupancy(cells(p))
    say(f"  V1  1 gear (1 dof)        : hit={o['hit']:5d} cov={o['coverage']:.4f} "
        f"max={o['max']:3d} H={o['entropy']:.2f}")

    g = np.linspace(0, TAU, 400, endpoint=False)
    A, B = np.meshgrid(g, g, indexing="ij")
    p = sphere_points(A, B)                         # two gears free
    o = occupancy(cells(p))
    say(f"  V2  2 gears free (2 dof)  : hit={o['hit']:5d} cov={o['coverage']:.4f} "
        f"max={o['max']:3d} H={o['entropy']:.2f}")

    p = sphere_points(t, -(8 / 3) * t)              # meshed: 1 dof again
    o = occupancy(cells(p))
    say(f"  V3  2 gears meshed (1dof): hit={o['hit']:5d} cov={o['coverage']:.4f} "
        f"max={o['max']:3d} H={o['entropy']:.2f}")

    al = (np.arange(400) + 0.5) / 400 * (math.pi / 2)
    de = np.linspace(0, TAU, 400, endpoint=False)
    A, B = np.meshgrid(al, de, indexing="ij")
    o = occupancy(cells(hopf_points(A, B)))
    say(f"  V4  Hopf, alpha uniform   : hit={o['hit']:5d} cov={o['coverage']:.4f} "
        f"max={o['max']:3d} H={o['entropy']:.2f}")

    u = (np.arange(400) + 0.5) / 400
    Zg, Dg = np.meshgrid(u, de, indexing="ij")
    al2 = 0.5 * np.arccos(1 - 2 * Zg)        # z = cos2a uniform -> equal area
    o = occupancy(cells(hopf_points(al2, Dg)))
    say(f"  V5  Hopf, z uniform      : hit={o['hit']:5d} cov={o['coverage']:.4f} "
        f"max={o['max']:3d} H={o['entropy']:.2f}")
    say(f"  ideal uniform entropy = log2({N_CELL}) = {math.log2(N_CELL):.2f} bits")
    say()

    # [4] injectivity / covering degree
    deg = cover_area_ratio()
    say("[4] injectivity (covering degree)")
    say(f"  area / 4pi = {deg:.3f}   (integer degree means a multi-cover)")
    g = np.linspace(0, TAU, 400, endpoint=False)
    A, B = np.meshgrid(g, g, indexing="ij")
    p = sphere_points(A, B).reshape(-1, 3)
    uniq = len(np.unique(np.round(p, 6), axis=0))
    say(f"  addresses={len(p)}  distinct points={uniq}  "
        f"multiplicity={len(p) / uniq:.3f}")
    if deg > 1.5:
        say("  => DOUBLE COVER: (a,b) and (pi-a, pi-b) land on the same point.")
        say("     R_x(b).R_y(a).p0 is really lat/long: a = polar, b = azimuth.")
        say("     Fix: the Hopf form q(a,b).z.q* is degree 1 (V4), but its cell")
        say("     density is 2*sin2a da, so equal teeth in angle still pile up at")
        say("     the pole. Address by (z, delta) instead -> V5 is equal-area.")
    say()

    # [5] height
    say("[5] height sweep, one gear")
    p = sphere_points(t, 0 * t)
    say(f"  h = z in [{p[:, 2].min():.4f}, {p[:, 2].max():.4f}]  "
        f"(one rotation already spans the full range)")
    say("  but azimuth is locked to h: 1 angle cannot set height and azimuth independently.")
    say()

    with open("epic_sphere_report.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")

    # drawing: the equal-area Hopf grid
    al = np.linspace(0, math.pi / 2, 200, endpoint=False)
    de = np.linspace(0, TAU, 200, endpoint=False)
    A, B = np.meshgrid(al, de, indexing="ij")
    write_svg(hopf_points(A, B).reshape(-1, 3), "epic_sphere.svg")
    print("wrote epic_sphere_report.txt, epic_sphere.svg")


if __name__ == "__main__":
    main()
