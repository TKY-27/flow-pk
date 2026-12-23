"""What carries a runner across the streets outside the slice: arches, bridges, stair towers, stations, car park decks, helipad.

Every row of structures.tbl that the slice does not build itself gets its geometry here, in the place and at the level the
traversal graph was tested with. `NOT_BUILT` lists the rows that have none.
"""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, Builder, rotz

from . import kit
from .infra import evacuation_stair, gz
from .kit import DARK, DECK, ENAMEL, GALV, GLASS, MEMBRANE, PRECAST, RAW, RENDER, RUST, SCREED, STONE, WARM, WHITE
from .plan import Building, load
from .q14 import escape_stair, grate
from .traverse import Node, structures

SLICE_BUILT = {"E7", "G1", "B3", "B13", "B14", "B6", "F4", "F7", "F8", "F9", "F10", "F11", "F19", "S1", "S2"}
#: Interiors of the hotel are planned, not made. The harbour rows stand in the chunk `mole_harbour`.
NOT_BUILT = {"F13"}
GALLERY = {"B1", "B2", "B4", "B5", "B9", "B11", "B15", "B17", "B18", "B19", "B21", "B23", "B25", "B36", "B41"}
TRUSS = {"B12", "B16", "B22", "B24", "B26", "B27", "B28", "B30", "B33", "B38"}


def tilt(slope):
    a = np.arctan(slope)
    return np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])


def arch(b: Builder, L, W, lo, hi, lands):
    """Two houses propped against each other: a segmental arch in render over stone, its back paved to walk on."""
    h, n = W / 2, 14
    rise = min(0.3 * L, 2.6)
    spring = lo - rise - 0.5
    r = (L * L / 4 + rise * rise) / (2 * rise)
    x = np.linspace(0, L, n + 1)
    under = spring + np.sqrt(np.maximum(r * r - (x - L / 2) ** 2, 0)) - (r - rise)
    top = lo + (hi - lo) * x / L
    steps = (hi - lo) / L > 0.36
    brim = 0.28 if not steps else 0.45
    with b.element():
        for s in (-1, 1):  # spandrels
            c = b.chart(L, top.max() + brim - under.min())
            P = np.concatenate([np.column_stack([x, 0 * x + s * h, under]), np.column_stack([x, 0 * x + s * h, top + brim])])
            uv = np.column_stack([P[:, 0], P[:, 2] - under.min()])
            k = np.arange(n)
            F = np.concatenate([np.stack([k, k + 1, k + n + 2], 1), np.stack([k, k + n + 2, k + n + 1], 1)])
            b.put(P, (0, s, 0), uv, F, WARM, (0, 1, 2), c, uv)
            b.hit(P, F, WARM)
            # Voussoirs stand a finger proud of the render.
            ring = np.column_stack([x, 0 * x + s * (h + 0.015), under])
            up = np.column_stack([x, 0 * x + s * (h + 0.015), under + 0.38])
            b.put(np.concatenate([ring, up]), (0, s, 0), np.concatenate([np.column_stack([x, 0 * x]), np.column_stack([x, 0 * x + 0.38])]), F, STONE, (0, 1))
        c = b.chart(L * 1.2, W)
        arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(under)))])
        nn = np.column_stack([(x - L / 2) / r, 0 * x, np.sqrt(np.maximum(1 - ((x - L / 2) / r) ** 2, 0))]) * -1
        P = np.concatenate([np.column_stack([x, 0 * x - h, under]), np.column_stack([x, 0 * x + h, under])])
        uv = np.concatenate([np.column_stack([arc, 0 * x]), np.column_stack([arc, 0 * x + W])])
        b.put(P, np.concatenate([nn, nn]), uv, F, WARM, (0, 1, 2), c, uv)
        b.hit(P, F, WARM)
        for s in (-1, 1):  # low brim either side of the path
            g.beam(b, (0, s * (h - 0.13), lo + brim / 2), (L, s * (h - 0.13), hi + brim / 2), 0.26, brim, WARM, 0.012)
            g.beam(b, (0, s * (h - 0.13), lo + brim + 0.02), (L, s * (h - 0.13), hi + brim + 0.02), 0.32, 0.05, STONE, 0.01)
    if steps:
        k = max(2, int(round((hi - lo) / 0.19)))
        with b.at(0, -h + 0.26, lo):
            g.stairs(b, k, (hi - lo) / k, L / (k - 1), W - 0.52, STONE, lands=lands)
    else:
        c = b.chart(L, W)
        P = np.array([(0, -h + 0.2, lo), (L, -h + 0.2, hi), (L, h - 0.2, hi), (0, h - 0.2, lo)])
        b.put(P, (0, 0, 1), P[:, :2], [(0, 1, 2), (0, 2, 3)], STONE, (0, 1, 2), c, P[:, :2] + (0, h))
        b.hit(P, [(0, 1, 2), (0, 2, 3)], STONE)


