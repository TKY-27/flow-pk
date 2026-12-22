"""Something to do every three seconds (docs/FUN.md, rule 4). From pipeline/: uv run python -m city.flow

`walks` turns the planned lines into the path a runner takes over every roof. `pace` puts something in the way wherever a roof
would otherwise be a plain run of more than `EVERY` metres, and `main` measures the longest stretch without a possible move on
the geometry as built.

Everything put there has a reason on that roof: a party wall between plots that were joined, a duct on its way to a fan, a
lantern over a stairwell, a rail between two terraces, a works barrier on a line under maintenance. Each has a plain way
(vault it, duck under it) and at one end a bolder one: a block to mount and leap from.
"""
from __future__ import annotations

import functools
import sys

import numpy as np
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points

from geo import shapes as g
from geo.mesh import Builder

from . import kit
from .kit import COLOUR, DARK, DECK, ENAMEL, GALV, GLASS, PRECAST, RENDER, STONE, WHITE
from .plan import Building

EVERY = 15.0  # metres between moves at an easy run, three seconds
ROOM = 4.5  # clear run before a take-off and after a landing
LIMIT = 25.0  # docs/FUN.md
#: Props low enough to vault, with their height.
LOW = {"ac_small": 0.7, "ac_old": 0.75, "ac_twin": 1.35, "pv_panel": 0.8, "block_stack": 1.0, "crate": 0.5, "cement_pallet": 0.9, "site_box": 0.9, "bench": 0.45, "table_round": 0.72, "switch_box": 1.2, "pipe_curb": 0.6, "roof_fan": 0.6}


# --- the way over the roofs --------------------------------------------------------------------------------------------------
def _through(poly, p, q):
    """Shortest path inside a roof, round its light wells."""
    if poly.buffer(0.3).covers(LineString([p, q])):
        return [p, q]
    inner = shapely.simplify(poly.buffer(-1.0, join_style="mitre"), 0.3)
    V = [p, q] + [tuple(c) for part in shapely.get_parts(inner) for ring in (part.exterior, *part.interiors) for c in ring.coords[:-1]]
    loose = poly.buffer(0.3)
    i, j = np.triu_indices(len(V), 1)
    lines = shapely.linestrings([[V[a], V[b]] for a, b in zip(i, j)])
    ok = shapely.covers(loose, lines)
    cost, prev = dijkstra(csr_matrix((shapely.length(lines[ok]) + 1e-6, (i[ok], j[ok])), shape=(len(V),) * 2), directed=False, indices=0, return_predecessors=True)
    if not np.isfinite(cost[1]):
        return [p, q]
    way = [1]
    while way[-1] != 0:
        way.append(int(prev[way[-1]]))
    return [V[k] for k in way[::-1]]


@functools.cache
def walks():
    """Every planned line as [(node, path, starts with a move, ends with a move)], in order."""
    from .traverse import edges, lines, nodes

    ns = nodes()
    at = {n.id: n for n in ns}
    out = []
    for leg, route, _ in lines(ns, edges(ns)):
        spots, here = [], np.array(at[route[0][0]].poly.representative_point().coords[0])
        for (i, *_), (j, verb, _, dz) in zip(route[:-1], route[1:]):
            a, c = at[i].poly, at[j].poly
            goal = np.array(c.centroid.coords[0])
            shared = a.boundary.intersection(c.buffer(0.08)) if a.distance(c) < 0.06 else None
            if shared is not None and shared.length > 1.0:  # straight on, a metre clear of the corner
                line = max((k for k in shapely.get_parts(shared) if k.geom_type == "LineString"), key=lambda k: k.length, default=shared)
                s = line.project(nearest_points(line, LineString([here, goal]))[0]) if line.geom_type == "LineString" else 0
                p = q = line.interpolate(min(max(s, 1.0), max(line.length - 1.0, line.length / 2))) if line.geom_type == "LineString" else nearest_points(a, c)[0]
            else:
                p, q = nearest_points(a, c)
            here = np.array(q.coords[0])
            spots.append((p.coords[0], q.coords[0], verb != "step" or abs(dz) > 0.35))
        way = []
        for k, (i, *_) in enumerate(route):
            start = spots[k - 1][1] if k else at[i].poly.representative_point().coords[0]
            stop = spots[k][0] if k < len(spots) else at[i].poly.representative_point().coords[0]
            way.append((at[i], _through(at[i].poly, start, stop), k == 0 or spots[k - 1][2], k == len(spots) or spots[k][2]))
        out.append((leg, way))
    return out


