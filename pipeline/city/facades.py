"""Facade compositions. Each belongs to a period; the buildings choose bays, rhythm and what their people did to them."""
from __future__ import annotations

import numpy as np

from . import kit
from .house import House, bays
from .kit import ALU, DARK, ENAMEL, GALV, OAK, PRECAST, STONE, WHITE

CORNICE = [(0, 0), (0.10, 0.0), (0.12, 0.10), (0.24, 0.16), (0.24, 0.24), (0.30, 0.28), (0.30, 0.34), (0, 0.38)]
STRING = [(0, 0), (0.05, 0.0), (0.08, 0.05), (0.08, 0.14), (0, 0.17)]
SLABBAND = [(0, 0), (0.04, 0), (0.04, 0.2), (0, 0.2)]


def household(h: House, k: int, i: int):
    """Everyone who lives behind bay i on floor k: a stable random source and how they keep their shutters."""
    rng = np.random.default_rng([sum(h.r.id.encode()), k, i])
    away = rng.random() < 0.22
    return rng, (0.98 if away else float(rng.choice([0.0, 0.0, 0.0, 0.18, 0.35, 0.5, 0.75])))


def shopfronts(h, f, units, base=0.0, sign=True, stall=0.45, awnings=(), closed=(), door_kind="shop"):
    """Shops along the street: (s0, s1) units with stall riser, glazing, recessed door, fascia and blinds."""
    z = f.base + 0.12
    top = h.r.level(1) - 0.75
    for n, (s0, s1) in enumerate(units):
        w = s1 - s0
        door = 1.0
        gw = w - door - 0.55
        shut = n in closed
        f.opening(s0 + 0.15 + gw / 2, z + stall, gw, top - z - stall, "garage" if shut else "shop", 0.12, blind=1.0 if shut else None, sill=False, frame=DARK if n % 2 else ALU, col=kit.GLASS)
        f.opening(s1 - 0.12 - door / 2, z, door, min(2.35, top - z), "garage" if shut else "shop", 0.35 if not shut else 0.12, blind=1.0 if shut else None, sill=False, frame=DARK if n % 2 else ALU)
        if sign:
            with h.b.element():
                f.block(s0 + 0.1, s1 - 0.1, top + 0.10, top + 0.55, 0, 0.09, (ENAMEL, kit.COLOUR, OAK, ENAMEL)[n % 4], 0.01, "k", lods=(0, 1, 2))
                k = int(w * 1.6)
                f.blocks(s0 + 0.6 + np.arange(k) * 0.22, s0 + 0.6 + np.arange(k) * 0.22 + 0.14, top + 0.24, top + 0.42, 0.09, 0.105, DARK if n % 4 != 1 else WHITE, 0.003, "k", lods=(0,), chart=False, col=False)
        if n in awnings:
            f.awning(s0 + 0.1, s1 - 0.1, top + 0.08, 1.35, 0.5, tone=(0.13 + n * 0.29) % 1)
        f.prop("lamp_bulkhead", s1 - 0.12 - door / 2, top + 0.62)


def street_services(h, f, pipes=(), meters=(), cable_z=None, number=True):
    """What hangs on every real street wall."""
    for s in pipes:
        f.downpipe(s, f.base, f.top - 0.1)
    for s in meters:
        f.prop("meter_box", s, f.base + 0.55)
        f.cable([(s, f.base + 1.17), (s, h.r.level(1) - 0.35)], 0.012, 0, kit.PLASTIC)
    if cable_z is not None:
        L = f.len
        f.cable([(0.05, cable_z), (L * 0.42, cable_z + 0.03), (L * 0.42, cable_z + 0.2), (L - 0.05, cable_z + 0.17)], 0.009)
        f.cable([(0.05, cable_z - 0.05), (L - 0.05, cable_z - 0.02)], 0.006)
        f.block(L * 0.42 - 0.09, L * 0.42 + 0.09, cable_z - 0.12, cable_z + 0.1, 0, 0.08, kit.PLASTIC, 0.008, "k", lods=(0, 1), chart=False)


