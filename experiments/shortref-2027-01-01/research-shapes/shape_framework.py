"""WP10 shape-agnostic carving research framework.

Self-contained probe. Compares alternative carving "shapes" (loci) against the
circle/phasor baseline using the same fixtures, ring count, sample count and
metrics. No production code is touched. Raw is used only as test oracle.

Representation model (proxy for Engine1 wavelet form):
  - each code = R rings, each ring value in [0, K)
  - waveform = sum_rings rotate(shape_r[value_r], freq_r * t)   (L samples, I/Q int32)
  - decode = DFT bin per freq -> nearest point on shape_r point set
  - storage per code = L samples * 2 channels * 4 bytes (+ shared setting bytes)

This is a research probe, not a production codec. See RESEARCH.md.
"""
import time
import numpy as np

SCALE = 1 << 14
K = 64
R = 3
L = 8
FREQS = [1, 2, 3]
RAW_BYTES_PER_CODE = 3   # 3 rings * 6 bits fits in 3 bytes


def _scale_pts(pts):
    pts = np.asarray(pts, dtype=np.float64)
    # normalize to [-1,1] then scale
    if pts.size == 0:
        return np.zeros((K, 2), dtype=np.int32)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    span = np.where(hi - lo > 1e-12, hi - lo, 1.0)
    norm = (pts - lo) / span * 2.0 - 1.0
    return np.rint(norm * SCALE).astype(np.int32)


def circle_shape(K, radius=SCALE):
    ang = np.arange(K) * (2.0 * np.pi / K)
    pts = np.column_stack([np.cos(ang), np.sin(ang)]) * (radius / SCALE)
    return _scale_pts(pts)


def polygon_shape(K, sides=6):
    verts = []
    for i in range(sides):
        a = i * (2.0 * np.pi / sides)
        verts.append((np.cos(a), np.sin(a)))
    verts = np.asarray(verts, dtype=np.float64)
    v = np.vstack([verts, verts[0]])
    seg = np.diff(v, axis=0)
    seglen = np.linalg.norm(seg, axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seglen)])
    total = cum[-1]
    s = np.linspace(0.0, total, K, endpoint=False)
    out = np.zeros((K, 2), dtype=np.float64)
    for i in range(K):
        idx = int(np.searchsorted(cum, s[i], side="right") - 1)
        idx = min(max(idx, 0), sides - 1)
        t = (s[i] - cum[idx]) / max(seglen[idx], 1e-12)
        out[i] = verts[idx] + t * (verts[(idx + 1) % sides] - verts[idx])
    return _scale_pts(out)


def lissajous_shape(K, a=3, b=2, delta=np.pi / 2):
    t = np.linspace(0.0, 2.0 * np.pi, K, endpoint=False)
    x = np.sin(a * t + delta)
    y = np.sin(b * t)
    return _scale_pts(np.column_stack([x, y]))


