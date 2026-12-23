"""What stands and lies in the streets outside the slice, found by walking along every centreline of the plan.

The quarter was cleared this morning: cars stay where they were parked, bins were not taken in, washing hangs. Each thing
keeps clear of house walls, crossings and the landings of stairs, and is placed by the ground tile it stands on.
"""
from __future__ import annotations

import collections
import functools

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from geo.mesh import Builder

from . import fabric, kit
from .infra import cover, gully, gz
from .kit import ENAMEL
from .plan import ground
from .traverse import structures

#: Side of Avenida do Hospital where 84 coaches wait (story, shot 4): nothing is parked there and no tree hangs over it.
COACHES = ("Avenida do Hospital", 1)
UP = (0, 0, 1)


def _stations(line: LineString, step, first):
    """(s, point, unit direction) along a line."""
    for s in np.arange(first, line.length - 2, step):
        p, q = np.array(line.interpolate(s).coords[0]), np.array(line.interpolate(s + 0.5).coords[0])
        yield float(s), p, (q - p) / np.linalg.norm(q - p)


@functools.lru_cache(maxsize=1)
def things() -> tuple:
    """Everything as (kind, x, y, yaw, extra), for the whole town. Kinds: a prop name, or mark, gully, cover, line."""
    from .plan import load, yards

    town = load()
    walls = shapely.union_all([r.poly for r in town])
    shapely.prepare(walls)
    names = list(fabric.STREETS)
    axes = {n: LineString(fabric.STREETS[n][0]) for n in names}
    out = []

    def crossing(n, p, more=4.0):
        return any(m != n and axes[m].distance(p) < max(fabric.STREETS[m][2], 8.0) / 2 + more for m in names)

    def put(kind, x, y, yaw, clear, extra=None):
        if walls.distance(Point(x, y)) > clear:
            out.append((kind, float(x), float(y), float(yaw), extra))
            return True
        return False

    for i, n in enumerate(names):
        pts, width, road = fabric.STREETS[n]
        rng = np.random.default_rng([1756, i])
        avenue = n == "Avenida da Linha"
        half, kerb = width / 2, 11.4 if avenue else road / 2
        line = axes[n]
        for side in (-1, 1):
            for s, p, d in _stations(line, 5.9, rng.uniform(4, 9)):  # parked cars
                r = np.array([d[1], -d[0]]) * side
                c = p + r * (kerb - 1.08)
                if (n, side) == COACHES or road and road < 6.5 and side > 0 or crossing(n, Point(c)) or rng.random() > 0.42:
                    continue
                yaw = np.degrees(np.arctan2(d[1], d[0])) + (0 if side > 0 else 180) + rng.normal() * 0.9
                put("car_van_b" if rng.random() < 0.13 else "car_small", *(c + rng.normal(0, 0.06, 2)), yaw, 1.3)
            for k, (s, p, d) in enumerate(_stations(line, 27.0, 9.0 + 13.0 * (side > 0))):  # lamps, side by side in turn
                r = np.array([d[1], -d[0]]) * side
                c = p + r * (kerb + 0.55)
                if not crossing(n, Point(c), 0.5):
                    put("streetlamp", *c, np.degrees(np.arctan2(-r[1], -r[0])) - 90, 0.6)
                if k % 2 == 0:
                    g = p + r * (kerb - 0.25)
                    put("gully", *g, 0, 0.5)
            if half - kerb > 3.4 and (n, side) != COACHES:  # room for trees
                for s, p, d in _stations(line, 17.0, 14.0):
                    r = np.array([d[1], -d[0]]) * side
                    c = p + r * (kerb + 1.2)
                    if not crossing(n, Point(c)) and rng.random() < 0.7:
                        put("tree_street", *c, rng.uniform(0, 360), 3.2, float(rng.uniform(0.7, 0.98)))
            for s, p, d in _stations(line, 41.0, rng.uniform(12, 30)):  # bins by the doors, now and then a scooter or a bench
                r = np.array([d[1], -d[0]]) * side
                a = np.degrees(np.arctan2(d[1], d[0]))
                if crossing(n, Point(p + r * half), 1.0):
                    continue
                for j in range(int(rng.integers(0, 3))):
                    put("bin_wheelie", *(p + d * j * 0.75 + r * (half - 0.55)), a + 90 * side + 90 + rng.normal() * 5, 0.32)
                if rng.random() < 0.4:
                    put("scooter", *(p + d * 6 + r * (kerb + 0.7)), a + 80 + rng.normal() * 8, 0.8)
                if rng.random() < 0.25 and half - kerb > 2.4:
                    put("bench", *(p + d * 12 + r * (half - 0.8)), a + (180 if side > 0 else 0), 0.3)
        if avenue:
            continue
        for s, p, d in _stations(line, 9.0, 6.0):
            if road >= 7 and not crossing(n, Point(p), 1.0):
                out.append(("mark", *p, float(np.degrees(np.arctan2(d[1], d[0]))), (3.0, 0.1)))
        for s, p, d in _stations(line, 46.0, 20.0):
            out.append(("cover", *(p + rng.normal(0, 0.8, 2)), 0.0, None))
        for m in names:  # a crossing for people beside every junction
            q = line.intersection(axes[m]) if m != n else None
            if q is None or q.is_empty or q.geom_type != "Point" or road < 7:
                continue
            for e in (-1, 1):
                s = line.project(q) + e * (max(fabric.STREETS[m][2], 22.8 if m == "Avenida da Linha" else 7) / 2 + 3.2)
                if 2 < s < line.length - 2:
                    p, t = np.array(line.interpolate(s).coords[0]), np.array(line.interpolate(min(s + 0.5, line.length)).coords[0])
                    d = (t - p) / max(np.linalg.norm(t - p), 1e-6)
                    r = np.array([d[1], -d[0]])
                    for w in np.arange(-road / 2 + 0.5, road / 2 - 0.3, 0.95):
                        out.append(("mark", *(p + r * w), float(np.degrees(np.arctan2(d[1], d[0]))), (3.0, 0.45)))
    for i, (n, (pts, width)) in enumerate(fabric.LANES.items()):
        rng = np.random.default_rng([1757, i])
        line = LineString(pts)
        for s, p, d in _stations(line, 12.0, rng.uniform(3, 9)):
            side = 1 if rng.random() < 0.5 else -1
            r, a = np.array([d[1], -d[0]]) * side, np.degrees(np.arctan2(d[1], d[0]))
            what = ("pot_geranium", "pot_agave", "bike", "bin_wheelie", "pot_fern", "grass_tuft", "crate", "chair_wood")[int(rng.integers(8))]
            put(what, *(p + r * (width / 2 - 0.42)), a + rng.normal() * 9, 0.22)
        for s, p, d in _stations(line, 31.0, rng.uniform(8, 25)):  # washing from wall to wall
            r = np.array([d[1], -d[0]])
            across = LineString([p - r * 5, p + r * 5]).difference(walls)
            gap = next((k for k in shapely.get_parts(across) if k.distance(Point(p)) < 0.01), None)
            if gap is not None and 2.4 < gap.length < 7.5 and gap.length < 9.9:
                a, c = np.array(gap.coords[0]), np.array(gap.coords[-1])
                out.append(("line", *a, 0.0, (*c, float(rng.uniform(6.5, 11.0)), int(rng.integers(1 << 20)))))
    for i, (n, sq) in enumerate(fabric.SQUARES.items()):
        rng = np.random.default_rng([1758, i])
        x0, y0, x1, y1 = sq.bounds
        inner = sq.buffer(-3.0)
        if inner.is_empty or n.startswith("Pátio"):
            continue
        for x in np.arange(x0 + 5, x1 - 3, 8.5):
            for y in (y0 + 4.5, y1 - 4.5):
                if inner.contains(Point(x, y)) and n not in ("Largo da Cisterna", "Adro de São Telmo") and rng.random() < 0.75:
                    put(("tree_orange", "tree_olive")[i % 2], x, y, rng.uniform(0, 360), 2.2, float(rng.uniform(0.85, 1.1)))
                    put("bench", x + 2.6, y, 0 if y > sq.centroid.y else 180, 0.8)
        if inner.area > 700:
            put("kiosk", inner.centroid.x, inner.centroid.y, 30 * i, 3.0)
    for i, y in enumerate(yards()):
        if i % 3 == 0 and y.area > 60:
            c = y.representative_point()
            put(("tree_orange", "tree_olive", "tree_orange", "tree_cypress")[i // 3 % 4], c.x, c.y, i * 40, 1.8, 0.9)
            put("shrub", c.x + 2.4, c.y - 1.2, i * 70, 0.9)
    rng = np.random.default_rng(1759)  # the quay between its sheds is where the lower town leaves its cars
    for x0, x1 in ((14, 160), (238, 292), (764, 984)):
        for x in np.arange(x0, x1, 2.8):
            if rng.random() < 0.28:
                put("car_van_b" if rng.random() < 0.2 else "car_small", x, 45.5 + rng.normal() * 0.15, 90 + rng.normal() * 1.5 + 180 * (rng.random() < 0.3), 2.8)
    return tuple(out)


def dress_tile(b: Builder, tile):
    """Place what belongs to one ground tile. The slice has its own hand-made streets."""
    clear = fabric.FROZEN
    for kind, x, y, yaw, extra in things():
        p = Point(x, y)
        if not tile.contains(p) or clear.contains(p):
            continue
        z = float(ground(x, y))
        if kind == "mark":
            with b.at(x, y, z, yaw):
                w, h = extra[0] / 2, extra[1] / 2
                slope = float(ground(x + np.cos(np.radians(yaw)) * w, y + np.sin(np.radians(yaw)) * w)) - z
                P = np.array([(-w, -h, 0.006 - slope), (w, -h, 0.006 + slope), (w, h, 0.006 + slope), (-w, h, 0.006 - slope)])
                b.put(P, UP, P[:, 1::-1] + (x, y), [(0, 1, 2), (0, 2, 3)], ENAMEL, (1, 2), wear=0.5)
        elif kind == "gully":
            gully(b, x, y)
        elif kind == "cover":
            cover(b, x, y, z)
        elif kind == "line":
            cx, cy, up, seed = extra
            kit.washing(b, (x, y, z + up), (cx, cy, z + up + 0.1), 0.85, 0.06, seed=seed)
        else:
            on_road = kind.startswith("car_") and y > 50  # the quay has no kerb
            b.prop(kind, x, y, z if on_road else gz(x, y) - (0.02 if kind.startswith("tree") else 0.0), yaw=yaw, scale=extra or 1.0)


def clear_stairs(chunks):
    """Nothing stands at the foot of a stair. Taken away after everything has been drawn and mixed, so all the rest stays as it is."""
    stairs = shapely.union_all([n.poly for n in structures() if n.id[0] in "EF" and n.id not in ("F7", "F10", "F13") or n.id in ("V3", "V5", "B31")])
    for b in chunks:
        if b.name.startswith("ground_"):
            b.instances = [i for i in b.instances if i["prop"].startswith(("streetlamp", "tree"))
                           or stairs.distance(Point(i["pos"][:2])) > (2.8 if i["prop"].startswith("car") else 1.2)]


def count() -> dict[str, int]:
    return dict(collections.Counter(t[0] for t in things()))
