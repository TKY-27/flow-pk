"""Construction primitives. Each one writes LOD0-2, collision, rods and lightmap charts through a Builder.

Shading rule used everywhere: large faces keep their flat normal and the narrow chamfers between them blend,
so an arris catches light like a real one without extra subdivision.
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

from .mesh import GRAINED, MAT, NO_CHART, Builder, lods_for, unit

UP = np.array([0.0, 0.0, 1.0])


# --- boxes ---------------------------------------------------------------------------------------------------------------
# Faces in unfolding order: front y-, right x+, back y+, left x-, then top and bottom. (axis, sign, u axis, u sign)
_FACES = [(1, -1, 0, 1), (0, 1, 1, 1), (1, 1, 0, -1), (0, -1, 1, -1), (2, 1, 0, 1), (2, -1, 0, -1)]
_FACE_ID = {(a, s): i for i, (a, s, _, _) in enumerate(_FACES)}
_SKIP = {"f": 0, "r": 1, "k": 2, "l": 3, "t": 4, "b": 5}  # front, right, bacK, left, top, bottom


def _box_topology(skip: frozenset[int], bevel: bool):
    """Vertex roles (corner signs, normal face, chart face, wear) and triangles for a chamfered or plain box."""
    roles: dict[tuple, int] = {}
    tris: list[tuple] = []

    def v(corner, normal, chart, wear):
        return roles.setdefault((corner, normal, chart, wear), len(roles))

    def fid(axis, corner):
        return _FACE_ID[(axis, corner[axis])]

    for f, (a, s, ua, us) in enumerate(_FACES):
        if f in skip:
            continue
        va = 2 if a != 2 else 1
        ring = []
        for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            c = [0, 0, 0]
            c[a], c[ua], c[va] = s, du * us, dv
            ring.append(v(tuple(c), f, f, 0))
        tris += [(ring[0], ring[1], ring[2]), (ring[0], ring[2], ring[3])]
    if bevel:
        for along in range(3):
            a, b = [x for x in (2, 0, 1) if x != along]
            for sa in (-1, 1):
                for sb in (-1, 1):
                    fa, fb = _FACE_ID[(a, sa)], _FACE_ID[(b, sb)]
                    if fa in skip or fb in skip:
                        continue
                    q = []
                    for e in (-1, 1):
                        c = [0, 0, 0]
                        c[a], c[b], c[along] = sa, sb, e
                        c = tuple(c)
                        q.append((v(c, fa, fa, 0), v(c, fb, fa, 1)))
                    tris += [(q[0][0], q[1][0], q[1][1]), (q[0][0], q[1][1], q[0][1])]
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    c = (sx, sy, sz)
                    ids = [fid(2, c), fid(0, c), fid(1, c)]
                    if not skip.intersection(ids):
                        tris.append((v(c, ids[0], ids[0], 0), v(c, ids[1], ids[0], 1), v(c, ids[2], ids[0], 1)))
    keys = list(roles)
    corner = np.array([k[0] for k in keys], float)
    normal = np.array([k[1] for k in keys])
    chart = np.array([k[2] for k in keys])
    wear = np.array([k[3] for k in keys], float)
    return corner, normal, chart, wear, np.array(tris)


_TOPO: dict = {}


def _topo(skip: str, bevel: bool):
    key = (skip, bevel)
    if key not in _TOPO:
        _TOPO[key] = _box_topology(frozenset(_SKIP[c] for c in skip), bevel)
    return _TOPO[key]


_FN = np.zeros((6, 3))
_FU = np.zeros((6, 3))
_FV = np.zeros((6, 3))
for _i, (_a, _s, _ua, _us) in enumerate(_FACES):
    _FN[_i, _a], _FU[_i, _ua], _FV[_i, 2 if _a != 2 else 1] = _s, _us, 1


def boxes(b: Builder, C, H, mat, bevel=0.008, skip="", R=None, lods=None, col=True, el=None, chart=True):
    """Many boxes at once: centres C (n, 3), half sizes H (n, 3) or (3,), optional rotations R (n, 3, 3)."""
    C = np.asarray(C, float).reshape(-1, 3)
    n = len(C)
    if n == 0:
        return
    H = np.broadcast_to(np.asarray(H, float), (n, 3))
    full = 2 * H
    srt = np.sort(full, 1)
    lods = lods_for(np.median(srt[:, 2]), np.median(srt[:, 1])) if lods is None else lods
    el_v = np.broadcast_to(np.asarray(b.el if el is None and b.el is not None else (b.rng.random(n) if el is None else el), float), (n,))
    off = b.rng.random((n, 2)) * 7.0
    grained = mat in GRAINED
    ids = np.full((n, 3), NO_CHART)
    if chart:
        for i in range(n):
            w, d, h = full[i]
            if srt[i, 1] < (2.0 if b.far else 0.18):
                continue
            ids[i] = (b.chart(2 * (w + d), h) if not {"f", "r", "k", "l"} <= set(skip) else NO_CHART,
                      b.chart(w, d) if "t" not in skip else NO_CHART, b.chart(w, d) if "b" not in skip else NO_CHART)
    skipped = np.array([[(-1 if a == _FACES[_SKIP[c]][0] and _FACES[_SKIP[c]][1] < 0 else 0) for a in range(3)] for c in skip]).reshape(-1, 3)
    neg = skipped.any(0) if len(skipped) else np.zeros(3, bool)
    pos = np.array([any(_FACES[_SKIP[c]][0] == a and _FACES[_SKIP[c]][1] > 0 for c in skip) for a in range(3)])
    for lod in lods:
        bev = bevel if lod == 0 and not (b.units and np.median(srt[:, 1]) < 0.4) else 0.0
        corner, fn, fc, wear, tri = _topo(skip, bev > 0)
        k = len(corner)
        P = corner[None] * H[:, None]
        if bev > 0:
            bv = np.minimum(bev, 0.3 * srt[:, 0])[:, None, None]
            inset = 1.0 - np.abs(_FN[fn])
            open_side = np.where(corner < 0, neg[None], pos[None])
            P = P - corner[None] * (inset * ~open_side)[None] * bv
        U = np.einsum("nki,ki->nk", P, _FU[fc])
        V = np.einsum("nki,ki->nk", P, _FV[fc])
        hu = np.einsum("ni,ki->nk", H, np.abs(_FU[fc]))
        hv = np.einsum("ni,ki->nk", H, np.abs(_FV[fc]))
        w, d = full[:, 0], full[:, 1]
        strip = np.stack([0 * w, w, w + d, 2 * w + d, 0 * w, 0 * w], 1)[:, fc]
        L = np.stack([U + hu + strip, V + hv], -1)
        T = np.stack([U + hu + strip, V + hv], -1)
        if grained:
            swap = hu > hv
            T = np.where(swap[..., None], T[..., ::-1], T)
        T = T + off[:, None]
        if mat in BOARDS:  # a slat is cut from one board: no joint of the texture runs along it
            wide = np.where(swap, hv, hu)
            mid = np.where(swap, hv, hu + strip) + off[:, :1]
            T[..., 0] += np.where(2 * wide < BOARDS[mat], (np.floor(mid / BOARDS[mat]) + 0.5) * BOARDS[mat] - mid, 0.0)
        slot = np.where(fc < 4, 0, fc - 3)
        N = np.broadcast_to(_FN[fn], (n, k, 3))
        if R is not None:
            P = np.einsum("nij,nkj->nki", R, P)
            N = np.einsum("nij,nkj->nki", R, N)
        F = (tri[None] + np.arange(n)[:, None, None] * k).reshape(-1, 3)
        b.put((P + C[:, None]).reshape(-1, 3), N.reshape(-1, 3), T.reshape(-1, 2), F, mat, (lod,), ids[:, slot].reshape(-1),
              L.reshape(-1, 2), np.tile(wear, n), np.repeat(el_v, k))
    if col:
        corner, _, _, _, tri = _topo(skip, False)  # hidden faces have no picture, so no collision either
        P = corner[None] * H[:, None]
        if R is not None:
            P = np.einsum("nij,nkj->nki", R, P)
        b.hit((P + C[:, None]).reshape(-1, 3), (tri[None] + np.arange(n)[:, None, None] * len(corner)).reshape(-1, 3), mat)


def box(b: Builder, x0, y0, z0, x1, y1, z1, mat, bevel=0.008, skip="", **kw):
    lo, hi = np.minimum((x0, y0, z0), (x1, y1, z1)).astype(float), np.maximum((x0, y0, z0), (x1, y1, z1)).astype(float)
    boxes(b, (lo + hi)[None] / 2, (hi - lo)[None] / 2, mat, bevel, skip, **kw)


def beam(b: Builder, p, q, w, h, mat, bevel=0.004, up=UP, **kw):
    """Rectangular member from p to q, w wide and h deep."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = unit(q - p)
    side = unit(np.cross(d, up if abs(d @ up) < 0.99 else np.array([0, 1.0, 0])))
    R = np.stack([d, -side, np.cross(d, -side)], 1)
    boxes(b, (p + q)[None] / 2, [[np.linalg.norm(q - p) / 2, w / 2, h / 2]], mat, bevel, R=R[None], **kw)


