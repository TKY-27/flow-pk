"""Gaivota's proportions and the one surface her skin is cut from.

Metres. +Y is forward (the nose), +X right, Z up. The origin lies between the skids at their soles, below the mast.
"""
from __future__ import annotations

import numpy as np
import shapely
from scipy.interpolate import CubicSpline
from shapely.geometry import Polygon

from ...kit.mesh import patch, unit
from ...kit.sdf import round_poly

HUB = np.array([0.0, 0.0, 3.12])
ROTOR_R, CHORD, BLADES, MAST_TILT = 5.1, 0.29, 4, np.radians(3.5)
TAIL_HUB = np.array([-0.27, -6.36, 2.62])
TAIL_R, TAIL_CHORD, TAIL_BLADES = 0.93, 0.18, 2
FLOOR, CEILING, WALL = 0.665, 1.945, 0.045
SKID_X, SKID_R, SKID_Y = 1.02, 0.042, (-1.45, 1.55)
CROSS_Y = (-0.78, 0.92)
DOOR_Y = (-0.47, 1.045)       # clear opening of the sliding door
DOOR_Z = (0.690, 1.850)
DOOR_TRAVEL = 1.36
NOSE, POD_END, BOOM_END = 2.74, -2.50, -6.30

#        y      top    bottom half    widest  n up  n low
_ST = np.array([
    [2.740, 1.010, 1.010, 0.000, 1.010, 2.0, 2.0],
    [2.715, 1.120, 0.905, 0.150, 1.008, 2.0, 2.0],
    [2.640, 1.215, 0.820, 0.290, 1.005, 2.05, 2.1],
    [2.500, 1.325, 0.735, 0.430, 1.005, 2.1, 2.2],
    [2.280, 1.458, 0.660, 0.560, 1.015, 2.2, 2.3],
    [1.980, 1.625, 0.595, 0.665, 1.035, 2.35, 2.5],
    [1.640, 1.800, 0.547, 0.735, 1.060, 2.55, 2.75],
    [1.260, 1.945, 0.516, 0.775, 1.085, 2.8, 3.0],
    [0.800, 2.030, 0.502, 0.795, 1.105, 3.0, 3.15],
    [0.200, 2.058, 0.500, 0.800, 1.115, 3.1, 3.2],
    [-0.400, 2.060, 0.502, 0.795, 1.125, 3.1, 3.2],
    [-0.950, 2.056, 0.535, 0.765, 1.165, 3.0, 3.0],
    [-1.450, 2.048, 0.655, 0.665, 1.270, 2.7, 2.6],
    [-1.900, 2.040, 0.880, 0.520, 1.430, 2.4, 2.3],
    [-2.300, 2.034, 1.160, 0.375, 1.590, 2.2, 2.1],
    [-2.700, 2.030, 1.385, 0.282, 1.705, 2.05, 2.0],
    [-3.300, 2.028, 1.510, 0.240, 1.769, 2.0, 2.0],
    [-4.300, 2.024, 1.590, 0.205, 1.807, 2.0, 2.0],
    [-5.300, 2.020, 1.665, 0.168, 1.842, 2.0, 2.0],
    [-6.300, 2.016, 1.740, 0.130, 1.878, 2.0, 2.0],
])
# The station coordinate runs along the skin, so the blunt nose is as well resolved as the cabin wall.
_c = np.concatenate([[0], np.cumsum(np.hypot(np.diff(_ST[:, 0]), 0.5 * (np.abs(np.diff(_ST[:, 1])) + np.abs(np.diff(_ST[:, 3])))))])
_SPL = CubicSpline(_c, _ST, axis=0)
_u = np.linspace(0, _c[-1], 1600)
_T = _SPL(_u)
_T[:, 0] = np.minimum.accumulate(_T[:, 0])
_K = 400


def _sections(tab):
    """Points of the right half section from keel to roof, resampled by arc length: (m, K, 2) of x, z, and its length."""
    f = np.linspace(-np.pi / 2, np.pi / 2, 1201)
    c, s = np.abs(np.cos(f)), np.abs(np.sin(f))
    out, L = np.empty((len(tab), _K, 2)), np.empty(len(tab))
    for i, (_, zt, zb, w, zc, nu, nl) in enumerate(tab):
        n = np.where(f > 0, nu, nl)
        x = max(w, 0) * c ** (2 / n)
        z = zc + np.where(f > 0, zt - zc, -(zc - zb)) * s ** (2 / n)
        d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
        L[i] = d[-1]
        q = np.linspace(0, d[-1], _K)
        out[i] = np.column_stack([np.interp(q, d, x), np.interp(q, d, z)])
    return out, L


_SEC, _LEN = _sections(_T)
G = 2.42  # metres per unit of q near the cabin, so that parameters are nearly metric


def u_of(y):
    return np.interp(-np.asarray(y, float), -_T[:, 0], _u)


def _raw(p):
    """(u, g) to a point. g = 0 at the keel, G at the roof line; beyond either the other side begins."""
    u, g = np.clip(p[:, 0], 0, _u[-1]), p[:, 1] / G
    side = np.where((g < 0) | (g > 1), -1.0, 1.0)
    q = np.where(g < 0, -g, np.where(g > 1, 2 - g, g)) * (_K - 1)
    i = np.clip((u / _u[-1] * (len(_u) - 1)).astype(int), 0, len(_u) - 2)
    a = (u - _u[i]) / (_u[1] - _u[0])
    j = np.clip(q.astype(int), 0, _K - 2)
    b = q - j
    S = lambda i, j: _SEC[i, j]
    s = ((1 - a) * (1 - b))[:, None] * S(i, j) + (a * (1 - b))[:, None] * S(i + 1, j) + ((1 - a) * b)[:, None] * S(i, j + 1) + (a * b)[:, None] * S(i + 1, j + 1)
    y = (1 - a) * _T[i, 0] + a * _T[i + 1, 0]
    return np.column_stack([s[:, 0] * side, y, s[:, 1]])


