"""Measure the runner's moves through the slice on the built collision mesh. From pipeline/: uv run python -m city.routes

A height profile is sampled along each move. It gives the real gap, the real step and what stands in the way.
"""
from __future__ import annotations

import sys

import numpy as np

from shapely.geometry import Point
from shapely.ops import nearest_points

from geo.export import collision_arrays
from geo.weather import Rays

from . import build, traverse

#: name, take-off (x, y, height hint), landing (x, y, height hint). Hints pick the surface when several lie above each other.
MOVES = [
    ("wash terrace over the party wall", (408.3, 316.5, 29), (411.6, 316.5, 30)),
    ("bedroom terrace over the lane", (422.6, 309.5, 27), (430.0, 309.5, 27)),
    ("service terrace up to Q14.5 roof", (432.6, 309.0, 24.5), (435.4, 309.0, 27.5)),
    ("cafe roof to evacuation stair 7", (462.5, 324.6, 20), (462.5, 331.0, 24)),
    ("stair 7 out to the deck", (462.5, 334.9, 17.5), (462.5, 336.2, 17.5)),
    ("cafe roof to the office escape stair", (466.6, 309.0, 20), (471.8, 311.4, 20.6)),
    ("staff terrace through the open door", (487.6, 300.9, 24), (491.0, 300.9, 24)),
    ("missing panel to the hoist platform", (501.9, 272.0, 24), (501.9, 265.4, 24)),
    ("hoist platform to the slab", (501.9, 263.4, 24), (501.9, 260.0, 24.5)),
    ("attic terrace to the health centre", (465.4, 267.3, 20.4), (465.4, 260.2, 18.4)),
    ("health centre to the site cabins", (466.4, 246.0, 18.4), (472.0, 246.0, 15)),
    ("Q14.7 to the point block", (440.0, 267.4, 25), (437.0, 260.4, 25)),
    ("housing roof to the old house", (393.0, 241.0, 20.4), (393.0, 236.8, 19.5)),
    ("cooperative roof to its bridge", (411.5, 199.2, 23.4), (411.5, 196.0, 19.8)),
    ("cooperative bridge to the workshops", (411.5, 184.4, 20.0), (411.5, 183.2, 22.8)),
    ("cooperative roof to the housing", (416.5, 236.6, 23.4), (416.5, 241.6, 20.4)),
]


def profile(rays: Rays, a, c, n=160):
    t = np.linspace(0, 1, n)
    xy = np.asarray(a[:2]) + (np.subtract(c[:2], a[:2])) * t[:, None]
    top = np.linspace(a[2], c[2], n) + 1.6
    o = np.column_stack([xy, top])
    return t, top - rays.distance(o, np.tile([0, 0, -1.0], (n, 1)), 60.0)


