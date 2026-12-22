"""Stains, repairs, signs. Every mark has a cause in the geometry: an edge that drips, a joint that leaks, a hand that pushes a door.

Names and sizes come from build/textures/decals and build/textures/signs (docs/materials.md).
"""
from __future__ import annotations

import numpy as np
import shapely

from geo.mesh import MAT, Builder

from .kit import DARK, GLASS, UP, Face

SIZE = {
    "bird": (0.4, 0.4), "buffed_paint": (1.8, 1.09), "crack_floor": (1.0, 2.9), "crack_long": (1.0, 1.9), "crack_map": (1.0, 1.0), "hand_grime": (0.6, 0.6), "leak": (1.0, 1.9), "moss_edge": (1.0, 0.137),
    "oil_stain": (0.9, 0.9), "patch_membrane": (1.0, 1.0), "patch_render": (1.2, 1.2), "poster_remains": (0.64, 0.78), "puddle_stain": (1.6, 1.6), "rust_weep": (0.32, 0.957), "sill_runs": (1.5, 1.09),
    "splash_base": (2.0, 0.516), "tar_strip": (2.0, 0.16), "trench_patch": (2.3, 1.3), "tyre_marks": (3.0, 0.69), "gum": (0.9, 0.9), "footprint": (0.149, 0.329),
}
COUNT = dict(bird=4, buffed_paint=2, crack_floor=3, crack_long=3, crack_map=2, hand_grime=2, leak=4, moss_edge=2, oil_stain=3, patch_membrane=2, patch_render=3, poster_remains=3, puddle_stain=3, rust_weep=4,
             sill_runs=2, splash_base=2, tar_strip=2, trench_patch=2, tyre_marks=2, gum=2)


#: Side of a roof paver in the texture `paver_roof`, metres.
SLAB = 0.5


def wall_mark(f: Face, rng, kind, s, z, w=None, h=None, opacity=1.0, anchor="centre", out=0.0, name=None):
    """Mark on a wall. `z` is the top edge for things that run down, the centre otherwise."""
    sw, sh = SIZE.get(kind, (w, h))
    w, h = sw if w is None else w, sh if h is None else h
    zc = z - h / 2 if anchor == "top" else z + h / 2 if anchor == "foot" else z
    if s - w / 2 < 0 or s + w / 2 > f.len or zc - h / 2 < f.z0 or zc + h / 2 > f.z1:
        return False
    if name is None:
        name = f"{kind}_{'abcd'[int(rng.integers(COUNT[kind]))]}"
    f.b.decal(name, f.pt(s, zc, out), f.n, UP, (w, h), opacity, bool(rng.random() < 0.5) if kind in COUNT else False)
    return True


def clear(f: Face, s0, s1, z0, z1):
    return not any(s0 < q[2] and s1 > q[0] and z0 < q[3] and z1 > q[1] for q in f.holes)


