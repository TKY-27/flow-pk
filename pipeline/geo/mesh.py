"""Mesh builder: one call emits every LOD, the collision shape and the lightmap chart together.

Pipeline space: Z up, +X east, +Y north, metres. See docs/city/kernel.md.
"""
from __future__ import annotations

import tomllib
from contextlib import contextmanager
from pathlib import Path

import numpy as np

PIPELINE = Path(__file__).resolve().parent.parent
_LIB = tomllib.loads((PIPELINE / "materials.toml").read_text())["material"]
MAT = {m["name"]: m["id"] for m in _LIB}


def material(name: str, stand_in: str) -> int:
    """Id of a material that has been requested but may not be in the library yet."""
    return MAT.get(name, MAT[stand_in])


GLASS = {MAT["glass_facade"], MAT["glass_clear"], MAT["solar_glass"]}
#: Materials with a grain. Their V axis follows the long side of a member.
GRAINED = {MAT[n] for n in ("timber_oak", "timber_deck", "aluminium_brushed", "plywood_form")}

NO_CHART = -1
#: Anything thinner than this takes light from the probe volume instead of the lightmap.
MIN_CHART = 0.10


def rotz(deg: float) -> np.ndarray:
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-12, 1, n)


class Layer:
    """Append-only vertex and index store."""

    def __init__(self) -> None:
        self.parts: list[tuple] = []
        self.count = 0

    def add(self, F: np.ndarray, *attrs: np.ndarray) -> None:
        self.parts.append((F + self.count, *attrs))
        self.count += len(attrs[0])

    def arrays(self) -> list[np.ndarray]:
        return [np.concatenate(c) for c in zip(*self.parts)] if self.parts else []