def lane_front(h, f, doors=(), vents=(), windows=(), meters=(), dado=None, conduit=True):
    """Ground floor on a lane: service doors, gratings, meters, a washable dado and the pipes that nobody hid."""
    z, top = f.base + 0.08, h.r.level(1)
    for s in doors:
        f.opening(s, z, 0.95, 2.15, "door", 0.18, sill=False, frame=(GALV, DARK, OAK)[int(s) % 3])
        f.prop("lamp_bulkhead", s, z + 2.4)
        h.b.decal(f"number_{(2, 5, 8, 11, 14, 17, 23, 38, 40)[int(s * 7) % 9]}", f.pt(s + 0.75, z + 1.9, 0.004), f.n, kit.UP, (0.14, 0.12))
    for s in windows:
        f.opening(s, z + 1.7, 1.0, 0.8, "casement", 0.16, frame=WHITE)
        f.blocks(s - 0.42 + np.arange(7) * 0.14, s - 0.408 + np.arange(7) * 0.14, z + 1.68, z + 2.52, -0.03, -0.018, DARK, 0, "tb", lods=(0, 1), chart=False)
    for s in vents:
        f.opening(s, z + 0.35, 0.7, 0.45, "louvre", 0.1, sill=False, frame=GALV)
    for s in meters:
        f.prop("meter_box", s, z + 0.7)
        f.cable([(s, z + 1.32), (s, top - 0.4)], 0.013, 0, kit.PLASTIC)
    if dado:
        edges = sorted([(q[0] - 0.02, q[2] + 0.02) for q in f.holes if q[1] < z + dado] + [(-1.0, 0.0), (f.len, f.len + 1)])
        for (_, a), (c, _) in zip(edges[:-1], edges[1:]):
            if c - a > 0.1:
                f.block(a, c, f.base - 0.3, z + dado, 0, 0.022, STONE, 0.004, "kb", lods=(0, 1))
    if conduit:
        L = f.len
        f.cable([(0.1, top - 0.55), (L - 0.1, top - 0.5)], 0.014, 0.012, kit.PLASTIC)
        f.cable([(0.1, top - 0.68), (L * 0.6, top - 0.64), (L * 0.6, z + 1.9)], 0.008)
        kit.g.tube(h.b, [f.pt(0.6, top - 0.8, 0.06), f.pt(L * 0.8, top - 0.86, 0.06), f.pt(L * 0.8, f.base, 0.06)], 0.03, kit.PLASTIC, bend=0.1, lods=(0, 1))


def masonry(h, f, bay=3.0, w=1.05, tall=2.2, first=1, balcony=(), run=(), surround=0.13, cornice=True, strings=True, frame=WHITE, blinds=True, lines=(), quoins=(), kind="transom", depth=0.24):
    """Load-bearing wall, 1900 to 1940: tall openings on a strict bay, stone trim, iron balconies.

    balcony: bay numbers with single balconies; run: floors with one balcony across all bays; lines: floors with washing outside.
    """
    r, b = h.r, h.b
    C = bays(f.len, bay)
    lv = h.levels(f, first)
    for k in lv:
        z = r.level(k)
        room = r.level(k + 1) - z
        for i, s in enumerate(C):
            rng, shut = household(h, k, i)
            door = k > 0 and i in balcony or k in run
            hh = min(tall + (0.35 if door else -0.45), room - 0.45)
            f.opening(s, z + (0.02 if door else 0.85), w, hh if door else min(tall - 0.6, room - 1.2), "french" if door else kind, depth, blind=shut if blinds else None, sill=not door, frame=frame, surround=surround)
            if k > 0 and i in balcony and k not in run:
                f.balcony(s - w / 2 - 0.32, s + w / 2 + 0.32, z, 0.62 if r.year < 1935 else 0.8, "balusters", STONE, 0.13, DARK, 1.0)
                balcony_life(h, f, s - w / 2 - 0.2, s + w / 2 + 0.2, z, 0.62, rng)
            elif not door and rng.random() < 0.2:
                f.condenser(min(s + w / 2 + 0.55, f.len - 0.6), z + 0.35, "ac_small" if rng.random() < 0.6 else "ac_old")
        if k in run:
            f.balcony(C[0] - w, C[-1] + w, z, 0.95, "balusters", STONE, 0.14, DARK, 1.0, dividers=[(C[j] + C[j + 1]) / 2 for j in range(1, len(C) - 1, 2)])
            for i, s in enumerate(C):
                balcony_life(h, f, s - 0.6, s + 0.6, z, 0.95, household(h, k, i)[0])
        if k in lines:
            for i, s in enumerate(C):
                if i not in balcony and household(h, k, i)[0].random() < 0.75:
                    window_line(h, f, s, z + 0.72, w + 0.7, seed=k * 10 + i)
    if strings and f.street and first <= 1:
        f.band(r.level(1) - 0.2, STRING, STONE)
    if cornice and f.street:
        f.band(f.top - 0.36, CORNICE, STONE, ends=0.0)
    for e in () if b.far else quoins:  # raised corner stones, long and short
        n = int((f.top - 0.4 - f.base) / 0.36)
        zz = f.base + np.arange(n) * 0.36
        ln = np.where(np.arange(n) % 2 == 0, 0.55, 0.36)
        if e == 0:
            f.blocks(0 * ln, ln, zz + 0.012, zz + 0.348, 0, 0.035, STONE, 0.008, "k")
        else:
            f.blocks(f.len - ln, 0 * ln + f.len, zz + 0.012, zz + 0.348, 0, 0.035, STONE, 0.008, "k")
    return C


