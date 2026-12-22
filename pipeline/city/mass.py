"""District buildings outside the slice, made from their plan record with the same facade and roof kit, at LOD1 and LOD2 only.

These are believable neighbours, not finished architecture. A building that enters production gets its own function like those in q14.py.
"""
from __future__ import annotations

import collections
import functools

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, NO_CHART, Builder
from geo.weather import instance_matrix

from . import facades as fc
from . import kit
from .house import House, bays
from .kit import ALU, DARK, ENAMEL, GALV, GLASS, PRECAST, RAW, RENDER, WHITE
from .plan import Building, load
from .traverse import Node, line_houses, sweeps_ladder

ROOFS = {"gravel": ("gravel", 0.55, "precast"), "terrace": ("terrace", 1.0, "stone"), "deck": ("membrane", 0.6, "alu"), "plant": ("membrane", 0.9, "alu"), "acoteia": ("screed", 0.9, "render"),
         "sawtooth": ("felt", 0.4, "metal"), "vaults": ("membrane", 0.6, "stone"), "site": ("screed", 1.1, "precast")}


def massing(chunk: str, houses: list[Building], everyone: dict[str, Building]) -> Builder:
    """One export chunk with every house of a zone."""
    b = Builder(chunk)
    b.units = True
    zone_far = chunk not in near_zones()
    for r in houses:
        b.far = zone_far or r.id not in fine_houses()
        n = len(b.lods[1].parts)
        one_house(r, everyone, b)
        if b.far and not zone_far:  # beside the line the coarse house stands in for its finest level
            base = sum(len(p[1]) for p in b.lods[1].parts[:n])
            for F, *rest in b.lods[1].parts[n:]:
                b.lods[0].add(F - base, *rest)
                base += len(rest[0])
    b.far = zone_far
    fold_units(b, everyone)
    return b


@functools.cache
def near_zones() -> frozenset[str]:
    """Zones that carry one of the three lines of a leg. Only they have a finest level."""
    on = line_houses()
    return frozenset(r.chunk for r in load() if r.id in on)


@functools.cache
def fine_houses() -> frozenset[str]:
    """Houses with a finest level of their own: those that carry a line, and whatever stands within a jump of one."""
    on = [r for r in load() if r.id in line_houses()]
    near = shapely.union_all([r.poly for r in on]).buffer(6.0)
    return frozenset(r.id for r in load() if r.poly.intersects(near))


def fold_units(b: Builder, everyone):
    """Melt the joinery units into the chunk: whole ones where a runner can stand before them, light ones elsewhere.

    shortcut: every copy is stored, because the renderer takes about 12,000 instances. Drop this call once it draws real instances.
    """
    units = collections.defaultdict(list)
    for i in b.instances:
        if i["prop"].startswith(("unit-", "guard-")):
            units[i["prop"]].append(i)
    b.instances = [i for i in b.instances if i["prop"] not in units]
    floors = [(p, z) for r in everyone.values() for p, z, _ in r.regions()]
    tree = shapely.STRtree([p for p, _ in floors])
    level = np.array([z for _, z in floors])
    for name, copies in units.items():
        lib = Builder(name, kind="prop")
        kit.unit(lib, name)
        M = [instance_matrix(i) for i in copies]
        R, t, el = np.stack([m[0] for m in M]), np.stack([m[1] for m in M]), np.array([i["rand"] for i in copies])
        who, floor = tree.query(shapely.points(t[:, :2]), predicate="dwithin", distance=7.0)
        near = np.zeros(len(copies), bool)
        near[who[np.abs(t[who, 2] - 1.0 - level[floor]) < 2.5]] = True
        for lod, source, some in ((0, 0, near), (0, 1, ~near), (1, 2, np.full(len(copies), True))):
            a = lib.lods[source].arrays()
            if not a or not some.any() or (b.far and lod == 0):
                continue
            F, P, N, T, L, C, col, m = a
            k, n = int(some.sum()), len(P)
            rep = lambda q: np.tile(q, (k,) + (1,) * (q.ndim - 1))
            col = rep(col)
            col[:, 1] = np.repeat(el[some], n)
            b.lods[lod].add((F[None] + n * np.arange(k)[:, None, None]).reshape(-1, 3), (np.einsum("kij,nj->kni", R[some], P) + t[some, None]).reshape(-1, 3).astype(np.float32),
                            np.einsum("kij,nj->kni", R[some], N).reshape(-1, 3).astype(np.float32), rep(T), rep(L), np.full(k * n, NO_CHART, C.dtype), col, rep(m))


