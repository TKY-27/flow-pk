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

from . import fabric, scenes
from . import facades as fc
from . import kit
from .house import House, bays
from .kit import ALU, DARK, ENAMEL, GALV, GLASS, PRECAST, RAW, RENDER, WHITE
from .plan import Building, load
from .traverse import Node, line_houses, on_lines, structures, sweeps_ladder

ROOFS = {"gravel": ("gravel", 0.55, "precast"), "terrace": ("terrace", 1.0, "stone"), "deck": ("membrane", 0.6, "alu"), "plant": ("membrane", 0.9, "alu"), "acoteia": ("screed", 0.9, "render"),
         "sawtooth": ("felt", 0.4, "metal"), "vaults": ("membrane", 0.6, "stone"), "site": ("screed", 1.1, "precast")}


def massing(chunk: str, houses: list[Building], everyone: dict[str, Building]) -> Builder:
    """One export chunk: the houses of a zone that stand beside a line (`q24_2`), its other houses (`q24_2_b`, no finest
    level, but windows, clutter and stains), or a whole zone off the lines, which is mesh alone."""
    b = Builder(chunk)
    b.units = True
    b.far = houses[0].id not in fine_houses()
    b.beside = b.far and houses[0].chunk in near_zones()
    for r in houses:
        one_house(r, everyone, b)
    if b.far and not b.beside:
        fold_units(b)
    return b


@functools.cache
def near_zones() -> frozenset[str]:
    """Zones that carry one of the three lines of a leg, border on a bridge or deck of one, or stand in a shot of the
    introduction. Only they have a finest level."""
    return frozenset(r.chunk for r in load() if r.id in fine_houses())


@functools.cache
def fine_houses() -> frozenset[str]:
    """Houses with a finest level of their own: those that carry a line, what stands within a step of one or beside a
    bridge, stair or platform of one, and the squares and doors of the introduction."""
    on = line_houses()
    roofs = shapely.union_all([r.poly for r in load() if r.id in on]).buffer(2.0)
    walks = shapely.union_all([n.poly for n in structures() if n.id in on_lines()]).buffer(9.0)
    shots = shapely.union_all([fabric.SQUARES["Largo da Cisterna"], fabric.SQUARES["Adro de São Telmo"]]).buffer(4.0)
    return frozenset(r.id for r in load() if any(r.poly.intersects(k) for k in (roofs, walks, shots)))


def fold_units(b: Builder):
    """Melt the joinery units of a far zone into its mesh, at their middle level: flat frame, sill, blind. Near zones keep them as instances:
    the renderer is tested to 60,000 copies, and all windows of the town would be twice that."""
    units = collections.defaultdict(list)
    for i in b.instances:
        if i["prop"].startswith(("unit-", "guard-")):
            units[i["prop"]].append(i)
    b.instances = [i for i in b.instances if i["prop"] not in units]
    for name, copies in units.items():
        lib = Builder(name, kind="prop")
        kit.unit(lib, name)
        a = lib.lods[1].arrays()
        if not a:
            continue
        M = [instance_matrix(i) for i in copies]
        R, t, el = np.stack([m[0] for m in M]), np.stack([m[1] for m in M]), np.array([i["rand"] for i in copies])
        F, P, N, T, L, C, col, m = a
        k, n = len(copies), len(P)
        rep = lambda q: np.tile(q, (k,) + (1,) * (q.ndim - 1))
        col = rep(col)
        col[:, 1] = np.repeat(el, n)
        b.lods[1].add((F[None] + n * np.arange(k)[:, None, None]).reshape(-1, 3), (np.einsum("kij,nj->kni", R, P) + t[:, None]).reshape(-1, 3).astype(np.float32),
                      np.einsum("kij,nj->kni", R, N).reshape(-1, 3).astype(np.float32), rep(T), rep(L), np.full(k * n, NO_CHART, C.dtype), col, rep(m))