# --- profiles ------------------------------------------------------------------------------------------------------------
def chamfer(points, r, closed=True):
    """Cut each corner of a polyline profile by r so it carries a shaded arris."""
    p = np.asarray(points, float)
    out = []
    m = len(p)
    for i in range(m):
        if not closed and i in (0, m - 1):
            out.append(p[i])
            continue
        a, c = p[i - 1] - p[i], p[(i + 1) % m] - p[i]
        la, lc = np.linalg.norm(a), np.linalg.norm(c)
        k = min(r, 0.35 * la, 0.35 * lc)
        out += [p[i] + a / la * k, p[i] + c / lc * k]
    return np.array(out)


def _profile(points, closed, flat):
    """Per-edge end normals. Edges longer than `flat` stay flat; shorter ones blend into their neighbours."""
    p = np.asarray(points, float)
    q = np.roll(p, -1, 0) if closed else p[1:]
    p0 = p if closed else p[:-1]
    d = q - p0
    ln = np.linalg.norm(d, axis=1)
    n = np.stack([d[:, 1], -d[:, 0]], 1) / ln[:, None]
    long_ = ln >= flat
    m = len(n)
    na, nb = n.copy(), n.copy()
    for i in range(m):
        if long_[i]:
            continue
        for arr, j in ((na, i - 1), (nb, i + 1)):
            if closed or 0 <= j < m:
                j %= m
                arr[i] = n[j] if long_[j] else unit(n[i] + n[j])
    s = np.concatenate([[0], np.cumsum(ln)])
    return p0, q, na, nb, s, long_


def sweep(b: Builder, prof, path, mat, closed=False, prof_closed=True, caps=True, smooth=False, flat=0.02, lods=None, col=True, el=None,
          chart=True):
    """Extrude a 2D profile (right of travel, up) along a 3D path with mitred corners.

    Surface normals point to the right of the profile's direction, so closed profiles run counter-clockwise.
    A path that runs counter-clockwise around a building has its right side outside.
    """
    path = np.asarray(path, float)
    m = len(path)
    seg = (np.roll(path, -1, 0) - path) if closed else np.diff(path, axis=0)
    ln = np.linalg.norm(seg, axis=1)
    d = seg / ln[:, None]
    flat_d = unit(np.stack([d[:, 0], d[:, 1], 0 * d[:, 0]], 1))
    right = np.stack([flat_d[:, 1], -flat_d[:, 0], 0 * d[:, 0]], 1)
    k = len(seg)
    mit = np.empty((m, 3))
    for i in range(m):
        r0 = right[i - 1] if closed or i > 0 else right[0]
        r1 = right[i % k] if closed or i < k else right[-1]
        v = unit(r0 + r1)
        mit[i] = v / max(v @ r1, 0.25)
    p0, p1, na, nb, s, long_ = _profile(prof, prof_closed, flat)
    e = len(p0)
    ext = np.ptp(np.asarray(prof), axis=0)
    lods = lods_for(ln.sum(), max(ext)) if lods is None else lods
    el = b.rng.random() if el is None and b.el is None else (b.el if el is None else el)
    big = chart and max(ext) >= 0.10
    along = np.concatenate([[0], np.cumsum(ln)]) + b.rng.random() * 5
    whole = b.chart(ln.sum(), s[-1]) if big and smooth else NO_CHART
    cut = lambda i, v: 0.0 if smooth else float(mit[v] @ flat_d[i])  # how far a mitre runs past the corner, per metre of offset
    for i in range(k):
        j = (i + 1) % m
        A = path[i] + p0[:, :1] * mit[i] + p0[:, 1:] * UP
        A2 = path[i] + p1[:, :1] * mit[i] + p1[:, 1:] * UP
        B = path[j] + p0[:, :1] * mit[j] + p0[:, 1:] * UP
        B2 = path[j] + p1[:, :1] * mit[j] + p1[:, 1:] * UP
        P = np.stack([A, B, B2, A2], 1).reshape(-1, 3)
        ra, rb = (unit(mit[i]), unit(mit[j])) if smooth else (right[i], right[i])
        nf = lambda r, q: q[:, :1] * r + q[:, 1:] * UP
        slope = d[i][2]
        N = np.stack([nf(ra, na), nf(rb, na), nf(rb, nb), nf(ra, nb)], 1).reshape(-1, 3)
        if abs(slope) > 1e-6:
            N = unit(N - (N @ d[i])[:, None] * d[i])
        u0, u1 = along[i], along[i + 1]
        T = np.empty((e, 4, 2))
        T[:, 0, 0], T[:, 3, 0] = u0 + p0[:, 0] * cut(i, i), u0 + p1[:, 0] * cut(i, i)
        T[:, 1, 0], T[:, 2, 0] = u1 + p0[:, 0] * cut(i, j), u1 + p1[:, 0] * cut(i, j)
        T[:, (0, 1), 1], T[:, (2, 3), 1] = s[:-1, None], s[1:, None]
        L = T.copy()
        L[..., 0] -= along[0] if smooth else T[..., 0].min()
        c = whole if smooth else (b.chart(L[..., 0].max(), s[-1]) if big else NO_CHART)
        if mat in GRAINED:
            T = T[..., ::-1]
        F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(e)[:, None, None]).reshape(-1, 3)
        wear = np.repeat(np.where(long_, 0.0, 1.0), 4)
        b.put(P, N, T.reshape(-1, 2), F, mat, lods, c, L.reshape(-1, 2), wear, el)
        if col:
            b.hit(P, F, mat)
    if caps and prof_closed and not closed:
        poly = np.asarray(prof, float)
        F = _earcut(poly)
        for i, sgn in ((0, -1), (m - 1, 1)):
            P = path[i] + poly[:, :1] * mit[i] + poly[:, 1:] * UP
            b.put(P, sgn * d[min(i, k - 1)], poly, F, mat, lods, el=el)
            if col:
                b.hit(P, F, mat)


