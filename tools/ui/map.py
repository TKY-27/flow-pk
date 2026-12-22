"""Exports the roof map used by the minimap and the score sheet, and a sample run for ?scene=ui.

uv run --project pipeline python tools/ui/map.py
Reads the master plan (pipeline/city). Runtime axes: x east, z south, heights above the sea.
"""
import json
import sys
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import nearest_points

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from city import plan, traverse  # noqa: E402

OUT = ROOT / "public/assets/ui/map.json"
RUN = ROOT / "src/ui/mock/run.json"
#: Plan nodes that carry a name in src/game/story/world.json, so a player and the handler use the same words.
NAMED = {"Q01.1": "annex", "Q02.1": "mercado", "Q23.1": "lusa", "Q16.2": "obra", "Q18.1": "miramar", "Q25.1": "hospital", "Q51.4": "terminal", "Q5": "pilots", "Q4": "mole"}


def ring(poly) -> list[float]:
    """Outline as x, z pairs. Courtyards become extra rings of the same roof."""
    return [round(v, 1) for x, y in poly.exterior.coords[:-1] for v in (x, -y)]


def polygons(poly):
    return [g for g in getattr(poly, "geoms", [poly]) if g.area > 1]


def roofs(nodes) -> list[dict]:
    out = []
    for n in nodes:
        for p in polygons(n.poly):
            r = {"p": ring(p), "y": round(n.hi, 1)}
            if n.lo != n.hi:
                r["lo"] = round(n.lo, 1)
            if p.interiors:
                r["holes"] = [[round(v, 1) for x, y in h.coords[:-1] for v in (x, -y)] for h in p.interiors]
            if n.id in NAMED:
                r["id"] = NAMED[n.id]
            out.append(r)
    return sorted(out, key=lambda r: r["y"])


def sample_run(nodes) -> dict:
    """The planner's fastest line over the roofs, walked from edge to edge. The viaduct is quicker and draws a dull line."""
    es, by = traverse.edges(nodes), {n.id: n for n in nodes}
    deck = {n.id for n in nodes if n.id.startswith("V1")}
    legs = [traverse.route(nodes, es, a, b, deck)[0] for a, b in (("Q01.1", "Q25.1"), ("Q25.1", "Q4"))]
    hops = legs[0] + legs[1][1:]
    at, points, t = Point(60, 430), [], 0.0

    def add(p, y, verb=None, cost=0.0):
        nonlocal at, t
        d = LineString([at, p]).length if at.distance(p) > 0 else 0.0
        t += d / 1.9 + cost
        points.append([round(p.x, 1), round(y, 1), round(-p.y, 1), round(t, 1), *([verb] if verb else [])])
        at = p

    add(at, by["Q01.1"].hi)
    for (a, *_), (b, verb, _, _) in zip(hops, hops[1:]):
        A, B = by[a], by[b]
        # Leave where the two roofs come closest to the line ahead, a metre in from the corner.
        near_b = nearest_points(B.poly, at)[0]
        out_a = nearest_points(A.poly.buffer(-1.0) if A.poly.buffer(-1.0).area else A.poly, near_b)[0]
        in_b = nearest_points(B.poly.buffer(-0.8) if B.poly.buffer(-0.8).area else B.poly, out_a)[0]
        ya = A.hi if A.hi == A.lo else min(max(points[-1][1], A.lo), A.hi)
        yb = B.hi if B.hi == B.lo else min(max(ya, B.lo), B.hi)
        add(out_a, ya)
        add(in_b, yb, verb)
    add(Point(640, -232), 24.0, "climb", 9.0)
    return {"points": points, "turn": len(legs[0]) * 2 - 1}


nodes = traverse.nodes()
OUT.parent.mkdir(parents=True, exist_ok=True)
RUN.parent.mkdir(parents=True, exist_ok=True)
quay = [[-60, 0], [1060, 0], [1060, -760], [-60, -760]]
data = {
    "version": 1,
    "roofs": roofs(nodes),
    "land": [v for x, z in quay for v in (x, z)],
    "canal": [-45, -760, 0, 0],
    # Street level by z, for the lanes in the long section.
    "ground": [[-y, z] for y, z in zip(plan._Y[1:-1], plan._Z[1:-1])],
    "start": [60, 30, -430],
    "sites": [{"id": "hospital", "pos": [860, 44, -518]}, {"id": "pilots", "pos": [640, 24, 232]}],
}
OUT.write_text(json.dumps(data, separators=(",", ":")))


def skyline(z: float = -430.0, step: float = 2.0) -> str:
    """The city cut from west to east through the start: the drawing on the loading screen (index.html)."""
    out, last, x = [], None, 0.0
    while x <= 1000:
        y = max([r["y"] for r in data["roofs"] if any_in(r, x, z)], default=float(plan.ground(x, -z)))
        if y != last:
            out.append(f"{'H' if out else 'M'}{x:g}{'V' if out else ' '}{-y:g}")
            last = y
        x += step
    return "".join(out) + "H1000"


def any_in(r, x, z) -> bool:
    p, c = r["p"], False
    for i in range(0, len(p), 2):
        x0, z0, x1, z1 = p[i], p[i + 1], p[i - 2], p[i - 1]
        c ^= (z0 > z) != (z1 > z) and x < (x1 - x0) * (z - z0) / (z1 - z0) + x0
    return c


print(skyline())
run = sample_run(nodes)
RUN.write_text(json.dumps(run, separators=(",", ":")))
print(f"{len(data['roofs'])} roofs, {OUT.stat().st_size / 1024:.0f} KB; run of {len(run['points'])} points, {run['points'][-1][3]:.0f} s")