@functools.cache
def corridor() -> shapely.Geometry:
    """Where the lines run: other things keep out, so the way ahead can be read."""
    return shapely.union_all([LineString(p).buffer(1.1) for _, w in walks() for _, p, *_ in w if len(p) > 1 and LineString(p).length > 0.1])


@functools.cache
def landings() -> shapely.Geometry:
    """Where bridges, stairs and arches meet a roof: nothing stands there, whichever line it belongs to."""
    from .traverse import runways, structures

    return shapely.union_all(runways() + [n.poly.buffer(2.6) for n in structures() if n.id[0] in "ABF" and n.id not in ("F7", "F10", "F13")])


# --- what stands in the way ------------------------------------------------------------------------------------------------------
# Local frame: the runner comes along +X, the thing spans Y from -left to right, floor at z = 0. `bold`: is there room for the block?
def _block(b, y, side, high=1.9, mat=RENDER):
    """Chimney breast or housing at the end of an obstacle: up in one, and the next roof looks closer from there."""
    lo, hi = (y, y + 1.3) if side > 0 else (y - 1.3, y)
    with b.element():
        g.box(b, -0.75, lo, 0, 0.75, hi, high, mat, 0.015, "b")
        g.box(b, -0.81, lo - 0.05, high, 0.81, hi + 0.05, high + 0.07, STONE if mat == RENDER else GALV, 0.008)


def party_wall(b, left, right, bold, rng):
    with b.element():
        g.box(b, -0.12, -left, 0, 0.12, right, 0.95, RENDER, 0.012, "b")
        g.box(b, -0.17, -left, 0.95, 0.17, right, 1.0, STONE, 0.008)
    if bold:
        _block(b, right, 1)


def lantern(b, left, right, bold, rng):
    """Glazed lantern over a stairwell: kerb, sloping panes, ridge. Deep enough to need both hands."""
    with b.element():
        g.box(b, -0.65, -left, 0, 0.65, right, 0.62, RENDER, 0.012, "b")
        for s in (-1, 1):
            P = [(s * 0.62, -left + 0.05, 0.62), (s * 0.62, right - 0.05, 0.62), (s * 0.06, right - 0.05, 0.98), (s * 0.06, -left + 0.05, 0.98)]
            g.quad(b, P if s > 0 else P[::-1], GLASS, chart=False)
        g.box(b, -0.08, -left, 0.95, 0.08, right, 1.02, ENAMEL, 0.005)
        for y in np.linspace(-left + 0.05, right - 0.05, max(3, int((left + right) / 0.8))):
            for s in (-1, 1):
                g.beam(b, (s * 0.63, y, 0.63), (s * 0.05, y, 1.0), 0.045, 0.045, ENAMEL, 0, lods=(0, 1), chart=False)
        for y, s in ((-left + 0.02, -1), (right - 0.02, 1)):
            g.quad(b, [(-0.62, y, 0.62), (0.62, y, 0.62), (0.06, y, 0.98), (-0.06, y, 0.98)][::-s], ENAMEL, chart=False, two_sided=True)
    if bold:
        _block(b, right + 0.3, 1, 1.7, GALV)


def duct_run(b, left, right, bold, rng):
    left = max(left - 0.8, 0.4)  # its curb stands within the width that was found free
    g.duct(b, [(0, -left, 0.68), (0, right, 0.68)], 0.6, 0.5, foot=0.0)
    with b.element():
        g.box(b, -0.45, -left - 0.8, 0, 0.45, -left, 1.0, GALV, 0.012, "b")
    if bold:
        _block(b, right, 1, 1.8, GALV)


def duck_duct(b, left, right, bold, rng):
    """Supply duct on a frame, 1.36 m clear: bend and run on, or up and over it."""
    with b.element():
        for y in np.linspace(-left, right, max(2, int((left + right) / 2.6) + 1)):
            for x in (-0.36, 0.36):
                g.box(b, x - 0.03, y - 0.03, 0, x + 0.03, y + 0.03, 1.36, GALV, 0, "tb", lods=(0, 1, 2), chart=False)
            g.box(b, -0.42, y - 0.03, 1.36, 0.42, y + 0.03, 1.42, GALV, 0, lods=(0, 1), chart=False)
    g.duct(b, [(0, -left, 1.69), (0, right, 1.69)], 0.7, 0.54)
    if bold:
        _block(b, right, 1, 1.15, GALV)


