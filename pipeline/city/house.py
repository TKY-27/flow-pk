"""A plan record turned into walls and clear roofs. The slice buildings are written on top of this."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring, unary_union

from geo.mesh import MAT, Builder

from . import kit
from .plan import Building, ground


class Roof:
    """One roof level: `z` is its surface, `clear` the area inside the parapets."""

    def __init__(self, z, region, clear, what):
        self.z, self.region, self.clear, self.what = z, region, clear, what


class House:
    def __init__(self, r: Building, everyone: dict[str, Building], b: Builder | None = None):
        self.r, self.all = r, everyone
        self.b = Builder(r.slug) if b is None else b
        self.mat = MAT[r.wall]
        # Place in the table of whites (`[tint]` in materials.toml), which runs from this spring's coat to one of thirty years.
        # Upkeep and age decide most of it, the owner's taste the rest.
        self.tone = float(np.clip(0.72 * (r.soil - 0.3) / 1.2 + 0.42 * (self.b.rng.random() - 0.3), 0.0, 0.999))
        self.faces: list[kit.Face] = []
        self.roofs: list[Roof] = []
        self._edges: list[tuple] = []

    def shell(self, parapet=1.0, t=0.2, cap="stone", heights=None, mat=None, party=None):
        """Cut every outline into runs with one neighbour each, then raise walls from that neighbour up."""
        r = self.r
        regions = r.regions()
        others = [self.all[n] for n in r.neighbours]
        for i, (poly, top, what) in enumerate(regions):
            h = parapet if heights is None else heights.get(i, parapet)
            shape0 = shapely.geometry.polygon.orient(poly, 1.0)
            rings = [np.asarray(k.coords) for k in (shape0.exterior, *shape0.interiors)]
            open_edges = []
            for p, q in (e for ring in rings for e in zip(ring[:-1], ring[1:])):
                line = LineString([p, q])
                if line.length < 0.05:
                    continue
                d = (q - p) / line.length
                out = np.array([d[1], -d[0]])
                cuts = {0.0, line.length}
                # A neighbour counts roof by roof: beside its terrace this wall goes on down to the terrace.
                around = [(g, z) for o in others for g, z, _ in o.regions()]
                for shape in [g for g, *_ in regions if g is not poly] + [g for g, _ in around]:
                    for c in np.asarray(shape.exterior.coords):
                        s = float(np.dot(c - p, d))
                        if abs(np.dot(c - p, out)) < 0.05 and 0.05 < s < line.length - 0.05:
                            cuts.add(round(s, 3))
                cuts = sorted(cuts)
                for s0, s1 in zip(cuts[:-1], cuts[1:]):
                    if s1 - s0 < 0.05:
                        continue
                    a, c = p + d * s0, p + d * s1
                    m = Point((a + c) / 2 + out * 0.06)
                    inner = next((z for g, z, _ in regions if g is not poly and g.contains(m)), None)
                    party_z = next((z for g, z in around if g.contains(m)), None)
                    if inner is not None and inner > top - 0.01:
                        continue  # the higher part of the house owns this wall, and terraces of one level run through
                    low = inner if inner is not None else r.low
                    if party_z is not None:
                        low = max(low, min(party_z, top) - 0.4)
                    guard = True
                    if party_z is not None and party_z > top + 0.1:
                        guard = False
                    f = kit.Face(self.b, a, c, low, top + (h if guard else 0.0), self.mat if mat is None else mat, self.tone)
                    f.region, f.street, f.party, f.top = i, inner is None and party_z is None, party_z, top
                    f.soil, f.year = r.soil, r.year
                    f.floors = [r.level(k) for k in range(r.floors + 1)]
                    f.base = low if inner is not None else float(ground(0, m.y))
                    if self.b.units:
                        f.taken = self.met_by_spans(f)
                    self.faces.append(f)
                    if guard:
                        open_edges.append((tuple(a), tuple(c)))
            self._edges.append((poly, top, what, open_edges, h, t, cap))
        return self

    def face(self, side: str, region: int = 0, near=None) -> kit.Face:
        """The longest run on a side of a region, or the one nearest to a point."""
        c = [f for f in self.faces if f.side == side and f.region == region]
        if not c:
            raise LookupError(f"{self.r.id}: no {side} face on region {region}; have {[(f.side, f.region) for f in self.faces]}")
        if near is not None:
            return min(c, key=lambda f: np.linalg.norm((f.p + f.q) / 2 - near))
        return max(c, key=lambda f: f.len)

    def close(self):
        """Mesh the walls and parapets. Call after all openings are placed."""
        if not self.b.far and self.r.year < 1976:
            for f in self.faces:
                if f.street and f.z0 < self.r.level(1) - 1.5:
                    services(self, f)
        for f in self.faces:
            gaps = self.landings(self._edges[f.region][0], f.top)
            if gaps.is_empty or f.z1 < f.top + 0.05:
                continue
            for part in shapely.get_parts(LineString([f.p[:2], f.q[:2]]).intersection(gaps)):
                if part.length > 0.3:
                    s = sorted(float(np.dot(np.subtract(c, f.p[:2]), f.d[:2])) for c in (part.coords[0], part.coords[-1]))
                    f.holes = [q for q in f.holes if q[3] < f.top - 0.05 or q[0] > s[1] or q[2] < s[0]] + [(max(s[0], 0.0), f.top, min(s[1], f.len), f.z1, 0.01)]
        for i, f in enumerate(self.faces):
            if not self.b.far and f.party is not None and f.top - f.z0 > 2.2 and f.len > 3 and not f.holes:
                party_wall(self, f, i)
            if not self.b.far and f.party is None and not f.street and not f.holes and f.top - f.z0 > 2.2 and f.len > 1.6:
                terrace_front(self, f)
            f.close()
        for poly, top, what, edges, h, t, cap in self._edges:
            clear = kit.parapet(self.b, poly, edges, top, h, t, self.mat, cap, self.tone, gaps=self.landings(poly, top)) if edges and h > 0 else poly
            self.roofs.append(Roof(top, poly, clear, what))
        return self

    def met_by_spans(self, f):
        """Stretches of a wall that a bridge or an arch runs against, with room to walk and 2.6 m of head."""
        from .traverse import structures

        wall, out = LineString([f.p[:2], f.q[:2]]), []
        for n in structures():
            if n.line and n.poly.distance(wall) < 0.3:
                s = [float(np.dot(np.subtract(c, f.p[:2]), f.d[:2])) for c in n.poly.exterior.coords if wall.distance(Point(c)) < 0.4]
                if s:
                    out.append((min(s) - 0.6, max(s) + 0.6, n.lo - 0.3, n.hi + 2.6))
        return out

    def ways_up(self, poly, top):
        """Gaps of 1.4 m where a lower roof meets this one at climbing height. A climb of 2.4 to 3.4 m plus a parapet is a wall."""
        gaps = []
        for g, z, _ in [*self.r.regions(), *(q for n in self.r.neighbours for q in self.all[n].regions())]:
            if 2.3 < top - z <= 3.45 and g.distance(poly) < 0.08:
                edge = poly.exterior.intersection(g.buffer(0.09))
                line = max((k for k in shapely.get_parts(shapely.line_merge(edge) if edge.geom_type == "MultiLineString" else edge) if k.geom_type == "LineString"), key=lambda k: k.length, default=None)
                if line is not None and line.length > 1.8:
                    gaps.append(substring(line, line.length / 2 - 0.7, line.length / 2 + 0.7).buffer(0.4, cap_style="flat"))  # sawn straight through
        return gaps

    def landings(self, poly, top):
        """Strips of the roof edge that bridges and arches of the town run over, or end below at climbing height."""
        if not self.b.units:
            return Polygon()
        from .traverse import gates, structures

        return unary_union(self.ways_up(poly, top) + [g for g in gates(top) if g.distance(poly) < 0.1] + [shapely.affinity.scale(n.poly, 1.12, 1.12) for n in structures() if n.id[0] in "AB" and n.lo - 0.3 < top < n.hi + 3.5 and n.poly.distance(poly) < 0.3])

    def levels(self, f, first=1):
        """Floor levels whose windows fit on this face."""
        r = self.r
        return [k for k in range(first, r.floors) if r.level(k) >= f.z0 - 0.05 and r.level(k + 1) <= f.top + 0.05]


def terrace_front(h: House, f: kit.Face):
    """Wall that rises from the house's own lower roof: a door to step out, windows beside and above it."""
    rng = np.random.default_rng([int(f.p[0] * 5), int(f.p[1] * 5), 8])
    old = h.r.year < 1950
    for k in h.levels(f, 1):
        z = h.r.level(k)
        first = z - f.z0 < 0.3
        S = bays(f.len, 2.7, 0.25)
        door = int(rng.integers(len(S)))
        for i, s in enumerate(S):
            if first and i == door:
                f.opening(s, z + 0.14, 0.9, 2.15, "french", 0.2 if old else 0.12, blind=float(rng.choice([0.0, 0.0, 0.4])), sill=False, frame=kit.WHITE)
                f.prop("lamp_bulkhead", min(s + 0.7, f.len - 0.2), z + 2.1)
            elif rng.random() < 0.8:
                f.opening(s, z + 0.98, 0.95 if old else 1.3, 1.2, "casement" if old else "slide", 0.2 if old else 0.12, blind=float(rng.choice([0.0, 0.0, 0.25, 0.6, 1.0])), frame=kit.WHITE)