def _earcut(poly):
    """Triangulate a simple polygon; indices refer to the input order."""
    pts = np.asarray(poly, float)
    P, F = triangulate(Polygon(pts))
    idx = np.array([np.argmin(((pts - q) ** 2).sum(1)) for q in P])
    return idx[F]


def triangulate(poly):
    """Constrained Delaunay triangles that keep every boundary vertex, so neighbours never meet at a T-junction."""
    tri = shapely.constrained_delaunay_triangles(poly)
    if tri.is_empty:
        return np.zeros((0, 2)), np.zeros((0, 3), int)
    c = np.round(np.array([np.asarray(t.exterior.coords)[:3] for t in tri.geoms]), 5)
    P, inv = np.unique(c.reshape(-1, 2), axis=0, return_inverse=True)
    return P, inv.reshape(-1, 3)


# --- round things --------------------------------------------------------------------------------------------------------
def _sides(r, lod):
    k = 5 if r < 0.02 else 6 if r < 0.035 else 8 if r < 0.07 else 12 if r < 0.2 else 18 if r < 0.7 else 28
    return k if lod == 0 else max(4, k // 2)


def fillet(path, r, steps=4):
    """Replace the corners of a pipe run by bends of radius r."""
    p = np.asarray(path, float)
    out = [p[0]]
    for i in range(1, len(p) - 1):
        a, c = unit(p[i - 1] - p[i]), unit(p[i + 1] - p[i])
        ang = np.arccos(np.clip(a @ c, -1, 1))
        if ang > np.pi - 0.05:
            out.append(p[i])
            continue
        t = min(r / np.tan(ang / 2), 0.45 * np.linalg.norm(p[i - 1] - p[i]), 0.45 * np.linalg.norm(p[i + 1] - p[i]))
        rr = t * np.tan(ang / 2)
        o = p[i] + unit(a + c) * rr / np.sin(ang / 2)
        s0, s1 = p[i] + a * t - o, p[i] + c * t - o
        th = np.arccos(np.clip(unit(s0) @ unit(s1), -1, 1))
        for q in np.linspace(0, 1, steps + 1):
            out.append(o + (np.sin((1 - q) * th) * s0 + np.sin(q * th) * s1) / np.sin(th))
    out.append(p[-1])
    return np.array(out)


#: Width of one board in the timber textures, in metres.
BOARDS = {MAT["timber_deck"]: 2.0 / 14, MAT["timber_oak"]: 1.6 / 12}

#: Tubes of these materials are pipes and cables, whose ends must go somewhere.
SERVICES = (MAT["plastic_white"], MAT["rubber_floor"], MAT["copper_patina"])


def tube(b: Builder, path, r, mat, bend=None, caps=True, lods=None, col=True, el=None, steps=4, sides=None, service=None):
    """Round member along a path. Straight runs that a hand can close around are also exported as rods."""
    raw = np.asarray(path, float)
    p = fillet(raw, bend, 2 if b.units else steps) if bend else raw
    d = unit(np.diff(p, axis=0))
    ln = np.linalg.norm(np.diff(p, axis=0), axis=1)
    total = ln.sum()
    tan = unit(np.concatenate([d[:1], d[:-1] + d[1:], d[-1:]]))
    ref = np.array([0, 0, 1.0]) if abs(tan[0][2]) < 0.9 else np.array([1.0, 0, 0])
    fr = np.empty((len(p), 2, 3))
    x = unit(ref - (ref @ tan[0]) * tan[0])
    for i, t in enumerate(tan):
        x = unit(x - (x @ t) * t)
        fr[i] = x, np.cross(t, x)
    if service is None:
        service = mat in SERVICES
    if service:
        b.end(p[0], -d[0], r)
        b.end(p[-1], d[-1], r)
    lods = lods_for(total, 2.2 * r) if lods is None else lods
    if b.units:  # thin members end sooner in the town
        lods = [k for k in lods if r >= (0.0, 0.018, 0.06)[k]]
    el = b.rng.random() if el is None and b.el is None else (b.el if el is None else el)
    off = b.rng.random() * 3
    s = np.concatenate([[0], np.cumsum(ln)])
    c = b.chart(2 * np.pi * r, total) if r >= 0.09 else NO_CHART

    def ring(k):
        a = np.linspace(0, 2 * np.pi, k + 1)
        n = np.cos(a)[None, :, None] * fr[:, None, 0] + np.sin(a)[None, :, None] * fr[:, None, 1]
        i, j = np.meshgrid(np.arange(len(p) - 1), np.arange(k), indexing="ij")
        q = (i * (k + 1) + j).ravel()
        F = np.concatenate([np.stack([q, q + 1, q + k + 2], 1), np.stack([q, q + k + 2, q + k + 1], 1)])
        return n, F, a

    for lod in lods:
        n, F, a = ring(sides if sides and lod == 0 else _sides(r, lod) if not b.units else (3, 4, 6)[(r >= 0.012) + (r >= 0.04)] if lod == 0 else 4 if r >= 0.04 else 3)
        P = p[:, None] + r * n
        T = np.stack(np.broadcast_arrays(a[None] * r, s[:, None]), -1)
        b.put(P, n.reshape(-1, 3), T.reshape(-1, 2) + off, F, mat, (lod,), c, T, 0, el)
        if caps:
            for e, sg in ((0, -1), (-1, 1)):
                k = n.shape[1] - 1
                Q = p[e] + r * n[e][:-1]
                b.put(Q, sg * tan[e], (n[e][:-1] @ fr[e].T) * r, [(0, i, i + 1) for i in range(1, k - 1)], mat, (lod,), el=el)
    if col:
        n, F, _ = ring(8 if r >= 0.05 else 6)
        b.hit((p[:, None] + r * n).reshape(-1, 3), F, mat)
        if r <= 0.12:
            for i in np.nonzero(ln >= 0.15)[0]:
                b.rod(p[i], p[i + 1], r, mat)


def lathe(b: Builder, prof, mat, sides=None, lods=None, col=True, el=None, flat=0.03, x=0.0, y=0.0, z=0.0, arc=(0.0, 360.0)):
    """Surface of revolution about the local Z axis. Profile is (radius, height), surface on the right of travel."""
    prof = np.asarray(prof, float)
    rmax = prof[:, 0].max()
    p0, p1, na, nb, s, long_ = _profile(prof, False, flat)
    lods = lods_for(max(2 * rmax, np.ptp(prof[:, 1])), min(2 * rmax, max(np.ptp(prof[:, 1]), rmax))) if lods is None else lods
    el = b.rng.random() if el is None and b.el is None else (b.el if el is None else el)
    c = b.chart(2 * np.pi * rmax, s[-1]) if rmax > 0.09 else NO_CHART
    off = b.rng.random(2) * 3
    span = np.radians(arc[1] - arc[0])

    def build(k):
        a = np.radians(arc[0]) + np.linspace(0, span, k + 1)
        ca, sa = np.cos(a), np.sin(a)
        rows = []
        for q, n in ((p0, na), (p1, nb)):
            P = np.stack([q[:, :1] * ca, q[:, :1] * sa, np.repeat(q[:, 1:], k + 1, 1)], -1)
            N = np.stack([n[:, :1] * ca, n[:, :1] * sa, np.repeat(n[:, 1:], k + 1, 1)], -1)
            rows.append((P, N))
        e = len(p0)
        P = np.stack([rows[0][0], rows[1][0]], 1).reshape(-1, 3)
        N = np.stack([rows[0][1], rows[1][1]], 1).reshape(-1, 3)
        rm = np.maximum(p0[:, 0], p1[:, 0])
        arcu = a - a[0]
        U0 = np.stack([rm[:, None] * arcu] * 2, 1)
        V = np.stack([np.repeat(s[:-1, None], k + 1, 1), np.repeat(s[1:, None], k + 1, 1)], 1)
        T = np.stack([U0, V], -1).reshape(-1, 2)
        L = np.stack([np.broadcast_to(arcu * rmax, U0.shape), V], -1).reshape(-1, 2)
        i, j = np.meshgrid(np.arange(e), np.arange(k), indexing="ij")
        q = (i * 2 * (k + 1) + j).ravel()
        F = np.concatenate([np.stack([q, q + 1, q + k + 2], 1), np.stack([q, q + k + 2, q + k + 1], 1)])
        return P + (x, y, z), N, T, L, F

    for lod in lods:
        P, N, T, L, F = build(sides if sides and lod == 0 else _sides(rmax, lod))
        b.put(P, N, T + off, F, mat, (lod,), c, L, 0, el)
    if col:
        P, _, _, _, F = build(12 if rmax > 0.2 else 8)
        b.hit(P, F, mat)


# --- flat fields ---------------------------------------------------------------------------------------------------------
def floor(b: Builder, poly, mat, z=0.0, cell=4.0, band=0.35, down=False, lods=(0, 1, 2), col=True, el=None, yaw=0.0, chart=True, dirt_free=False):
    """Horizontal or gently falling surface over a shapely polygon. `z` is a height or a function of (x, y) arrays.

    The mesh is partitioned by a grid and by a margin band so dirt and occlusion can collect along the edges.
    """
    poly = shapely.set_precision(shapely.make_valid(poly), 1e-4)
    zf = z if callable(z) else (lambda x, y, z=z: np.full_like(np.asarray(x, float), z))
    if poly.is_empty or poly.area < 1e-6:
        return
    x0, y0, x1, y1 = poly.bounds
    el = b.rng.random() if el is None and b.el is None else (b.el if el is None else el)
    c = b.chart(x1 - x0, y1 - y0) if chart else NO_CHART
    off = b.rng.random(2) * 7
    ca, sa = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))

    def field(parts):
        Ps, Fs, n = [], [], 0
        for g in parts:
            P, F = triangulate(g)
            Ps.append(P)
            Fs.append(F + n)
            n += len(P)
        P, inv = np.unique(np.concatenate(Ps), axis=0, return_inverse=True)
        return P, inv.reshape(-1)[np.concatenate(Fs)]

    def partition():
        lines = [poly.boundary]
        # Grid lines stop at the band: a node on the outer edge would be a T-junction for whatever borders this floor.
        inner = poly.buffer(-band, join_style="mitre") if band else poly
        if inner.is_empty:
            return list(shapely.get_parts(poly))
        lines.append(inner.boundary)
        for a0, a1, vert in ((x0, x1, True), (y0, y1, False)):
            k = max(1, round((a1 - a0) / cell))
            for q in np.linspace(a0, a1, k + 1)[1:-1]:
                lines.append(LineString([(q, y0 - 1), (q, y1 + 1)] if vert else [(x0 - 1, q), (x1 + 1, q)]).intersection(inner))
        net = shapely.node(shapely.GeometryCollection([l for l in lines if not l.is_empty]))
        cells = shapely.polygonize(list(shapely.get_parts(net)))
        return [g for g in cells.geoms if g.area > 1e-5 and poly.contains(g.representative_point())]

    fine = field(partition()) if cell else field(shapely.get_parts(poly))
    # A falling surface has to keep its shape in every LOD and in collision, so only flat ones may simplify.
    coarse = fine if callable(z) else field(shapely.get_parts(poly))
    sgn = -1.0 if down else 1.0
    for lod in lods:
        P, F = fine if lod == 0 else coarse
        Z = np.asarray(zf(P[:, 0], P[:, 1]), float)
        h = 0.05
        gx = (zf(P[:, 0] + h, P[:, 1]) - zf(P[:, 0] - h, P[:, 1])) / (2 * h)
        gy = (zf(P[:, 0], P[:, 1] + h) - zf(P[:, 0], P[:, 1] - h)) / (2 * h)
        N = unit(np.stack([-gx, -gy, np.ones_like(Z)], 1)) * sgn
        T = np.stack([P[:, 0] * ca + P[:, 1] * sa, -P[:, 0] * sa + P[:, 1] * ca], 1) + off
        b.put(np.column_stack([P, Z]), N, T, F, mat, (lod,), c, P - (x0, y0), 0, el)
    if col:
        P, F = coarse
        b.hit(np.column_stack([P, zf(P[:, 0], P[:, 1])]), F, mat)