def terrace_rail(b, left, right, bold, rng):
    """Kerb and rail where one flat's terrace ends and the next begins, with the plants that mark it."""
    with b.element():
        g.box(b, -0.1, -left, 0, 0.1, right, 0.45, RENDER, 0.012, "b")
    g.railing(b, [(0, -left, 0.45), (0, right, 0.45)], 0.55, "bars", DARK, plates=False, spacing=1.2)
    for y in (-left + 0.4, right - 0.4):
        b.prop(("pot_agave", "pot_geranium", "pot_lemon")[int(rng.integers(3))], 0.5, y, 0, yaw=float(rng.uniform(0, 360)))
    if bold:
        _block(b, right, 1)


def works_barrier(b, left, right, bold, rng):
    """Barrier boards across a closed track or deck, and the toolbox trolley left beside them."""
    with b.element():
        for y in np.arange(-left, right + 0.01, max(1.0, (left + right) / max(1, round((left + right) / 2.0)))):
            g.box(b, -0.03, y - 0.03, 0, 0.03, y + 0.03, 1.0, GALV, 0, "b", lods=(0, 1, 2), chart=False)
            g.box(b, -0.28, y - 0.09, 0, 0.28, y + 0.09, 0.07, DARK, 0, "b", lods=(0, 1), chart=False)
        n = max(2, int((left + right) / 0.5))
        y = np.linspace(-left, right, n + 1)
        for z in (0.55, 0.88):
            for i in range(n):
                g.box(b, -0.055, y[i], z, -0.03, y[i + 1], z + 0.16, (WHITE, COLOUR)[i % 2], 0, "", lods=(0, 1, 2), el=0.95, chart=False)
    if bold:
        with b.element():
            g.box(b, 0.6, right - 1.7, 0.28, 2.3, right - 0.5, 1.12, COLOUR, 0.02)
            for x in (0.95, 1.95):
                g.box(b, x - 0.14, right - 1.8, 0, x + 0.14, right - 0.4, 0.28, DARK, 0.02, "")


def buttress(b, left, right, bold, rng):
    """Granite block over a joint of the wave wall, as high as a chest and nearly as deep."""
    with b.element():
        g.box(b, -0.55, -left, 0, 0.55, right, 0.92, STONE, 0.03, "b")
    for i in range(int(rng.integers(0, 3))):
        b.prop("crate", 1.1 + 0.1 * i, -left + 0.5 + i * 0.7, 0, yaw=float(rng.uniform(-15, 15)))


def cabinet(b, left, right, bold, rng):
    """Signal cabinet across the service walk of the metro."""
    with b.element():
        g.box(b, -0.42, -left, 0, 0.42, right, 0.98, GALV, 0.012, "b")
        g.box(b, -0.46, -left - 0.02, 0.98, 0.46, right + 0.02, 1.02, GALV, 0.006)
    g.box(b, -0.435, -left + 0.08, 0.1, -0.42, right - 0.08, 0.9, DARK, 0, "", lods=(0, 1), chart=False)


HOMES = (party_wall, terrace_rail, lantern, party_wall, duct_run)
WORK = (duct_run, lantern, duck_duct, party_wall, duct_run)


def kinds(r: Building):
    use = r.use.lower()
    if "car park" in use:
        return (works_barrier,)
    if r.roof == "plant" or any(w in use for w in ("office", "hospital", "clinic", "faculty", "school", "library", "station", "exchange", "hall", "depot", "store", "works", "shed")):
        return WORK
    return HOMES


# --- placing ------------------------------------------------------------------------------------------------------------------------
def _gaps(length, start, stop, met):
    """Positions for new things so that no stretch is longer than about EVERY. `met`: what is there already."""
    marks = sorted([0.0 if start else -EVERY / 2, *met, length if stop else length + EVERY / 2])
    out = []
    for a, c in zip(marks[:-1], marks[1:]):
        n = int(np.ceil((c - a) / (EVERY * 1.1))) - 1
        out += [a + (c - a) * (k + 1) / (n + 1) for k in range(n)]
    return [s for s in out if ROOM <= s <= length - ROOM]


def put(b: Builder, make, path: LineString, s, z, room, rng):
    """One thing across the path at s, or a step beside it, up to 3 m wide a side. False if there is no room for it."""
    return any(_put(b, make, path, s, z, room, rng, aside) for aside in (0.0, 1.2, -1.2))


