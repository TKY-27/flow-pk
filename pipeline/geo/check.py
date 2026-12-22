"""Geometry invariants, usable from tests and from the build."""
from __future__ import annotations

import numba as nb
import numpy as np

from .export import PAGE, chart_uv, collision_arrays, pack_charts
from .mesh import NO_CHART, Builder
from .weather import Rays


def open_edges(P, F, tol=1e-4) -> int:
    """Edges that do not belong to exactly two triangles once coincident vertices are welded."""
    _, inv = np.unique(np.round(np.asarray(P) / tol).astype(np.int64), axis=0, return_inverse=True)
    f = inv.reshape(-1)[F]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    return int((np.unique(e, axis=0, return_counts=True)[1] != 2).sum())


def uv_stretch(b: Builder, lod=0):
    """Largest and smallest texture scale of every triangle over 4 cm², in texture metres per metre. Chamfers are left out."""
    F, P, _, T, _, _, WE = b.lods[lod].arrays()[:7]
    F = F[WE[F][:, :, 0].max(1) == 0]
    p, t = P[F].astype(float), T[F].astype(float)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = np.linalg.norm(np.cross(e1, e2), axis=1) / 2
    l1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-9)
    x2 = (e1 * e2).sum(1) / l1
    y2 = 2 * area / l1
    ok = (area > 4e-4) & (y2 > 0.004) & (l1 > 0.004)
    A = np.stack([np.stack([l1, 0 * l1], -1), np.stack([x2, y2], -1)], 1)[ok]
    B = np.stack([t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]], 1)[ok]
    s = np.linalg.svd(np.linalg.solve(A, B), compute_uv=False)
    return s[:, 0], s[:, 1], area[ok], np.nonzero(ok)[0]


@nb.njit(cache=True)
def _cover(uv, size):
    hits = np.zeros((size[1], size[0]), np.uint8)
    for t in range(len(uv)):
        a, b, c = uv[t]
        x0, x1 = int(max(0, np.floor(min(a[0], b[0], c[0])))), int(min(size[0] - 1, np.ceil(max(a[0], b[0], c[0]))))
        y0, y1 = int(max(0, np.floor(min(a[1], b[1], c[1])))), int(min(size[1] - 1, np.ceil(max(a[1], b[1], c[1]))))
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) < 1e-9:
            continue
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px, py = x + 0.5, y + 0.5
                u = ((b[0] - px) * (c[1] - py) - (c[0] - px) * (b[1] - py)) / area
                v = ((c[0] - px) * (a[1] - py) - (a[0] - px) * (c[1] - py)) / area
                # Shared edges are not overlaps, so the test keeps clear of the border.
                if u > 1e-3 and v > 1e-3 and 1 - u - v > 1e-3 and hits[y, x] < 255:
                    hits[y, x] += 1
    return hits


def chart_overlap(b: Builder, texels=8.0):
    """(texels covered twice, texels covered, region area) at LOD0."""
    place, (w, h) = pack_charts(b.charts, texels)
    a = b.lods[0].arrays()
    F, L, C = a[0], a[4], a[5]
    F = F[C[F[:, 0]] != NO_CHART]
    uv = chart_uv(C, L.astype(float), place, np.zeros(2))[F] * PAGE
    hits = _cover(uv, np.array([w, h]))
    return int((hits > 1).sum()), int((hits > 0).sum()), w * h


def sample(P, F, n, rng):
    p = P[F]
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
    t = rng.choice(len(F), n, p=area / area.sum())
    u = rng.random((n, 2))
    u = np.where(u.sum(1, keepdims=True) > 1, 1 - u, u)
    q = p[t]
    return q[:, 0] + u[:, :1] * (q[:, 1] - q[:, 0]) + u[:, 1:] * (q[:, 2] - q[:, 0]), t


def surface_gap(P, F, target: Rays, n=20000, seed=3, reach=0.12):
    """Distance from random points on one surface to another, measured along both sides of the normal."""
    rng = np.random.default_rng(seed)
    X, t = sample(P.astype(float), F, n, rng)
    N = np.cross(P[F[t, 1]] - P[F[t, 0]], P[F[t, 2]] - P[F[t, 0]]).astype(float)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    best = np.full(n, reach)
    for s in (1.0, -1.0):
        best = np.minimum(best, np.abs(target.distance(X - s * N * 1e-3, s * N, reach) - 1e-3))
    return best, t


def collision_gap(b: Builder, n=20000):
    """How far the collision surface sits from the picture, over random collision points."""
    c = collision_arrays(b)
    F, P = b.lods[0].arrays()[:2]
    return surface_gap(c[0], c[1].astype(np.int64), Rays(P[F]), n)[0]
