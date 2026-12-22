"""Roof-to-roof reasoning on the plan: which moves are humanly possible, and how many independent lines reach each landing site.

From pipeline/: uv run python -m city.traverse
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import shapely
from scipy.sparse.csgraph import dijkstra, maximum_flow
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points

from . import plan

G = 9.81
RUN, HOP = 7.2, 3.1  # take-off speed along and up, m/s, for a strong runner
MAX_GAP = 5.8  # nobody trusts more than this off a coping
CLIMB = 3.4  # wall run to a ledge
ROLL = 3.5  # comfortable drop
HANG = 2.1  # hanging from the edge first shortens a drop by this much


@dataclass
class Node:
    id: str
    name: str
    poly: Polygon
    lo: float
    hi: float
    why: str


def structures(path: Path = plan.HERE / "structures.tbl") -> list[Node]:
    """Walkable things that are not buildings. A row gives a rectangle and its levels, or `A > B @ x y, width`: the shortest
    span near a point between two buildings, at a height both roofs can use."""
    out = []
    town = plan.load()
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        i, name, where, z, why = (c.strip() for c in line.split("|"))
        if ">" not in where:
            lo, hi = map(float, z.split())
            out.append(Node(i, name, box(*map(float, where.split())), lo, hi, why))
            continue
        ends, rest = where.split("@")
        spot, width = rest.split(",")
        hint = Point(*map(float, spot.split()))
        if ends.strip() == "* > *":  # whichever two houses face each other here
            c = [b for b in town if b.poly.distance(hint) < 18]
            pairs = [(LineString(nearest_points(p.poly, q.poly)), p, q) for n, p in enumerate(c) for q in c[n + 1:] if 3 < p.poly.distance(q.poly) < 17]
            if not pairs:
                raise ValueError(f"structures.tbl {i}: no two houses face each other near {spot.strip()}")
            _, a, b = min(pairs, key=lambda t: (t[0].distance(hint) + 0.15 * t[0].length, t[1].id, t[2].id))
        else:
            a, b = (_house(town, k.strip(), hint) for k in ends.split(">"))
        p = nearest_points(a.poly, hint)[0]
        q = nearest_points(b.poly, p)[0]
        p = nearest_points(a.poly, q)[0]
        line = LineString([p, q])
        d = np.subtract(q.coords[0], p.coords[0]) / max(line.length, 1e-6)
        span = LineString([np.array(p.coords[0]) - d * 0.05, np.array(q.coords[0]) + d * 0.05]).buffer(float(width) / 2, cap_style="flat")
        za, zb = (_level(k, p if k is a else q) for k in (a, b))
        low, high = min(za, zb), max(za, zb)
        # Level with the lower roof. A taller neighbour is met one climb below its edge, by a ramp if need be.
        out.append(Node(i, name, span, low, max(low, high - 3.0), why))
    return out


def _house(town, key: str, at):
    """The building with this id, or the nearest house of the zone with this id."""
    c = [b for b in town if b.id == key] or [b for b in town if b.id.startswith(key) and b.id[len(key):].isalpha()]
    if not c:
        raise ValueError(f"structures.tbl names unknown building {key}")
    return min(c, key=lambda b: (b.poly.distance(at), b.id))


def _level(b, at) -> float:
    return min(b.regions(), key=lambda r: r[0].distance(at))[1]


def nodes() -> list[Node]:
    out = []
    for b in plan.load():
        for n, (poly, z, what) in enumerate(b.regions()):
            out.append(Node(b.id + (f"/{n}" if n else ""), b.address, poly, z, z, b.note if n == 0 else what))
    return out + structures()


def move(gap: float, dz: float) -> tuple[str, float] | None:
    """Verb and rough cost in seconds for crossing a gap to a level dz higher, or None if a person cannot do it."""
    if gap <= 0.7:
        if 0.6 >= dz >= -0.6:
            return "step", 0.3
        if dz > 0:
            return ("climb", 0.8 + 0.6 * dz) if dz <= CLIMB else None
        if dz >= -ROLL:
            return "drop", 0.6
        return ("hang drop", 2.0) if dz >= -ROLL - HANG else None
    if gap > MAX_GAP or dz < -5.0:
        return None

    def reach(rise):
        s = HOP * HOP - 2 * G * rise
        return RUN * (HOP + np.sqrt(s)) / G + 0.3 if s >= 0 else -1

    if reach(dz) >= gap:
        return ("jump" if dz >= -ROLL else "jump and roll"), 1.0
    if reach(dz - 1.4) - 0.4 >= gap:
        return "arm jump", 2.4
    return None


#: Highest wall that carries a sweep's ladder.
LADDER = 8.5


def sweeps_ladder(a: Node, b: Node, gap: float, dz: float) -> bool:
    """Two roofs that share at least 1.2 m of wall. `mass.massing` builds the ladder for exactly these pairs."""
    if gap > 0.1 or not CLIMB < abs(dz) <= LADDER or not (a.id.startswith("Q") and b.id.startswith("Q")) or a.id[1:2] == "5":
        return False
    return a.poly.buffer(0.06).intersection(b.poly.exterior).length > 1.2


def edges(ns: list[Node]):
    """Directed moves. A node with a level range can be left or entered at any level inside it."""
    out = []
    tree = shapely.STRtree([a.poly for a in ns])
    near = tree.query([a.poly for a in ns], predicate="dwithin", distance=MAX_GAP).T
    for i, j in near[np.lexsort((near[:, 1], near[:, 0]))]:
        if i == j:
            continue
        i, j = int(i), int(j)
        a, b = ns[i], ns[j]
        gap = a.poly.distance(b.poly)
        dz = b.lo - a.hi if b.lo > a.hi else b.hi - a.lo if b.hi < a.lo else 0.0
        m = move(gap, dz)
        # A step higher than a wall climb has the sweep's ladder: iron rungs on the party wall, from roof to roof.
        if m is None and sweeps_ladder(a, b, gap, dz):
            m = "ladder", 1.0 + 0.5 * abs(dz)
        if m:
            pa, pb = a.poly.centroid, b.poly.centroid
            run = min(np.hypot(pa.x - pb.x, pa.y - pb.y), 60) / 5.5
            out.append((i, j, m[0], m[1] + run, gap, dz))
    return out


def independent_lines(ns, es, s: str, t: str, without: set[str] = frozenset()) -> tuple[int, list[str]]:
    """Number of routes from s to t that share no roof or structure in between, and the places that limit it."""
    n = len(ns)
    k = {a.id: i for i, a in enumerate(ns)}
    cap = sp.lil_matrix((2 * n, 2 * n), dtype=np.int32)
    for i, a in enumerate(ns):
        cap[2 * i, 2 * i + 1] = 0 if a.id in without else 99 if a.id in (s, t) else 1
    for i, j, *_ in es:
        cap[2 * i + 1, 2 * j] = 1
    cap = cap.tocsr()
    f = maximum_flow(cap, 2 * k[s] + 1, 2 * k[t])
    rest = cap - f.flow
    rest.data = np.maximum(rest.data, 0)
    rest.eliminate_zeros()
    side = np.zeros(2 * n, bool)
    side[sp.csgraph.breadth_first_order(rest, 2 * k[s] + 1, return_predecessors=False)] = True
    cut = [a.id for i, a in enumerate(ns) if side[2 * i] and not side[2 * i + 1]]
    cut += [f"{ns[i].id}>{ns[j].id}" for i, j, *_ in es if side[2 * i + 1] and not side[2 * j]]
    return int(f.flow_value), cut


def route(ns, es, s: str, t: str, avoid: set[str] = frozenset()):
    """Fastest line as [(node, verb into it, gap, dz)] and its rough time, leaving out the nodes in `avoid`."""
    k = {a.id: i for i, a in enumerate(ns)}
    info = {(i, j): (v, g, dz) for i, j, v, _, g, dz in es}
    keep = [(i, j, c) for i, j, _, c, *_ in es if ns[i].id not in avoid and ns[j].id not in avoid]
    m = sp.csr_matrix(([e[2] for e in keep], ([e[0] for e in keep], [e[1] for e in keep])), shape=(len(ns),) * 2)
    dist, prev = dijkstra(m, indices=k[s], return_predecessors=True)
    if not np.isfinite(dist[k[t]]):
        return None, np.inf
    path = [k[t]]
    while path[-1] != k[s]:
        path.append(prev[path[-1]])
    path = path[::-1]
    return [(ns[path[0]].id, "start", 0, 0)] + [(ns[j].id, *info[i, j]) for i, j in zip(path, path[1:])], float(dist[k[t]])


#: All lines join on the hospital roof and on the mole itself, so independence is counted up to there.
LEGS = [("Q01.1", "Q25.1", "Annex to the hospital roof"), ("Q25.1", "Q4", "Hospital roof to the mole"), ("Q01.1", "Q4", "Annex straight to the mole")]


def report() -> str:
    ns = nodes()
    es = edges(ns)
    seen, todo = {"Q01.1"}, ["Q01.1"]
    by = {}
    for i, j, *_ in es:
        by.setdefault(ns[i].id, []).append(ns[j].id)
    while todo:
        for m in by.get(todo.pop(), []):
            if m not in seen:
                seen.add(m)
                todo.append(m)
    roofs = [a for a in ns if a.id.startswith("Q")]
    lost = [a.id for a in roofs if a.id not in seen]
    out = [f"{len(ns)} places, {len(es)} possible moves", f"reached from the start without touching a street: {len(roofs) - len(lost)} of {len(roofs)} roofs. Not reached: {', '.join(lost[:60]) or 'none'}"]
    for s, t, name in LEGS:
        lines, cut = independent_lines(ns, es, s, t)
        dry, _ = independent_lines(ns, es, s, t, {a.id for a in ns if a.id.startswith("V1")})
        out.append(f"\n{name}: {lines} independent lines, {dry} without the viaduct deck. Limited by {', '.join(cut)}")
        used: set[str] = set()
        for _ in range(3):
            r, cost = route(ns, es, s, t, used)
            if r is None:
                break
            out.append(f"  {cost:4.0f} s  " + " > ".join(f"{n}" if v in ("start", "step") else f"[{v} {g:.1f}/{dz:+.1f}] {n}" for n, v, g, dz in r))
            used |= {n for n, *_ in r[1:-1]}
    return "\n".join(out)


if __name__ == "__main__":
    print(report())