def _put(b, make, path, s, z, room, rng, aside):
    p, q = np.array(path.interpolate(s).coords[0]), np.array(path.interpolate(min(s + 0.5, path.length)).coords[0])
    if np.linalg.norm(q - p) < 1e-6:
        return False
    d = (q - p) / np.linalg.norm(q - p)
    across = np.array([-d[1], d[0]])
    p = p + across * aside
    reach = []
    for side in (-1, 1):
        ray = LineString([p, p + across * side * 5.0])
        first = shapely.get_parts(ray.intersection(room))
        first = next((k for k in first if k.distance(Point(p)) < 0.05), None)
        reach.append(0.0 if first is None else first.length)
    if min(reach) < 0.5:
        return False
    left, right = min(reach[0], 3.0), min(reach[1], 3.0)
    bold = reach[1] >= right + 1.6
    if not bold and reach[1] > 3.2:
        right, bold = reach[1] - 1.6, True
    with b.at(*p, z, float(np.degrees(np.arctan2(d[1], d[0])))):
        make(b, left, right, bold, rng)
    return True


def pace(b: Builder, r: Building) -> int:
    """Give the lines over the roofs of one house something to do. Returns how many things were added."""
    done = 0
    P = b.finest().arrays()[1]
    rng = np.random.default_rng([1764, *r.id.encode()])
    menu, seen = kinds(r), []
    for _, way in walks():
        for n, path, start, stop in way:
            if n.id.split("/")[0] != r.id or len(path) < 2:
                continue
            line = LineString(path)
            if line.length < 2 * ROOM + 1 or any(line.hausdorff_distance(k) < 1.5 for k in seen):
                continue
            seen.append(line)
            strip = line.buffer(1.4)
            tall = P[(P[:, 2] > n.lo + 0.4) & (P[:, 2] < n.lo + 1.45)][:, :2]
            tall = tall[shapely.contains_xy(strip, tall[:, 0], tall[:, 1])]
            props = [i["pos"][:2] for i in b.instances if i["prop"] in LOW and abs(i["pos"][2] - n.lo) < 0.6 and strip.contains(Point(i["pos"][:2]))]
            met = sorted(line.project(Point(c)) for c in [*tall, *props])
            high = P[(P[:, 2] > n.lo + 0.3) & (P[:, 2] < n.lo + 3.0)][:, :2]
            high = high[shapely.contains_xy(line.buffer(5.5), high[:, 0], high[:, 1])]
            room = n.poly.buffer(-0.35, join_style="mitre").difference(landings())
            if len(high):
                room = room.difference(shapely.union_all(shapely.buffer(shapely.points(high), 0.5)))
            for s in _gaps(line.length, start, stop, met):
                for near in (0.0, 1.5, -1.5, 3.0, -3.0, 4.5, -4.5, 6.0, -6.0):
                    if ROOM <= s + near <= line.length - ROOM and put(b, menu[(done + len(r.id)) % len(menu)], line, s + near, n.lo, room, rng):
                        done += 1
                        break
    return done


def opened(b: Builder, r: Building):
    """What stands at an edge that `traverse.OPEN` leaves open, and nothing on its runway."""
    from .traverse import OPEN, runways

    for k, (one, other, *_) in enumerate(OPEN):
        for here, there in ((one, other), (other, one)):
            if here[0] != r.id:
                continue
            clear, z = runways()[k], here[1]
            b.instances = [i for i in b.instances if not (abs(i["pos"][2] - z) < 2.5 and clear.contains(Point(i["pos"][:2])))]
            d = np.subtract(there[2], here[2])
            with b.at(*here[2], z, float(np.degrees(np.arctan2(d[1], d[0])))), b.element():
                for n in range(4):  # copings taken off and stacked beside the gap
                    g.box(b, -1.75, 1.75 + 0.02 * n, 0.004 + 0.075 * n, -0.85, 2.1 + 0.02 * n, 0.074 + 0.075 * n, PRECAST, 0.006, "b" if n else "")
                b.prop("bucket", -2.1, 1.9, 0)
                if r.id == "Q23.2":  # a new gutter outlet, and the plank to it
                    g.box(b, -0.34, 0.5, 0.004, 0.0, 0.95, 0.03, GALV, 0.004, "b")
                    g.box(b, -1.6, -0.95, 0.004, 0.1, -0.67, 0.045, DECK, 0.004, "")
                if r.id == "Q33.1g":  # hoist platform for the works on this terrace
                    g.box(b, -0.12, -1.25, -0.06, 1.6, 1.25, 0.0, DECK, 0.004, "", lods=(0, 1, 2))
                    for y in (-1.1, 1.1):
                        g.beam(b, (-0.5, y, -0.14), (1.58, y, -0.14), 0.1, 0.16, GALV, 0.004, lods=(0, 1, 2))
                        g.beam(b, (1.4, y, -0.2), (0.02, y, -1.7), 0.08, 0.08, GALV, 0.004, lods=(0, 1, 2))
                        g.railing(b, [(0.0, y * 1.1, 0), (1.55, y * 1.1, 0)], 1.05, "bars", GALV, plates=False, spacing=0.75)