def one_house(r: Building, everyone: dict[str, Building], b: Builder):
    rng = np.random.default_rng([1755, *r.id.encode()])
    kind, parapet, cap = ROOFS[r.roof]
    h = House(r, everyone, b)
    h.shell(parapet, 0.22, cap)
    after = scenes.FRONTS[r.id](h) if r.id in scenes.FRONTS else None
    b.small_props = False
    for f in h.faces:
        if f.len < 2.0 or f.z1 - f.z0 < 2.5:
            continue
        front(h, f, rng)
    h.close()
    b.small_props = True
    if after:
        after()
    scenes.roofs(h)
    for i, roof in enumerate(h.roofs):
        if r.floors > 20 and i == 0:
            crown(h, roof)
            continue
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
    r, use = h.r, h.r.use.lower()
    hall = r.roof in ("sawtooth", "vaults") and r.floors <= 3 or r.floors == 1 and r.level(1) - r.level(0) > 6.5
    if r.id == "Q23.1" or "glass" in r.note.lower() and r.year > 2000:
        curtain(h, f)
    elif "car park" in use:
        with h.b.element():
            for k in h.levels(f, 0):
                f.opening(f.len / 2, r.level(k) + 0.95, f.len - 0.8, r.level(k + 1) - r.level(k) - 1.3, "void", 0.4, sill=False)
    elif any(w in use for w in ("data centre", "substation", "archive", "cold store", "annex")):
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
    elif any(w in use for w in ("office", "clinic", "school", "hospital", "library", "faculty", "bank only", "insurance", "exchange", "store", "conservatory", "station", "wing", "outpatients", "swimming", "museum", "museu")):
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
    """Office front that reads from afar in this order: floors, structure, corners, plant levels, panes.

    A white band stands proud at every slab, piers follow the 9 m steel frame, corners are closed, plant floors are louvred.
    Between them runs one ribbon of glass per bay. All of a floor belongs to one tenant, so its rooms share one look.
    """
    r, b = h.r, h.b
    lv = h.levels(f, 0)
    if not lv:
        return
    count = max(1, int(round((f.len - 2.4) / 9.0)))
    X = np.linspace(1.2, f.len - 1.2, count + 1)
    plant = {r.floors // 2, r.floors - 1} if r.floors > 12 else {r.floors - 1} if r.floors > 6 else set()
    z0, z1 = r.level(lv[0]), f.top
    with b.element(h.tone):
        for a, c in ((0.0, 1.2), (f.len - 1.2, f.len)):  # corner piers
            f.block(a, c, z0, z1, 0, 0.34, ENAMEL, 0.02, "kb", lods=(0, 1, 2))
        f.blocks(X[1:-1] - 0.28, X[1:-1] + 0.28, z0, z1, 0, 0.42, ENAMEL, 0.015, "kb", lods=(0, 1, 2))
    for k in lv:
        z, hh = r.level(k), r.level(k + 1) - r.level(k)
        with b.element(h.tone):
            f.block(1.2, f.len - 1.2, z + hh - 0.42, z + hh + 0.63 if k + 1 < r.floors else z + hh, 0, 0.3, ENAMEL, 0.012, "k", lods=(0, 1, 2))
        lo, hi = z + (0.1 if k == 0 else 0.63), z + hh - 0.42
        if k in plant:
            n = int((hi - lo) / 0.32)
            f.block(1.2, f.len - 1.2, lo, hi, 0, 0.05, DARK, 0, "k", lods=(0, 1, 2), chart=False)
            zz = lo + (np.arange(n) + 0.5) * (hi - lo) / n
            f.blocks(np.full(n, 1.2), f.len - 1.2, zz - 0.05, zz + 0.05, 0.05, 0.2, GALV, 0, "klr", lods=(0, 1, 2), chart=False)
            continue
        el = (h.tone * 7 + k * 0.618) % 1
        g.panes(b, f.pt(X[:-1], np.full(count, lo), 0.1), f.d, np.diff(X), hi - lo, GLASS, lods=(0, 1, 2), el=el, floor=z, storey=hh, room=9.0)
        for a, c in zip(X[:-1], X[1:]):
            m = max(2, int(round((c - a) / 1.5)))
            q = a + np.arange(1, m) * (c - a) / m
            f.blocks(q - 0.03, q + 0.03, lo, hi, 0.1, 0.17, ALU, 0, "ktb", lods=(0, 1), chart=False)


def crown(h, roof):
    """Top of the tower: a screen of white blades around the plant, held by a ring beam, with masts and a cleaning crane."""
    b, z = h.b, roof.z
    kit.roof_surface(b, roof.clear, z, "membrane", [], cell=6)
    edge = roof.region.buffer(-0.25, join_style="mitre")
    x0, y0, x1, y1 = edge.bounds
    high = z + 6.4
    with b.element(h.tone):
        for f in kit.ring_faces(b, edge, z, high, ENAMEL):
            n = int(f.len / 0.9)
            s = (np.arange(n) + 0.5) * f.len / n
            f.blocks(s - 0.06, s + 0.06, z, high - 0.5, -0.5, 0.1, ENAMEL, 0, "b", lods=(0, 1, 2), chart=False)
            for zz in (z + 2.6, high - 0.5):
                f.block(0, f.len, zz, zz + 0.5, -0.5, 0.2, ENAMEL, 0.01, "", lods=(0, 1, 2))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    core = kit.box(cx - 8, cy - 6, cx + 8, cy + 6)
    for f in kit.ring_faces(b, core, z, z + 5.2, RENDER, h.tone):
        for i in range(3):
            f.opening((i + 0.5) * f.len / 3, z + 1.0, f.len / 3 - 1.0, 3.0, "louvre", 0.14, sill=False, frame=GALV)
        f.close(arris=0)
    g.slab(b, core, z + 5.2, z + 5.5, RAW)
    for x, y, top in ((cx - 6, cy - 4, 17.0), (cx + 5, cy + 4, 11.0)):
        g.tube(b, [(x, y, z + 5.5), (x, y, z + top)], 0.09, WHITE, lods=(0, 1, 2))
        g.tube(b, [(x, y, z + top), (x, y, z + top + 3.0)], 0.035, WHITE, lods=(0, 1, 2))
        for a in np.arange(6.5, top, 1.4):
            g.box(b, x - 0.45, y - 0.05, z + a, x + 0.45, y + 0.05, z + a + 0.5, ENAMEL, 0, "", lods=(0, 1), chart=False)
    with b.element():  # window cleaners' crane, parked
        g.box(b, x1 - 7.5, y0 + 2.0, z, x1 - 5.0, y0 + 4.2, z + 2.2, GALV, 0.02, "b")
        g.beam(b, (x1 - 6.2, y0 + 3.1, z + 2.2), (x1 - 6.2, y0 + 3.1, z + 7.2), 0.4, 0.4, GALV, 0)
        g.beam(b, (x1 - 6.2, y0 + 3.1, z + 7.0), (x1 - 0.4, y0 + 1.0, z + 8.2), 0.3, 0.35, GALV, 0)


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
            shut = sorted((p.bounds[0], p.bounds[2]) for p in shapely.get_parts(way.intersection(kit.box(x0, ya, x1, yb))) if p.area > 0)
            edges = [x0 + 0.8, *(e for pair in shut for e in pair), x1 - 0.8]
            for xa, xb in zip(edges[::2], edges[1::2]):  # a tooth stands open where a bridge lands
                if xb - xa < 3:
                    continue
                g.quad(b, [(xa, ya, z + 0.1), (xb, ya, z + 0.1), (xb, yb, z + 2.0), (xa, yb, z + 2.0)], GALV)
                g.quad(b, [(xb, yb + 0.03, z), (xa, yb + 0.03, z), (xa, yb + 0.02, z + 2.0), (xb, yb + 0.02, z + 2.0)], GLASS, chart=False)
                for x, s in ((xa, -1), (xb, 1)):
                    T = np.array([(x, ya, z), (x, yb, z), (x, yb, z + 2.0)])
                    b.put(T, (s, 0, 0), T[:, 1:], [(0, 1, 2)], h.mat, (0, 1, 2))
                    b.hit(T, [(0, 1, 2)], h.mat)
        return
    if "car park" in r.use:  # the top deck: bays half taken, lamps down the middle
        for k, y in enumerate(np.arange(y0 + 4.0, y1 - 3.0, 8.2)):
            for x in np.arange(x0 + 3.0, x1 - 2.5, 2.6):
                if fits(x, y, 2.4) and way.distance(shapely.Point(x, y)) > 2.5 and rng.random() < 0.45:
                    b.prop("car_small", x, y, z, yaw=(90 if k % 2 else -90) + float(rng.normal() * 1.5))
        for y in np.arange(y0 + 12.0, y1 - 6, 24.6):
            b.prop("streetlamp", (x0 + x1) / 2, y, z, yaw=90)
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
        put("pot_agave", int(a * 1.4), 0.6)
        put("pot_lemon", int(a * 0.6), 0.8)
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
