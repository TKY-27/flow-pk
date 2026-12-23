"""No house is open: at every edge of every roof its wall reaches down to the roof or the street outside."""
import numpy as np
import shapely

from city import plan
from city.house import House


def test_walls_reach_what_lies_beside_them():
    town = {r.id: r for r in plan.load()}
    roofs = [(g, z) for r in town.values() for g, z, _ in r.regions()]
    tree = shapely.STRtree([g for g, _ in roofs])
    open_ = []
    for r in town.values():
        faces = House(r, town).shell(1.0, 0.2).faces
        for i, (poly, top, _) in enumerate(r.regions()):
            ring = shapely.geometry.polygon.orient(poly, 1.0).exterior
            for s in np.arange(0.4, ring.length, 1.5):
                a, c = (np.array(ring.interpolate(k % ring.length).coords[0]) for k in (s - 0.03, s + 0.03))
                if np.linalg.norm(c - a) < 0.0599:
                    continue  # round a corner
                d = (c - a) / np.linalg.norm(c - a)
                m = (a + c) / 2
                out = shapely.Point(m + 0.06 * np.array([d[1], -d[0]]))
                beside = max((roofs[k][1] for k in tree.query(out.buffer(0.08), predicate="intersects") if roofs[k][0] is not poly), default=r.low)
                if beside > top - 0.3:
                    continue  # the higher neighbour owns this wall
                near = [f for f in faces if f.region == i and shapely.LineString([f.p[:2], f.q[:2]]).distance(shapely.Point(m)) < 0.04]
                if not any(f.z0 <= max(beside, r.low) + 0.02 and f.z1 >= top - 0.02 for f in near):
                    open_.append((r.id, i, np.round(m, 1).tolist(), round(beside, 1), round(top, 1)))
    assert not open_, f"{len(open_)} spots, first {open_[:5]}"
