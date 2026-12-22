"""Library props with real construction: smooth skins cut into panels, detail levels by error, dirt by cause.

City axes: x east, y north, z up, metres. Shapes from `props.kit.sdf` are in millimetres in the same axes.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from geo.mesh import MAT, Builder
from geo.weather import Rays, _hemisphere
from props.kit import mesh as km
from props.kit import sdf as s
from props.kit.mesh import unit

#: Metres of texture space covered by one sheet (materials.toml), so that a texel is several quantisation steps wide.
SHEET = 16.0
CACHE = Path(__file__).resolve().parents[3] / "build/cache/objects"


@dataclass
class Skin:
    """Triangles in metres with one normal per vertex. `uv` is in texture metres, or None for a box projection."""
    V: np.ndarray
    N: np.ndarray
    F: np.ndarray
    uv: np.ndarray | None = None
    rim: np.ndarray = field(default_factory=lambda: np.zeros(0, bool))  # vertex lies on a cut

    def __post_init__(self):
        if len(self.rim) != len(self.V):
            self.rim = np.zeros(len(self.V), bool)

    def take(self, keep) -> Skin:
        F = self.F[keep]
        used, inv = np.unique(F, return_inverse=True)
        return Skin(self.V[used], self.N[used], inv.reshape(-1, 3), None if self.uv is None else self.uv[used], self.rim[used])

    def moved(self, t=(0, 0, 0), R=None, scale=1.0) -> Skin:
        R = np.eye(3) if R is None else np.asarray(R, float)
        F = self.F[:, ::-1] if np.linalg.det(R) < 0 else self.F
        return Skin(self.V * scale @ R.T + np.asarray(t, float), self.N @ R.T, F, self.uv, self.rim)

    def mirrored(self) -> Skin:
        return self.moved(R=np.diag([1.0, -1, 1]))

    def flipped(self) -> Skin:
        return Skin(self.V, -self.N, self.F[:, ::-1], self.uv, self.rim)

    def pushed(self, d) -> Skin:
        """Along the normals, metres."""
        return Skin(self.V + self.N * np.asarray(d)[..., None] if np.ndim(d) else self.V + self.N * d, self.N, self.F, self.uv, self.rim)

    @property
    def tris(self):
        return len(self.F)


def join(*skins) -> Skin:
    skins = [q for q in skins if len(q.F)]
    at = np.cumsum([0] + [len(q.V) for q in skins])
    uv = None if any(q.uv is None for q in skins) else np.concatenate([q.uv for q in skins])
    return Skin(np.concatenate([q.V for q in skins]), np.concatenate([q.N for q in skins]), np.concatenate([q.F + a for q, a in zip(skins, at)]), uv, np.concatenate([q.rim for q in skins]))


def mesh(shape, lo, hi, h=12.0, error=0.0, bend=0.4) -> Skin:
    """Surface of a distance shape in mm. `error` in mm simplifies at once, for parts that are never cut."""
    V, F = s.surface(shape, lo, hi, h)
    N = s.gradient(shape, V, 0.05 * h + 0.01).astype(float)
    V = V.astype(float) / 1000
    if error:
        F = km.simplify(V, N, F, error / 1000, bend)
        F, (V, N) = km.compact(F, V, N)
    return Skin(V, N, F)


def cached(key, make):
    """Keeps a slow mesh on disk. `key` must name everything the result depends on."""
    f = CACHE / f"{hashlib.sha1(repr(key).encode()).hexdigest()[:20]}.npz"
    if f.exists():
        with np.load(f) as d:
            return Skin(d["V"], d["N"], d["F"])
    k = make()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f"{f.stem}.{os.getpid()}.npz")
    np.savez(tmp, V=k.V.astype(np.float32), N=k.N.astype(np.float32), F=k.F.astype(np.int32))
    tmp.rename(f)
    return k


def cut(k: Skin, value) -> tuple[Skin, Skin]:
    """Splits along value = 0. Returns the parts where it is negative and positive."""
    d = np.where(np.abs(value) < 1e-9, 1e-9, value)
    neg = d < 0
    count = neg[k.F].sum(1)
    mixed = (count > 0) & (count < 3)
    if not mixed.any():
        return k.take(count == 3), k.take(count == 0)
    T = k.F[mixed]
    # Turn each triangle so that its lone corner comes first.
    lone = np.where(neg[T].sum(1) == 1, neg[T].argmax(1), (~neg[T]).argmax(1))
    T = np.stack([T[np.arange(len(T)), (lone + j) % 3] for j in range(3)], 1)
    a = np.concatenate([T[:, 0], T[:, 0]])
    b = np.concatenate([T[:, 1], T[:, 2]])
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    key, first, inv = np.unique(lo * len(k.V) + hi, return_index=True, return_inverse=True)
    lo, hi = lo[first], hi[first]
    t = (d[lo] / (d[lo] - d[hi]))[:, None]
    mix = lambda A: A[lo] + (A[hi] - A[lo]) * t
    n, m = len(k.V), len(T)
    p, q = n + inv[:m], n + inv[m:]
    V, N = np.vstack([k.V, mix(k.V)]), np.vstack([k.N, unit(mix(k.N))])
    uv = None if k.uv is None else np.vstack([k.uv, mix(k.uv)])
    rim = np.concatenate([k.rim, np.ones(len(lo), bool)])
    tip = np.stack([T[:, 0], p, q], 1)
    rest = np.concatenate([np.stack([p, T[:, 1], T[:, 2]], 1), np.stack([p, T[:, 2], q], 1)])
    low = neg[T[:, 0]]
    parts = []
    for side, whole in ((True, count == 3), (False, count == 0)):
        F = np.concatenate([k.F[whole], tip[low == side], rest[np.tile(low != side, 2)]])
        parts.append(Skin(V, N, F, uv, rim).take(slice(None)))
    return parts[0], parts[1]


def shrink(k: Skin, field_, gap) -> Skin:
    """Draws the rim created by `field_` back by `gap` metres, along the surface."""
    e = 1e-4
    r = np.nonzero(k.rim & (np.abs(field_(k.V)) < 2e-4))[0]
    if not len(r):
        return k
    P = k.V[r]
    g = np.stack([(field_(P + e * a) - field_(P - e * a)) / (2 * e) for a in np.eye(3)], 1)
    g = unit(g - (g * k.N[r]).sum(1, keepdims=True) * k.N[r])
    V = k.V.copy()
    V[r] = P - g * gap
    return replace(k, V=V)


def reduce(k: Skin, error, target=0, bend=0.5) -> Skin:
    """Fewest triangles within `error` metres."""
    if len(k.F) < 4 or error <= 0:
        return k
    F = km.simplify(k.V, k.N, k.F, error, bend, target)
    return Skin(k.V, k.N, F, k.uv, k.rim).take(slice(None)) if len(F) else k.take(slice(0, 0))


def border(k: Skin):
    """Directed edges that belong to one triangle only, as vertex pairs."""
    e = np.concatenate([k.F[:, [0, 1]], k.F[:, [1, 2]], k.F[:, [2, 0]]])
    n = len(k.V)
    key = e[:, 0] * n + e[:, 1]
    return e[~np.isin(key, e[:, 1] * n + e[:, 0])]


def walls(k: Skin, depth, along=None, out=0.0) -> Skin:
    """Turns every open edge inwards by `depth` metres, or in the direction `along`. This is what makes a gap a gap."""
    e = border(k)
    if not len(e):
        return k.take(slice(0, 0))
    A, B, NA, NB = k.V[e[:, 0]], k.V[e[:, 1]], k.N[e[:, 0]], k.N[e[:, 1]]
    side = unit(np.cross(B - A, NA + NB))
    # One normal per rim vertex, so the wall reads as one bent edge.
    m = np.zeros_like(k.V)
    np.add.at(m, e[:, 0], side)
    np.add.at(m, e[:, 1], side)
    m = unit(m)
    dn = (lambda n: -n * depth) if along is None else (lambda n: np.broadcast_to(np.asarray(along, float) * depth, n.shape))
    top = unit(m + 0.6 * k.N)
    V = np.concatenate([A, B, B + dn(NB) + m[e[:, 1]] * out, A + dn(NA) + m[e[:, 0]] * out])
    N = np.concatenate([top[e[:, 0]], top[e[:, 1]], m[e[:, 1]], m[e[:, 0]]])
    n = len(e)
    i = np.arange(n)
    return Skin(V, N, np.concatenate([np.stack([i, i + 2 * n, i + n], 1), np.stack([i, i + 3 * n, i + 2 * n], 1)]))


# --- fields for cuts: metres in, metres out, negative inside ----------------------------------------------------------
def area(points, axes, r=0.0, where=None, sign=1.0):
    """Outline in millimetres in the plane of two axes ("xz" is the side view), with rounded corners."""
    g = s.poly_distance(s.round_poly(points, r, 5))
    i, j = ("xyz".index(c.lower()) for c in axes)

    def f(P):
        d = np.asarray(g((np.abs(P[:, i]) if axes[0] == "Y" else P[:, i]) * 1000, P[:, j] * 1000), float) / 1000 * sign
        return d if where is None else np.where(where(P), d, 9.0)
    return f


# --- plain solids ---------------------------------------------------------------------------------------------------------
def tube(path, r, sides=8, caps=True, taper=None) -> Skin:
    P = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(r, float), len(P)) if taper is None else np.linspace(r, taper, len(P))
    T = unit(np.gradient(P, axis=0))
    u = unit(np.cross(T[0], (0, 0, 1) if abs(T[0][2]) < 0.9 else (1, 0, 0)))
    rows, nrm = [], []
    a = np.linspace(0, 2 * np.pi, sides + 1)
    for p, t, q in zip(P, T, r):
        u = unit(u - t * (u @ t))
        w = np.cross(t, u)
        n = np.cos(a)[:, None] * u + np.sin(a)[:, None] * w
        rows.append(p + n * q)
        nrm.append(n)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    uv = np.stack(np.broadcast_arrays(a[None, :] * r[:, None], L[:, None]), -1)
    k = grid(np.array(rows), np.array(nrm), uv)
    if caps:
        for i, sg in ((0, -1), (-1, 1)):
            V = np.vstack([P[i], rows[i][:-1]])
            j = np.arange(sides)
            F = np.stack([0 * j, 1 + j, 1 + (j + 1) % sides], 1)
            k = join(k, Skin(V, np.tile(T[i] * sg, (len(V), 1)), F if sg > 0 else F[:, ::-1], (V - P[i])[:, :2] * 0 + np.stack([(V - P[i]) @ u, (V - P[i]) @ np.cross(T[i], u)], 1)))
    return k


def grid(P, N=None, uv=None, wrap=False) -> Skin:
    """Rows by columns of points. Faces look along the normals; without them, du x dv."""
    P = np.asarray(P, float)
    m, n = P.shape[:2]
    if N is None:
        N = unit(np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)))
    if uv is None:
        U = np.concatenate([np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1)
        W = np.concatenate([np.zeros((1, n)), np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2), 0)], 0)
        uv = np.stack([U, W], -1)
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n - 1), indexing="ij")
    k = (i * n + j).ravel()
    F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
    V, N = P.reshape(-1, 3), np.asarray(N, float).reshape(-1, 3)
    g = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    ok = np.linalg.norm(g, axis=1) > 1e-12
    F, g = F[ok], g[ok]
    back = (g * N[F].sum(1)).sum(1) < 0
    return Skin(V, N, np.where(back[:, None], F[:, ::-1], F), np.asarray(uv, float).reshape(-1, 2))


def lathe(prof, sides=24, at=(0, 0, 0), axis="z", flat=0.6) -> Skin:
    """Outline (radius, height) in metres, turned. Corners sharper than about 35 degrees stay hard."""
    P = np.asarray(prof, float)
    a = np.linspace(0, 2 * np.pi, sides + 1)
    d = unit(np.diff(P, axis=0))
    n = np.stack([d[:, 1], -d[:, 0]], 1)
    out, L = [], 0.0
    for i in range(len(P) - 1):
        ends = []
        for j, o in ((i, i - 1), (i + 1, i + 1)):
            soft = 0 <= o < len(n) and n[i] @ n[o] > 1 - flat * 0.3
            ends.append(unit(n[i] + n[o]) if soft else n[i])
        ln = np.linalg.norm(P[i + 1] - P[i])
        ring = lambda q, w: np.stack([q[0] * np.cos(a), q[0] * np.sin(a), np.full_like(a, q[1])], -1)
        rows = np.stack([ring(P[i], 0), ring(P[i + 1], 0)])
        nn = np.stack([ring(e, 0) for e in ends])
        rr = max(P[i][0], P[i + 1][0], 1e-3)
        uv = np.stack([np.stack([a * rr, np.full_like(a, L)], -1), np.stack([a * rr, np.full_like(a, L + ln)], -1)])
        out.append(grid(rows, nn, uv))
        L += ln
    k = join(*out)
    if axis != "z":
        R = {"x": np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]]), "y": np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])}[axis]
        k = k.moved(R=R)
    return k.moved(at)


def box(lo, hi, r=0.0, R=None, t=(0, 0, 0), grain=None, skip="") -> Skin:
    """Box with one chamfer that shades round. V of the texture runs along `grain`, by default the longest side."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    size, c = hi - lo, (lo + hi) / 2
    r = min(r, size.min() * 0.45)
    grain = int(size.argmax()) if grain is None else "xyz".index(grain)
    V, N, F, UV = [], [], [], []
    n = 0
    cor = {}
    for ax in range(3):
        u, w = (ax + 1) % 3, (ax + 2) % 3
        if w != grain:
            u, w = (w, u) if u == grain else (u, w)
        for sg in (-1, 1):
            if "xyz"[ax] + ("+" if sg > 0 else "-") in skip.split():
                continue
            q = np.zeros((4, 3))
            for i, (a, b) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                q[i, ax], q[i, u], q[i, w] = sg * size[ax] / 2, a * (size[u] / 2 - r), b * (size[w] / 2 - r)
            nn = np.zeros(3)
            nn[ax] = sg
            f = np.array([[0, 1, 2], [0, 2, 3]])
            if np.cross(q[1] - q[0], q[2] - q[0]) @ nn < 0:
                f = f[:, ::-1]
            V.append(q), N.append(np.tile(nn, (4, 1))), F.append(f + n), UV.append(np.stack([q[:, u] + sg * size[ax], q[:, w]], 1))
            for i in range(4):
                cor[(ax, *np.sign(q[i] + nn * 1e-9).astype(int))] = n + i
            n += 4
    k = Skin(np.concatenate(V), np.concatenate(N), np.concatenate(F), np.concatenate(UV))
    if r > 0 and not skip:
        f = []
        for a in range(3):  # twelve edges
            u, w = (a + 1) % 3, (a + 2) % 3
            for su in (-1, 1):
                for sw in (-1, 1):
                    s0, s1 = np.zeros(3, int), np.zeros(3, int)
                    s0[[u, w]] = s1[[u, w]] = su, sw
                    s0[a], s1[a] = -1, 1
                    p = [cor[(u, *s0)], cor[(w, *s0)], cor[(w, *s1)], cor[(u, *s1)]]
                    f += [[p[0], p[1], p[2]], [p[0], p[2], p[3]]]
        for i in np.ndindex(2, 2, 2):
            sg = np.array(i) * 2 - 1
            f.append([cor[(a, *sg)] for a in range(3)])
        f = np.array(f)
        g = np.cross(k.V[f[:, 1]] - k.V[f[:, 0]], k.V[f[:, 2]] - k.V[f[:, 0]])
        flip = (g * k.V[f].mean(1)).sum(1) < 0
        k.F = np.vstack([k.F, np.where(flip[:, None], f[:, ::-1], f)])
    k.V = k.V + c
    return k.moved(t, R) if R is not None or np.any(t) else k


