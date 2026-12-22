"""Signed distance shapes in millimetres, and a mesher for them.

A shape is a function from points (n, 3) to distances. Every primitive takes the radius of its edges, so nothing is
ever sharper than a real tool leaves it, and the exact normal at any point is the gradient.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange
from scipy import ndimage

F = np.float32
AX = {"x": (1, 2, 0), "y": (2, 0, 1), "z": (0, 1, 2)}  # (u, v, along)


def _len(*c):
    return np.sqrt(sum(a * a for a in c))


# --- primitives ---------------------------------------------------------------------------------------------------

def box(c, size, r=0.5):
    """`size` is the full extent."""
    c, h = np.asarray(c, F), np.asarray(size, F) / 2 - r

    def f(p):
        q = np.abs(p - c) - h
        return _len(*np.maximum(q, 0).T) + np.minimum(q.max(1), 0) - r
    return f


def cyl(a, b, radius, r=0.3):
    """Cylinder from a to b with rounded rims."""
    a, b = np.asarray(a, F), np.asarray(b, F)
    L = float(np.linalg.norm(b - a))
    d = (b - a) / L

    def f(p):
        t = (p - a) @ d
        q0 = np.sqrt(np.maximum(((p - a) ** 2).sum(1) - t * t, 0)) - radius + r
        q1 = np.abs(t - L / 2) - L / 2 + r
        return _len(np.maximum(q0, 0), np.maximum(q1, 0)) + np.minimum(np.maximum(q0, q1), 0) - r
    return f


def cone(a, b, ra, rb, r=0.2):
    """Truncated cone, good enough near its surface when the taper is mild."""
    a, b = np.asarray(a, F), np.asarray(b, F)
    L = float(np.linalg.norm(b - a))
    d, k = (b - a) / L, (rb - ra) / L
    s = 1 / np.sqrt(1 + k * k)

    def f(p):
        t = (p - a) @ d
        q0 = (np.sqrt(np.maximum(((p - a) ** 2).sum(1) - t * t, 0)) - ra - k * t) * s + r
        q1 = np.abs(t - L / 2) - L / 2 + r
        return _len(np.maximum(q0, 0), np.maximum(q1, 0)) + np.minimum(np.maximum(q0, q1), 0) - r
    return f


def capsule(a, b, r):
    a, b = np.asarray(a, F), np.asarray(b, F)
    ab = b - a

    def f(p):
        t = np.clip((p - a) @ ab / max(ab @ ab, 1e-9), 0, 1)
        return np.linalg.norm(p - a - t[:, None] * ab, axis=1) - r
    return f


def sphere(c, r):
    c = np.asarray(c, F)
    return lambda p: np.linalg.norm(p - c, axis=1) - r


def ellipsoid(c, radii):
    c, k = np.asarray(c, F), np.asarray(radii, F)

    def f(p):
        q = (p - c) / k
        a = np.linalg.norm(q, axis=1)
        return a * (a - 1) / np.maximum(np.linalg.norm(q / k, axis=1), 1e-6)
    return f


def torus(c, axis, R, r):
    c = np.asarray(c, F)
    u, v, w = AX[axis]
    return lambda p: _len(_len(p[:, u] - c[u], p[:, v] - c[v]) - R, p[:, w] - c[w]) - r


@njit(parallel=True, fastmath=True, cache=True)
def _poly(px, py, q):
    n, m = len(px), len(q)
    out = np.empty(n, np.float32)
    for i in prange(n):
        x, y, best, inside = px[i], py[i], 1e30, False
        for j in range(m):
            ax, ay = q[j]
            bx, by = q[(j + 1) % m]
            ex, ey, wx, wy = bx - ax, by - ay, x - ax, y - ay
            t = min(max((wx * ex + wy * ey) / (ex * ex + ey * ey + 1e-12), 0.0), 1.0)
            dx, dy = wx - ex * t, wy - ey * t
            best = min(best, dx * dx + dy * dy)
            if (ay > y) != (by > y) and x < ex * (y - ay) / (by - ay) + ax:
                inside = not inside
        out[i] = -np.sqrt(best) if inside else np.sqrt(best)
    return out


def poly_distance(poly):
    q = np.asarray(poly, F)
    return lambda u, v: _poly(np.ascontiguousarray(u, F), np.ascontiguousarray(v, F), q)


def round_poly(points, r=0.0, steps=6):
    """Polygon with rounded corners. A point may carry its own radius: (u, v, r)."""
    P = [tuple(p) + (r,) * (3 - len(p)) for p in points]
    out = []
    for i, (x, y, rad) in enumerate(P):
        b = np.array([x, y], float)
        a, c = np.array(P[i - 1][:2], float), np.array(P[(i + 1) % len(P)][:2], float)
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        half = np.arccos(np.clip(u @ v, -1, 1)) / 2
        if rad <= 0 or half > np.pi / 2 - 0.02:
            out.append(b)
            continue
        cut = min(rad / np.tan(half), 0.49 * lu, 0.49 * lv)
        rad = cut * np.tan(half)
        m = b + (u + v) / np.linalg.norm(u + v) * rad / np.sin(half)
        s, e = b + u * cut - m, b + v * cut - m
        a0 = np.arctan2(s[1], s[0])
        da = (np.arctan2(e[1], e[0]) - a0 + np.pi) % (2 * np.pi) - np.pi
        out += [m + rad * np.array([np.cos(a0 + da * t), np.sin(a0 + da * t)]) for t in np.linspace(0, 1, steps + 1)]
    return np.array(out)


def prism(poly, axis, lo, hi, r=0.4, corner=0.0):
    """Outline extruded along an axis, all edges rounded by r. Outline axes: x -> (y, z), y -> (z, x), z -> (x, y)."""
    g = poly_distance(round_poly(poly, corner) if corner or any(len(p) > 2 for p in poly) else poly)
    u, v, w = AX[axis]
    mid, half = (lo + hi) / 2, (hi - lo) / 2

    def f(p):
        a = g(p[:, u], p[:, v]) + r
        b = np.abs(p[:, w] - mid) - half + r
        return _len(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r
    return f


def side(poly, lo, hi, r=0.4, corner=0.0):
    """Prism along x whose outline is given as (y forward, z up), the usual side view."""
    return prism(poly, "x", lo, hi, r, corner)


def lathe(poly, a, d, r=0.0):
    """Outline (radius, height along d) turned about the line through a."""
    g = poly_distance(poly)
    a, d = np.asarray(a, F), np.asarray(d, F) / np.linalg.norm(d)

    def f(p):
        t = (p - a) @ d
        return g(np.sqrt(np.maximum(((p - a) ** 2).sum(1) - t * t, 0)), t) - r
    return f


def tube(path, r, n=None):
    """Round bar along a polyline or, with n, along a smooth curve through the points."""
    P = np.asarray(path, F)
    if n:
        P = smooth_path(P, n).astype(F)
    A, B = P[:-1], P[1:]

    def f(p):
        return _bar(np.ascontiguousarray(p, F), A, B) - r
    return f


@njit(parallel=True, fastmath=True, cache=True)
def _bar(p, A, B):
    out = np.empty(len(p), np.float32)
    for i in prange(len(p)):
        best = 1e30
        for j in range(len(A)):
            d = B[j] - A[j]
            w = p[i] - A[j]
            t = min(max((w[0] * d[0] + w[1] * d[1] + w[2] * d[2]) / (d[0] ** 2 + d[1] ** 2 + d[2] ** 2 + 1e-12), 0.0), 1.0)
            x, y, z = w[0] - d[0] * t, w[1] - d[1] * t, w[2] - d[2] * t
            best = min(best, x * x + y * y + z * z)
        out[i] = np.sqrt(best)
    return out


def smooth_path(P, n):
    """Centripetal Catmull-Rom through the points, n steps per span."""
    P = np.asarray(P, float)
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]
        t = np.cumsum([0, *(max(np.linalg.norm(b - a), 1e-6) ** 0.5 for a, b in ((p0, p1), (p1, p2), (p2, p3)))])
        x = np.linspace(t[1], t[2], n, endpoint=False)[:, None]
        a1 = (t[1] - x) / (t[1] - t[0]) * p0 + (x - t[0]) / (t[1] - t[0]) * p1
        a2 = (t[2] - x) / (t[2] - t[1]) * p1 + (x - t[1]) / (t[2] - t[1]) * p2
        a3 = (t[3] - x) / (t[3] - t[2]) * p2 + (x - t[2]) / (t[3] - t[2]) * p3
        b1 = (t[2] - x) / (t[2] - t[0]) * a1 + (x - t[0]) / (t[2] - t[0]) * a2
        b2 = (t[3] - x) / (t[3] - t[1]) * a2 + (x - t[1]) / (t[3] - t[1]) * a3
        out.append((t[2] - x) / (t[2] - t[1]) * b1 + (x - t[1]) / (t[2] - t[1]) * b2)
    return np.vstack([*out, P[-1:]])


# --- combinations -------------------------------------------------------------------------------------------------

def _round_max(a, b, r):
    u, v = np.maximum(a + r, 0), np.maximum(b + r, 0)
    return np.minimum(np.maximum(a, b), -r) + np.sqrt(u * u + v * v)


def join(*fs, r=0.0):
    """Union. With r, a fillet of about that radius where the shapes meet."""
    def f(p):
        d = fs[0](p)
        for g in fs[1:]:
            e = g(p)
            d = -_round_max(-d, -e, r) if r else np.minimum(d, e)
        return d
    return f


def meet(*fs, r=0.0):
    def f(p):
        d = fs[0](p)
        for g in fs[1:]:
            e = g(p)
            d = _round_max(d, e, r) if r else np.maximum(d, e)
        return d
    return f


def cut(base, *tools, r=0.0):
    """Subtraction. With r, the new edge is rounded."""
    def f(p):
        d = base(p)
        for g in tools:
            e = -g(p)
            d = _round_max(d, e, r) if r else np.maximum(d, e)
        return d
    return f


def groove(base, tool, depth, r=0.0):
    """Sinks the footprint of `tool` into the surface of `base` by a constant depth."""
    def f(p):
        d = base(p)
        e = np.minimum(-tool(p), d + depth)
        return _round_max(d, e, r) if r else np.maximum(d, e)
    return f


def raise_(base, tool, height, r=0.1):
    """Lifts the footprint of `tool` above the surface of `base`."""
    return lambda p: np.minimum(base(p), _round_max(base(p) - height, tool(p), r))


def offset(f, d):
    return lambda p: f(p) - d


def shell(f, t):
    """Wall of thickness t inside the surface."""
    return lambda p: np.maximum(f(p), -f(p) - t)


def half(axis, at, keep=-1):
    """Half space on the low (-1) or high (+1) side of a plane."""
    k = "xyz".index(axis)
    return (lambda p: p[:, k] - at) if keep < 0 else (lambda p: at - p[:, k])


def plane(point, normal):
    a, n = np.asarray(point, F), np.asarray(normal, F) / np.linalg.norm(normal)
    return lambda p: (p - a) @ n


def move(f, t=(0, 0, 0), R=None):
    """Places a shape: rotate, then translate."""
    t = np.asarray(t, F)
    R = np.eye(3, dtype=F) if R is None else np.asarray(R, F)
    return lambda p: f(((p - t) @ R).astype(F))


def warp(f, c, radius, v):
    """Pushes everything near c by the vector v, fading over `radius`. Dents."""
    c, v = np.asarray(c, F), np.asarray(v, F)

    def g(p):
        w = np.exp(-(((p - c) / np.asarray(radius, F)) ** 2).sum(1))
        return f(p - w[:, None] * v)
    return g


def mirror(f, axis="x"):
    """Both sides of a plane through the origin, given the positive one."""
    k = "xyz".index(axis)

    def g(p):
        q = p.copy()
        q[:, k] = np.abs(q[:, k])
        return f(q)
    return g


def repeat(f, axis, pitch, lo, hi):
    """Copies at k * pitch for k in lo..hi. The shape sits at the origin and must stay inside one pitch."""
    k = "xyz".index(axis)

    def g(p):
        q = p.copy()
        q[:, k] -= pitch * np.clip(np.round(q[:, k] / pitch), lo, hi)
        return f(q)
    return g


def around(f, axis, n, c=(0, 0, 0), phase=0.0):
    """n copies about an axis. The shape sits on the positive u axis of `AX`."""
    c = np.asarray(c, F)
    u, v, _ = AX[axis]

    def g(p):
        q = p - c
        a = np.arctan2(q[:, v], q[:, u]) - phase
        step = 2 * np.pi / n
        a -= step * np.round(a / step)
        rad = _len(q[:, u], q[:, v])
        q[:, u], q[:, v] = rad * np.cos(a), rad * np.sin(a)
        return f(q + c)
    return g


def rot(axis, deg):
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


def bounded(f, lo, hi):
    """Skips a costly shape far from its box. The box must hold the shape."""
    lo, hi = np.asarray(lo, F), np.asarray(hi, F)
    pad = 0.12 * float((hi - lo).max()) + 1

    def g(p):
        q = np.maximum(np.maximum(lo - p, p - hi), 0)
        d = np.linalg.norm(q, axis=1) + 0.5 * pad
        near = d < 1.5 * pad
        if near.any():
            d[near] = f(p[near])
        return d
    return g


def image(img, px, origin=(0, 0)):
    """Distance field of a mask image (True inside) as a function of (u, v) in mm. Row 0 is the top."""
    d = (ndimage.distance_transform_edt(~img) - ndimage.distance_transform_edt(img)).astype(F) * px
    h, w = img.shape

    def f(u, v):
        x = (u - origin[0]) / px + w / 2 - 0.5
        y = h / 2 - 0.5 - (v - origin[1]) / px
        out = ndimage.map_coordinates(d, [np.clip(y, 0, h - 1), np.clip(x, 0, w - 1)], order=1)
        return out + _len(np.maximum(np.abs(x - w / 2) - w / 2, 0), np.maximum(np.abs(y - h / 2) - h / 2, 0)) * px
    return f


# --- meshing ------------------------------------------------------------------------------------------------------

def evaluate(f, P, chunk=1_500_000):
    P = np.asarray(P, F)
    return np.concatenate([np.asarray(f(P[i:i + chunk]), F) for i in range(0, len(P), chunk)]) if len(P) else np.zeros(0, F)


_TET = np.array([[1, -1, -1], [-1, -1, 1], [-1, 1, -1], [1, 1, 1]], F)


def gradient(f, P, e=0.02):
    g = sum(evaluate(f, P + e * t)[:, None] * t for t in _TET)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12)


def curvature(f, P, h):
    """Mean curvature at scale h, in 1/mm times h: about +1 on an outer edge sharper than h, -1 in an inner corner."""
    s = -6 * evaluate(f, P)
    for k in range(3):
        o = np.zeros(3, F)
        o[k] = h
        s = s + evaluate(f, P + o) + evaluate(f, P - o)
    return s / h


def project(f, P, steps=3, e=0.02):
    for _ in range(steps):
        P = P - np.clip(evaluate(f, P), -1, 1)[:, None] * gradient(f, P, e)
    return P


def surface(f, lo, hi, h):
    """Closed surface net at cell size h: vertices, faces. Only blocks near the surface are evaluated.

    Some shapes overstate their distance far away. When that hides a block, the search widens."""
    lo, hi = np.asarray(lo, F), np.asarray(hi, F)
    for grow in (0, .06, .2, .5):
        pad = grow * (hi - lo).max()
        for margin in (1.25, 3) if grow < .5 else (9,):
            r = _net(f, lo - pad, hi + pad, h, margin)
            if r:
                return r
    raise ValueError(f"The shape does not fit its box {lo} {hi}, or its distance jumps")


def _net(f, lo, hi, h, margin):
    lo, hi = np.asarray(lo, F) - 1.5 * h, np.asarray(hi, F) + 1.5 * h
    n, m = 8, np.ceil((hi - lo) / (8 * h)).astype(int)
    B = np.stack(np.meshgrid(*(np.arange(k) for k in m), indexing="ij"), -1).reshape(-1, 3)
    d = evaluate(f, lo + (B + 0.5) * n * h)
    B = B[np.abs(d) < n * h * 0.5 * np.sqrt(3) * margin]
    dims = m * n
    L = np.stack(np.meshgrid(*(np.arange(n + 1),) * 3, indexing="ij"), -1).reshape(-1, 3)
    cells, verts, quads = [], [], []
    key = lambda c: (c[..., 0] * dims[1] + c[..., 1]) * dims[2] + c[..., 2]
    corner = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    edges = [(a, b) for a in range(8) for b in range(a + 1, 8) if np.abs(corner[a] - corner[b]).sum() == 1]
    for s in range(0, len(B), 1500):
        b = B[s:s + 1500]
        D = evaluate(f, (lo + (b[:, None] * n + L[None]) * h).reshape(-1, 3)).reshape(len(b), n + 1, n + 1, n + 1)
        D = np.where(D == 0, 1e-9, D)
        C = np.stack([D[:, i:n + i, j:n + j, k:n + k] for i, j, k in corner], -1)
        inside = C < 0
        act = np.argwhere(inside.any(-1) & ~inside.all(-1))
        v = C[tuple(act.T)]
        pos, cnt = np.zeros((len(act), 3)), np.zeros(len(act))
        for a, c in edges:
            x = (v[:, a] < 0) != (v[:, c] < 0)
            t = np.where(x, v[:, a] / np.where(x, v[:, a] - v[:, c], 1), 0)[:, None]
            pos += np.where(x[:, None], corner[a] + t * (corner[c] - corner[a]), 0)
            cnt += x
        base = b[act[:, 0]] * n + act[:, 1:]
        cells.append(key(base))
        verts.append(lo + (base + pos / cnt[:, None]) * h)
        for ax in range(3):
            u, w = (ax + 1) % 3, (ax + 2) % 3
            sl = [slice(0, n)] * 3
            hi_ = [slice(0, n)] * 3
            hi_[ax] = slice(1, n + 1)
            p0, p1 = D[(slice(None), *sl)] < 0, D[(slice(None), *hi_)] < 0
            e = np.argwhere(p0 != p1)
            if not len(e):
                continue
            c = b[e[:, 0]] * n + e[:, 1:]
            eu, ew = np.eye(3, dtype=int)[u], np.eye(3, dtype=int)[w]
            q = np.stack([key(c - eu - ew), key(c - ew), key(c), key(c - eu)], 1)
            flip = ~p0[tuple(e.T)]
            q[flip] = q[flip][:, ::-1]
            quads.append(q)
    cells, verts, quads = np.concatenate(cells), np.concatenate(verts), np.concatenate(quads)
    order = np.argsort(cells)
    cells, verts = cells[order], verts[order]
    idx = np.searchsorted(cells, quads)
    if idx.max() >= len(cells) or not np.array_equal(cells[idx], quads):
        return None
    V = project(f, verts.astype(F))
    short = np.linalg.norm(V[idx[:, 0]] - V[idx[:, 2]], axis=1) < np.linalg.norm(V[idx[:, 1]] - V[idx[:, 3]], axis=1)
    T = np.where(short[:, None, None], idx[:, [[0, 1, 2], [0, 2, 3]]], idx[:, [[0, 1, 3], [1, 2, 3]]]).reshape(-1, 3)
    return V, T