def gallery(b: Builder, L, W, mat, glazed=True, deep=2.9):
    """Closed passage between two buildings. The way over is its roof: white membrane between low metal edges."""
    h = W / 2
    with b.element():
        g.slab(b, kit.box(-0.1, -h, L + 0.1, h), -0.16, 0.0, MEMBRANE, side=ENAMEL, under=PRECAST, cell=2.0)
        g.slab(b, kit.box(-0.1, -h, L + 0.1, h), -deep, -deep + 0.22, PRECAST, cell=2.0)
        for s in (-1, 1):
            g.beam(b, (-0.1, s * (h - 0.05), 0.06), (L + 0.1, s * (h - 0.05), 0.06), 0.12, 0.14, ENAMEL, 0.008)
            g.beam(b, (-0.1, s * (h - 0.1), -deep - 0.2), (L + 0.1, s * (h - 0.1), -deep - 0.2), 0.2, 0.42, DARK, 0.006)
        for p, q in (((0, -h + 0.02), (L, -h + 0.02)), ((L, h - 0.02), (0, h - 0.02))):
            f = kit.Face(b, p, q, -deep + 0.2, -0.14, mat)
            f.floors = [-deep, 0.0]
            n = max(2, int(L / 2.6))
            for i in range(n):
                f.opening((i + 0.5) * L / n, -deep + (0.35 if glazed else 1.3), L / n - (0.16 if glazed else 1.0), deep - (0.75 if glazed else 1.8), "fix", 0.1, sill=False, frame=DARK if glazed else WHITE)
            f.close(arris=0)
        q = np.arange(0.5, L, 2.4)  # membrane laps
        g.boxes(b, np.column_stack([q, 0 * q, 0 * q + 0.0015]), (0.04, h - 0.12, 0.0015), MEMBRANE, 0, "b", lods=(0,), col=False, chart=False)


def open_deck(b: Builder, L, W, rail="glass"):
    """Steel trough bridge with a boarded deck, as the cooperative has in the slice."""
    h = W / 2
    with b.element():
        for s in (-1, 1):
            g.beam(b, (-0.1, s * (h - 0.15), -0.3), (L + 0.1, s * (h - 0.15), -0.3), 0.2, 0.55, WHITE, 0.008)
        q = np.arange(0.6, L, 2.2)
        g.boxes(b, np.column_stack([q, 0 * q, 0 * q - 0.2]), (0.05, h - 0.2, 0.1), WHITE, 0, lods=(0, 1), chart=False)
        q = np.arange(-0.03, L + 0.05, 0.147)
        g.boxes(b, np.column_stack([q, 0 * q, 0 * q - 0.016]), (0.068, h - 0.1, 0.016), DECK, 0, lods=(0,), el=b.rng.random(len(q)), chart=False, col=False)
        g.slab(b, kit.box(-0.1, -h + 0.1, L + 0.1, h - 0.1), -0.05, -0.002, DECK, cell=2.0, bevel=0.002, lods=(1, 2))
        for s in (-1, 1):
            g.railing(b, [(0.3, s * (h - 0.12), 0), (L - 0.3, s * (h - 0.12), 0)], 1.1, rail, WHITE, plates=False)