def window_line(h, f, s, z, w, seed=0):
    """Lisbon washing line: two iron arms under the window and three wires."""
    b = h.b
    for q in (s - w / 2, s + w / 2):
        kit.g.tube(b, [f.pt(q, z, 0), f.pt(q, z + 0.02, 0.48)], 0.008, GALV, lods=(0, 1), col=False)
        kit.g.tube(b, [f.pt(q, z - 0.25, 0), f.pt(q, z, 0.3)], 0.006, GALV, lods=(0,), col=False)
    for i, o in enumerate((0.2, 0.33, 0.46)):
        kit.washing(b, f.pt(s - w / 2, z + 0.015, o), f.pt(s + w / 2, z + 0.015, o), (0.85, 0.5, 0.2)[i], 0.02, seed=seed + i)


def balcony_life(h, f, s0, s1, z, depth, rng):
    """One or two things a balcony really holds."""
    c = rng.random()
    if c < 0.35:
        for i in range(int(rng.integers(1, 4))):
            f.prop(("pot_geranium", "pot_agave", "pot_geranium")[i], s0 + 0.12 + i * 0.3, z, depth - 0.22, yaw=float(rng.uniform(0, 360)), scale=float(rng.uniform(0.75, 1.0)))
    elif c < 0.5 and depth > 0.75:
        f.prop("chair_plastic", s0 + 0.35, z, depth * 0.45, yaw=float(rng.uniform(140, 220)))
    elif c < 0.62:
        kit.washing(h.b, f.pt(s0 - 0.05, z + 1.02, depth - 0.06), f.pt(s1 + 0.05, z + 1.02, depth - 0.06), 0.8, 0.0, seed=int(rng.integers(999)))
    elif c < 0.72 and depth > 0.75:
        f.prop("ac_small", s1 - 0.45, z + 0.02, 0.05)
    elif c < 0.78:
        f.prop("dish", s0 + 0.1, z + 0.75, depth - 0.02)
    elif c < 0.86 and depth > 0.75:
        f.prop(("gas_bottle", "bucket", "crate")[int(rng.integers(3))], s1 - 0.25, z, 0.3)