def spline_shape(K, n_ctrl=8):
    ctrl = []
    for i in range(n_ctrl):
        a = i * (2.0 * np.pi / n_ctrl)
        ctrl.append((np.cos(a), np.sin(a)))
    ctrl = np.asarray(ctrl, dtype=np.float64)
    n = len(ctrl)
    ts = np.linspace(0.0, float(n), K, endpoint=False)
    out = np.zeros((K, 2), dtype=np.float64)

    def cr(p0, p1, p2, p3, u):
        return 0.5 * (
            2 * p1
            + (-p0 + p2) * u
            + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
            + (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u
        )

    for j, t in enumerate(ts):
        i = int(np.floor(t)) % n
        u = t - np.floor(t)
        p0 = ctrl[(i - 1) % n]
        p1 = ctrl[i]
        p2 = ctrl[(i + 1) % n]
        p3 = ctrl[(i + 2) % n]
        out[j, 0] = cr(p0[0], p1[0], p2[0], p3[0], u)
        out[j, 1] = cr(p0[1], p1[1], p2[1], p3[1], u)
    return _scale_pts(out)


def spiral_tree_shape(K, turns=3):
    t = np.arange(K, dtype=np.float64)
    r = 1.0 - t / max(K - 1, 1)
    theta = t * (turns * 2.0 * np.pi / K)
    x = r * np.cos(theta)
    y = r * np.sin(theta)
    return _scale_pts(np.column_stack([x, y]))


def grid_shape(K):
    side = int(np.ceil(np.sqrt(K)))
    xs = np.linspace(-1.0, 1.0, side)
    ys = np.linspace(-1.0, 1.0, side)
    X, Y = np.meshgrid(xs, ys)
    pts = np.column_stack([X.ravel(), Y.ravel()])[:K]
    if pts.shape[0] < K:
        pad = np.repeat(pts[-1:], K - pts.shape[0], axis=0)
        pts = np.vstack([pts, pad])
    return _scale_pts(pts)


SHAPE_FACTORIES = {
    "circle": lambda: circle_shape(K),
    "polygon4": lambda: polygon_shape(K, 4),
    "polygon6": lambda: polygon_shape(K, 6),
    "lissajous_3_2": lambda: lissajous_shape(K, 3, 2),
    "spline_catmull": lambda: spline_shape(K, 8),
    "spiral_tree": lambda: spiral_tree_shape(K, 3),
    "grid_basis": lambda: grid_shape(K),
}


class Shape:
    def __init__(self, name, points):
        self.name = name
        self.points = np.asarray(points, dtype=np.int32)
        assert self.points.shape == (K, 2), (name, self.points.shape)

    @property
    def setting_bytes(self):
        return int(self.points.nbytes + 128)  # +metadata overhead


def make_shape_set(factory_name):
    pts = SHAPE_FACTORIES[factory_name]()
    return [Shape(factory_name, pts) for _ in range(R)]


def encode(codes, shapes, freqs=FREQS, L=L):
    codes = np.asarray(codes)
    N, Rr = codes.shape
    assert Rr == len(shapes)
    ring_pts = np.zeros((N, Rr, 2), dtype=np.float64)
    for r in range(Rr):
        ring_pts[:, r, :] = shapes[r].points[codes[:, r]]
    wave = np.zeros((N, L, 2), dtype=np.int64)
    t = np.arange(L)
    for r in range(Rr):
        fr = freqs[r]
        base = ring_pts[:, r, :]
        for ti in range(L):
            ang = fr * ti * (2.0 * np.pi / L)
            ca, sa = np.cos(ang), np.sin(ang)
            xr = base[:, 0] * ca - base[:, 1] * sa
            yr = base[:, 0] * sa + base[:, 1] * ca
            wave[:, ti, 0] += np.rint(xr).astype(np.int64)
            wave[:, ti, 1] += np.rint(yr).astype(np.int64)
    return wave.astype(np.int32)


def decode(wave, shapes, freqs=FREQS, L=L):
    wave = np.asarray(wave)
    N = wave.shape[0]
    Rr = len(shapes)
    wave_c = wave[:, :, 0].astype(np.float64) + 1j * wave[:, :, 1].astype(np.float64)
    t = np.arange(L)
    decoded = np.zeros((N, Rr), dtype=np.int64)
    margins = np.zeros((N, Rr), dtype=np.float64)
    min_dist = np.zeros((N, Rr), dtype=np.float64)
    for r in range(Rr):
        fr = freqs[r]
        rot = np.exp(-1j * fr * t * (2.0 * np.pi / L))
        X = (wave_c * rot[None, :]).sum(axis=1) / float(L)
        pts = shapes[r].points.astype(np.float64)
        pts_c = pts[:, 0] + 1j * pts[:, 1]
        diff = X[:, None] - pts_c[None, :]
        dist = np.abs(diff)
        order = np.argsort(dist, axis=1)
        nn = order[:, 0]
        second = order[:, 1]
        d1 = dist[np.arange(N), nn]
        d2 = dist[np.arange(N), second]
        decoded[:, r] = nn
        margins[:, r] = (d2 - d1) / np.where(d2 > 0, d2, 1.0)
        min_dist[:, r] = d1
    return decoded, margins, min_dist


def make_fixtures(N, K, R, rng):
    fixtures = {}
    fixtures["uniform"] = rng.integers(0, K, size=(N, R), dtype=np.int64)
    ramp = (np.arange(N)[:, None] * 7 + np.arange(R)[None, :]) % K
    fixtures["smooth_ramp"] = np.broadcast_to(ramp, (N, R)).copy().astype(np.int64)
    sparse = np.zeros((N, R), dtype=np.int64)
    mask = rng.random((N, R)) < 0.05
    sparse[mask] = rng.integers(1, K, size=mask.sum(), dtype=np.int64)
    fixtures["sparse"] = sparse
    edge_vals = np.array([0, K - 1, K // 2], dtype=np.int64)
    fixtures["edge"] = edge_vals[rng.integers(0, len(edge_vals), size=(N, R))]
    w = rng.normal(size=(N, R))
    wmin = w.min(axis=0, keepdims=True)
    wmax = w.max(axis=0, keepdims=True)
    q = np.rint((w - wmin) / np.where(wmax - wmin > 0, wmax - wmin, 1.0) * (K - 1)).astype(np.int64)
    fixtures["quantized_weights"] = q
    return fixtures


def evaluate(shape_name, codes, rng_seed=0):
    shapes = make_shape_set(shape_name)
    codes = np.asarray(codes, dtype=np.int64)
    N = codes.shape[0]

    t0 = time.perf_counter()
    wave = encode(codes, shapes)
    t_enc = time.perf_counter() - t0

    t0 = time.perf_counter()
    dec, margins, min_dist = decode(wave, shapes)
    t_dec = time.perf_counter() - t0

    exact_rows = np.all(dec == codes, axis=1)
    exact_rate = float(exact_rows.mean())
    miss_rate = 1.0 - exact_rate
    if (~exact_rows).any():
        verr = np.abs(dec[~exact_rows] - codes[~exact_rows])
        max_val_err = int(verr.max())
        mean_val_err = float(verr.mean())
    else:
        max_val_err = 0
        mean_val_err = 0.0

    # determinism
    wave2 = encode(codes, shapes)
    det_enc = bool(np.array_equal(wave, wave2))
    dec2, _, _ = decode(wave, shapes)
    det_dec = bool(np.array_equal(dec, dec2))

    # noise stress (deterministic)
    rng = np.random.default_rng(12345)
    noise_exact = {}
    for amp in (0, 64, 256, 1024, 4096):
        if amp == 0:
            noisy = wave.copy()
        else:
            noisy = wave.astype(np.int64) + rng.integers(-amp, amp + 1, wave.shape, dtype=np.int64)
            noisy = noisy.astype(np.int32)
        d, _, _ = decode(noisy, shapes)
        noise_exact[str(amp)] = float(np.mean(np.all(d == codes, axis=1)))

    setting_bytes = sum(s.setting_bytes for s in shapes)
    total_bytes = N * L * 2 * 4 + setting_bytes
    raw_bytes = N * RAW_BYTES_PER_CODE
    ratio = total_bytes / raw_bytes

    return {
        "shape": shape_name,
        "N": int(N),
        "R": int(codes.shape[1]),
        "K": int(K),
        "L": int(L),
        "exact_rate": exact_rate,
        "miss_rate": miss_rate,
        "max_val_err": max_val_err,
        "mean_val_err": mean_val_err,
        "margin_min": float(margins.min()),
        "margin_mean": float(margins.mean()),
        "min_dist_mean": float(min_dist.mean()),
        "enc_ms": t_enc * 1000.0,
        "dec_ms": t_dec * 1000.0,
        "us_per_code_enc": t_enc * 1e6 / N,
        "us_per_code_dec": t_dec * 1e6 / N,
        "setting_bytes": int(setting_bytes),
        "total_bytes": int(total_bytes),
        "raw_bytes": int(raw_bytes),
        "ratio_vs_raw": float(ratio),
        "deterministic_enc": det_enc,
        "deterministic_dec": det_dec,
        "noise_exact": noise_exact,
    }