def truss(b: Builder, L, W, pipes=2, mat=GALV):
    """Pipe bridge: two lattice girders with the mains slung between them and a grating for the fitter on top."""
    h, d, n = W / 2, 1.5, max(3, int(L / 1.7))
    x = np.linspace(0, L, n + 1)
    with b.element():
        for s in (-1, 1):
            y = s * (h - 0.08)
            for z in (-0.12, -d):
                g.beam(b, (-0.1, y, z), (L + 0.1, y, z), 0.12, 0.12, mat, 0.003)
            for i in range(n):
                a, c = (-d, -0.12) if i % 2 else (-0.12, -d)
                g.beam(b, (x[i], y, a), (x[i + 1], y, c), 0.07, 0.07, mat, 0, lods=(0, 1, 2), chart=False)
                g.beam(b, (x[i], y, -d), (x[i], y, -0.12), 0.05, 0.05, mat, 0, lods=(0, 1), chart=False)
        for q in x[::2]:
            g.beam(b, (q, -h, -d), (q, h, -d), 0.08, 0.1, mat, 0, lods=(0, 1), chart=False)
        for i in range(pipes):
            y = (i + 0.5) / pipes * (W - 0.7) - (W - 0.7) / 2
            r = min(0.34, W / pipes * 0.3)
            g.tube(b, [(-0.3, y, -d + r + 0.06), (L + 0.3, y, -d + r + 0.06)], r, ENAMEL if i % 2 else GALV)
        for i in range(n):
            grate(b, x[i] - (0.15 if i == 0 else 0), -h + 0.1, x[i + 1] + (0.15 if i == n - 1 else 0), h - 0.1, 0.0)
        g.railing(b, [(0.2, h - 0.08, 0), (L - 0.2, h - 0.08, 0)], 1.05, "bars", mat, plates=False)


def across(b: Builder, n: Node):
    """A span between two houses, in its own frame: x runs from the lower roof to the higher one."""
    (px, py), (qx, qy) = n.line
    L = float(np.hypot(qx - px, qy - py))
    if L < 0.6:
        return  # the houses touch
    W = n.poly.area / (L + 0.1)
    slope = (n.hi - n.lo) / L
    px, py, L = px - (qx - px) / L * 0.08, py - (qy - py) / L * 0.08, L + 0.16  # it beds into both walls
    with b.at(px, py, 0.004, np.degrees(np.arctan2(qy - py, qx - px))):
        if n.id[0] == "A":
            return arch(b, L, W, n.lo, n.hi, n.high - n.hi < 0.6)
        flat = L * np.hypot(1, slope)
        with b.at(0, 0, n.lo, R=tilt(slope)):
            if n.id in GALLERY:
                old = n.id in ("B2", "B9", "B15", "B41")
                gallery(b, flat, W, RENDER if old else ENAMEL, not old, 2.9)
            elif n.id in TRUSS:
                truss(b, flat, W)
            else:
                open_deck(b, flat, W)


def stair_tower(b: Builder, n: Node, mat=GALV, turn=False):
    """Escape stair filling the row's rectangle, flights along its longer side, six metres at most and not steeper than 32
    degrees. The top landing lies at the south or west end; with `turn` at the other one, and open towards it."""
    x0, y0, x1, y1 = n.poly.bounds
    wide = x1 - x0 > y1 - y0
    L, W = (min(x1 - x0, 6.0), y1 - y0) if wide else (min(y1 - y0, 6.0), x1 - x0)
    c, yaw = np.array([(x0 + x1) / 2, (y0 + y1) / 2, 0]), 90 * wide + 180 * turn
    foot = c + rotz(yaw) @ (-W / 4, -L / 2 + 0.85, 0)
    z0 = n.lo if any(r.poly.contains(n.poly) for r in load()) else gz(*foot[:2], False)  # one that stands on a roof starts there
    k = max(1, int(round((n.hi - z0) / 3.4)), int(np.ceil((n.hi - z0) / (1.25 * (L - 1.7)))))
    with b.at(*c, yaw):
        escape_stair(b, -W / 2, -L / 2, W / 2, L / 2, z0, [z0 + (n.hi - z0) * (i + 1) / k for i in range(k)], mat, ways=((n.hi, "s"),) if turn else ())