def one_house(r: Building, everyone: dict[str, Building], b: Builder):
    rng = np.random.default_rng([1755, *r.id.encode()])
    kind, parapet, cap = ROOFS[r.roof]
    h = House(r, everyone, b)
    h.shell(parapet, 0.22, cap)
    b.small_props = False
    for f in h.faces:
        if f.len < 2.0 or f.z1 - f.z0 < 2.5:
            continue
        front(h, f, rng)
    h.close()
    b.small_props = True
    for i, roof in enumerate(h.roofs):
        dress_roof(h, roof, i, kind, rng)
    sweeps_ladders(h, everyone)


def sweeps_ladders(h: House, everyone):
    """Iron rungs on the party wall wherever `traverse.sweeps_ladder` promises them: from this roof up to a higher one."""
    r = h.r
    for poly, z, _ in r.regions():
        me = Node("Q", "", poly, z, z, "")
        for o in [r, *(everyone[n] for n in r.neighbours)]:
            for q, zq, _ in o.regions():
                if zq <= z or not sweeps_ladder(me, Node("Q", "", q, zq, zq, ""), poly.distance(q), zq - z):
                    continue
                wall = q.boundary.intersection(poly.buffer(0.08))
                line = max((k for k in getattr(shapely.line_merge(wall) if wall.geom_type == "MultiLineString" else wall, "geoms", [wall]) if k.geom_type == "LineString"), key=lambda k: k.length, default=None)
                if line is None or line.length < 1.0:
                    continue
                a, c = line.interpolate(0.5, normalized=True), line.interpolate(min(line.length, line.length / 2 + 0.3))
                d = np.array([c.x - a.x, c.y - a.y])
                d /= max(np.linalg.norm(d), 1e-6)
                if poly.contains(shapely.Point(a.x - d[1] * 0.3, a.y + d[0] * 0.3)):  # local +Y must point into the wall
                    d = -d
                    a = shapely.Point(a.x, a.y)
                n = np.array([-d[1], d[0]])
                with h.b.at(a.x - n[0] * 0.17, a.y - n[1] * 0.17, 0, np.degrees(np.arctan2(d[1], d[0]))):
                    g.ladder(h.b, z, zq)


def front(h: House, f, rng):
    r = h.r
    hall = r.roof in ("sawtooth", "vaults") and r.floors <= 3
    if r.id == "Q23.1" or "glass" in r.note.lower() and r.year > 2000:
        curtain(h, f)
    elif "car park" in r.use:
        with h.b.element():
            for k in h.levels(f, 0):
                f.opening(f.len / 2, r.level(k) + 0.95, f.len - 0.8, r.level(k + 1) - r.level(k) - 1.3, "void", 0.4, sill=False)
    elif any(w in r.use for w in ("data centre", "substation", "archive", "cold store", "Annex")):
        for k in h.levels(f, 0):
            for i, s in enumerate(bays(f.len, 7.6, 0.3)):
                if (i + k) % 3 == 0:
                    f.opening(s, r.level(k) + 1.2, 3.0, 1.8, "louvre", 0.14, sill=False, frame=GALV)
        q = np.arange(3.8, f.len, 3.8)
        f.blocks(q - 0.12, q + 0.12, f.z0 + 0.5, f.top, 0, 0.12, h.mat, 0, "kb")
    elif hall:
        for k in h.levels(f, 0):
            top = r.level(k + 1) - r.level(k)
            for s in bays(f.len, 5.4, 0.4):
                f.opening(s, r.level(k) + 1.3, 2.8, max(1.2, top - 2.2), "shop", 0.2, frame=DARK)
        f.band(f.top - 0.3, fc.STRING, kit.STONE)
    elif r.year < 1950:
        fc.masonry(h, f, 3.1 + (r.year % 4) * 0.15, w=1.05, balcony=tuple(range(1, 12, 3)) if f.street else (), surround=0.12 if f.street else 0, cornice=f.street and r.wall != "render_white", quoins=(0, 1) if r.year % 2 and f.street else (), first=0)
    elif any(w in r.use for w in ("office", "clinic", "school", "hospital", "library", "faculty", "bank only", "insurance", "exchange", "store", "conservatory", "station", "wing", "outpatients", "swimming", "museum", "Museu")):
        if "sunscreen" in r.structure and f.street:
            fc.sunscreen(h, f, 1, step=1.4, sills=1)
        else:
            for k in h.levels(f, 0):
                hh = r.level(k + 1) - r.level(k)
                for s in bays(f.len, 2.6 + (r.year % 3) * 0.3, 0.3):
                    f.opening(s, r.level(k) + 0.95, 2.35, hh - 1.45, "slide", 0.14, sill=False, frame=ALU)
                f.band(r.level(k) + 0.6, [(0, 0), (0.05, 0), (0.05, 0.3), (0, 0.3)], PRECAST)
    elif f.street and f.len > 11.5 and r.floors > 3:
        fc.loggias(h, f, bay=5.1 + (r.year % 3) * 0.2, enclosed=0.35)
        for i, s in enumerate(bays(f.len, 4.2, 0.4)):
            f.opening(s, f.base + 0.4, 3.0, r.gf - 1.2, "garage" if i % 3 == 1 else "shop", 0.12, blind=1.0 if i % 3 == 1 else None, sill=False, frame=DARK)
    else:
        for k in h.levels(f, 0):
            for i, s in enumerate(bays(f.len, 3.0, 0.3)):
                _, shut = fc.household(h, k, i + 11 * "nesw".index(f.side))
                f.opening(s, r.level(k) + 0.95, 1.35, 1.35, "slide", 0.12, blind=shut, frame=WHITE)
                if k and i % 4 == 1 and f.street:
                    f.balcony(s - 1.4, s + 1.4, r.level(k), 1.1, "half" if r.year % 2 else "solid")


