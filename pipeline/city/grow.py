"""Turns the rows of district.tbl into plots: institutions keep theirs, zones of houses are divided into parcels.

Every parcel gets an owner's history: year, height, use, upkeep, and wings that follow from its period and its depth.
All of it is deterministic, and `docs/city/buildings.csv` lists the result for reading.
"""
from __future__ import annotations

import string

import numpy as np
import shapely
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from . import fabric

TRADES = ("haberdasher", "locksmith", "greengrocer", "bookbinder", "barber", "shoe repair", "tavern", "stationer", "chemist", "seamstress", "clockmaker", "wine merchant", "bicycle shop", "photographer", "ironmonger", "laundrette", "tobacconist",
          "piano tuner", "fishmonger", "notary", "dentist", "radio repair", "printer", "hatter", "picture framer", "travel agent", "basket maker", "optician", "chess club", "union office", "coffee roaster", "upholsterer", "florist", "pawnbroker")
MASONRY = ("masonry, timber floors", "masonry, concrete balconies", "rubble masonry, concrete ring beams")
FRAME = ("concrete frame", "concrete cross walls 4.8 m", "concrete frame, brick infill")
HISTORY = {1890: 0.10, 1908: 0.14, 1922: 0.16, 1934: 0.16, 1948: 0.10, 1959: 0.11, 1968: 0.10, 1977: 0.07, 1991: 0.03, 2008: 0.03}


def settle(rows, slice_, Building, Part, ground):
    """All buildings outside the slice. `rows` are the records of district.tbl with rectangular plots."""
    open_ground = fabric.corridors()
    by = {r.id: r for r in rows}
    out, taken = [], [b.poly for b in slice_]
    for r in rows:
        if r.id in fabric.ANCHORS:
            plot = box(*r.poly.bounds)
            on_square = any(g.contains(plot) for g in fabric.SQUARES.values())  # the clock tower stands free
            r.poly = plot if on_square else fabric._biggest(plot.difference(open_ground))
            taken.append(r.poly)
            out.append(r)
    zones = [r for r in rows if r.id not in fabric.ANCHORS]
    kept = unary_union([box(*r.poly.bounds) for r in zones if r.id in fabric.KEEP])
    free = fabric.BUILDABLE.difference(unary_union([open_ground, kept, *taken, fabric.FROZEN])).buffer(-0.02).buffer(0.02)
    # Strips too thin for a house belong to the institution beside them, whose front then follows the bent street.
    thick = free.buffer(-3.6, join_style="mitre").buffer(3.6, join_style="mitre").intersection(free)
    spare = []
    for g in getattr(free.difference(thick.buffer(0.01)), "geoms", []):
        if g.area < 0.5:
            continue
        r = max((r for r in out if r.id not in fabric.KEEP and r.roof not in ("sawtooth", "vaults")), key=lambda r: r.poly.buffer(0.1).intersection(g).area)
        if r.poly.buffer(0.1).intersection(g).area > 0.25:
            joined = fabric._biggest(unary_union([r.poly, g.buffer(0.03, join_style="mitre")]).buffer(0.0).difference(thick).difference(open_ground).difference(unary_union([q.poly for q in (*out, *slice_) if q is not r])))
            r.poly = shapely.simplify(joined, 0.15)
        else:
            spare.append(g)
    done = unary_union([kept, *(b.poly for b in slice_)])
    for r in (r for r in out if r.id not in fabric.KEEP):  # centimetres of overlap from joining strips go to whoever came first
        r.poly = fabric._biggest(r.poly.difference(done)) if r.poly.intersects(done) else r.poly
        done = done.union(r.poly.buffer(0.001))
        r.__dict__.pop("court", None)
        if not r.poly.buffer(-2.5).contains(Point(r.core)):
            inner = r.poly.buffer(-3.0)
            at = (inner if not inner.is_empty else r.poly).representative_point()
            r.core = (round(at.x, 1), round(at.y, 1))
    free = thick.difference(done)
    lots: dict[str, list] = {r.id: [] for r in zones}
    access = unary_union([open_ground, shapely.box(-60, 60, 1000, 60.1)])
    yards = [g for g in spare if g.area > 6]

    def divide(block, name, owner=None):
        rng = np.random.default_rng([1755, *name.encode()])
        # The lower town is the oldest and has the narrowest plots.
        c = block.centroid
        low = np.interp(c.y, [80, 200, 460, 700], [270, 350, 450, 360])
        for p in fabric.parcels(block, rng, (low, low * 2.5)):
            p = shapely.remove_repeated_points(p, 0.05)
            window = p.intersects(fabric.FROZEN)  # no yard may open beside the finished slice
            if p.area < 48 and not window:
                yards.append(p)
                continue
            z = owner or min(zones, key=lambda r: (box(*by[r.id].poly.bounds).distance(p.centroid), r.id)).id
            street = fabric.frontage(p, access)
            if street < 4.0 and not window:
                if p.area > 85 and rng.random() < 0.45:
                    lots[z].append((p, "rear", rng))
                else:
                    yards.append(p)
            else:
                lots[z].append((p, "front", rng))

    for r in zones:
        if r.id in fabric.KEEP:
            for i, g in enumerate(getattr(box(*r.poly.bounds).difference(open_ground), "geoms", [box(*r.poly.bounds).difference(open_ground)])):
                divide(g, f"{r.id}-{i}", r.id)
    for i, g in enumerate(sorted(getattr(free, "geoms", [free]), key=lambda g: g.bounds)):
        if g.area > 40:
            divide(g, f"block{g.centroid.x:.0f}-{g.centroid.y:.0f}")
    numbers: dict[str, int] = {}
    for r in zones:
        plots = sorted(lots[r.id], key=lambda t: (round(t[0].centroid.y / 14), t[0].centroid.x))
        for i, (p, where, rng) in enumerate(plots):
            out.append(house(r, p, where, i, len(plots), rng, open_ground, numbers, Building, Part, ground))
    return out, yards