def station(b: Builder, canopy: Node, entrance: Node, top):
    """Two side platforms beside the deck, a white folded canopy on Y columns, and a glazed stair tower from the pavement."""
    x0, y0, x1, y1 = canopy.poly.bounds
    z = canopy.lo
    xs = np.arange(x0 + 4, x1, 8.0)
    for s, (a, c) in ((-1, (y0 + 0.4, 335.4)), (1, (344.6, y1 - 0.4))):
        with b.element():
            g.slab(b, kit.box(x0, a, x1, c), top - 0.5, top, PRECAST, cell=2.0)
            edge = a + 0.12 if s < 0 else c - 0.12
            way = [(x0, edge, top), (x1, edge, top)]
            if s < 0:  # the entrance opens through the guard
                e0, _, e1, _ = entrance.poly.bounds
                g.railing(b, [way[0], (e0, edge, top)], 1.1, "glass", WHITE, plates=False)
                g.railing(b, [(e1, edge, top), way[1]], 1.1, "glass", WHITE, plates=False)
            else:
                g.railing(b, way, 1.1, "glass", WHITE, plates=False)
        for x in xs:
            y = (a + c) / 2
            with b.element():
                g.box(b, x - 0.3, y - 0.3, gz(x, y) - 0.3, x + 0.3, y + 0.3, top - 0.5, RAW, 0.03, "tb")
                g.tube(b, [(x, y, top), (x, y, top + 1.6)], 0.11, WHITE)
                for d in (-1.6, 1.6):
                    g.tube(b, [(x, y, top + 1.6), (x, y + d, z - 0.25)], 0.07, WHITE)
            if int(x) % 16 < 8:
                b.prop("bench", x + 4, y, top, yaw=0 if s > 0 else 180)
    with b.element():
        g.slab(b, kit.box(x0, y0, x1, y1), z - 0.12, z, MEMBRANE, side=ENAMEL, under=ENAMEL, cell=2.5)
        for x in np.arange(x0 + 0.2, x1, 2.6):
            g.beam(b, (x, y0 + 0.1, z - 0.22), (x, y1 - 0.1, z - 0.22), 0.08, 0.2, WHITE, 0, lods=(0, 1), chart=False)
        g.sweep(b, [(0, 0), (0.0, 0.14), (-0.1, 0.14), (-0.1, 0)], [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], ENAMEL, closed=True)
    for x in (x0 - 0.18, x1 + 0.18):  # maintenance ladder at each end, from platform to roof
        with b.at(x, 334.2, 0, 90 if x < x0 else -90):
            g.ladder(b, top, z)
    e0, f0, e1, f1 = entrance.poly.bounds
    zg = gz((e0 + e1) / 2, f0)
    stair_tower(b, Node(entrance.id, "", kit.box(e0 + 0.4, f0 + 0.4, e0 + 3.6, f1 - 0.3), zg, top, ""), WHITE, turn=True)
    with b.element():
        g.box(b, e1 - 2.6, f0 + 1.0, zg, e1 - 0.3, f1 - 0.6, z - 1.0, GLASS, 0.0, "b", chart=False)
        g.slab(b, kit.box(e0, f0, e1, f1), z - 1.0, z - 0.86, MEMBRANE, side=ENAMEL)
        for x in (e0 + 0.12, e1 - 0.12):
            for y in (f0 + 0.12, f1 - 0.12):
                g.box(b, x - 0.08, y - 0.08, zg - 0.3, x + 0.08, y + 0.08, z - 1.0, WHITE, 0.006, "b")
        g.slab(b, kit.box(e0 + 0.2, f1 - 1.0, e1 - 0.2, y0 + 0.5), top - 0.25, top, PRECAST)