def slab(b: Builder, poly, z0, z1, mat, side=None, under=None, bevel=0.012, cell=4.0, band=0.35, lods=(0, 1, 2), col=True, bottom=True):
    """Flat plate with chamfered edges: top field, edge profile and soffit."""
    side = mat if side is None else side
    under = side if under is None else under
    with b.element(b.el):
        for g in shapely.get_parts(shapely.make_valid(poly)):
            g = shapely.geometry.polygon.orient(g)
            top = g.buffer(-bevel, join_style="mitre")
            for t in shapely.get_parts(top):
                floor(b, t, mat, z1, cell, band, lods=lods, col=col)
            if bottom:
                floor(b, g, under, z0, cell if band else 0, band, down=True, lods=lods, col=col)
            for ring in (g.exterior, *g.interiors):
                pts = np.asarray(ring.coords)[:-1]
                path = np.column_stack([pts, np.full(len(pts), z0)])
                h = z1 - z0
                sweep(b, [(0, 0), (0, h - bevel), (-bevel, h)], path, side, closed=True, prof_closed=False, lods=lods, col=col, flat=bevel * 2)


# --- walls ---------------------------------------------------------------------------------------------------------------
def _lines(lo, hi, cuts, extra):
    """Grid lines: every cut is kept, optional lines are dropped where they would make slivers."""
    keep = sorted({round(v, 4) for v in (lo, hi, *cuts) if lo - 1e-6 <= v <= hi + 1e-6})
    out = list(keep)
    for v in extra:
        if lo < v < hi and min(abs(v - k) for k in out) > 0.12:
            out.append(v)
    return np.array(sorted(out))