def measure(rays: Rays, a, c) -> dict:
    t, h = profile(rays, a, c)
    L = float(np.hypot(*np.subtract(c[:2], a[:2])))
    z0, z1 = float(np.median(h[:6])), float(np.median(h[-6:]))
    low = h < min(z0, z1) - 0.6
    gap, best = 0, 0
    for v in low:
        gap = gap + 1 if v else 0
        best = max(best, gap)
    gap = best * L / (len(t) - 1)
    idx = np.nonzero(low)[0]
    before = h[: max(idx[0], 1)] if len(idx) else h[: len(h) // 2]
    after = h[min(idx[-1] + 1, len(h) - 1):] if len(idx) else h[len(h) // 2:]
    edge0, edge1 = float(before.max()), float(after.max())
    # Feet leave from the near coping and have to clear the far one.
    move = traverse.move(gap, edge1 - edge0 if gap > 0.7 else z1 - z0)
    # A body needs 0.5 m of free width at chest height on the way.
    d = np.subtract(c[:2], a[:2]) / L
    side = np.array([-d[1], d[0]])
    chest = max(edge0, edge1) + 1.1
    o = np.array([[*(np.asarray(a[:2]) + side * s), chest] for s in (-0.22, 0.0, 0.22)])
    free = float(rays.distance(o, np.tile([*d, 0.0], (3, 1)), L).min())
    return dict(gap=gap, z0=z0, z1=z1, rise0=edge0 - z0, rise1=edge1 - z1, dz=z1 - z0, move=move[0] if move else None, free=free >= L - 0.05, blocked_at=free)


def walk(rays: Rays, path, z) -> tuple[float, float, float]:
    """Follow a polyline on foot. Returns the height reached, the largest step and the least head room."""
    worst, head = 0.0, 9.0
    for a, c in zip(path[:-1], path[1:]):
        for t in np.linspace(0, 1, max(2, int(np.hypot(*np.subtract(c, a)) / 0.05))):
            p = np.add(a, np.subtract(c, a) * t)
            new = z + 0.9 - float(rays.distance(np.array([[*p, z + 0.9]]), np.array([[0, 0, -1.0]]), 5)[0])
            worst, z = max(worst, abs(new - z)), new
            # From above the next tread, or standing on a riser line would read as no head room at all.
            head = min(head, 0.25 + float(rays.distance(np.array([[*p, z + 0.25]]), np.array([[0, 0, 1.0]]), 5)[0]))
    return z, worst, head


def gaps(rays: Rays, foot, head, half, lands=True) -> tuple[float, float]:
    """Widest hole and highest step met on a flight of stairs, from 0.5 m before it to 0.6 m on to its landing, at three places
    across it. A hole is where the floor lies more than one step below the line from landing to landing."""
    foot, head = np.array(foot), np.array(head)
    run = float(np.hypot(*(head - foot)[:2]))
    d = np.append((head - foot)[:2] / run, 0.0)
    s = np.arange(-0.5, run + (0.6 if lands else -0.75), 0.01)  # without a landing a climb up the wall begins there
    line = foot[2] + np.clip(s / run, 0, 1) * (head[2] - foot[2])
    hole = step = 0.0
    for off in (-1, 0, 1):
        o = foot * (1, 1, 0) + s[:, None] * d + off * max(0.0, min(half - 0.15, 0.25)) * np.array([-d[1], d[0], 0])
        o[:, 2] = line + 1.0
        z = o[:, 2] - rays.distance(o, np.tile([0, 0, -1.0], (len(s), 1)), 9.0)
        floor = z > line - 0.25
        edges = np.flatnonzero(np.diff(np.r_[True, floor, True]))
        hole = max([hole, *(0.01 * (edges[1::2] - edges[::2]))])
        step = max([step, *np.abs(np.diff(z[floor]))])
    return hole, step


#: Highest ledge a body gets up to, parapet included (docs/FUN.md).
LEDGE = 3.5


def crossing(rays, one, other):
    """(verb, rise) of the best way from one roof to a neighbour, tried at up to 30 spots along the edge; verb None if there is none."""
    a, c = one.poly, other.poly
    edge, found, rise = a.boundary, None, 99.0
    spots = [edge.interpolate(s) for s in np.arange(0.4, edge.length, 0.7)]
    spots = sorted(spots, key=lambda p: p.distance(c))[:30]
    for p in spots:
        q = nearest_points(c, p)[0]
        n = np.subtract(q.coords[0], p.coords[0])
        if np.hypot(*n) < 0.05:  # a shared wall: straight across it
            k = edge.project(p)
            u, v = (np.array(edge.interpolate(k + e).coords[0]) for e in (-0.05, 0.05))
            n = np.array([(v - u)[1], -(v - u)[0]])
            if not c.contains(Point(np.array(p.coords[0]) + n / np.hypot(*n) * 0.3)):
                n = -n
        n = n / np.hypot(*n)
        s, e = np.array(p.coords[0]) - n * 1.4, np.array(q.coords[0]) + n * 1.4
        if not (a.contains(Point(s)) and c.contains(Point(e))):
            continue
        m = measure(rays, (*s, one.hi + 0.9), (*e, other.lo + 0.9))
        top = max(m["dz"], m["dz"] + m["rise1"]) if m["dz"] > 0.6 else m["dz"]
        if m["move"] and m["free"] and top <= LEDGE:
            found, rise = m["move"], top
            break
        rise = min(rise, top)
    return found, rise


def on_the_lines(rays):
    """Every move between two places on the planned lines, tried at up to 30 spots along the shared edge.

    Yields (from, to, planned verb, best measured move or None, the rise a runner meets there).
    """
    ns = traverse.nodes()
    at, done = {n.id: n for n in ns}, set()
    for _, route, _ in traverse.lines(ns, traverse.edges(ns)):
        for (i, *_), (j, verb, *_) in zip(route[:-1], route[1:]):
            if (i, j) in done or verb == "ladder" or not (i[0] == j[0] == "Q" and "." in i and "." in j):  # harbour rows are no roofs
                continue
            done.add((i, j))
            found, rise = crossing(rays, at[i], at[j])
            yield i, j, verb, found, rise


def spans(rays):
    """Walk every bridge and arch of the town from 2 m inside the lower roof to its far end. Yields (name, height reached, goal, step, head room)."""
    from . import span

    for n in traverse.structures():
        if not n.line or n.id in span.SLICE_BUILT:
            continue
        p, q = np.array(n.line, float)
        d = (q - p) / np.linalg.norm(q - p)
        onto = n.high - n.hi < 0.6  # else the last step is a climb up the wall of the higher house
        path = [tuple(p - d * 2.2), tuple(p), tuple(q - d * 0.5)] + [tuple(q + d * 2.0)] * onto
        z, step, head = walk(rays, path, n.lo)
        yield f"{n.id} {n.name}", z, n.high if onto else n.hi, step, head


def stair_lines():
    """Stairs a runner can take from bottom to top: name, start height, goal height, path."""
    from . import plan, q01, q16

    r = next(r for r in plan.load() if r.id == "Q16.1")
    x0, y0, x1, y1 = q16.SHAFT
    e, w = x1 - 0.7, x0 + 0.7
    turn = [(e, y1 - 0.7), (e, y1 - 1.45), (e, y0 + 0.6), (w, y0 + 0.6), (w, y1 - 1.45), (w, y1 - 0.7)]
    up = [(506.3, 326.0), (506.3, 304.0), (503.2, 303.0), (503.2, y1 - 0.4)]
    yield "avenue, lobby, stair, plant roof of Q16.1", float(plan.ground(0, 326)) + 0.12, r.top, up + turn * r.floors + [(504.12, y1 - 0.5), (504.12, y1 + 1.6)]
    a = next(r for r in plan.load() if r.id == "Q01.1")
    yield "archive drawer to the roof of the annex", q01.FLOOR, a.top, q01.WALK
    s = next(r for r in plan.load() if r.id == "Q16.2")
    zs, xa, sy = [s.level(k) for k in range(s.floors + 1)], 500.0, 225.7
    way = [(xa, 222.6), (xa, 225.0), (xa + 0.7, 225.2)]
    for a, c in zip(zs[:-1], zs[1:]):
        far = sy + (int(round((c - a) / 0.18 / 2)) - 1) * 0.28 + 0.5
        way += [(xa + 0.7, far), (xa - 0.7, far), (xa - 0.7, 225.2), (xa + 0.7, 225.2)]
    yield "core stair of Obra 17 to level 9", zs[0], zs[-1], way[:-1] + [(xa, 225.0), (xa, 222.6)]
    yield "stair to the terrace across the fourth floor", r.level(q16.FLOOR), r.level(q16.FLOOR), [(503.2, y1 - 0.4), (503.2, 302.6), (492.5, 302.6), (491.5, 300.9), (486.0, 300.9)]


def main():
    chunks, *_ = build.assemble()
    T = []
    for b in chunks:
        if b.col.parts and b.kind != "backdrop":
            c = collision_arrays(b)
            T.append(c[0][c[1].astype(np.int64)])
    rays = Rays(np.concatenate(T))
    bad = 0
    print(f"{'move':42}{'gap':>6}{'step':>7}{'edge out':>10}{'edge in':>9}  verb")
    for name, a, c in MOVES:
        m = measure(rays, a, c)
        ok = m["move"] is not None and m["free"]
        bad += not ok
        note = "" if m["free"] else f"  blocked after {m['blocked_at']:.1f} m"
        print(f"{name:42}{m['gap']:6.1f}{m['dz']:+7.2f}{m['rise0']:10.2f}{m['rise1']:9.2f}  {m['move'] or 'IMPOSSIBLE'}{note}")
    print(f"{len(MOVES) - bad} of {len(MOVES)} moves are possible as built")
    for name, start, goal, path in stair_lines():
        z, step, head = walk(rays, path, start)
        ok = abs(z - goal) < 0.25 and step < 0.32 and head > 1.95
        bad += not ok
        print(f"{name}: reached {z:.2f} of {goal:.2f} m, largest step {step:.2f}, least head room {head:.2f}{'' if ok else '  FAILS'}")
    stairs = [(b.name, *f, *gaps(rays, *f)) for b in chunks for f in b.flights]
    open_ = [f for f in stairs if f[-2] > 0.05 or f[-1] > 0.25]
    bad += len(open_)
    print(f"{len(stairs) - len(open_)} of {len(stairs)} flights of stairs have floor all the way and on to the landing")
    for name, foot, head, *_, hole, step in open_:
        print(f"  {name} from {np.round(foot, 1).tolist()} to {np.round(head, 1).tolist()}: hole {hole:.2f} m, step {step:.2f}  FAILS")
    walks = list(spans(rays))
    lost = [w for w in walks if abs(w[1] - w[2]) > 0.5 or w[3] > 1.1 or w[4] < 1.7]  # a barrier to vault is fine, a wall is not
    print(f"{len(walks) - len(lost)} of {len(walks)} bridges and arches can be walked from roof to roof")
    for name, z, goal, step, head in lost:
        print(f"  {name}: reached {z:.2f} of {goal:.2f} m, step {step:.2f}, head room {head:.2f}  FAILS")
    moves = list(on_the_lines(rays))
    broken = [m for m in moves if m[3] is None]
    print(f"{len(moves) - len(broken)} of {len(moves)} moves between roofs on the lines are possible as built")
    for i, j, verb, _, rise in broken:
        print(f"  {i} to {j}: planned {verb}, met a rise of {rise:.2f} m  FAILS")
    return bad + len(lost) + len(broken)


if __name__ == "__main__":
    sys.exit(main() > 0)