def skin(p, off=0.0):
    """Point and outward normal of the body, `off` metres outside it."""
    p = np.asarray(p, float)
    e = 0.006
    du = _raw(p + [e, 0]) - _raw(np.column_stack([np.maximum(p[:, 0] - e, 0), p[:, 1]]))
    dg = _raw(p + [0, e]) - _raw(p - [0, e])
    n = unit(np.cross(dg, du))
    tip = p[:, 0] < 0.004
    n[tip] = [0, 1, 0]
    flip = (n * (_raw(p) - np.column_stack([np.zeros(len(p)), _raw(p)[:, 1], np.interp(p[:, 0], _u, _T[:, 4])]))).sum(1) < 0
    n[flip & ~tip] *= -1
    return _raw(p) + n * off, n


def inner(off=WALL):
    return lambda p: (lambda x, n: (x, n))(*skin(p, -off))


def g_of(y, z):
    """Height on the right side at a station to the section parameter."""
    y, z = np.broadcast_arrays(np.asarray(y, float), np.asarray(z, float))
    out = np.empty(y.shape)
    for k, (a, b) in enumerate(zip(y.ravel(), z.ravel())):
        i = int(np.clip(np.searchsorted(_u, u_of(a)), 0, len(_u) - 1))
        out.ravel()[k] = np.interp(b, _SEC[i, :, 1], np.linspace(0, 1, _K)) * G
    return out


def side(points, r=0.0):
    """Outline drawn in the side view (y, z), with round corners, to a polygon in skin parameters."""
    q = round_poly(points, r, 7)
    q = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.05) + 1), endpoint=False)[:, None] for a, b in zip(q, np.roll(q, -1, 0))])
    return Polygon(np.column_stack([u_of(q[:, 0]), g_of(q[:, 0], q[:, 1])])).buffer(0)


def metric(p):
    """Chart coordinates: true length along the section at each station."""
    L = np.interp(p[:, 0], _u, _LEN)
    return np.column_stack([p[:, 0], (p[:, 1] - G / 2) / G * L])


def panel(poly, mat, h=0.075, off=0.0, **kw):
    S = (lambda p: skin(p, off)) if off else skin
    return patch(S, poly, h, mat, metric=metric, **kw)


# --- outlines on the right side ----------------------------------------------------------------------------------------

GAP = 0.0045
CREW = side([(2.115, 0.800, .16), (1.175, 0.690, .10), (1.140, 1.835, .11), (1.440, 1.795, .10), (2.030, 1.300, .30)])
CREW_WINDOW = side([(2.010, 1.150, .11), (1.250, 1.120, .07), (1.215, 1.765, .07), (1.425, 1.730, .08), (1.965, 1.275, .16)])
SLIDE = side([(DOOR_Y[0], DOOR_Z[0], .11), (DOOR_Y[1], DOOR_Z[0], .10), (DOOR_Y[1] - .02, DOOR_Z[1], .11), (DOOR_Y[0], DOOR_Z[1], .13)])
SLIDE_WINDOW = side([(-0.335, 1.145, .09), (0.935, 1.130, .09), (0.915, 1.770, .09), (-0.335, 1.770, .11)])
QUARTER = side([(-1.180, 1.330, .11), (-0.625, 1.205, .09), (-0.625, 1.765, .10), (-1.050, 1.745, .13)])
CHIN = side([(2.560, 0.905, .07), (2.030, 0.745, .09), (2.075, 0.985, .10), (2.470, 1.000, .06)])


def _screen():
    """Windscreen: from the scuttle to the roof, bounded by the door post. A post stands on the centre line."""
    foot = [(2.535, 1.170), (2.36, 1.130), (2.180, 1.115)]
    post = [(2.115, 1.290), (1.960, 1.445), (1.700, 1.660), (1.500, 1.800)]
    p = [(float(u_of(y)), float(g_of(y, z))) for y, z in foot + post]
    top = float(u_of(1.40))
    q = [(u_of(2.560), G - 0.030 * G / np.interp(u_of(2.56), _u, _LEN)), *p, (top + 0.04, G - 0.30), (top, G - 0.030)]
    return Polygon(round_poly([(a, b, 0.05) for a, b in q], 0, 6)).buffer(0)


SCREEN = _screen()
HALF = Polygon([(0.0, 0.0), (float(u_of(POD_END)), 0.0), (float(u_of(POD_END)), G), (0.0, G)])
FULL_CUTS = shapely.unary_union([CREW, SLIDE, QUARTER, SCREEN, CHIN])


def strip(y0, y1, z0=None, z1=None, g0=0.0, g1=G):
    """Band of skin between two stations, optionally between two heights on the side."""
    y = np.linspace(y0, y1, 24)
    lo = g_of(y, np.full(24, z0)) if z0 is not None else np.full(24, g0)
    hi = g_of(y, np.full(24, z1)) if z1 is not None else np.full(24, g1)
    return Polygon(np.vstack([np.column_stack([u_of(y), lo]), np.column_stack([u_of(y), hi])[::-1]])).buffer(0)


def polys(g):
    return [g] if isinstance(g, Polygon) else [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and p.area > 1e-4]