def loggias(h, f, width=3.1, bay=5.08, depth=1.35, first=1, enclosed=0.3, guard="half", side=0.95, sideh=1.15):
    """Post-war slab: one deep loggia and one window per flat, some of the loggias glazed in by their owners."""
    r, b = h.r, h.b
    C = bays(f.len, bay, 0.0)
    out = []
    for k in h.levels(f, first):
        z = r.level(k)
        room = r.level(k + 1) - z
        for i, c in enumerate(C):
            rng, shut = household(h, k, i)
            m = 1 if i % 2 else -1  # mirrored plans, paired wet walls
            s = c + m * (bay - width - 0.55) / 2
            q = c - m * (width / 2 + 0.28)
            if not f.opening(s, z + 0.02, width, room - 0.32, "void", depth, sill=False):
                continue
            hole = f.holes[-1]
            f.opening(q, z + 1.0, side, sideh, "casement", 0.16, blind=shut, frame=WHITE)
            out.append((k, i, s, z, room, rng, shut, hole))
    yaw = f.d
    for k, i, s, z, room, rng, shut, (s0, low, s1, high, deep) in out:
        back = kit.Face(b, f.pt(s0, 0, -deep)[:2], f.pt(s1, 0, -deep)[:2], low, high, h.mat, h.tone)
        back.floors = f.floors
        back.opening(width * 0.36, z + 0.06, 1.75, 2.1, "slide", 0.08, blind=shut, sill=False, frame=ALU)
        back.opening(width * 0.84, z + 0.98, 0.62, 1.15, "casement", 0.08, blind=None, frame=ALU)
        back.close(arris=0.0)
        if rng.random() < enclosed:  # marquise: aluminium glazing over a solid breast
            f.block(s0, s1, z + 0.02, z + 0.95, -0.14, -0.04, h.mat, 0.006, "blr")
            n = 4
            w = width / n
            o = f.pt(s0 + np.arange(n) * w, np.full(n, z + 0.95), np.where(np.arange(n) % 2, -0.06, -0.09))
            kit.g.ring_frame(b, o, yaw, w, room - 1.25, [(0, 0), (0.05, 0)] if b.units else [(0, -0.03), (0, 0), (0.04, 0), (0.04, -0.02)], ALU, lods=(0, 1) if b.coarse_ships else (0,))
            kit.g.panes(b, o - f.n * 0.015, yaw, w, room - 1.25, kit.GLASS)
        else:
            breast = 0.55 if guard == "half" else 1.0
            with b.element():
                f.block(s0, s1, z + 0.02, z + breast, -0.12, -0.02, PRECAST if guard == "half" else h.mat, 0.008, "blr")
            if guard == "half":
                kit.g.tube(b, [f.pt(s0, z + 1.05, -0.07), f.pt(s1, z + 1.05, -0.07)], 0.021, WHITE)
                kit.g.tube(b, [f.pt(s0, z + 0.8, -0.07), f.pt(s1, z + 0.8, -0.07)], 0.014, WHITE, lods=(0, 1))
            if rng.random() < 0.6:
                for j, o in enumerate((0.35, 0.55)):
                    kit.washing(b, f.pt(s0 + 0.02, z + 2.15, -o), f.pt(s1 - 0.02, z + 2.15, -o), 0.65, 0.03, seed=k * 50 + i * 3 + j)
            things = ("chair_plastic", "pot_agave", "gas_bottle", "crate", "pot_lemon", "broom", "bucket", "ac_small", "table_round", "bike")
            for j in range(int(rng.integers(1, 4))):
                name = things[int(rng.integers(len(things)))]
                f.prop(name, s0 + 0.35 + j * (width - 0.7) / 3, z + 0.02, -depth + (0.02 if name in ("ac_small", "broom") else 0.4), yaw=0 if name in ("ac_small", "broom", "bike") else float(rng.uniform(0, 360)))
    return C


def sunscreen(h, f, first=1, s0=0.0, s1=None, step=0.92, depth=0.62, sills=2, mat=PRECAST):
    """Concrete egg-crate brise-soleil in front of a recessed glass wall. Fins stop short of the slabs with a shadow gap."""
    r = h.r
    s1 = f.len if s1 is None else s1
    n = int(round((s1 - s0) / step))
    S = np.linspace(s0 + 0.05, s1 - 0.05, n + 1)
    lv = h.levels(f, first)
    zz = np.array([r.level(k) for k in lv])
    hh = r.fh
    with h.b.element():
        f.blocks(s0, s1, np.append(zz, zz[-1] + hh) - 0.09, np.append(zz, zz[-1] + hh) + 0.05, 0, depth, mat, 0.012, "k")
    for k, z in zip(lv, zz):
        f.blocks(S - 0.045, S + 0.045, z + 0.07, z + hh - 0.11, 0.1, depth - 0.05, mat, 0.012, "")
        for j in range(0 if h.b.far else sills):
            zq = z + hh * (0.62 + 0.18 * j)
            f.blocks(S[:-1] + 0.045, S[1:] - 0.045, zq - 0.03, zq + 0.03, 0.22, depth - 0.1, mat, 0.008, "lr", lods=(0, 1))
        m = max(1, int((s1 - s0) / 2.76))
        for i in range(m):
            _, shut = household(h, k, i)
            w = (s1 - s0) / m
            f.opening(s0 + (i + 0.5) * w, z + 0.75, w - 0.26, hh - 1.15, "slide", 0.1, blind=shut if shut < 0.9 else 0.5, frame=ALU)