class Builder:
    """Accumulates one chunk. Every primitive goes through `put` and `hit`."""

    def __init__(self, name: str, seed: int = 1755, kind: str = "building") -> None:
        self.name, self.kind = name, kind
        self.rng = np.random.default_rng([seed, *name.encode()])
        self.lods = [Layer(), Layer(), Layer()]
        self.col = Layer()
        self.rods: list[tuple] = []
        self.charts: list[tuple[float, float, float]] = []
        self.instances: list[dict] = []
        #: Tide marks and grime on horizontal faces: (x, y, radius, strength), world position.
        self.stains: list[tuple] = []
        #: Printed or stained quads laid over a surface, and the walls and roofs that still wait for theirs.
        self.decals: list[dict] = []
        self.walls: list = []
        #: Named places, doors, washing lines and breakable panes, for the game rather than the picture.
        self.facts: list[tuple] = []
        self.surfaces: list[tuple] = []
        #: Every flight of stairs that is met: (foot, head, half its width, whether a landing follows), foot and head in
        #: the middle of the edge of a landing.
        self.flights: list[tuple] = []
        #: Open ends of pipes, ducts and cables (point, direction out of the end, radius), for `city.fittings.close_ends`.
        self.ends: list[tuple] = []
        #: Far chunks are never seen from nearby and carry no LOD0. `small_props` off drops people's clutter.
        self.far, self.small_props = False, True
        #: Joinery as shared props named by their size, see `city.kit.unit`. For the town, where windows repeat by the thousand.
        self.units = False
        #: Built whole, but shipped without its finest level.
        self.dropped = False
        #: A far chunk whose windows, clutter and stains are kept all the same, because a line runs past it.
        self.beside = False
        #: Where `city.build.split` cuts this chunk, as (axis, position). None: in the middle, and only if it is too big.
        self.cut: tuple[int, float] | None = None
        #: Position and texture steps per metre in the exported file. Distant chunks do not need half-millimetres.
        self.grid = 2048.0
        self.R, self.t = np.eye(3), np.zeros(3)
        self.el: float | None = None
        self.density = 1.0

    # --- context -------------------------------------------------------------------------
    @contextmanager
    def at(self, x=0.0, y=0.0, z=0.0, yaw=0.0, R=None):
        saved = self.R, self.t
        self.t = self.R @ np.array([x, y, z], float) + self.t
        self.R = self.R @ (rotz(yaw) if R is None else R)
        try:
            yield self
        finally:
            self.R, self.t = saved

    @property
    def coarse_ships(self) -> bool:
        """LOD1 is the finest level that leaves the house. The light is baked from it, so it takes no coarse stand-ins."""
        return self.far or self.dropped or self.kind == "backdrop"

    @contextmanager
    def aside(self):
        """For coarse stand-ins. What is put here changes neither the random numbers, nor the lightmap charts, nor the
        collision of what comes after, so the finest level stays the same to the byte."""
        saved = self.rng.bit_generator.state
        self.chart, self.hit, self.rod, self.end = (lambda *a: NO_CHART), (lambda *a, **k: None), (lambda *a: None), (lambda *a: None)
        try:
            yield self
        finally:
            self.rng.bit_generator.state = saved
            for name in ("chart", "hit", "rod", "end"):
                del self.__dict__[name]

    @contextmanager
    def _muted(self, **instead):
        saved = {k: self.__dict__[k] for k in instead if k in self.__dict__}
        self.__dict__.update(instead)
        try:
            yield self
        finally:
            for k in instead:
                del self.__dict__[k]
            self.__dict__.update(saved)

    def shape_only(self):
        """What is built here is met but not seen: collision, rods and props. It draws the same random numbers as the whole."""
        def put(P, N, T, F, mat, lods=(0, 1, 2), chart=NO_CHART, cuv=None, wear=0.0, el=None):
            if el is None and self.el is None and len(F) and lods:
                self.rng.random()
        nothing = lambda *a, **k: None
        return self._muted(put=put, chart=lambda *a: NO_CHART, end=nothing, decal=nothing)

    def look_only(self):
        """What is built here is seen but not met: another chunk holds its shape."""
        nothing = lambda *a, **k: None
        return self._muted(hit=nothing, rod=nothing, prop=nothing, fact=nothing, flight=nothing)

    @contextmanager
    def element(self, value: float | None = None):
        """Everything inside shares one per-element random, so it reads as one casting or one paint job."""
        saved, self.el = self.el, float(self.rng.random()) if value is None else value
        try:
            yield self
        finally:
            self.el = saved

    @contextmanager
    def texels(self, scale: float):
        saved, self.density = self.density, self.density * scale
        try:
            yield self
        finally:
            self.density = saved

    # --- charts --------------------------------------------------------------------------
    def chart(self, w: float, h: float) -> int:
        if min(w, h) < MIN_CHART or self.density <= 0:
            return NO_CHART
        self.charts.append((float(w), float(h), self.density))
        return len(self.charts) - 1

    # --- sinks ---------------------------------------------------------------------------
    def put(self, P, N, T, F, mat, lods=(0, 1, 2), chart=NO_CHART, cuv=None, wear=0.0, el=None):
        """Append triangles. Winding follows the normals, so callers never think about it."""
        P = np.asarray(P, float).reshape(-1, 3)
        N = np.broadcast_to(np.asarray(N, float), P.shape)
        F = np.asarray(F, np.int64).reshape(-1, 3)
        if self.far:
            lods = [k for k in lods if k > 0]
        if not len(F) or not lods:
            return
        g = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        flip = np.einsum("ij,ij->i", g, N[F].sum(1)) < 0
        F = np.where(flip[:, None], F[:, ::-1], F)
        n = len(P)
        if el is None:
            el = self.el if self.el is not None else self.rng.random()
        T = np.asarray(T, float).reshape(-1, 2)
        C = np.broadcast_to(np.asarray(chart, np.int32), (n,))
        L = np.zeros((n, 2)) if cuv is None else np.asarray(cuv, float).reshape(-1, 2)
        col = np.empty((n, 2), np.float32)
        col[:, 0], col[:, 1] = wear, el
        W, NW = P @ self.R.T + self.t, N @ self.R.T
        M = np.broadcast_to(np.asarray(mat, np.uint8), (n,))
        for k in lods:
            self.lods[k].add(F, W.astype(np.float32), NW.astype(np.float32), T.astype(np.float32),
                             L.astype(np.float32), C, col, M)

    def hit(self, P, F, mat, infill=False, wall=False):
        """Append collision triangles. The material id is the surface id. `infill` marks a plane that stands for bars or mesh.
        A `wall` counts however narrow it is."""
        P = np.asarray(P, float).reshape(-1, 3) @ self.R.T + self.t
        # Pipes and glazing bars go. A parapet cap is 0.3 m wide and a window reveal 0.12 m: without them a wall is open.
        if self.far and not wall and np.sort(np.ptp(P, axis=0))[1] < 0.1:
            return
        F = np.asarray(F, np.int64).reshape(-1, 3)
        S = np.full(len(F), int(mat), np.uint8)
        self.col.parts.append((F + self.col.count, P.astype(np.float32), S, np.full(len(F), infill)))
        self.col.count += len(P)

    def end(self, p, d, r: float):
        self.ends.append(((self.R @ np.asarray(p, float) + self.t).tolist(), (self.R @ np.asarray(d, float)).tolist(), float(r)))

    def flight(self, foot, head, half: float, lands=True):
        """`city.routes.gaps` walks it: the lower landing has to reach `foot`, the upper one `head`."""
        self.flights.append((*((self.R @ np.asarray(p, float) + self.t).tolist() for p in (foot, head)), float(half), lands))

    def rod(self, a, b, r: float, mat: int):
        a, b = (np.asarray(p, float) @ self.R.T + self.t for p in (a, b))
        self.rods.append((a.tolist(), b.tolist(), float(r), int(mat)))

    def prop(self, name: str, x=0.0, y=0.0, z=0.0, yaw=0.0, scale=1.0, tilt=(0.0, 0.0)):
        """Place an instance of a library prop. Yaw, then pitch and roll in degrees for things that lean."""
        if not self.small_props and not name.startswith(("unit-", "guard-")):
            return
        p = self.R @ np.array([x, y, z], float) + self.t
        base = np.degrees(np.arctan2(self.R[1, 0], self.R[0, 0]))
        self.instances.append(dict(prop=name, pos=p.tolist(), yaw=float(base + yaw), scale=float(scale),
                                   tilt=[float(tilt[0]), float(tilt[1])], rand=float(self.rng.random())))

    def decal(self, name: str, pos, normal, up, size, opacity=1.0, flip=False):
        """Mark centred on `pos`, a hand's width of texture on a surface that faces `normal`."""
        p = self.R @ np.asarray(pos, float) + self.t
        n, u = self.R @ np.asarray(normal, float), self.R @ np.asarray(up, float)
        self.decals.append(dict(name=name, pos=p.tolist(), normal=n.tolist(), up=u.tolist(), size=[float(size[0]), float(size[1])], opacity=float(opacity), flip=bool(flip)))

    def fact(self, kind: str, name: str = "", toward=None, **data):
        """Record something the game needs. Tuples of three are points; `toward` is the direction it faces."""
        for k, v in data.items():
            if isinstance(v, (tuple, np.ndarray)) and len(v) == 3:
                data[k] = (self.R @ np.asarray(v, float) + self.t).tolist()
        if toward is not None:
            data["toward"] = (self.R @ np.asarray(toward, float)).tolist()
        self.facts.append((kind, name, data))

    def pack(self):
        """Join the many small pieces into one block per layer."""
        for layer in (*self.lods, self.col):
            if len(layer.parts) > 1:
                layer.parts = [tuple(np.concatenate(c) for c in zip(*layer.parts))]

    def finest(self) -> Layer:
        return next(l for l in self.lods if l.parts)

    def tris(self, lod: int = 0) -> int:
        return sum(len(p[0]) for p in self.lods[lod].parts)


def lods_for(size: float, second: float) -> tuple[int, ...]:
    """Detail levels in which a part of these two largest dimensions is still worth drawing."""
    vis = float(np.sqrt(max(size, 1e-6) * max(second, 1e-6)))
    return (0, 1, 2) if vis >= 0.75 else (0, 1) if vis >= 0.16 else (0,)