def car_park(b: Builder, r: Building):
    """Decks behind the open fronts: flat slabs on a column grid, one straight ramp per level, cars that stay for the winter."""
    x0, y0, x1, y1 = r.poly.buffer(-0.35, join_style="mitre").bounds
    rx, rw = (x0 + x1) / 2 - 3.2, 6.4
    ya, yb = y0 + 14.0, y1 - 14.0
    rng = np.random.default_rng(51)
    inside = r.poly.buffer(-0.02, join_style="mitre")  # up to the breast walls: whoever climbs in stands on the deck
    with b.element():
        g.slab(b, inside, r.level(0) - 0.2, r.level(0), SCREED, side=RAW, under=RAW, cell=4.0)
    for k in range(1, r.floors):
        z, up = r.level(k), r.level(k + 1) if k + 1 <= r.floors else r.top
        with b.element():
            g.slab(b, inside.difference(kit.box(rx, ya, rx + rw, yb)), z - 0.28, z, SCREED, side=RAW, under=RAW, cell=4.0)
        g.railing(b, [(rx, ya, z), (rx, yb, z)], 0.9, "bars", GALV, plates=False)
        g.railing(b, [(rx + rw, ya, z), (rx + rw, yb, z)], 0.9, "bars", GALV, plates=False)
        for y in np.arange(ya + 9.0, yb - 6.0, 16.0):  # crash barriers between the bays, chest high, with gaps to walk through
            for xa, xb in ((x0 + 2.0, rx - 2.2), (rx + rw + 2.2, x1 - 2.0)):
                g.box(b, xa, y - 0.11, z, xb, y + 0.11, z + 0.86, RAW, 0.02, "b")
        for x in np.arange(x0 + 4.5, x1 - 6, 2.6):
            for y, yaw in ((y0 + 3.2, 90), (y1 - 3.2, -90)):
                if rng.random() < 0.3 and not rx - 2 < x < rx + rw + 2:
                    b.prop("car_small" if rng.random() < 0.8 else "car_van", x, y, z, yaw=yaw + rng.normal() * 1.5)
        for x in np.arange(x0 + 4.0, x1 - 2, 8.0):
            for y in np.arange(y0 + 8.0, y1 - 4, 8.0):
                if not (rx - 0.6 < x < rx + rw + 0.6 and ya - 0.6 < y < yb + 0.6):
                    g.box(b, x - 0.25, y - 0.25, r.level(k - 1), x + 0.25, y + 0.25, z - 0.28, RAW, 0.02, "tb", lods=(0, 1, 2))
    for k in range(r.floors - 1):  # ramps lean the other way on every second floor
        lo, hi = r.level(k), r.level(k + 1)
        a, c = ((ya, lo), (yb, hi)) if k % 2 == 0 else ((yb, lo), (ya, hi))
        with b.element():
            mid = rx + rw / 2
            g.beam(b, (mid, a[0], a[1] - 0.11), (mid, c[0], c[1] - 0.11), rw - 0.1, 0.22, RAW, 0.0)


def helipad(b: Builder, n: Node, roof):
    """Steel deck above the plant floor, a safety net round it, a stair and a trolley lift hatch."""
    x0, y0, x1, y1 = n.poly.bounds
    cx, cy, z = (x0 + x1) / 2, (y0 + y1) / 2, n.hi
    deck = shapely.Polygon([(cx + 14 * np.cos(a) / np.cos(np.pi / 8), cy + 14 * np.sin(a) / np.cos(np.pi / 8)) for a in np.pi / 8 + np.arange(8) * np.pi / 4])
    with b.element():
        g.slab(b, deck, z - 0.35, z, MAT["asphalt"], side=ENAMEL, under=GALV, cell=2.5)
        for x in np.linspace(x0 + 4, x1 - 4, 4):
            g.beam(b, (x, y0 + 1.5, z - 0.6), (x, y1 - 1.5, z - 0.6), 0.25, 0.5, WHITE, 0.0)
            for y in np.linspace(y0 + 4, y1 - 4, 4):
                g.tube(b, [(x, y, roof), (x, y, z - 0.85)], 0.14, WHITE)
        inner = np.asarray(deck.exterior.coords)[:-1]
        ring = (cx, cy) + (inner - (cx, cy)) * 15.4 / 14  # corner for corner; a buffer would run the other way round
        for a, c, d, e in zip(inner, np.roll(inner, -1, 0), np.roll(ring, -1, 0), ring):
            side = np.linalg.norm(c - a)
            gate = 3.3 / side if max(a[0], c[0]) < x0 + 0.01 else 0.0  # the stair comes up through the net on the west side
            for s, t in ((0, 0.5 - gate), (0.5 + gate, 1)) if gate else ((0, 1),):
                p, q, u, v = a + (c - a) * s, a + (c - a) * t, e + (d - e) * t, e + (d - e) * s
                g.quad(b, [(*p, z - 0.1), (*q, z - 0.1), (*u, z + 0.12), (*v, z + 0.12)], GALV, (0, 1), two_sided=True, chart=False)
        # Circle and H in worn white.
        t = np.radians(np.arange(0, 360, 2.5))
        r0, r1 = 9.0, 9.5
        for a, c in zip(t, np.roll(t, -1)):
            g.quad(b, [(cx + r1 * np.cos(a), cy + r1 * np.sin(a), z + 0.004), (cx + r1 * np.cos(c), cy + r1 * np.sin(c), z + 0.004), (cx + r0 * np.cos(c), cy + r0 * np.sin(c), z + 0.004), (cx + r0 * np.cos(a), cy + r0 * np.sin(a), z + 0.004)], WHITE, (0, 1, 2), col=False, chart=False)
        for u0, v0, u1, v1 in ((-2.2, -3.2, -1.4, 3.2), (1.4, -3.2, 2.2, 3.2), (-1.4, -0.4, 1.4, 0.4)):
            g.quad(b, [(cx + u0, cy + v0, z + 0.004), (cx + u1, cy + v0, z + 0.004), (cx + u1, cy + v1, z + 0.004), (cx + u0, cy + v1, z + 0.004)], WHITE, (0, 1, 2), col=False, chart=False)
    escape_stair(b, x0 - 3.2, cy - 3.0, x0 - 0.6, cy + 3.0, roof, [(roof + z) / 2, z], ways=((z, "e"),))
    grate(b, x0 - 0.7, cy - 3.0, x0 + 1.4, cy - 1.6, z)