def pace_metro(b: Builder, tile) -> int:
    """The closed line: every 16 m a cabinet or a barrier on both service walks, boards across the tracks, now and then a trolley."""
    from .plan import LINHA

    y, half, top = LINHA["y"], LINHA["half"], LINHA["top"]
    rng = np.random.default_rng([1766, *b.name.encode()])
    done = 0
    for k, x in enumerate(np.arange(22.0, 985.0, EVERY)):
        if not tile.contains(Point(x, y)):
            continue
        for side in (-1, 1):  # walks of 1.05 m, out of step with each other so that changing sides pays
            at = x + (EVERY / 2 if side > 0 else 0.0)
            with b.at(at, y + side * (half - 0.62), top):
                (cabinet, works_barrier)[(k + (side > 0)) % 2](b, 0.5, 0.5, False, rng)
            if any(a - 1 < at < c + 1 for a, c in ((236, 300), (812, 876))):  # the platforms of the two stations are closed off in bays
                with b.at(at + 5.0, y + side * 5.9, top):
                    works_barrier(b, 0.95, 0.95, False, rng)
        with b.at(x + 4.0, y, top - 0.85):
            works_barrier(b, 2.9, 2.9, k % 3 == 1, rng)
        done += 3
    return done


def pace_mole(b: Builder) -> int:
    """Granite blocks over the joints of the wave wall, and between them on the road what a harbour stores on its mole."""
    rng = np.random.default_rng(1767)
    ys = np.arange(-20.0, -216.0, -EVERY)
    for k, y in enumerate(ys):
        with b.at(631.8, y, 5.6, -90):
            buttress(b, 1.55, 1.55, False, rng)
        with b.at(641.2, y - EVERY / 2, 3.0, -90):
            (buttress, works_barrier, buttress)[k % 3](b, 6.4, 6.4, k % 2 == 1, rng)
    return 2 * len(ys)


def pace_decks(b: Builder, tile) -> int:
    """The same for level bridges, and for the harbour's own decks and walls in the chunk that holds them."""
    done, seen = 0, []
    rng = np.random.default_rng([1765, *b.name.encode()])
    for _, way in walks():
        for n, path, start, stop in way:
            harbour = n.id == "Q10"
            if harbour != (b.name == "mole_harbour") or n.id[0] == "Q" and not harbour or n.id[0] in "VFED" or abs(n.hi - n.lo) > 0.3 or len(path) < 2:
                continue
            line = LineString(path)
            if line.length < 14 or any(line.hausdorff_distance(k) < 3.0 for k in seen):
                continue
            seen.append(line)
            for s in _gaps(line.length, start, stop, []):
                if tile.contains(line.interpolate(s)):
                    done += put(b, lantern if harbour else works_barrier, line, s, n.lo, n.poly.buffer(-0.2), rng)
    return done


# --- measuring ---------------------------------------------------------------------------------------------------------------------
def _met(rays, z, line: LineString, step=0.25) -> list[float]:
    """Positions along a path over a floor at about z where there is something to vault, mount or duck within two metres."""
    t = np.arange(0, line.length, step)
    at = lambda s: np.array([line.interpolate(float(k)).coords[0] for k in s])
    p = at(t)
    d = at(np.minimum(t + 0.3, line.length)) - at(np.maximum(t - 0.3, 0))
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    hit = np.zeros(len(t), bool)
    for off in (-1.8, -0.9, 0.0, 0.9, 1.8):
        o = np.column_stack([p + np.stack([-d[:, 1], d[:, 0]], 1) * off, np.full(len(t), z + 2.1)])
        h = 2.1 - rays.distance(o, np.tile([0, 0, -1.0], (len(t), 1)), 6.0)
        # Over the lowest ground within two metres: tracks lie below the walk, a road below its wall.
        floor = np.r_[np.full(8, h[0]), h, np.full(8, h[-1])][np.arange(len(h))[:, None] + np.arange(17)].min(1)
        hit |= (h - floor > 0.4) & (h - floor < 2.05)
        # A barrier board is 3 cm thick: look ahead at knee height too, or a step of 0.25 m passes over it.
        knee = np.column_stack([o[:, :2], z + floor + 0.6])
        hit |= rays.distance(knee, np.column_stack([d, np.zeros(len(t))]), step) < step - 1e-3
    return list(t[hit])


