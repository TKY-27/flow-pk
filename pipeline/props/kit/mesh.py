"""Parts and models: triangles with normals, chart coordinates in metres, a material and an optional exact shape.

Pipeline space: Z up, +Y forward (the nose, the muzzle), +X right. Everything here is in metres; `sdf` is in millimetres.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field

import meshoptimizer as mo
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import Delaunay
from shapely.geometry import MultiPolygon, Polygon

from . import sdf

# The binding declares no types for this call, and a plain float cannot be passed without them.
_simplify = mo.simplifier.lib.meshopt_simplifyWithAttributes
_u, _f, _z = ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_float), ctypes.c_size_t
_simplify.argtypes = [_u, _u, _z, _f, _z, _z, _f, _z, _f, _z, ctypes.POINTER(ctypes.c_ubyte), _z, ctypes.c_float, ctypes.c_uint, _f]
_simplify.restype = _z


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


@dataclass
class Part:
    V: np.ndarray
    N: np.ndarray
    UV: np.ndarray  # metres; connected pieces of the index are the charts
    F: np.ndarray
    mat: str
    name: str = ""
    edge: np.ndarray | None = None  # 1 on exposed edges of parts without a shape
    shape: object = None            # distance in mm, in the frame R, t
    R: np.ndarray = field(default_factory=lambda: np.eye(3))
    t: np.ndarray = field(default_factory=lambda: np.zeros(3))
    density: float = 1.0
    levels: int = 9                 # number of detail levels that keep this part
    error: float = 0.0004           # metres of shape error allowed at the first reduced level
    solid: bool = True              # throws occlusion on others
    local: np.ndarray | None = None  # coordinates handed to the paint instead of model space, metres
    atlas: str = ""                 # image this part is painted in, by default the model's own
    pose: tuple = (0, 0, 0)         # where the part stands while occlusion is measured: a drawer is painted open

    def moved(self, R=None, t=(0, 0, 0)):
        R = np.eye(3) if R is None else np.asarray(R, float)
        t = np.asarray(t, float)
        flip = np.linalg.det(R) < 0
        return Part(self.V @ R.T + t, self.N @ R.T, self.UV, self.F[:, ::-1] if flip else self.F, self.mat, self.name, self.edge, self.shape,
                    R @ self.R, R @ self.t + t, self.density, self.levels, self.error, self.solid, self.V if self.local is None else self.local, self.atlas, self.pose)


@dataclass
class Node:
    name: str
    parent: str | None = None
    pivot: tuple = (0, 0, 0)
    parts: list[Part] = field(default_factory=list)
    extras: dict = field(default_factory=dict)


class Model:
    def __init__(self, name):
        self.name = name
        self.nodes: dict[str, Node] = {"body": Node("body")}
        self.stamps: list = []
        self.extras: dict = {}
        self.paints: dict = {}
        #: Settings of `atlas.bake` per image, and the shape error in metres of each reduced level.
        self.atlases: dict[str, dict] = {}
        self.errors = (0.0005, 0.002, 0.008)

    @property
    def parts(self):
        return [p for n in self.nodes.values() for p in n.parts]

    def node(self, name, parent="body", pivot=(0, 0, 0), **extras):
        self.nodes[name] = Node(name, parent, tuple(map(float, pivot)), [], extras)
        return self.nodes[name]

    def add(self, node, *parts):
        for p in parts:
            self.nodes[node].parts.append(p)
        return parts[0]


# --- simplification -----------------------------------------------------------------------------------------------

def simplify(V, N, F, error, bend=0.4, target=0, lock=None):
    """Fewest triangles within an absolute error in metres. A normal that turns by `bend` weighs as much as that error.
    Vertices are only dropped, never moved."""
    V32, N32 = np.ascontiguousarray(V, np.float32), np.ascontiguousarray(N, np.float32)
    idx = np.ascontiguousarray(F, np.uint32).ravel()
    out = np.zeros_like(idx)
    scale = float(mo.simplify_scale(V32))
    extra = dict(vertex_lock=np.asarray(lock, np.uint8)) if lock is not None else {}
    n = mo.simplify_with_attributes(out, idx, V32, N32, np.full(3, error / scale / bend, np.float32), target_index_count=max(3, target * 3),
                                    target_error=error / scale, options=0, **extra)
    return out[:n].reshape(-1, 3).astype(np.int64)


def compact(F, *arrays):
    used, inv = np.unique(F, return_inverse=True)
    return inv.reshape(F.shape), [a[used] if a is not None else None for a in arrays]


def weld(V, *arrays, tol=1e-6):
    key = np.round(np.column_stack([V / tol, *(a / 1e-4 for a in arrays)])).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return first, inv.ravel()


# --- shapes to parts ----------------------------------------------------------------------------------------------

_last = {}


def unwrap(V, N, F, axes=None, small=0.02):
    """Charts in metres: every face is projected along the axis it faces best, crumbs join their neighbours."""
    A = unit(np.vstack([np.eye(3), -np.eye(3)]) if axes is None else axes)
    a, b, c = (V[F[:, k]] for k in range(3))
    g = np.cross(b - a, c - a)
    area = np.linalg.norm(g, axis=1)
    span = np.max([((b - a) ** 2).sum(1), ((c - b) ** 2).sum(1), ((a - c) ** 2).sum(1)], 0)
    sliver = area < 0.02 * span  # its own normal means nothing, so it takes the one of its corners
    dot = np.where(sliver[:, None], unit(N[F].sum(1)), g / np.maximum(area, 1e-20)[:, None]) @ A.T
    label = dot.argmax(1)
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    who = np.tile(np.arange(len(F)), 3)
    key = e[:, 0] * len(V) + e[:, 1]
    o = np.argsort(key, kind="stable")
    same = np.nonzero(key[o][1:] == key[o][:-1])[0]
    f0, f1 = who[o][same], who[o][same + 1]
    length = np.linalg.norm(V[e[o][same][:, 0]] - V[e[o][same][:, 1]], axis=1)

    def pieces(lab):
        k = lab[f0] == lab[f1]
        return connected_components(coo_matrix((np.ones(k.sum()), (f0[k], f1[k])), (len(F), len(F))), False)

    total = area.sum()
    for limit in (small / 20, small / 4, small):
        for _ in range(12):
            n, comp = pieces(label)
            size = np.bincount(comp, area, n)
            worst = np.full((n, len(A)), 9.0)
            for k in range(len(A)):
                np.minimum.at(worst[:, k], comp, dot[:, k])
            touch = np.zeros((n, len(A)))
            cross = comp[f0] != comp[f1]
            np.add.at(touch, (comp[f0[cross]], label[f1[cross]]), length[cross])
            np.add.at(touch, (comp[f1[cross]], label[f0[cross]]), length[cross])
            touch[worst < 0.12] = -1
            touch[np.arange(n), label[np.unique(comp, return_index=True)[1]]] = -1
            best = touch.argmax(1)
            go = (size < limit * total) & (touch.max(1) > 0)
            # Only a piece smaller than all it touches moves, so two never swap places.
            low = np.full(n, np.inf)
            np.minimum.at(low, comp[f0[cross]], size[comp[f1[cross]]])
            np.minimum.at(low, comp[f1[cross]], size[comp[f0[cross]]])
            go &= size <= low
            if not go.any():
                break
            label = np.where(go[comp], best[comp], label)
    n, comp = pieces(label)
    _last["charts"] = n
    corner = F.ravel() * n + np.repeat(comp, 3)
    u, inv = np.unique(corner, return_inverse=True)
    vm, ch = u // n, u % n
    lab = label[np.unique(comp, return_index=True)[1]]
    ref = np.where(np.abs(A[:, 2:3]) > 0.9, [[1.0, 0, 0]], [[0, 0, 1.0]])
    X = unit(np.cross(ref, A))
    Y = np.cross(A, X)
    uv = np.stack([(V[vm] * X[lab[ch]]).sum(1), (V[vm] * Y[lab[ch]]).sum(1)], 1)
    # A slanted chart is enlarged so that it keeps its texels.
    lean = np.bincount(comp, area * dot[np.arange(len(F)), label], n) / np.maximum(np.bincount(comp, area, n), 1e-20)
    uv /= np.sqrt(np.clip(lean, 0.45, 1))[ch][:, None]
    return vm, inv.reshape(-1, 3), uv


def _faired(V, N, F, turn=0.90):
    """Normals for drawing. Where a corner belongs to both sides of a hard edge, each chart takes the mean of its own faces:
    the image can then store the true normal as a small correction."""
    g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    m = np.zeros_like(N)
    for k in range(3):
        np.add.at(m, F[:, k], g)
    m = unit(m)
    return np.where(((m * N).sum(1) > turn)[:, None], N, m)


def solid(shape, lo, hi, mat, h=0.4, error=0.03, name="", R=None, t=(0, 0, 0), bend=0.7, axes=None, span=None, **kw):
    """Meshes a distance shape given in mm. `error` is the largest departure of the first level, in mm."""
    error *= coarse[0]
    key = (id(shape), *map(float, lo), *map(float, hi), h, error, bend, span)
    if key not in _made:
        _made[key] = shape, *_solid(shape, lo, hi, h, error, bend, axes, span)
    _, V, N, uv, F = _made[key]
    p = Part(V, N, uv, F, mat, name, shape=shape, error=error / 1000 * 4, **kw)
    return p.moved(R, t) if R is not None or np.any(t) else p


#: Factor on every shape's error. Large objects can afford more, because the image carries the true normals.
coarse = [1.0]
#: Meshes of shapes used more than once. Holds the shape too, so its id stays its own.
_made: dict = {}


def _shorten(V, F, span):
    """Halves edges longer than `span` until none is left. Slivers metres long cannot be packed into an image."""
    while True:
        e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
        u, inv = np.unique(e, axis=0, return_inverse=True)
        cut = np.linalg.norm(V[u[:, 0]] - V[u[:, 1]], axis=1) > span
        if not cut.any():
            return V, F
        mid = np.full(len(u), -1)
        mid[cut] = len(V) + np.arange(cut.sum())
        V = np.vstack([V, V[u[cut]].mean(1)])
        m = mid[inv.reshape(3, -1).T]
        out = [F[(m < 0).all(1)]]
        for k in range(3):  # turn every triangle so that its cut edges come first, then deal with 1, 2 or 3 of them
            a, b, c = F[:, k], F[:, (k + 1) % 3], F[:, (k + 2) % 3]
            x, y, z = m[:, k], m[:, (k + 1) % 3], m[:, (k + 2) % 3]
            one = (x >= 0) & (y < 0) & (z < 0)
            out += [np.stack([a, x, c], 1)[one], np.stack([x, b, c], 1)[one]]
            two = (x >= 0) & (y >= 0) & (z < 0)
            out += [np.stack([x, b, y], 1)[two], np.stack([a, x, y], 1)[two], np.stack([a, y, c], 1)[two]]
        three = (m >= 0).all(1)
        a, b, c = F[three].T
        x, y, z = m[three].T
        out += [np.stack(t, 1) for t in ((a, x, z), (x, b, y), (z, y, c), (x, y, z))]
        F = np.concatenate(out)


def _solid(shape, lo, hi, h, error, bend, axes, span):
    V, F = sdf.surface(shape, lo, hi, h)
    N = sdf.gradient(shape, V, 0.05 * h + 0.01)
    F = simplify(V / 1000, N, F, error / 1000, bend)
    F, (V, N) = compact(F, V, N)
    if span:
        V, F = _shorten(V, F, span * 1000)
        N = sdf.gradient(shape, V, 0.05 * h + 0.01)
    vm, F, uv = unwrap(V / 1000, N, F, axes)
    return V[vm] / 1000, _faired(V[vm], N[vm].astype(float), F), uv, F


# --- generated surfaces -------------------------------------------------------------------------------------------

def fill(poly, h, keep_out=0.55):
    """Even triangles inside a polygon with holes, in its own plane: every boundary point is kept."""
    poly = shapely.geometry.polygon.orient(poly)
    rings = [np.asarray(poly.exterior.coords)[:-1], *(np.asarray(r.coords)[:-1] for r in poly.interiors)]
    B = np.vstack(rings)
    x0, y0, x1, y1 = poly.bounds
    hx, hy = (h, h) if np.isscalar(h) else h
    gx, gy = np.meshgrid(np.arange(x0 + hx / 2, x1, hx), np.arange(y0 + hy / 2, y1, hy * 0.866))
    gx = gx + (np.arange(gx.shape[0]) % 2)[:, None] * hx / 2
    G = np.column_stack([gx.ravel(), gy.ravel()])
    S = np.array([1 / hx, 1 / hy])
    inner = shapely.contains_xy(poly, G)
    G = G[inner]
    if len(G):
        from scipy.spatial import cKDTree
        G = G[cKDTree(B * S).query(G * S)[0] > keep_out]
    P = np.vstack([B, G])
    # A hair of noise breaks ties of cocircular points.
    T = Delaunay((P + np.random.default_rng(1).normal(0, 1e-7, P.shape)) * S).simplices
    c = P[T].mean(1)
    T = T[shapely.contains_xy(poly, c)]
    a = P[T]
    area = cross2(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
    T = T[np.abs(area) > 1e-12]
    T = np.where((area[np.abs(area) > 1e-12] < 0)[:, None], T[:, ::-1], T)
    return P, T, [len(r) for r in rings]


def dense(ring, h):
    """Resamples a closed ring so that no step is longer than h. Corners stay."""
    r = np.asarray(ring, float)
    if np.allclose(r[0], r[-1]):
        r = r[:-1]
    out = []
    for a, b in zip(r, np.roll(r, -1, 0)):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / h)))
        out += [a + (b - a) * k / n for k in range(n)]
    return np.array(out)


def polygon(ring, holes=(), h=None):
    return Polygon(dense(ring, h) if h else ring, [dense(x, h) if h else x for x in holes])


def inset(poly, d):
    q = poly.buffer(-d, join_style="round", quad_segs=4)
    return max(q.geoms, key=lambda g: g.area) if isinstance(q, MultiPolygon) else q


def _ring_normals(r):
    t = unit(np.roll(r, -1, 0) - np.roll(r, 1, 0))
    return np.column_stack([t[:, 1], -t[:, 0]])  # outside of a counter-clockwise ring


def patch(S, poly, h, mat, lip=0.003, depth=0.02, back=False, metric=None, name="", h_edge=None, flip=False, trim=0.0006, **kw):
    """A panel cut from a surface S(p) -> (points, outward normals) along a polygon in its parameters.

    The rim turns over a small radius `lip` and runs `depth` inwards, so a gap between two panels is a real gap.
    `metric(p)` maps parameters to chart metres. `back` closes the panel with an inner face.
    """
    he = h_edge or (h if np.isscalar(h) else min(h))
    poly = poly.simplify(trim)
    poly = shapely.geometry.polygon.orient(Polygon(dense(poly.exterior.coords, he), [dense(i.coords, he) for i in poly.interiors]))
    P, T, counts = fill(poly, h)
    rings, k = [], 0
    for c in counts:
        rings.append(np.arange(k, k + c))
        k += c
    X, N = S(P)
    sg = -1.0 if flip else 1.0
    N = N * sg
    UV = P if metric is None else metric(P)
    e0 = np.zeros(len(P))  # wear stays on the turned-over rim: between face points it would smear over centimetres
    Vs, Ns, Us, Fs, Es, n = [X], [N], [UV], [T], [e0], len(X)
    for r in rings:
        q = P[r]
        # Outward direction in the surface, from a step in parameters.
        d2 = _ring_normals(q)
        eps = 1e-3
        X1, _ = S(q + d2 * eps)
        out = X1 - X[r]
        tan = unit(np.roll(X[r], -1, 0) - np.roll(X[r], 1, 0))
        out = out - (out * tan).sum(1, keepdims=True) * tan
        out = unit(out - (out * N[r]).sum(1, keepdims=True) * N[r])
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(X[np.append(r, r[0])], axis=0), axis=1))])
        steps = [(0.0, 0.0, 0.0)] if lip <= 0 else [(a, lip * np.sin(a), lip * (1 - np.cos(a))) for a in np.radians([0, 45, 90])]
        rows = [(X[r] + out * o - N[r] * i, unit(N[r] * np.cos(a) + out * np.sin(a)), 0.74) for a, o, i in steps]  # exposed, but not a cutting edge
        if lip <= 0:
            rows = [(X[r], out, 1.0)]
        last = rows[-1][0]
        rows.append((last - N[r] * max(depth - lip, 1e-4), rows[-1][1], 0.0))
        m = len(r)
        w = np.concatenate([[0], np.cumsum([np.linalg.norm(rows[i + 1][0] - rows[i][0], axis=1).mean() for i in range(len(rows) - 1)])])
        close = np.append(np.arange(m), 0)
        for i, (x, nn, e) in enumerate(rows):
            Vs.append(x[close]); Ns.append(nn[close]); Es.append(np.full(m + 1, e))
            Us.append(np.column_stack([L, np.full(m + 1, w[i])]))
        for i in range(len(rows) - 1):
            a = n + i * (m + 1) + np.arange(m)
            b = a + m + 1
            Fs += [np.stack([a, b, b + 1], 1), np.stack([a, b + 1, a + 1], 1)]
        n += len(rows) * (m + 1)
    if back:
        Vs.append(X - N * depth); Ns.append(-N); Us.append(UV); Es.append(np.zeros(len(X))); Fs.append(T[:, ::-1] + n)
    V, N, UV, F, E = map(np.concatenate, (Vs, Ns, Us, Fs, Es))
    g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    bad = (g * N[F].sum(1)).sum(1) < 0
    F = np.where(bad[:, None], F[:, ::-1], F)
    return Part(V, N, UV, F, mat, name, edge=E, **kw)


def sheet(S, poly, h, mat, metric=None, name="", **kw):
    """A surface without thickness, for panes: light passes it once."""
    poly = shapely.geometry.polygon.orient(Polygon(dense(poly.exterior.coords, h), [dense(i.coords, h) for i in poly.interiors]))
    P, T, _ = fill(poly, h)
    X, N = S(P)
    return _wound([X], [N], [P if metric is None else metric(P)], [T], mat, name, solid=False, **kw)


def plate(poly, thickness, mat, lip=0.002, h=0.5, R=None, t=(0, 0, 0), back=True, **kw):
    """Flat panel: polygon in the local XY plane, its face at z = 0 looking up, thickness downwards."""
    if not isinstance(poly, Polygon):
        poly = Polygon(poly)
    S = lambda p: (np.column_stack([p, np.zeros(len(p))]), np.tile([0, 0, 1.0], (len(p), 1)))
    p = patch(S, poly, h, mat, lip, thickness, back, h_edge=max(h, 0.04), **kw)
    return p.moved(R, t)


def rounded(w, h, r, c=(0, 0), steps=5):
    """Rectangle with round corners, counter-clockwise."""
    x, y = w / 2, h / 2
    return sdf.round_poly([(c[0] - x, c[1] - y), (c[0] + x, c[1] - y), (c[0] + x, c[1] + y), (c[0] - x, c[1] + y)], r, steps)


def frames(path, up=(0, 0, 1)):
    d = unit(np.diff(path, axis=0))
    tan = unit(np.concatenate([d[:1], d[:-1] + d[1:], d[-1:]]))
    x = np.asarray(up, float)
    if abs(tan[0] @ x) > 0.95:
        x = np.array([1.0, 0, 0])
    out = []
    for t in tan:
        x = unit(x - (x @ t) * t)
        out.append((x, np.cross(t, x)))
    return tan, np.array([o[0] for o in out]), np.array([o[1] for o in out])


def pipe(path, r, mat, sides=10, bend=0, caps=True, name="", **kw):
    """Round member along a path; bend > 0 rounds the polyline with that many steps per span."""
    p = sdf.smooth_path(path, bend) if bend else np.asarray(path, float)
    r = np.broadcast_to(np.asarray(r, float), len(p)) if np.ndim(r) == 0 or len(np.atleast_1d(r)) == len(p) else np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(r)), r)
    tan, a, b = frames(p)
    ang = np.linspace(0, 2 * np.pi, sides + 1)
    n = np.cos(ang)[None, :, None] * a[:, None] + np.sin(ang)[None, :, None] * b[:, None]
    V = p[:, None] + r[:, None, None] * n
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    UV = np.stack(np.broadcast_arrays(ang[None] * r.mean(), s[:, None]), -1)
    F = _grid(len(p), sides + 1)
    Vs, Ns, Us, Fs = [V.reshape(-1, 3)], [n.reshape(-1, 3)], [UV.reshape(-1, 2)], [F]
    if caps:
        k = len(Vs[0])
        for e, sg in ((0, -1.0), (-1, 1.0)):
            Vs.append(V[e, :-1]); Ns.append(np.tile(sg * tan[e], (sides, 1)))
            Us.append(np.column_stack([np.cos(ang[:-1]), np.sin(ang[:-1])]) * r[e])
            Fs.append(np.array([(0, i, i + 1) for i in range(1, sides - 1)]) + k)
            k += sides
    return _wound(Vs, Ns, Us, Fs, mat, name, **kw)


def ribbon(path, w, t, side, mat, name="", bend=0, **kw):
    """Flat strap along a path. `side` is the direction of its width, one vector or one per point."""
    p = sdf.smooth_path(path, bend) if bend else np.asarray(path, float)
    side = np.asarray(side, float)
    if side.ndim == 2 and len(side) != len(p):
        x = np.linspace(0, 1, len(side))
        side = np.column_stack([np.interp(np.linspace(0, 1, len(p)), x, side[:, k]) for k in range(3)])
    tan = frames(p)[0]
    s = unit(np.broadcast_to(side, p.shape) - (np.broadcast_to(side, p.shape) * tan).sum(1, keepdims=True) * tan)
    n = np.cross(s, tan)
    a = np.linspace(-1, 1, 3)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    prof = [(-w / 2, t / 2), (w / 2, t / 2), (w / 2 + t / 2, 0), (w / 2, -t / 2), (-w / 2, -t / 2), (-w / 2 - t / 2, 0), (-w / 2, t / 2)]
    nrm = [(-.2, 1), (.2, 1), (1, 0), (.2, -1), (-.2, -1), (-1, 0), (-.2, 1)]
    V = np.stack([p + s * x + n * z for x, z in prof], 1)
    N = unit(np.stack([s * x + n * z for x, z in nrm], 1))
    c = np.concatenate([[0], np.cumsum([np.hypot(*(np.subtract(prof[i + 1], prof[i]))) for i in range(6)])])
    UV = np.stack(np.broadcast_arrays(c[None], L[:, None]), -1)
    return _wound([V.reshape(-1, 3)], [N.reshape(-1, 3)], [UV.reshape(-1, 2)], [_grid(len(p), 7)], mat, name, **kw)


def turned(profile, mat, a=(0, 0, 0), axis=(0, 0, 1), sides=24, name="", smooth=35, **kw):
    """Profile of (radius, height) turned about an axis. Corners sharper than `smooth` degrees get their own normals."""
    q = np.asarray(profile, float)
    d = np.diff(q, axis=0)
    seg = unit(np.column_stack([d[:, 1], -d[:, 0]]))
    rows = []
    for i in range(len(q)):
        prev, nxt = seg[max(i - 1, 0)], seg[min(i, len(seg) - 1)]
        if 0 < i < len(q) - 1 and prev @ nxt < np.cos(np.radians(smooth)):
            rows += [(q[i], prev), (q[i], nxt)]
        else:
            rows.append((q[i], unit(prev + nxt)))
    ang = np.linspace(0, 2 * np.pi, sides + 1)
    w = unit(np.asarray(axis, float))
    x = unit(np.cross(w, [0, 1, 0] if abs(w[1]) < 0.9 else [1, 0, 0]))
    y = np.cross(w, x)
    ring = np.cos(ang)[:, None] * x + np.sin(ang)[:, None] * y
    V = np.array([np.asarray(a) + ring * r + w * z for (r, z), _ in rows])
    N = np.array([ring * nr + w * nz for _, (nr, nz) in rows])
    s = np.concatenate([[0], np.cumsum([np.linalg.norm(rows[i + 1][0] - rows[i][0]) for i in range(len(rows) - 1)])])
    # Faces across the axis are discs, faces along it are cylinders: both stay undistorted enough as separate strips.
    UV, F, base = [], [], 0
    Vs, Ns = [], []
    for i in range(len(rows) - 1):
        (r0, z0), (r1, z1) = rows[i][0], rows[i + 1][0]
        if abs(r0 - r1) + abs(z0 - z1) < 1e-9:
            continue
        if abs(r1 - r0) > abs(z1 - z0):
            uv = np.concatenate([np.column_stack([np.cos(ang), np.sin(ang)]) * r0, np.column_stack([np.cos(ang), np.sin(ang)]) * r1])
        else:
            m = (r0 + r1) / 2
            uv = np.concatenate([np.column_stack([ang * m, np.full(sides + 1, s[i])]), np.column_stack([ang * m, np.full(sides + 1, s[i + 1])])])
        Vs.append(np.concatenate([V[i], V[i + 1]])); Ns.append(np.concatenate([N[i], N[i + 1]])); UV.append(uv)
        F.append(_grid(2, sides + 1) + base)
        base += 2 * (sides + 1)
    return _wound(Vs, Ns, UV, F, mat, name, **kw)


def loft(rings, mat, name="", closed=True, caps=False, **kw):
    """Skin over rings of points (m, n, 3), outward normals from the surface itself."""
    P = np.asarray(rings, float)
    if closed:
        P = np.concatenate([P, P[:, :1]], 1)
    du = np.gradient(P, axis=0)
    dv = np.concatenate([P[:, -2:-1], P, P[:, 1:2]], 1) if closed else P
    dv = dv[:, 2:] - dv[:, :-2] if closed else np.gradient(P, axis=1)
    N = unit(np.cross(dv, du))
    c = P.mean(1, keepdims=True)
    if ((P - c) * N).sum() < 0:
        N = -N
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1))])
    q = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2).mean(0))])
    UV = np.stack(np.broadcast_arrays(q[None], s[:, None]), -1)
    Vs, Ns, Us, Fs = [P.reshape(-1, 3)], [N.reshape(-1, 3)], [UV.reshape(-1, 2)], [_grid(*P.shape[:2])]
    if caps:
        k = len(Vs[0])
        for e, o in ((0, 1), (-1, -2)):
            r = P[e, :-1] if closed else P[e]
            n = unit((P[e] - P[o]).mean(0))
            x = unit(r[len(r) // 2] - r[0])
            y = np.cross(n, x)
            uv = np.column_stack([(r - r[0]) @ x, (r - r[0]) @ y])
            tri = shapely.constrained_delaunay_triangles(Polygon(uv))
            idx = np.array([[np.argmin(((uv - c) ** 2).sum(1)) for c in np.asarray(g.exterior.coords)[:3]] for g in tri.geoms])
            Vs.append(r); Ns.append(np.tile(n, (len(r), 1))); Us.append(uv); Fs.append(idx + k)
            k += len(r)
    return _wound(Vs, Ns, Us, Fs, mat, name, **kw)


def _grid(m, n):
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n - 1), indexing="ij")
    a = (i * n + j).ravel()
    return np.concatenate([np.stack([a, a + 1, a + n + 1], 1), np.stack([a, a + n + 1, a + n], 1)])


def _wound(V, N, UV, F, mat, name, **kw):
    V, N, UV, F = map(np.concatenate, (V, N, UV, F))
    g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    ok = np.linalg.norm(g, axis=1) > 1e-14
    F, g = F[ok], g[ok]
    bad = (g * N[F].sum(1)).sum(1) < 0
    return Part(V, unit(N), UV, np.where(bad[:, None], F[:, ::-1], F), mat, name, **kw)