def curtain(h, f):
    """Coated curtain wall: panes in 1.5 m modules between slim caps, a darker spandrel at every slab."""
    r = h.r
    n = max(1, int(round(f.len / 1.5)))
    w = f.len / n
    lv = h.levels(f, 0)
    q = (np.arange(n) + 0.0) * w
    for k in lv:
        z, hh = r.level(k), r.level(k + 1) - r.level(k)
        g.panes(h.b, f.pt(q + 0.03, np.full(n, z + 0.35), 0.16), f.d, w - 0.06, hh - 0.38, GLASS, lods=(0, 1, 2), floor=z, storey=hh, room=6.0)
        f.block(0, f.len, z - 0.02, z + 0.33, 0, 0.15, DARK, 0, "k", lods=(0, 1, 2), chart=False)
    f.blocks(np.append(q, f.len) - 0.03, np.append(q, f.len) + 0.03, r.level(lv[0]), f.top, 0.1, 0.24, ALU, 0, "k", lods=(0, 1), chart=False)


def dress_roof(h: House, roof, i, kind, rng):
    """Weathering layer, stair head, and plant that suits the use. Three quiet roofs in ten, two dense."""
    r, b, z, area = h.r, h.b, roof.z, roof.clear
    if area.area < 3:
        return
    x0, y0, x1, y1 = area.bounds
    kit.roof_surface(b, area, z, kind if i == 0 else "terrace", [], cell=6)
    if i:
        if rng.random() < 0.5:
            c = area.centroid
            b.prop(("chair_plastic", "pot_lemon", "pot_agave", "lounger")[int(rng.integers(4))], c.x, c.y, z, yaw=float(rng.uniform(0, 360)))
        return
    fits = lambda x, y, m: area.buffer(-m).contains(shapely.Point(x, y))
    way = h.landings(roof.region, z).buffer(1.6)  # where a bridge or an arch lands, the roof stays clear
    if r.roof == "vaults":
        from .q15 import vault

        n = max(2, int((y1 - y0) / 7.5))
        for k in range(n):
            y = y0 + (k + 0.5) * (y1 - y0) / n
            if x1 - x0 > 12 and not way.intersects(kit.box(x0, y - 3.2, x1, y + 3.2)):
                vault(b, x0 + 1.5, x1 - 1.5, y, min(6.0, (y1 - y0) / n - 1.4), z, 1.9)
        return
    if r.roof == "sawtooth":
        n = max(2, int((y1 - y0) / 5.2))
        for k in range(n):
            ya = y0 + 0.5 + k * (y1 - y0 - 1) / n
            yb = ya + (y1 - y0 - 1) / n - 0.8
            if way.intersects(kit.box(x0, ya, x1, yb)):
                continue
            g.quad(b, [(x0 + 0.8, ya, z + 0.1), (x1 - 0.8, ya, z + 0.1), (x1 - 0.8, yb, z + 2.0), (x0 + 0.8, yb, z + 2.0)], GALV)
            g.quad(b, [(x1 - 0.8, yb + 0.03, z), (x0 + 0.8, yb + 0.03, z), (x0 + 0.8, yb + 0.02, z + 2.0), (x1 - 0.8, yb + 0.02, z + 2.0)], GLASS, chart=False)
            for x, s in ((x0 + 0.8, -1), (x1 - 0.8, 1)):
                T = np.array([(x, ya, z), (x, yb, z), (x, yb, z + 2.0)])
                b.put(T, (s, 0, 0), T[:, 1:], [(0, 1, 2)], h.mat, (0, 1, 2))
                b.hit(T, [(0, 1, 2)], h.mat)
        return
    cx, cy = np.clip(r.core[0], x0 + 2.2, x1 - 2.2), np.clip(r.core[1], y0 + 2.8, y1 - 2.8)
    heads = [(cx, cy)]
    if area.area > 900:
        heads.append((x0 + x1 - cx if abs(x0 + x1 - 2 * cx) > 12 else cx, y0 + y1 - cy if abs(y0 + y1 - 2 * cy) > 14 else cy + 16))
    placed = [way] if not way.is_empty else []
    for k, (x, y) in enumerate(heads):
        poly = kit.box(x - 1.8, y - 2.4, x + 1.8, y + 2.4)
        if not area.contains(poly):
            near = shapely.ops.nearest_points(area.buffer(-3.0), shapely.Point(x, y))[0] if not area.buffer(-3.0).is_empty else None
            if near is None:
                continue
            x, y = near.x, near.y
            poly = kit.box(x - 1.8, y - 2.4, x + 1.8, y + 2.4)
        if not area.contains(poly) or any(poly.distance(p) < 1.5 for p in placed):
            continue
        placed.append(poly.buffer(1.2))
        kit.stair_head(b, x - 1.8, y - 2.4, x + 1.8, y + 2.4, z, 2.5, h.mat, door="sn"[k % 2], ladder="e")
        if r.year > 1950 and r.floors > 5:
            g.box(b, x - 1.3, y - 1.8, z + 2.6, x + 1.3, y + 1.0, z + 4.2, RENDER, 0.018, "b")

    def put(name, count, margin=1.5, on=0.0, **kw):
        for _ in range(count):
            for _ in range(8):
                x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
                p = shapely.Point(x, y)
                if fits(x, y, margin) and all(q.distance(p) > margin for q in placed):
                    placed.append(p.buffer(margin * 0.6))
                    b.prop(name, x, y, z + on, yaw=float(rng.choice([0, 90, 180, 270]) + rng.normal() * 3), **kw)
                    break

    a = area.area / 100
    if r.roof == "plant":
        put("ahu", max(1, int(a / 5)), 2.8)
        put("chiller", 1 if a > 6 else 0, 3.4)
        put("roof_fan", int(a * 0.7), 1.0)
        put("ac_twin", int(a * 0.8), 1.0)
        y = y0 + (y1 - y0) * 0.32
        if fits(x0 + 3, y, 1) and fits(x1 - 3, y, 1) and all(q.distance(shapely.LineString([(x0 + 3, y), (x1 - 3, y)])) > 0.8 for q in placed) and h.r.court is None:
            g.duct(b, [(x0 + 3, y, z + 0.8), (x1 - 3, y, z + 0.8)], 0.8, 0.6, foot=z)
    elif r.roof == "deck":
        put("pv_panel", int(a * 3), 1.0)
        put("shrub", int(a * 2), 0.6)
        put("bench", 3, 1.0)
    else:
        for k in range(int(3 + (x1 - x0) // 9)):  # flues at the party walls
            y = y0 + 0.5 if k % 2 else y1 - 0.5
            x = x0 + 2 + (k + rng.random() * 0.6) * (x1 - x0 - 4) / (3 + (x1 - x0) // 9)
            if r.year < 1965 and fits(x, y, 0.4) and way.distance(shapely.Point(x, y)) > 0.8:
                kit.chimney(b, x, y, 1.2, 0.5, z, z + float(rng.uniform(1.5, 2.2)), 2, h.mat)
        put("yagi", int(rng.integers(1, 4)), 1.2)
        put("tank_round" if r.year < 1970 else "tank_steel", int(rng.integers(0, 3)), 1.2)
        put("vent_pipe", int(a * 0.7), 0.8)
        if "flats" in r.use or "house" in r.use:
            put("solar_heater", int(rng.integers(0, 4)), 1.8)
            put("ac_small", int(a * 0.8), 0.9)
            for _ in range(0 if x1 - x0 < 8.5 or y1 - y0 < 7.5 else 1 if r.roof == "gravel" else 2):
                x, y = rng.uniform(x0 + 2, x1 - 6), rng.uniform(y0 + 2, y1 - 5)
                q = kit.box(x, y, x + 4, y + 2.6)
                if area.buffer(-0.8).contains(q) and all(p.distance(q) > 0.6 for p in placed):
                    placed.append(q)
                    kit.drying_frame(b, x, y, x + 4, y + 2.6, z, lines=4, load=0.6, seed=int(rng.integers(9999)))
