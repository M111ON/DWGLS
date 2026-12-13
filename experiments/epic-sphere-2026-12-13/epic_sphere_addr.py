"""Equal-area address map for the epic-sphere.

Locked design (stage 1 verdict): address by z = cos(2a) and the azimuth delta,
NOT by the raw gear angle. z is uniform over the sphere, so 144 x 144 cells are
exactly equal-area: each cell has solid angle 4*pi / 20736.

A block at address i sits at cell centre decode(i). The gear angle that puts it
there is a = acos(z)/2 (derived, not stored).
"""
import math
import numpy as np

N = 144
N_CELL = N * N            # 20736
TAU = 2.0 * math.pi


def encode_pair(p, *, n_lat=N, n_lon=N, flip_z=False, swap=False, use_asin=False):
    """unit vector(s) -> cell index for n_lat latitude bands x n_lon longitude.

    Equal-area for any (n_lat, n_lon): the band count comes from z, which is
    uniform on the sphere. Mutations exist only so tests can go red.
    """
    p = np.asarray(p, float)
    z = np.clip(p[..., 2], -1.0, 1.0)
    if use_asin:                       # wrong on purpose: angle-uniform instead of z
        z = np.arcsin(z) * (2.0 / math.pi)
    if flip_z:                         # wrong on purpose: mirror the pole
        z = -z
    zi = np.clip(np.floor((1.0 - z) / 2.0 * n_lat).astype(int), 0, n_lat - 1)
    delta = np.arctan2(p[..., 1], p[..., 0]) + math.pi
    di = np.floor(delta / TAU * n_lon).astype(int) % n_lon
    if swap:                           # wrong on purpose: swap the two axes
        zi, di = di, zi
    return zi * n_lon + di


def decode_pair(idx, *, n_lat=N, n_lon=N, center=True):
    """cell index -> unit vector at the cell centre (or corner when center=False)."""
    idx = np.asarray(idx)
    zi, di = idx // n_lon, idx % n_lon
    off = 0.5 if center else 0.0
    z = 1.0 - 2.0 * (zi + off) / n_lat
    delta = (di + off) / n_lon * TAU - math.pi
    r = np.sqrt(np.clip(1.0 - z * z, 0.0, None))
    return np.stack([r * np.cos(delta), r * np.sin(delta), z], axis=-1)


def encode(p, *, n=N, **kw):
    return encode_pair(p, n_lat=n, n_lon=n, **kw)


def decode(idx, *, n=N, **kw):
    return decode_pair(idx, n_lat=n, n_lon=n, **kw)


def gear_angles(p):
    """address point -> (alpha, delta) of the two gears. alpha is derived from z."""
    p = np.asarray(p, float)
    z = np.clip(p[..., 2], -1.0, 1.0)
    alpha = 0.5 * np.arccos(z)
    delta = np.arctan2(p[..., 1], p[..., 0])
    return alpha, delta


def cell_solid_angle():
    """exact solid angle of one cell, from the equal-area design."""
    return 4.0 * math.pi / N_CELL