def house(zone, plot, where, i, of, rng, open_ground, numbers, Building, Part, ground):
    """One parcel of a zone. The zone sets character; the parcel's own history sets the rest."""
    years = list(HISTORY)
    first = i == 0
    old = zone.year if first or rng.random() < 0.3 else int(rng.choice(years, p=np.array(list(HISTORY.values())) / sum(HISTORY.values())) + rng.integers(-6, 7))
    fh = zone.fh if first else 3.25 if old < 1945 else 2.95 if old < 1970 else 2.8
    storeys = zone.top - zone.base
    c = plot.centroid
    name, _ = fabric.street_name(c)
    wide = any(name == n.split(",")[0] for n in fabric.STREETS)
    if where == "rear":
        floors, gf, use = int(rng.integers(1, 3)), 3.6, str(rng.choice(["workshop", "store", "garage", "studio"])) + " in the yard"
    else:
        gf = 4.2 if wide else 3.5
        # Heights follow the zone, a floor up or down: owners built what the neighbour had, or one more.
        floors = max(2, int(round((storeys * (1.0 if wide else 0.86) - gf) / fh)) + 1 + int(rng.choice([-1, 0, 0, 0, 1])))
        shop = wide or rng.random() < 0.3
        use = zone.use if first else f"flats over {rng.choice(TRADES)}" if shop else "flats" if plot.area > 170 else "house"
    side = 1 if fabric.LANES.get(name) is None and c.y > 341 else 0
    numbers[name] = numbers.get(name, 0) + int(rng.integers(1, 3)) * 2
    address = zone.address if first else f"{name} {numbers[name] + side}"
    wall = zone.wall if first else str(rng.choice(["render_white", "render_warm", "tile_white_glazed"], p=[.45, .4, .15] if old < 1950 else [.8, .1, .1])) if old < 1998 else "precast_white"
    roof = zone.roof if first else "acoteia" if old < 1915 and floors < 4 else "terrace" if old < 1950 or rng.random() < 0.25 else "deck" if old > 2000 else "gravel"
    if where == "rear":
        wall, roof = "render_warm", "gravel"
    b = Building(zone.id if of == 1 else zone.id + (string.ascii_lowercase[i] if i < 26 else "z" + string.ascii_lowercase[i - 26]), address, use, old, plot, floors, gf, 0.0 if floors == 1 else fh,
                 zone.structure if first else str(rng.choice(MASONRY if old < 1950 else FRAME)), wall, roof, round(float(np.clip(rng.normal(0.52, 0.16), 0.2, 0.95)), 2), (0.0, 0.0), zone.note if first else "", chunk=zone.slug)
    front = fabric.front_edge(plot, open_ground)
    if where == "front":
        b.parts = wings(b, plot, front, rng, Part)
        if b.main.area < 0.3 * plot.area or min([b.main.area, *(q.poly.area for q in b.parts)]) < 14:
            b.parts = []
        if not first:
            b.note = describe(b, plot, front)
    else:
        b.note = "Reached through a passage from the street."
    m = b.main.buffer(-1.5)
    at = (m if not m.is_empty else b.main).representative_point()
    b.core = (round(at.x, 1), round(at.y, 1))
    return b


def wings(b, plot, front, rng, Part):
    """Lower parts by period: rear wings before the war, a set-back top floor after 1936, nothing on cheap post-war slabs."""
    if front is None or b.floors < 3:
        return []
    p, d, n = front
    c = np.asarray(plot.exterior.coords)
    depth = float(((c - p) @ n).max())
    out = []
    roll = rng.random()
    if depth > 12.5 and roll < (0.72 if b.year < 1945 else 0.38):
        cut = depth * rng.uniform(0.52, 0.72)
        rear = fabric.beyond(plot, front, cut, float(rng.normal() * 3))
        if rear.area > 22 and rear.area < plot.area * 0.55:
            k = b.floors - (2 if b.floors > 4 and rng.random() < 0.4 else 1)
            # Half of the rear wings leave a light well beside them.
            if rng.random() < 0.5 and rear.area > 60:
                a, _, _ = fabric._halves(rear, rng, 2.0)
                if len(a) == 2 and min(q.area for q in a) > 18:
                    out.append(Part(a[0], k, "rear wing"))
                    out.append(Part(a[1], max(1, k - 1), "wash terrace behind the kitchen"))
                    return out
            out.append(Part(rear, k, "rear wing"))
    elif 1936 <= b.year and b.floors > 3 and roll < 0.8:
        back = fabric.beyond(plot, front, float(rng.uniform(2.4, 3.6)))
        strip = fabric._biggest(plot.difference(back))
        if strip.area > 14 and back.area > 40:
            out.append(Part(strip, b.floors - 1, "terrace in front of the set-back top floor"))
    elif roll > 0.9:
        a, long_, _ = fabric._halves(plot, rng, 2.0)
        if len(a) == 2 and long_ > 14:
            s = min(a, key=lambda q: q.area)
            if s.area > 30:
                out.append(Part(s, b.floors - 1, "lower half, built first"))
    return out


def describe(b, plot, front):
    c = np.asarray(plot.exterior.coords)
    p, d, n = front
    width = float(np.ptp((c - p) @ d))
    text = f"Plot {width:.0f} m wide, {float(((c - p) @ n).max()):.0f} m deep"
    return text + ("; " + ", ".join(q.what for q in b.parts) if b.parts else "") + "."


def straight(line: LineString):
    a, c = np.asarray(line.coords)[[0, -1]]
    return a, c


__all__ = ["settle", "Point"]