def party_wall(h: House, f: kit.Face, i: int):
    """The side a neighbour once hid or may hide again: flue breasts, a tarred foot, a vent stack, cables that take the short way."""
    b = h.b
    rng = np.random.default_rng([i, int(f.p[0] * 3), int(f.p[1] * 3)])
    top = f.z1 - 0.12
    with b.element(h.tone):
        for k in range(int(f.len / 5.5)):
            s = (k + 0.5) * f.len / max(1, int(f.len / 5.5)) + rng.normal() * 0.5
            w = float(rng.choice([0.5, 0.8, 1.15]))
            if 0.3 < s - w / 2 and s + w / 2 < f.len - 0.3:
                f.block(s - w / 2, s + w / 2, f.z0, top, 0, 0.07 + 0.05 * rng.random(), f.mat, 0.012, "kb")
    f.block(0.02, f.len - 0.02, f.z0, f.z0 + 0.72, 0, 0.008, kit.FELT, 0.003, "kb", lods=(0, 1))
    f.block(0.02, f.len - 0.02, f.z0 + 0.70, f.z0 + 0.735, 0, 0.018, kit.GALV, 0.002, "k", lods=(0,), chart=False, col=False)
    s = f.len * float(rng.uniform(0.15, 0.85))
    kit.g.tube(b, [f.pt(s, f.z0 + 0.4, 0.2), f.pt(s, f.z1 + 0.9, 0.2)], 0.055, kit.PLASTIC, lods=(0, 1, 2))
    zs = np.arange(f.z0 + 1.0, f.z1, 1.7)
    f.blocks(np.full(len(zs), s - 0.075), s + 0.075, zs - 0.02, zs + 0.02, 0, 0.26, kit.GALV, 0, "k", lods=(0,), chart=False, col=False)
    if f.len > 5:
        q = f.len * float(rng.uniform(0.2, 0.8))
        f.cable([(q, f.z1 - 0.15), (q + 0.05, f.z0 + 1.1), (min(f.len - 0.2, q + 2.4), f.z0 + 0.95)], 0.008, 0.03)