TILE = 200.0


def tiles() -> dict[str, list[Node]]:
    """Rows to build by chunk name, one chunk per 200 m tile so that the fine level loads where the runner is."""
    out: dict[str, list[Node]] = {}
    for n in structures():
        if n.id in SLICE_BUILT or n.id in NOT_BUILT or n.id[0] == "Q" or n.id in ("V1a", "V1b", "V1c", "V1d", "V1e", "V3", "V5"):
            continue
        c = n.poly.centroid
        out.setdefault(f"span_{int(c.x // TILE)}{int(c.y // TILE)}", []).append(n)
    return out


def town_structures(name: str, everyone: dict[str, Building]) -> Builder:
    b = Builder(name, kind="infra")
    rows = {n.id: n for n in structures()}
    top = 16.6
    for n in tiles()[name]:
        i = n.id
        if n.line:
            across(b, n)
        elif i[0] == "E":
            x0, y0, x1, y1 = n.poly.bounds
            # Stair 1 stands taller and has deep eaves: the line from the printing works lands on it.
            evacuation_stair(b, x0, y0, x1, y1, "s" if y1 < 340 else "n", **(dict(roof=n.hi, eaves=1.6) if i == "E1" else {}))
        elif i in ("B18", "B24", "B35", "C1", "C3"):  # rows given as a rectangle
            x0, y0, x1, y1 = n.poly.bounds
            tall = y1 - y0 > x1 - x0
            L, W = (y1 - y0, x1 - x0) if tall else (x1 - x0, y1 - y0)
            # C and B35 come down to the quay, which lies south.
            with b.at(*(((x0 + x1) / 2, y0, 0, 90) if tall else (x0, (y0 + y1) / 2, 0, 0))), b.at(0, 0, n.lo, R=tilt((n.hi - n.lo) / L)):
                run = float(np.hypot(L, n.hi - n.lo))
                {"B24": truss, "B35": open_deck}.get(i, lambda b, a, c: gallery(b, a, c, ENAMEL, i == "B18", 2.4))(b, run, W)
        elif i == "C2":
            x0, y0, x1, y1 = n.poly.bounds
            with b.at((x0 + x1) / 2, y0, n.hi, 90):
                truss(b, y1 - y0, x1 - x0, 0, DARK)
                with b.at((y1 - y0) / 2, 0, 0):  # the crab of the travelling crane, parked on its rails
                    g.box(b, -0.7, -(x1 - x0) / 2 + 0.3, 0.05, 0.7, (x1 - x0) / 2 - 0.3, 1.0, DARK, 0.02, "")
        elif i[0] in "F" or i == "B31":
            stair_tower(b, n, RUST if i == "B31" else GALV)
        elif i == "D1":
            car_park(b, everyone["Q05.1"])
        elif i == "H1":
            helipad(b, n, everyone["Q25.1"].top)
        elif i in ("V2", "V4"):
            station(b, n, rows["V3" if i == "V2" else "V5"], top)
    return b