def wall(b: Builder, p, q, z0, z1, mat, holes=(), arris=0.012, reveal_mat=None, lods=(0, 1, 2), col=True, streaks=True, pane=None, step=6.0,
         u0=0.0, flush=None, grip=None, skins=None):
    """Vertical wall from p to q with rectangular openings and real reveals. Outside is right of travel.

    holes: (s0, z0, s1, z1, depth). Reveals share the wall's lightmap chart by folding into the opening.
    pane: material drawn flush in the openings at LOD2, where frames and reveals are gone.
    flush: below this height LOD1 draws them so too. From the roofs, low storeys are seen late and at a slant.
    skins: one per hole, how it looks at LOD1 as a picture on the wall: (frame, sashes, share shut, shutter), or None for a
    hole that stays open. Without them `flush` decides.
    grip: below this height the collision runs flat over windows, which are out of reach of any hand. Loggias stay open.
    """
    p, q = np.asarray(p, float)[:2], np.asarray(q, float)[:2]
    length = float(np.linalg.norm(q - p))
    d = np.array([*(q - p) / length, 0.0])
    n = np.array([d[1], -d[0], 0.0])
    o = np.array([p[0], p[1], 0.0])
    el = b.rng.random() if b.el is None else b.el
    holes = [tuple(map(float, h)) for h in holes]
    c = b.chart(length, z1 - z0)
    off = np.array([u0, 0.0]) + np.floor(el * 9)

    def pt(s, z, depth=0.0):
        s, z = np.asarray(s, float), np.asarray(z, float)
        return o + s[..., None] * d + z[..., None] * UP - np.asarray(depth, float)[..., None] * n

    def paint(some, lod):
        for s0, h0, s1, h1, _ in some:
            w = pt(np.array([s0, s1, s1, s0]), np.array([h0, h0, h1, h1]), -0.03)
            b.put(w, n, np.array([(s0, 0.9), (s1, 0.9), (s1, 0.9 + h1 - h0), (s0, 0.9 + h1 - h0)]), [(0, 1, 2), (0, 2, 3)], pane, (lod,), cuv=np.full((4, 2), 3.4 / 16), wear=3.1 / 8, el=(el * 7 + s0 * 0.37 + h0 * 0.71) % 1)

    def picture(hole, skin):
        """Frame, sashes and shutter as three flat layers a finger proud of the wall."""
        s0, h0, s1, h1, _ = hole
        frame, sashes, shut, shutter = skin
        shade = (el * 7 + s0 * 0.37 + h0 * 0.71) % 1

        def layer(a, lo, c, hi, out, m, **kw):
            q = pt(np.array([a, c, c, a]), np.array([lo, lo, hi, hi]), -out)
            uv = np.array([(a, 0.9), (c, 0.9), (c, 0.9 + hi - lo), (a, 0.9 + hi - lo)])
            b.put(q, n, uv, [(0, 1, 2), (0, 2, 3)], m, (1,), el=shade, **kw)

        if shut > 0.95:  # the frame behind it would only show as a black line: its corners lie in the shutter's shade
            return layer(s0, h0, s1, h1, 0.03, shutter)
        layer(s0, h0, s1, h1, 0.02, frame, **(dict(cuv=np.full((4, 2), 3.4 / 16), wear=3.1 / 8) if frame == pane else {}))
        top = h1 - shut * (h1 - h0)
        for i in range(sashes):
            w = (s1 - s0) / sashes
            if top - h0 > 0.25:
                layer(s0 + i * w + 0.06, h0 + 0.07, s0 + (i + 1) * w - 0.06, top - 0.06, 0.03, pane, cuv=np.full((4, 2), 3.4 / 16), wear=3.1 / 8)
        if shut > 0.05:
            layer(s0 + 0.02, top, s1 - 0.02, h1 - 0.02, 0.035, shutter)

    every = holes
    for lod in (*lods, "col"):
        if lod == "col" and not col:
            continue
        holes = every
        if lod == 1 and skins is not None:
            holes = [q for q, k in zip(every, skins) if k is None]
            for q, k in zip(every, skins):
                if k is not None:
                    picture(q, k)
        elif lod == 1 and flush is not None:
            holes = [q for q in every if q[3] > flush]
            paint([q for q in every if q[3] <= flush], 1)
        if lod == "col" and grip is not None:
            holes = [q for q in every if q[3] > grip or q[4] > 0.5]
        if lod == 2:
            quad = pt(np.array([0, length, length, 0]), np.array([z0, z0, z1, z1]))
            L = np.array([[0, 0], [length, 0], [length, z1 - z0], [0, z1 - z0]])
            b.put(quad, n, L + (0, z0) + off, [(0, 1, 2), (0, 2, 3)], mat, (2,), c, L, 0, el)
            if pane is not None:
                paint(holes, 2)
            continue
        a = arris if lod == 0 else 0.0
        cs, cz, xs, xz = [], [], [], []
        for s0, h0, s1, h1, _ in holes:
            cs += [max(0, s0 - a), min(length, s1 + a)]
            cz += [max(z0, h0 - a), min(z1, h1 + a)]
        if lod == 0:
            if streaks:  # rows for the splash at the foot
                xz += [z0 + 0.25, z0 + 0.7]
            xs += list(np.linspace(0, length, max(2, int(np.ceil(length / step)) + 1)))
            xz += list(np.linspace(z0, z1, max(2, int(np.ceil((z1 - z0) / step)) + 1)))
        S, Z = _lines(0, length, cs, xs), _lines(z0, z1, cz, xz)
        ms, mz = (S[1:] + S[:-1]) / 2, (Z[1:] + Z[:-1]) / 2
        solid = np.ones((len(mz), len(ms)), bool)
        for s0, h0, s1, h1, _ in holes:
            solid &= ~((ms > s0 - a) & (ms < s1 + a) & (mz > h0 - a)[:, None] & (mz < h1 + a)[:, None])
        SS, ZZ = np.meshgrid(S, Z)
        j, i = np.nonzero(solid)
        w = len(S)
        k = j * w + i
        F = np.concatenate([np.stack([k, k + 1, k + w + 1], 1), np.stack([k, k + w + 1, k + w], 1)])
        used, inv = np.unique(F, return_inverse=True)
        F = inv.reshape(-1, 3)
        s, z = SS.ravel()[used], ZZ.ravel()[used]
        if b.units:
            s, z, F = _strips(length, z0, z1, holes)
        Ps, Ns, Ls, Fs, Ws = [pt(s, z)], [np.tile(n, (len(s), 1))], [np.stack([s, z - z0], 1)], [F], [np.zeros(len(s))]
        base = len(s)
        for s0, h0, s1, h1, dep in holes:
            inner = np.array([(s0, h0), (s1, h0), (s1, h1), (s0, h1)])
            sign = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)])
            outer = np.clip(inner + sign * a, (0, z0), (length, z1))
            for e in range(4):
                if e == 2 and h1 >= z1 - 1e-6:  # open to the sky: a gap in a parapet
                    continue
                f = (e + 1) % 4
                rn = [UP, -d, -UP, d][e]
                ring = [(outer[e], 0.0, n, 1), (outer[f], 0.0, n, 1)] if a else []
                ring += [(inner[f], a, rn, 0), (inner[e], a, rn, 0), (inner[f], dep, rn, 0), (inner[e], dep, rn, 0)]
                fold = min(dep, 0.45 * min(s1 - s0, h1 - h0))
                ss = np.array([r[0] for r in ring])
                dd = np.array([r[1] for r in ring])
                mv = -sign[[e, f, f, e, f, e]] if a else -sign[[f, e, f, e]]
                Ps.append(pt(ss[:, 0], ss[:, 1], dd))
                Ns.append(np.array([r[2] for r in ring]))
                Ls.append(ss + mv * (np.where(dd >= dep, fold, 0))[:, None] - (0, z0))
                Ws.append(np.array([float(r[3]) for r in ring]))
                Fs.append(np.array([(0, 1, 2), (0, 2, 3), (3, 2, 4), (3, 4, 5)] if a else [(1, 0, 2), (1, 2, 3)]) + base)
                base += len(ring)
        P, N, L, F = np.concatenate(Ps), np.concatenate(Ns), np.concatenate(Ls), np.concatenate(Fs)
        if lod == "col":
            b.hit(P, F, mat, wall=True)
        else:
            b.put(P, N, _reveal_uv(P, N, o, d, n) + off, F, mat, (lod,), c, L, np.concatenate(Ws), el)