def bar(p, q, w, h, r=0.0, up=(0, 0, 1)) -> Skin:
    """Straight member from p to q, w wide across `up`, h high, with the grain along it."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = q - p
    L = np.linalg.norm(d)
    x = d / L
    up = np.asarray(up, float)
    if abs(x @ up) > 0.98:
        up = np.array([1.0, 0, 0])
    y = unit(np.cross(up, x))
    R = np.stack([x, y, np.cross(x, y)], 1)
    return box((0, -w / 2, -h / 2), (L, w / 2, h / 2), r, R, p, grain="x")


# --- a prop: pieces with a material, reduced level by level ------------------------------------------------------------------
@dataclass
class Piece:
    skin: Skin
    mat: int
    levels: tuple  # detail levels that show it
    wear: float
    dirt: float    # factor on the prop's own dirt
    ao: float | None
    rate: float    # factor on the error of each level
    bend: float    # normal change that weighs as much as the error; small for anything that mirrors


class Thing:
    """Collects pieces and writes them into a Builder at every detail level.

    `errors` are metres of allowed departure per level, `distances` metres at which each level takes over, `last` the most
    triangles the farthest level may have.
    """

    def __init__(self, b: Builder, errors=(0.0004, 0.003, 0.012, 0.04), distances=(0, 9, 28, 80), dirt=None, ground=True, last=128):
        self.b, self.errors, self.distances = b, errors, distances
        self.pieces: list[Piece] = []
        self.dirt = dirt or (lambda P, N, ao: 0.12 + 0.6 * (1 - ao))
        self.ground, self.last = ground, last
        self.cards: list[dict] = []

    def add(self, k: Skin, mat, levels=(0, 1, 2, 3), wear=0.0, dirt=1.0, ao=None, rate=1.0, bend=0.5, hit=False, hit_error=0.012):
        if len(k.F):
            m = MAT[mat] if isinstance(mat, str) else mat
            self.pieces.append(Piece(k, m, tuple(levels), wear, dirt, ao, rate, bend))
            if hit:
                self.hit(k, m, hit_error)
        return k

    def hit(self, k: Skin, mat, error=0.012, two=False):
        q = reduce(Skin(*_weld(k)), error, bend=3.0)
        m = MAT[mat] if isinstance(mat, str) else mat
        self.b.hit(q.V, q.F, m)
        if two:
            self.b.hit(q.V, q.F[:, ::-1], m)

    def card(self, name, pos, normal, up, size=None):
        """Alpha-tested quad, see `cards`. `pos` is the middle of its lower edge."""
        rt = lambda v: [round(float(q), 4) + 0.0 for q in (v[0], v[2], -v[1])]
        self.cards.append(dict(name=name, pos=rt(pos), normal=rt(normal), up=rt(up), **({"size": [round(float(q), 4) for q in size]} if size else {})))

    def level(self, p: Piece, lod, loose=1.0) -> Skin:
        """A piece at one level. From the third on, shape counts and shading does not: nobody sees a reflection turn there."""
        k = p.skin if lod < 2 else welded(p.skin, p.mat)
        return reduce(k, self.errors[lod] * (p.rate if loose == 1.0 else max(p.rate, .5) * loose), bend=p.bend if lod < 2 else max(p.bend, 1.5) * loose)

    def squeeze(self, lod) -> float:
        """How much the last level must be loosened to stay within `last` triangles, one cluster by default."""
        loose = 1.0
        for _ in range(9):
            if sum(self.level(p, lod, loose).tris for p in self.pieces if lod in p.levels) <= self.last:
                break
            loose *= 1.45
        return loose

    def finish(self):
        b = self.b
        from geo.mesh import Layer
        n = len(self.errors)
        b.lods = [Layer() for _ in range(n)]
        b.distances, b.own, b.cards = tuple(self.distances), True, self.cards
        solid = [p for p in self.pieces if 0 in p.levels and p.mat not in _CLEAR and p.ao != 1.0]  # films and lettering throw no shade
        tri = [reduce(p.skin, 0.002) for p in solid]
        T = np.concatenate([q.V[q.F] for q in tri]) if tri else np.zeros((0, 3, 3))
        if self.ground:
            lo, hi = T.min((0, 1)) - 3, T.max((0, 1)) + 3
            z = min(0.0, T[..., 2].min()) - 0.002
            c = np.array([[lo[0], lo[1], z], [hi[0], lo[1], z], [hi[0], hi[1], z], [lo[0], hi[1], z]])
            T = np.concatenate([T, c[[[0, 1, 2], [0, 2, 3]]]])
        rays = Rays(T.astype(np.float32))
        for lod in range(n):
            loose = self.squeeze(lod) if lod == n - 1 else 1.0
            for p in self.pieces:
                if lod not in p.levels:
                    continue
                k = self.level(p, lod, loose)
                g = np.cross(k.V[k.F[:, 1]] - k.V[k.F[:, 0]], k.V[k.F[:, 2]] - k.V[k.F[:, 0]])
                k = k.take(np.linalg.norm(g, axis=1) > 2e-7)
                if not len(k.F):
                    continue
                ao = occlusion(k, rays, 32 if lod == 0 else 20) if p.ao is None else np.full(len(k.V), p.ao)
                d = np.clip(self.dirt(k.V, k.N, ao) * p.dirt, 0, 1)
                if k.uv is None:
                    vm, F, uv = km.unwrap(k.V, k.N, k.F)
                else:
                    vm, F, uv = np.arange(len(k.V)), k.F, k.uv
                if p.mat in BOARD:
                    uv = one_board(F, uv, BOARD[p.mat])
                b.put(k.V[vm], k.N[vm], uv, F, p.mat, (lod,), cuv=np.stack([d, ao], 1)[vm], wear=p.wear(k.V[vm]) if callable(p.wear) else p.wear, el=0.5)
        while len(b.lods) > 1 and not b.lods[-1].parts:  # nothing left at this distance: the level before stays
            b.lods.pop()
        return b


_CLEAR = {MAT["glass_clear"]}
_PAGES = {MAT[n] for n in ("sheet_vehicle", "sheet_kit", "sheet_cloth", "sheet_leaf")}
#: Width of the boards drawn side by side in the timber textures.
BOARD = {MAT["timber_deck"]: 2.0 / 14, MAT["timber_oak"]: 1.6 / 12}


def one_board(F, uv, pitch):
    """Moves every face that fits into the middle of one drawn board, so no joint runs across a post or a slat."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]]])
    n, c = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(uv), len(uv))), False)
    lo, hi = np.full(n, np.inf), np.full(n, -np.inf)
    np.minimum.at(lo, c, uv[:, 0])
    np.maximum.at(hi, c, uv[:, 0])
    k = np.random.default_rng(n).integers(0, 97, n)
    span, mid = hi - lo, (lo + hi) / 2
    fits = span < pitch * 1.3
    squeeze = np.where(fits, np.minimum(1, pitch * .88 / np.maximum(span, 1e-6)), 1)  # clear of the gap on both sides
    out = uv.copy()
    out[:, 0] = (uv[:, 0] - mid[c]) * squeeze[c] + np.where(fits, (k + .5) * pitch, mid)[c]
    out[:, 1] += (k * .37 % 1)[c]
    return out