def services(h: House, f: kit.Face):
    """Fill the blank stretches of a ground floor with what a street wall carries: vents, meters, a small door, a downpipe."""
    from .facades import lane_front

    top = h.r.level(1)
    busy = sorted([(q[0] - 0.25, q[2] + 0.25) for q in f.holes if q[1] < top - 0.6] + [(-1.0, 0.35), (f.len - 0.35, f.len + 1)])
    rng = np.random.default_rng([int(f.p[0] * 7), int(f.p[1] * 7), int(f.len * 10)])
    doors, vents, windows, meters = [], [], [], []
    end = busy[0][1]
    for a, c in busy[1:]:
        gap = a - end
        if gap > 2.2:
            n = int(gap // 2.6) + 1
            for i in range(n):
                s = end + gap * (i + 0.5) / n
                k = int(rng.integers(6))
                if k == 0 and gap / n > 1.6:
                    doors.append(s)
                elif k in (1, 2):
                    vents.append(s)
                elif k == 3:
                    windows.append(s)
                else:
                    meters.append(s)
        end = max(end, c)
    lane_front(h, f, doors, vents, windows, meters, conduit=f.len > 8)


def bays(length, width, margin=0.6):
    """Centres of equal bays that fill a wall."""
    n = max(1, int(round((length - 2 * margin) / width)))
    return margin + (np.arange(n) + 0.5) * (length - 2 * margin) / n


def rect(x0, y0, x1, y1) -> Polygon:
    return shapely.box(x0, y0, x1, y1)