def _strips(length, z0, z1, holes, lap=0.003):
    """The solid part of a wall as few upright rectangles: bands above and below the windows, piers between them.

    A grid would cut the whole wall along every edge of every window. Strips meet in T-junctions, so they overlap by `lap`:
    the same plane, colour and light, and no crack for the sky to shine through.
    """
    cuts = sorted({z0, z1, *(min(max(q, z0), z1) for h in holes for q in (h[1], h[3]))})
    rows = []
    for lo, hi in zip(cuts[:-1], cuts[1:]):
        if hi - lo < 1e-6:
            continue
        at, free = 0.0, []
        for s0, s1 in sorted((h[0], h[2]) for h in holes if h[1] < (lo + hi) / 2 < h[3]):
            if s0 - at > 1e-6:
                free.append((at, s0))
            at = max(at, s1)
        if length - at > 1e-6:
            free.append((at, length))
        if rows and rows[-1][2] == free:
            rows[-1][1] = hi
        else:
            rows.append([lo, hi, free])
    q = np.array([(a, max(lo - lap, z0), c, min(hi + lap, z1)) for lo, hi, free in rows for a, c in free]).reshape(-1, 4)
    s, z = q[:, [0, 2, 2, 0]].ravel(), q[:, [1, 1, 3, 3]].ravel()
    return s, z, (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(len(q))[:, None, None]).reshape(-1, 3)


def _reveal_uv(P, N, o, d, n):
    """Metric texture coordinates: along and up on the face, depth folded in on reveals."""
    r = P - o
    s, z, dep = r @ d, r[:, 2], -(r @ n)
    jamb, head = np.abs(N @ d) > 0.7, np.abs(N[:, 2]) > 0.7
    return np.stack([np.where(jamb, s + np.sign(N @ d) * dep, s), np.where(head, z + np.sign(N[:, 2]) * dep, z)], 1)


def ring_frame(b: Builder, o, d, w, h, prof, mat, lods=(0, 1), col=False, el=None):
    """Mitred rectangular frames in a vertical plane, one or many: origins (n, 3) at the lower left, sizes w and h.

    Profile points are (inset from the edge, height above the plane toward the viewer).
    """
    o = np.asarray(o, float).reshape(-1, 3)
    cnt = len(o)
    if cnt == 0:
        return
    if b.units and 1 in lods and len(prof) > 2:  # the town's coarse frames are flat
        ring_frame(b, o, d, w, h, [(min(q[0] for q in prof), max(q[1] for q in prof)), (max(q[0] for q in prof), max(q[1] for q in prof))], mat, (1,), el=el)
        lods = [k for k in lods if k != 1]
    w, h = (np.broadcast_to(np.asarray(v, float), (cnt,)) for v in (w, h))
    d = np.asarray(d, float)
    n = np.array([d[1], -d[0], 0.0])
    prof = np.asarray(prof, float)
    e = len(prof) - 1
    seg = np.diff(prof, axis=0)
    ln = np.maximum(np.linalg.norm(seg, axis=1), 1e-9)
    nn = np.stack([-seg[:, 1], seg[:, 0]], 1) / ln[:, None]
    v = np.concatenate([[0], np.cumsum(ln)])
    corner = np.stack([np.stack([0 * w, 0 * h], 1), np.stack([w, 0 * h], 1), np.stack([w, h], 1), np.stack([0 * w, h], 1)], 1)
    inward = np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)], float)
    dirs = np.array([UP, -d, -UP, d])
    # Ring points: frame, corner, profile point.
    xy = corner[:, :, None] + inward[None, :, None] * prof[None, None, :, :1]
    pts = o[:, None, None] + xy[..., :1] * d + xy[..., 1:] * UP + prof[None, None, :, 1:] * n
    k = np.arange(4)
    m = (k + 1) % 4
    P = np.stack([pts[:, k, :-1], pts[:, m, :-1], pts[:, m, 1:], pts[:, k, 1:]], 3)
    N = np.broadcast_to((nn[None, :, :1] * dirs[:, None] + nn[None, :, 1:] * n)[None, :, :, None], P.shape)
    run = np.stack([w, h, w, h], 1)[:, :, None]
    va, vb = (np.broadcast_to(q, (cnt, 4, e)) for q in (v[:-1], v[1:]))
    rn = np.broadcast_to(run, (cnt, 4, e))
    ia, ib = (np.broadcast_to(q, (cnt, 4, e)) for q in (prof[:-1, 0], prof[1:, 0]))  # a mitre shortens the inner edge
    T = np.stack([np.stack([va, ia], -1), np.stack([va, rn - ia], -1), np.stack([vb, rn - ib], -1), np.stack([vb, ib], -1)], 3)
    F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(cnt * 4 * e)[:, None, None]).reshape(-1, 3)
    b.put(P, N.reshape(-1, 3), T.reshape(-1, 2), F, mat, lods, el=el)
    if col:
        b.hit(P, F, mat)


def panes(b: Builder, o, d, w, h, mat, lods=(0, 1), col=True, el=None, back=False, floor=None, storey=3.1, room=3.4):
    """Vertical panes, one or many, each with its own per-element random unless `el` is given.

    Coated glass shows rooms: it needs the floor line below each pane, the storey height and the room width.
    """
    o = np.asarray(o, float).reshape(-1, 3)
    cnt = len(o)
    if cnt == 0:
        return
    w, h = (np.broadcast_to(np.asarray(v, float), (cnt,))[:, None] for v in (w, h))
    d = np.asarray(d, float)
    n = np.array([d[1], -d[0], 0.0])
    P = np.stack([o, o + w * d, o + w * d + h * UP, o + h * UP], 1)
    T = np.stack([np.hstack([0 * w, 0 * h]), np.hstack([w, 0 * h]), np.hstack([w, h]), np.hstack([0 * w, h])], 1)
    F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(cnt)[:, None, None]).reshape(-1, 3)
    el = np.repeat(b.rng.random(cnt), 4) if el is None else el
    wear, cuv = 0.0, None
    if mat == MAT["glass_facade"]:
        base = o[:, 2] - 0.9 if floor is None else np.broadcast_to(np.asarray(floor, float), (cnt,))
        T = T + np.stack([o @ d, o[:, 2] - base], 1)[:, None]
        wear, cuv = np.repeat(np.broadcast_to(np.asarray(storey, float), (cnt,)) / 8, 4), np.full((4 * cnt, 2), room / 16)
    b.put(P, n, T, F, mat, lods, cuv=cuv, wear=wear, el=el)
    if back:
        b.put(P, -n, T, F, mat, lods, cuv=cuv, wear=wear, el=el)
    if col:
        b.hit(P, F, mat)


def quad(b: Builder, pts, mat, lods=(0, 1, 2), col=True, two_sided=False, chart=True, el=None, wear=0.0):
    """Planar quad given counter-clockwise from the visible side."""
    P = np.asarray(pts, float)
    e0, e1 = P[1] - P[0], P[3] - P[0]
    w, h = np.linalg.norm(e0), np.linalg.norm(e1)
    n = unit(np.cross(e0, e1))
    ux, uy = unit(e0), np.cross(n, unit(e0))
    L = np.stack([(P - P[0]) @ ux, (P - P[0]) @ uy], 1)
    L -= L.min(0)
    F = [(0, 1, 2), (0, 2, 3)]
    b.put(P, n, L, F, mat, lods, b.chart(w, h) if chart else NO_CHART, L, wear, el)
    if two_sided:
        b.put(P, -n, L, F, mat, lods, b.chart(w, h) if chart else NO_CHART, L, wear, el)
    if col:
        b.hit(P, F, mat)