def weather_wall(f: Face, soil: float, year: int, rng):
    """Marks of one facade. `soil` is the dirt multiplier of the building, about 0.4 for a fresh coat and 1.4 for neglect."""
    if f.len < 1.2 or f.z1 - f.z0 < 1.2:
        return
    old = year < 1950
    for q in f.fill:
        if not q["sill"]:
            continue
        w = q["s1"] - q["s0"]
        s = (q["s0"] + q["s1"]) / 2
        # Water leaves a sill at its two ends. A few drip hard, most a little, a repainted wall not at all.
        drop, strong = 0.4 + 0.9 * soil * rng.beta(1.4, 2.2), 0.18 + 0.8 * soil * rng.beta(1.3, 2.4)
        below = max([h[3] for h in f.holes if h[0] < q["s1"] and h[2] > q["s0"] and h[3] < q["z0"] - 0.1], default=f.z0)
        drop = min(drop, q["z0"] - 0.05 - below - 0.05)
        if rng.random() < 0.85 * min(soil, 1.1) and drop > 0.3:
            wall_mark(f, rng, "sill_runs", s, q["z0"] - 0.045, w + 0.16, drop, min(1.0, strong), "top")
        if old and rng.random() < 0.05 * soil:  # cracks start at the corner of an opening
            e = q["s1"] + 0.3 if rng.random() < 0.5 else q["s0"] - 0.3
            if clear(f, e - 0.28, e + 0.28, q["z0"] - 1.5, q["z0"] + 0.2):
                wall_mark(f, rng, "crack_long", e, q["z0"] - 0.6, 0.75, 1.5, 0.85)
    for s0, s1, z in f.ledges:  # slab edges drip at their ends, long mouldings wherever a joint has opened
        if s1 - s0 < 3.4:
            if rng.random() < 0.6 * soil:
                h = 0.35 + 0.7 * soil * rng.random()
                if clear(f, s0, s0 + 0.3, z - h, z) and clear(f, s1 - 0.3, s1, z - h, z):
                    wall_mark(f, rng, "sill_runs", (s0 + s1) / 2, z, s1 - s0 + 0.1, h, min(1.0, 0.2 + 0.7 * soil * rng.random()), "top")
            continue
        s = s0 + rng.uniform(0.6, 5.0)
        while s < s1 - 0.5:
            h = 0.4 + 0.9 * soil * rng.random()
            if rng.random() < 0.45 * soil and clear(f, s - 0.25, s + 0.25, z - h, z):
                wall_mark(f, rng, "leak", s, z, 0.3 + 0.35 * rng.random(), h, min(1.0, 0.2 + 0.6 * soil * rng.random()), "top")
            s += rng.uniform(1.8, 6.5)
    # Coping joints let water down the face; some more than others.
    s = 0.8 + rng.random() * 2
    while s < f.len - 0.6 and f.z1 > f.top:
        if rng.random() < 0.5 * soil:
            h = 0.7 + 1.2 * rng.random() * min(soil, 1.2)
            if clear(f, s - 0.4, s + 0.4, f.z1 - h, f.z1):
                wall_mark(f, rng, "leak", s, f.z1 - 0.01, 0.5 + 0.6 * rng.random(), h, min(1.0, 0.3 + 0.5 * soil * rng.random()), "top")
        s += 1.6 + 2.6 * rng.random()
    if f.street:
        s = 0.02
        while s + 2.0 < f.len:  # rain splash and rising damp at the foot
            if clear(f, s, s + 2.0, f.base, f.base + 0.45):
                wall_mark(f, rng, "splash_base", s + 1.0, f.base + 0.07, 2.0, 0.36 + 0.2 * rng.random(), min(1.0, 0.35 + 0.5 * soil), "foot")
                s += 2.0
            else:
                s += 0.4
        for q in f.fill:
            if q["kind"] == "door" and q["z0"] < f.base + 0.5:
                wall_mark(f, rng, "hand_grime", q["s1"] + 0.22, q["z0"] + 1.15, 0.45, 0.6, min(1.0, 0.4 + 0.4 * soil))
        for _ in range(int(f.len / 13 * soil)):  # what a lane wall collects at arm's height
            kind = ("poster_remains", "buffed_paint", "poster_remains", "crack_map")[int(rng.integers(4))]
            w, h = SIZE[kind]
            s, z = rng.uniform(1, max(1.1, f.len - 1)), f.base + rng.uniform(1.2, 1.9)
            if clear(f, s - w / 2, s + w / 2, z - h / 2, z + h / 2):
                wall_mark(f, rng, kind, s, z)
    if soil > 0.75:  # repairs, one owner's white next to another's
        for _ in range(int(rng.poisson(f.len * (f.z1 - f.z0) / 170 * soil))):
            s, z, k = rng.uniform(1, max(1.1, f.len - 1)), rng.uniform(f.z0 + 1, max(f.z0 + 1.1, f.z1 - 1.5)), 0.7 + rng.random()
            if clear(f, s - 0.6 * k, s + 0.6 * k, z - 0.6 * k, z + 0.6 * k):
                wall_mark(f, rng, "patch_render", s, z, 1.2 * k, 1.2 * k)


def apply(b: Builder, soil: float, year: int):
    """The weathering pass over everything a building function put up."""
    rng = np.random.default_rng([1755, *b.name.encode()])
    if b.kind == "interior":
        for f in b.walls:
            wear_room(f, rng)
        b.walls, b.surfaces = [], []
        return
    for f in b.walls:
        if f.mat == GLASS:
            continue
        own = soil if f.soil is None else f.soil
        weather_wall(f, own, year if f.year is None else f.year, rng)
        for s, z in f.weeps:
            if rng.random() < 0.45 * own:
                rust(f, rng, s, z - 0.02, min(1.0, 0.4 + 0.5 * rng.random() * own))
    for poly, z, kind in b.surfaces:
        weather_roof(b, poly, z, kind, soil, rng)
        if kind == "terrace":
            old_slabs(b, poly, z, soil)
    b.walls, b.surfaces = [], []


