"""Roof-to-roof reasoning on the plan: which moves are humanly possible, and how many independent lines reach each landing site.

From pipeline/: uv run python -m city.traverse
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra, maximum_flow
from shapely.geometry import Polygon, box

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
    out = []
    for line in path.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            i, name, rect, z, why = (c.strip() for c in line.split("|"))
            lo, hi = map(float, z.split())
            out.append(Node(i, name, box(*map(float, rect.split())), lo, hi, why))
    return out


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


def edges(ns: list[Node]):
    """Directed moves. A node with a level range can be left or entered at any level inside it."""
    out = []
    for i, a in enumerate(ns):
        for j, b in enumerate(ns):
            if i == j:
                continue
            gap = a.poly.distance(b.poly)
            if gap > MAX_GAP:
                continue
            dz = b.lo - a.hi if b.lo > a.hi else b.hi - a.lo if b.hi < a.lo else 0.0
            m = move(gap, dz)
            # Steps inside one building higher than a wall climb have the fixed ladder that its roofers need.
            if m is None and gap < 0.1 and 0 < abs(dz) <= 4.6 and a.id.split("/")[0] == b.id.split("/")[0]:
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
    out = [f"{len(ns)} places, {len(es)} possible moves", f"reached from the start without touching a street: {len(roofs) - len(lost)} of {len(roofs)} roofs. Not reached: {', '.join(lost) or 'none'}"]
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