def top_up(b: Builder, r: Building) -> int:
    """Look at the finished roof as `main` does, and put one more thing where a stretch is still too long."""
    paths = [(n, LineString(p), start, stop) for _, w in walks() for n, p, start, stop in w if n.id.split("/")[0] == r.id and len(p) > 1]
    paths = [q for q in paths if q[1].length > 2 * ROOM + 1]
    if not paths:
        return 0
    from geo.weather import Rays

    done = 0
    rng = np.random.default_rng([1769, *r.id.encode()])
    for n, line, start, stop in paths:
        F, P = b.col.arrays()[:2]
        props = [Point(i["pos"][:2]).buffer(0.5) for i in b.instances if i["prop"] in LOW and abs(i["pos"][2] - n.lo) < 0.6]
        near = [line.project(q.centroid) for q in props if q.distance(line) < 1.4]
        marks = sorted([0.0 if start else -EVERY / 2, *_met(Rays(P[F].astype(float)), n.lo, line), *near, line.length if stop else line.length + EVERY / 2])
        high = P[(P[:, 2] > n.lo + 0.3) & (P[:, 2] < n.lo + 3.0)][:, :2]
        high = high[shapely.contains_xy(line.buffer(5.5), high[:, 0], high[:, 1])]
        room = n.poly.buffer(-0.35, join_style="mitre").difference(shapely.union_all([*props, *shapely.buffer(shapely.points(high), 0.35)]))
        menu = kinds(r)
        for a, c in zip(marks[:-1], marks[1:]):
            count = int(np.ceil((c - a) / (LIMIT - 4.0))) - 1 if c - a > LIMIT - 1.0 else 0
            for k in range(count):
                s = a + (c - a) * (k + 1) / (count + 1)
                spots = [q for q in (s + e for m in range(12) for e in (0.7 * m, -0.7 * m)) if 2.0 < q < line.length - 2.0 and a + 3 < q < c - 3]
                done += any(put(b, make, line, q, n.lo, room, rng) for make in (menu[(done + k) % len(menu)], party_wall) for q in spots)
    return done


def stretches(rays):
    """(leg, longest stretch without a possible move, all that are too long, moves per 100 m, length) for every line."""
    for leg, way in walks():
        s, last, worst, count, plain = 0.0, 0.0, 0.0, 0, []
        for n, path, start, stop in way:
            marks = [0.0] if start else []
            line = LineString(path) if len(path) > 1 else None
            length = line.length if line is not None else 0.0
            if length > 0.25:
                marks += _met(rays, n.lo, line)
            if stop:
                marks.append(length)
            for m in sorted(marks):
                if s + m - last > worst:
                    worst = s + m - last
                if s + m - last > LIMIT:
                    end = line.interpolate(m).coords[0] if line is not None else path[0]
                    plain.append(f"{n.id} {s + m - last:.0f} m to {end[0]:.0f},{end[1]:.0f}")
                if s + m - last > 1.5:
                    count += 1
                last = max(last, s + m)
            s += length
        yield leg, worst, plain, 100 * count / max(s, 1), s


def main() -> int:
    from geo.export import collision_arrays
    from geo.weather import Rays, instance_matrix

    from . import build

    chunks, lib, *_ = build.assemble()
    T = []
    for b in chunks:
        if b.kind == "backdrop":
            continue
        if b.col.parts:
            c = collision_arrays(b)
            T.append(c[0][c[1].astype(np.int64)])
        for i in b.instances:
            if i["prop"] in LOW or i["prop"].startswith(("tank", "solar", "ahu", "chiller", "car_")):
                a = lib[i["prop"]].finest().arrays()
                R, t = instance_matrix(i)
                T.append((a[1][a[0]] @ R.T + t).astype(np.float32))
    bad = 0
    for leg, worst, plain, rate, length in stretches(Rays(np.concatenate(T))):
        bad += worst > LIMIT
        print(f"{leg:30} {length:5.0f} m, {rate:4.1f} moves per 100 m, longest plain stretch {worst:4.1f} m{'  TOO LONG: ' + ', '.join(plain) if plain else ''}")
    return bad


if __name__ == "__main__":
    sys.exit(main() > 0)