def wear_room(f: Face, rng):
    """What people do to a wall: chair backs, trolleys along the skirting, hands beside doors. Water never comes here."""
    if f.len < 1.6 or f.z1 - f.z0 < 2.0:
        return
    s = rng.uniform(0.6, 2.5)
    while s < f.len - 0.8:  # chair backs, 0.7 to 0.86 m up
        w, h = rng.uniform(0.7, 1.5), rng.uniform(0.1, 0.2)
        z = f.z0 + rng.uniform(0.7, 0.86)
        if rng.random() < 0.6 and clear(f, s - w / 2, s + w / 2, z - 0.2, z + 0.2):
            wall_mark(f, rng, "hand_grime", s, z, w, h, rng.uniform(0.25, 0.65))
        s += rng.uniform(1.2, 4.0)
    s = 0.1
    while s + 1.6 < f.len:  # mops and vacuum cleaners
        if rng.random() < 0.7 and clear(f, s, s + 1.6, f.z0, f.z0 + 0.3):
            wall_mark(f, rng, "splash_base", s + 0.8, f.z0 + 0.1, 1.6, rng.uniform(0.06, 0.13), rng.uniform(0.2, 0.45), "foot")
        s += 1.6
    for q in f.holes:  # hands on both jambs of a door
        if q[1] < f.z0 + 0.2 and q[3] > f.z0 + 1.8:
            for e in (q[0] - 0.14, q[2] + 0.14):
                if 0.25 < e < f.len - 0.25:
                    wall_mark(f, rng, "hand_grime", e, f.z0 + rng.uniform(1.0, 1.15), 0.3, 0.42, rng.uniform(0.4, 0.8))


def rust(f: Face, rng, s, z, strength=0.8):
    """Weep below a steel fixing."""
    wall_mark(f, rng, "rust_weep", s, z, 0.18 + 0.12 * rng.random(), 0.45 + 0.5 * rng.random(), strength, "top")


def floor_mark(b: Builder, rng, kind, x, y, z, w=None, h=None, yaw=None, opacity=1.0, name=None):
    sw, sh = SIZE.get(kind, (w, h))
    w, h = sw if w is None else w, sh if h is None else h
    a = np.radians(rng.uniform(0, 360) if yaw is None else yaw)
    b.decal(name or f"{kind}_{'abcd'[int(rng.integers(COUNT[kind]))]}", (x, y, z), UP, (-np.sin(a), np.cos(a), 0), (w, h), opacity, bool(rng.random() < 0.5) if name is None else False)


def slab_grid(b: Builder, area, z):
    """(turn, offset) of the paving on a terrace: slab k lies at turn.T @ ((k + 0.5) * SLAB - offset). None without paving."""
    F, P, _, T, *_, M = b.finest().arrays()
    at = P[F].mean(1)
    k = np.nonzero((M[F[:, 0]] == MAT["paver_roof"]) & (np.abs(at[:, 2] - z) < 0.12))[0]
    k = k[shapely.contains_xy(area.buffer(0.3), at[k, 0], at[k, 1])]
    if not len(k):
        return None
    p, t = P[F[k], :2].astype(float), T[F[k]].astype(float)
    e, f = p[:, 1:] - p[:, :1], t[:, 1:] - t[:, :1]
    big = int(np.argmax(np.abs(np.linalg.det(e))))
    turn = np.linalg.solve(e[big], f[big]).T
    return turn, t[big, 0] - turn @ p[big, 0]


def old_slabs(b: Builder, area, z, soil):
    """Fifty years of one terrace: slabs replaced with paler ones, slabs a dropped bottle cracked, weeds in the joints."""
    grid = slab_grid(b, area, z)
    if grid is None:
        return
    turn, offset = grid
    yaw = float(np.degrees(np.arctan2(turn[0, 1], turn[0, 0])))
    rng = np.random.default_rng([1768, int(abs(area.bounds[0]) * 10), int(abs(area.bounds[1]) * 10)])
    x0, y0, x1, y1 = area.bounds
    inner = area.buffer(-0.45)
    for kind, per in (("new", 45.0), ("crack", 30.0 / soil), ("weed", 22.0 / soil)):
        for _ in range(int(rng.poisson(area.area / per))):
            cell = np.floor((turn @ (rng.uniform(x0, x1), rng.uniform(y0, y1)) + offset) / SLAB)
            x, y = turn.T @ ((cell + (0.5, 1.0 if kind == "weed" else 0.5)) * SLAB - offset)
            if not inner.contains(shapely.Point(x, y)):
                continue
            quarter = 90.0 * int(rng.integers(4))
            if kind == "new":
                floor_mark(b, rng, "patch_membrane", x, y, z + 0.004, SLAB - 0.012, SLAB - 0.012, yaw + quarter, rng.uniform(0.35, 0.7))
            elif kind == "crack":
                floor_mark(b, rng, "crack_floor", x, y, z + 0.004, 0.2, SLAB - 0.03, yaw + quarter + float(rng.normal() * 9), 1.0)
            else:
                floor_mark(b, rng, "moss_edge", x, y, z + 0.005, SLAB * int(rng.integers(1, 3)), 0.05, yaw, rng.uniform(0.6, 1.0))