def welded(k: Skin, mat) -> Skin:
    """Strips of a turned or swept part joined into one surface, which can then be thinned. Pictures keep their seams."""
    if k.uv is None:
        return k
    flat = np.ptp(k.uv, axis=0).max(initial=0) < 1e-9
    if mat in _PAGES and not flat:
        return k
    q = Skin(*_weld(k))
    q.uv = np.tile(k.uv[0], (len(q.V), 1)) if flat else None
    return q


def _weld(k):
    first, inv = km.weld(k.V, tol=1e-4)
    F = inv[k.F]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return k.V[first], k.N[first], F[ok]


def occlusion(k: Skin, rays: Rays, n=32, reach=0.9):
    """Share of the sky over each vertex that the prop itself and the ground leave open."""
    N = unit(k.N)
    t1 = unit(np.cross(N, np.where(np.abs(N[:, 2:]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])))
    t2 = np.cross(N, t1)
    # Sample a little inside the faces around a vertex, so a corner that touches something does not go black.
    cen, cnt = np.zeros_like(k.V), np.zeros(len(k.V))
    mid = k.V[k.F].mean(1)
    for j in range(3):
        np.add.at(cen, k.F[:, j], mid)
        np.add.at(cnt, k.F[:, j], 1)
    to = cen / np.maximum(cnt, 1)[:, None] - k.V
    ln = np.linalg.norm(to, axis=1, keepdims=True)
    S = k.V + to * np.minimum(0.3, 0.02 / np.maximum(ln, 1e-6)) + N * 0.004
    occ = np.zeros(len(S))
    for h in _hemisphere(n):
        t = rays.distance(S, h[0] * t1 + h[1] * t2 + h[2] * N, reach)
        occ += (1 - t / reach) ** 1.2
    # Neighbours share a little: a step of a few millimetres must not break into dashes.
    e = np.concatenate([k.F[:, [0, 1]], k.F[:, [1, 2]], k.F[:, [2, 0]]])
    for _ in range(2):
        m, c = occ.copy(), np.ones(len(occ))
        for a, b in ((0, 1), (1, 0)):
            np.add.at(m, e[:, a], occ[e[:, b]])
            np.add.at(c, e[:, a], 1)
        occ = m / c
    return np.clip(1 - occ / n, 0, 1)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