# --- assemblies ----------------------------------------------------------------------------------------------------------
def stairs(b: Builder, n, rise, going, width, mat, waist=0.16, nosing=0.02, lods=(0, 1, 2), side_mat=None, lands=True):
    """Solid flight from the origin along +X, width along +Y, n risers. The last riser lands on the upper floor, so that floor has
    to begin at x = (n - 1) * going."""
    b.flight((0, width / 2, 0), ((n - 1) * going, width / 2, n * rise), width / 2, lands)
    side_mat = mat if side_mat is None else side_mat
    c = 0.006
    with b.element(b.el):
        prof, sharp = [], []
        for i in range(n):
            x, z = i * going, (i + 1) * rise
            prof += [(x, z - rise), (x - nosing, z - 0.03), (x - nosing, z - c), (x - nosing + c, z)]
            sharp += [(x, z - rise), (x, z)]
        prof.append(((n - 1) * going, n * rise))
        prof, sharp = np.array(prof), np.array(sharp)
        d = np.diff(prof, axis=0)
        ln = np.linalg.norm(d, axis=1)
        keep = ln > 1e-6
        a, e, nn, s = prof[:-1][keep], prof[1:][keep], np.stack([-d[:, 1], d[:, 0]], 1)[keep] / ln[keep, None], np.cumsum(ln[keep])
        k = len(a)
        P = np.stack([np.column_stack([a[:, 0], np.zeros(k), a[:, 1]]), np.column_stack([a[:, 0], np.full(k, width), a[:, 1]]),
                      np.column_stack([e[:, 0], np.full(k, width), e[:, 1]]), np.column_stack([e[:, 0], np.zeros(k), e[:, 1]])], 1)
        s0 = s - ln[keep]
        T = np.stack([np.stack([np.zeros(k), s0], 1), np.stack([np.full(k, width), s0], 1), np.stack([np.full(k, width), s], 1), np.stack([np.zeros(k), s], 1)], 1)
        F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(k)[:, None, None]).reshape(-1, 3)
        N = np.repeat(np.column_stack([nn[:, 0], np.zeros(k), nn[:, 1]]), 4, 0)
        wear = np.repeat((ln[keep] < 0.012).astype(float), 4)
        b.put(P, N, T, F, mat, [l for l in lods if l < 2], b.chart(width, s[-1]), T, wear)
        top = (n - 1) * going, n * rise
        slope = rise / going
        under = [(0, 0), (waist * 0.6, 0), (top[0], top[1] - rise - waist), (top[0], top[1])]
        poly = np.concatenate([sharp[:-1], np.array([under[2], under[1]])])
        poly = poly[np.concatenate([[True], np.linalg.norm(np.diff(poly, axis=0), axis=1) > 1e-6])]
        FF = _earcut(poly)
        w0 = b.chart(np.ptp(poly[:, 0]), np.ptp(poly[:, 1]))
        w1 = b.chart(np.ptp(poly[:, 0]), np.ptp(poly[:, 1]))
        for y, sg, ch in ((0.0, -1, w0), (width, 1, w1)):
            S = np.column_stack([poly[:, 0], np.full(len(poly), y), poly[:, 1]])
            b.put(S, (0, sg, 0), poly, FF, side_mat, lods, ch, poly - poly.min(0))
            b.hit(S, FF, side_mat)
        u0, u1 = under[1], under[2]
        quad(b, [(u0[0], width, u0[1]), (u0[0], 0, u0[1]), (u1[0], 0, u1[1]), (u1[0], width, u1[1])][::-1], side_mat, lods)
        if 2 in lods:
            quad(b, [(0, 0, 0), (0, width, 0), (top[0], width, top[1]), (top[0], 0, top[1])][::-1], mat, (2,), col=False, chart=False)
        q = np.array([(p0, p1) for p0, p1 in zip(sharp[:-1], sharp[1:]) if np.linalg.norm(p1 - p0) > 1e-6])
        CP = np.stack([np.column_stack([q[:, 0, 0], np.zeros(len(q)), q[:, 0, 1]]), np.column_stack([q[:, 0, 0], np.full(len(q), width), q[:, 0, 1]]),
                       np.column_stack([q[:, 1, 0], np.full(len(q), width), q[:, 1, 1]]), np.column_stack([q[:, 1, 0], np.zeros(len(q)), q[:, 1, 1]])], 1)
        b.hit(CP, (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(len(q))[:, None, None]).reshape(-1, 3), mat)
    return top[0], slope


def _posts(path, spacing):
    """Even post positions along a polyline, always including its corners."""
    path = np.asarray(path, float)
    out = []
    for a, c in zip(path[:-1], path[1:]):
        k = max(1, int(np.ceil(np.linalg.norm(c - a) / spacing)))
        out += [a + (c - a) * i / k for i in range(k)]
    return np.array([*out, path[-1]])


def railing(b: Builder, path, h=1.05, kind="bars", mat=None, post=0.02, rail=0.021, spacing=1.4, plates=True, inset=0.0):
    """Guard rail along a 3D path at foot level. Kinds: bars (two rails), balusters, flat (steel flats), glass, mesh."""
    mat = MAT["galvanised"] if mat is None else mat
    path = np.asarray(path, float)
    with b.element(b.el):
        posts = _posts(path, spacing)
        up = np.array([0, 0, h])
        if kind in ("bars", "mesh"):
            for p in posts:
                tube(b, [p, p + up], post, mat, caps=False, lods=(0, 1))
            tube(b, path + up, rail, mat, lods=(0, 1, 2))
            for f in (0.5,) if kind == "bars" else (0.12,):
                tube(b, path + up * f, rail * 0.8, mat, lods=(0, 1))
        else:
            boxes(b, posts + up / 2, (0.02, 0.008, h / 2) if kind == "flat" else (0.012, 0.012, h / 2), mat, 0.002, "tb", lods=(0,) if b.units else (0, 1))
            for a, c in zip(path[:-1], path[1:]):
                beam(b, a + up, c + up, 0.045, 0.014, mat, 0.003, lods=(0, 1, 2))
                if kind != "glass":
                    beam(b, a + up * 0.09, c + up * 0.09, 0.03, 0.01, mat, 0.0, lods=(0,) if b.units else (0, 1))
            tops = path + up
            for a, c in zip(tops[:-1], tops[1:]):
                b.rod(a, c, 0.022, mat)
        for a, c in zip(path[:-1], path[1:]):
            run = np.linalg.norm(c - a)
            d = (c - a) / run
            if kind in ("balusters", "flat"):
                # The town's coarse level has a third of the bars, each three times as wide.
                if not b.units and not b.coarse_ships:
                    with b.aside():
                        k = max(2, int(run / 0.46))
                        s = (np.arange(1, k) / k)[:, None]
                        boxes(b, a + s * (c - a) + up * 0.545, (0.022, 0.006, h * 0.455), mat, 0, "tb", lods=(1,), chart=False)
                for gap, half, lods in ((0.115, 0.006, (0,)), (0.46, 0.022, (1,))) if b.units else ((0.4 if b.far else 0.115, 0.006, (0, 1) if b.coarse_ships else (0,)),):
                    k = int(run / gap)
                    s = (np.arange(1, k) / k)[:, None]
                    boxes(b, a + s * (c - a) + up * 0.545, (half, 0.006, h * 0.455), mat, 0, "tb", lods=lods, col=False, chart=False)
            if kind == "glass":
                z = np.array([0, 0, 1.0])
                quad(b, [a + z * 0.08, c + z * 0.08, c + z * (h - 0.03), a + z * (h - 0.03)], MAT["glass_clear"], (0, 1), two_sided=True, chart=False)
            if kind in ("balusters", "flat", "mesh"):
                z = np.array([0, 0, 1.0])
                b.hit([a + z * 0.09, c + z * 0.09, c + z * h, a + z * h], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], mat, infill=True)
            if kind == "mesh":
                k = int(run / 0.1)
                s = (np.arange(1, k) / k)[:, None]
                boxes(b, a + s * (c - a) + up * 0.56, (0.0022, 0.0022, h * 0.44), mat, 0, "tb", lods=(0,), col=False, chart=False)
                for f in np.arange(0.2, 0.98, 0.1):
                    beam(b, a + up * f, c + up * f, 0.0044, 0.0044, mat, 0, lods=(0,), col=False, chart=False)
        if plates:
            boxes(b, posts + (0, 0, 0.005), (0.045, 0.045, 0.005), mat, 0.002, "b", lods=(0,), col=False, chart=False)


