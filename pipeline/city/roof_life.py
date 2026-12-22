"""Fill bare roofs with what the building below needs, group by group, largest gap first.

Not decoration: flats dry, heat water and receive television; offices breathe and cool. Groups stand where the largest empty
circle is, square to the house, with their pipes going somewhere. Bridge landings, the runner's tested moves and the strip
inside every parapet stay free.
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from geo import shapes as g
from geo.mesh import Builder

from . import kit
from .kit import BRICK, GALV, RUBBER
from .plan import Building

#: Empty circle, in metres across, that a roof may keep. Below that it reads as used.
GAP = 6.0


# --- groups, each around its own origin, about 4 m across, floor at z = 0 ------------------------------------------------------
def cooling(b, rng):
    n = int(rng.integers(2, 4))
    kit.condenser_row(b, -n * 0.52, -0.3, 0, n, 1.05, 0, "ac_small", to=(n * 0.52 + 0.5, 0.9))
    b.prop("pipe_curb", n * 0.52 + 0.6, 1.2, 0, yaw=-90)


def big_cooling(b, rng):
    kit.condenser_row(b, -1.7, 0.0, 0, 3, 1.2, 0, "ac_twin", to=(2.3, 1.1))
    b.prop("pipe_curb", 2.5, 1.3, 0, yaw=-90)
    b.prop("switch_box", -2.3, 0.4, 0, yaw=90)


def breathing(b, rng):
    for i, x in enumerate((-1.3, 0.0, 1.3)):
        b.prop(("roof_fan", "vent_pipe", "roof_fan")[i], x, rng.normal() * 0.1, 0, yaw=float(rng.uniform(0, 360)))
    b.prop("vent_pipe", 0.7, 1.2, 0)


def daylight(b, rng):
    kit.rooflight(b, -1.1, 0, 1.5, 1.2, 0)
    kit.rooflight(b, 1.1, 0, 1.5, 1.2, 0)


def hot_water(b, rng):
    for x in (-1.15, 1.15):
        b.prop("solar_heater", x, 0, 0, yaw=float(rng.normal() * 2))
    b.prop("vent_pipe", 2.3, 0.9, 0)


def cistern(b, rng):
    with b.element():
        g.box(b, -0.9, -0.9, 0, 0.9, 0.9, 0.42, BRICK, 0.012, "b", lods=(0, 1, 2))
    b.prop(("tank_round", "tank_steel")[int(rng.integers(2))], 0, 0, 0.42)
    b.prop("pipe_curb", 1.7, 0.3, 0, yaw=-90)


def washing(b, rng):
    kit.drying_frame(b, -1.9, -1.2, 1.9, 1.2, 0, lines=4, load=0.7, seed=int(rng.integers(9999)))
    b.prop("bucket", 1.4, -1.6, 0)


def evening(b, rng):
    b.prop("table_round", 0, 0, 0)
    for a in (0.6, 2.9):
        b.prop("chair_plastic", 0.8 * np.cos(a), 0.8 * np.sin(a), 0, yaw=float(np.degrees(a) + 90 + rng.normal() * 20))
    for x, name in ((-1.5, "pot_agave"), (-1.9, "pot_geranium"), (1.6, "pot_lemon")):
        b.prop(name, x, 1.1 + rng.normal() * 0.2, 0, yaw=float(rng.uniform(0, 360)))


def reception(b, rng):
    b.prop("yagi", 0, 0, 0, yaw=float(rng.uniform(0, 360)))
    b.prop("yagi", 1.4, 0.5, 0, yaw=float(rng.uniform(0, 360)))
    b.prop("dish", -1.1, 0.3, 0, yaw=float(rng.uniform(-40, 40)))


def air(b, rng):
    """Extract duct on feet from a curb to a cowled end."""
    with b.element():
        g.box(b, -2.2, -0.5, 0, -1.2, 0.5, 1.05, GALV, 0.012, "b")
        g.box(b, 1.9, -0.45, 0.1, 2.5, 0.45, 1.05, GALV, 0.012, "", lods=(0, 1, 2))
    g.duct(b, [(-1.25, 0, 0.72), (1.95, 0, 0.72)], 0.6, 0.45, foot=0.0)
    b.prop("turbine_vent", -1.7, 1.2, 0)


def spare(b, rng):
    """Pavers and tiles left for repairs, the reason every old roof has a heap in a corner."""
    with b.element():
        for i in range(5):
            g.box(b, -0.25 + rng.normal() * 0.02, -0.25 + rng.normal() * 0.02, i * 0.05, 0.25, 0.25, i * 0.05 + 0.046, kit.PAVER, 0.004, "b", lods=(0, 1), chart=False)
        g.box(b, 0.6, -0.6, 0, 0.75, 1.9, 0.1, RUBBER, 0.01, "b", lods=(0, 1), chart=False)
    b.prop("bucket", -0.8, 0.4, 0)
    b.prop("broom", 0.4, 0.9, 0, yaw=float(rng.uniform(0, 360)))


HOMES = (hot_water, washing, reception, cooling, cistern, evening, breathing, washing, cooling, spare)
WORK = (big_cooling, breathing, daylight, air, cooling, daylight, big_cooling, breathing)
HALLS = (breathing, daylight, breathing, spare)


def kept_free() -> shapely.Geometry:
    """Landings of everything walkable in the plan, and the moves that `city.routes` measures."""
    from .flow import corridor
    from .routes import MOVES
    from .traverse import runways, structures

    spans = runways() + [n.poly.buffer(2.4) for n in structures() if n.id not in ("F7", "F13", "D1", "H1", "V2", "V4", "F10")]
    return shapely.union_all([corridor(), *spans] + [LineString([a[:2], c[:2]]).buffer(2.2) for _, a, c in MOVES])


def fill(b: Builder, r: Building, free=None, gap=GAP):
    """Place groups on every roof of `r` until no empty circle is wider than `gap`. Returns how many."""
    use = r.use.lower()
    groups = WORK if any(w in use for w in ("office", "hospital", "clinic", "bank", "faculty", "school", "insurance", "library", "station")) or r.roof == "plant" else HALLS if r.roof in ("sawtooth", "vaults") else HOMES
    if r.roof in ("sawtooth", "vaults", "site"):
        return 0
    rng = np.random.default_rng([1763, *r.id.encode()])
    free = kept_free() if free is None else free
    P = b.finest().arrays()[1]
    done = 0
    e = np.asarray(shapely.minimum_rotated_rectangle(r.poly).exterior.coords)
    d = max((e[1] - e[0], e[2] - e[1]), key=lambda v: float(np.hypot(*v)))
    square = float(np.degrees(np.arctan2(d[1], d[0])))
    for n, (poly, z, _) in enumerate(r.regions()):
        if poly.area < 60:
            continue
        inner = poly.buffer(-1.5)  # a path along the parapet
        up = P[(P[:, 2] > z + 0.3) & (P[:, 2] < z + 4.0)]
        up = np.unique(np.round(up[:, :2] * 2) / 2, axis=0)
        up = up[shapely.contains_xy(poly.buffer(-0.6), up[:, 0], up[:, 1])]
        near = [i["pos"] for i in b.instances if abs(i["pos"][2] - z) < 1.3 and poly.contains(Point(i["pos"][:2]))]
        taken = shapely.union_all([Point(p[:2]).buffer(1.0) for p in near] + [Point(p).buffer(0.7) for p in up])
        room = inner.difference(taken).difference(free)
        for k in range(24):
            room = max(shapely.get_parts(room), key=lambda q: q.area) if not room.is_empty else room
            if room.is_empty or room.geom_type != "Polygon" or room.area < 9:
                break
            c = shapely.maximum_inscribed_circle(room, tolerance=0.2)
            if 2 * c.length < gap:
                break
            x, y = c.coords[0]
            make = groups[(done + n + int(rng.integers(2))) % len(groups)]
            turn = 0.0 if make is hot_water else square + float(rng.choice([0, 90, 180, 270]))  # water heaters face the sun
            with b.at(x, y, z, turn):
                make(b, rng)
            room = room.difference(Point(x, y).buffer(3.4 if gap <= GAP else 4.2))
            done += 1
    return done