def weather_roof(b: Builder, clear_area, z, kind, soil, rng, start=0):
    """Rings at outlets, patches at old leaks, tar at the turn-ups, birds under aerials. `start`: first instance that belongs to this roof."""
    x0, y0, x1, y1 = clear_area.bounds
    on = lambda x, y, r=0.3: clear_area.buffer(-r).contains(shapely.Point(x, y))
    soft = kind in ("membrane", "felt", "gravel")
    top = z + (0.056 if kind == "gravel" else 0.003)
    for i in b.instances[start:]:
        x, y, zi = i["pos"]
        if abs(zi - z) > 0.4 or not on(x, y, 0.5):
            continue
        if i["prop"] == "roof_drain":
            floor_mark(b, rng, "puddle_stain", x, y, z + 0.004, 2.0 + rng.random(), 1.6 + rng.random(), opacity=min(1, 0.5 + 0.4 * soil))
        elif i["prop"] in ("yagi", "tank_round", "dish") and rng.random() < 0.8:
            for _ in range(int(rng.integers(1, 4))):
                floor_mark(b, rng, "bird", x + rng.normal() * 0.35, y + rng.normal() * 0.35, top, opacity=0.9)
        elif soft and kind != "gravel" and i["prop"] in ("vent_pipe", "cowl", "roof_fan") and rng.random() < 0.5 * soil:
            floor_mark(b, rng, "patch_membrane", x + rng.normal() * 0.1, y + rng.normal() * 0.1, z + 0.003, 1.0 + 0.5 * rng.random(), 1.0 + 0.5 * rng.random(), yaw=float(rng.normal() * 6))
    area = clear_area.area
    if kind in ("membrane", "felt"):
        for _ in range(int(rng.poisson(area / 55 * soil))):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if on(x, y, 0.8):
                floor_mark(b, rng, "patch_membrane", x, y, z + 0.003, 0.7 + 1.1 * rng.random(), 0.6 + rng.random(), yaw=float(rng.normal() * 5 + 90 * rng.integers(2)))
    if kind in ("screed", "tile", "terrace"):
        for _ in range(int(rng.poisson(area / 70 * soil))):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if on(x, y, 1.2):
                floor_mark(b, rng, "crack_floor" if rng.random() < 0.6 else "puddle_stain", x, y, z + 0.004, opacity=0.8)
    if kind != "gravel":  # the foot of a wall that faces north never dries
        ring = shapely.geometry.polygon.orient(clear_area, 1.0).exterior
        c = np.asarray(ring.coords)
        for p, q in zip(c[:-1], c[1:]):
            L = np.linalg.norm(q - p)
            d = (q - p) / max(L, 1e-9)
            if d[0] > 0.8:  # south edge of the roof, shaded by its own parapet
                for s in np.arange(0.6, L - 0.5, 1.0):
                    if rng.random() < 0.55 * soil:
                        o = p + d * s
                        floor_mark(b, rng, "moss_edge", o[0], o[1] + 0.14, z + 0.006, 1.0, 0.12 + 0.08 * rng.random(), yaw=0.0, opacity=0.9)


def sign(f: Face, name, s, z, w, h, plate=0.004, mat=DARK):
    """Printed sign on a thin plate."""
    f.block(s - w / 2, s + w / 2, z - h / 2, z + h / 2, 0, plate, mat, 0, "k", lods=(0, 1), chart=False, col=False)
    f.b.decal(name, f.pt(s, z, plate), f.n, UP, (w, h), 1.0, False)


def weather_street(b: Builder, rng, gz, road):
    """Oil below parked cars, old trenches, gum where people wait."""
    for i in b.instances:
        x, y, z = i["pos"]
        if i["prop"].startswith("car"):
            floor_mark(b, rng, "oil_stain", x + rng.normal() * 0.4, y + rng.normal() * 0.2, z + 0.006, opacity=0.75)
        elif i["prop"] in ("bench", "bin_wheelie") and rng.random() < 0.7:
            floor_mark(b, rng, "gum", x + rng.normal() * 0.4, y + rng.normal() * 0.4, z + 0.004, opacity=0.8)
    for x0, x1, y in ((386, 540, 332.0), (386, 540, 347.6), (386, 540, 190.6)):
        for _ in range(7):
            x = rng.uniform(x0, x1)
            floor_mark(b, rng, ("crack_floor", "tyre_marks", "trench_patch", "oil_stain")[int(rng.integers(4))], x, y + rng.normal() * 0.8, road(x, y) + 0.005, yaw=float(rng.normal() * 4 + (90 if rng.random() < 0.3 else 0)))
    for x, y in ((394, 328.0), (433, 328.6), (462, 328.0), (505, 327.8), (425.8, 300), (425.6, 262), (436, 264.2), (470.4, 300)):
        floor_mark(b, rng, "gum", x, y, gz(x, y) + 0.004, opacity=0.7)