def pipe(b: Builder, path, r, mat, bend=None, flange=2.8, hanger=2.0, foot=None, collar=True):
    """Service pipe with bends, flanged or welded joints and supports. `foot` is the roof height that supports stand on."""
    path = np.asarray(path, float)
    bend = 1.6 * r + 0.03 if bend is None else bend
    with b.element(b.el):
        tube(b, path, r, mat, bend, service=True)
        for a, c in zip(path[:-1], path[1:]):
            run = np.linalg.norm(c - a)
            if run < 4 * bend:
                continue
            d = (c - a) / run
            if collar:
                for s in np.arange(bend + 0.05, run - bend, flange):
                    tube(b, [a + d * s, a + d * (s + 0.02 + 0.25 * r)], r * 1.22 + 0.004, mat, lods=(0,), col=False, service=False)
            if foot is not None and abs(d[2]) < 0.1:
                for s in np.arange(min(0.6, run / 2), run, hanger):
                    p = a + d * s
                    top = p[2] - r
                    side = np.array([-d[1], d[0], 0])
                    if top - foot > 0.05:
                        beam(b, p - side * (r + 0.06) - (0, 0, r + 0.02), p + side * (r + 0.06) - (0, 0, r + 0.02), 0.04, 0.04, MAT["galvanised"], 0.002, lods=(0, 1), chart=False)
                        for sg in (-1, 1):
                            q = p + sg * side * (r + 0.05)
                            boxes(b, [(q[0], q[1], (foot + top) / 2)], (0.018, 0.018, max(0.01, (top - foot) / 2)), MAT["galvanised"], 0, "tb", lods=(0, 1), col=False, chart=False)
                            boxes(b, [(q[0], q[1], foot + 0.02)], (0.08, 0.08, 0.02), MAT["rubber_floor"], 0.004, "b", lods=(0,), col=False, chart=False)


def duct(b: Builder, path, w, h, mat=None, seam=1.2, foot=None):
    """Rectangular sheet-metal duct with standing flanges at every seam and mitred elbows."""
    mat = MAT["galvanised"] if mat is None else mat
    path = np.asarray(path, float)
    pr = chamfer([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], 0.01)
    fl = [(-w / 2 - 0.03, -h / 2 - 0.03), (w / 2 + 0.03, -h / 2 - 0.03), (w / 2 + 0.03, h / 2 + 0.03), (-w / 2 - 0.03, h / 2 + 0.03)]
    with b.element(b.el):
        sweep(b, pr, path, mat)
        for a, c in zip(path[:-1], path[1:]):
            run = np.linalg.norm(c - a)
            d = (c - a) / run
            for s in np.arange(w / 2 + 0.1, run - w / 4, seam):
                sweep(b, fl, [a + d * (s - 0.012), a + d * (s + 0.012)], mat, lods=(0, 1), col=False, chart=False)
                if foot is not None and int(s / seam) % 2 == 0 and abs(d[2]) < 0.1:
                    side = np.array([-d[1], d[0], 0])
                    for sg in (-1, 1):
                        q = a + d * s + sg * side * (w / 2 + 0.05)
                        zt = a[2] - h / 2
                        if zt - foot > 0.06:
                            boxes(b, [(q[0], q[1], (foot + zt) / 2)], (0.02, 0.02, (zt - foot) / 2), mat, 0, "tb", lods=(0, 1), chart=False)
                            boxes(b, [(q[0], q[1], foot + 0.025)], (0.1, 0.1, 0.025), MAT["rubber_floor"], 0.005, "b", lods=(0,), chart=False)
                    zt = a[2] - h / 2 - 0.02
                    beam(b, a + d * s - side * (w / 2 + 0.08) + (0, 0, zt - a[2]), a + d * s + side * (w / 2 + 0.08) + (0, 0, zt - a[2]), 0.04, 0.04, mat, 0.002, lods=(0, 1), chart=False)


def cable_tray(b: Builder, path, w=0.2, foot=None, cables=5):
    """Perforated steel tray on sleepers with real cables lying in it."""
    path = np.asarray(path, float)
    m = MAT["galvanised"]
    with b.element():
        sweep(b, [(-w / 2, 0.05), (-w / 2, 0.0), (w / 2, 0.0), (w / 2, 0.05), (w / 2 - 0.003, 0.05), (w / 2 - 0.003, 0.004), (-w / 2 + 0.003, 0.004), (-w / 2 + 0.003, 0.05)],
              path, m, flat=0.002, chart=False)
    for i in range(cables):
        r = float(b.rng.choice([0.006, 0.008, 0.011]))
        y = (i + 0.5) / cables * (w - 0.04) - (w - 0.04) / 2
        off = np.stack([np.zeros(2)] * len(path))
        d = unit(np.gradient(path, axis=0))
        side = np.stack([d[:, 1], -d[:, 0], 0 * d[:, 0]], 1)
        tube(b, path + side * y + (0, 0, 0.004 + r) + np.pad(off, ((0, 0), (0, 1))), r, MAT["plastic_white"] if b.rng.random() < 0.3 else MAT["rubber_floor"], lods=(0,), col=False, sides=4)
    if foot is not None:
        for a, c in zip(path[:-1], path[1:]):
            run = np.linalg.norm(c - a)
            for s in np.arange(0.4, run, 1.5):
                p = a + (c - a) * s / run
                box(b, p[0] - 0.14, p[1] - 0.14, foot, p[0] + 0.14, p[1] + 0.14, max(foot + 0.02, p[2]), MAT["rubber_floor"], 0.01, "b", lods=(0, 1), chart=False)


def ladder(b: Builder, z0, z1, width=0.42, cage=False, mat=None, stand=0.16):
    """Fixed ladder in the local XZ plane, climbing side toward -Y, wall at y = stand."""
    mat = MAT["galvanised"] if mat is None else mat
    with b.element():
        top = z1 + 1.05
        for x in (-width / 2, width / 2):
            tube(b, [(x, 0, z0), (x, 0, top), (x, stand + 0.35, top), (x, stand + 0.35, z1)], 0.021, mat, bend=0.12, lods=(0, 1, 2))
            for z in np.arange(z0 + 0.5, z1, 2.0):
                beam(b, (x, 0, z), (x, stand, z), 0.04, 0.008, mat, 0, lods=(0,), chart=False)
        for z in np.arange(z0 + 0.28, z1 + 0.02, 0.28):
            tube(b, [(-width / 2, 0, z), (width / 2, 0, z)], 0.013, mat, caps=False, lods=(0, 1))
        if cage:
            a = np.radians(np.linspace(0, 180, 9))
            hoop = np.column_stack([np.cos(a) * 0.35, -np.sin(a) * 0.68, 0 * a])
            for z in np.arange(z0 + 2.3, top, 0.9):
                for p, q in zip(hoop[:-1], hoop[1:]):
                    beam(b, p + (0, 0, z), q + (0, 0, z), 0.006, 0.045, mat, 0, lods=(0, 1), chart=False)
            for i in (1, 4, 7):
                beam(b, hoop[i] + (0, 0, z0 + 2.3), hoop[i] + (0, 0, top), 0.035, 0.006, mat, 0, lods=(0, 1), chart=False)
