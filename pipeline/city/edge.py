"""Where the playable district ends: the motorway in its cutting to the east, the wall of the escarpment to the north, the canal to
the west. A runner meets something solid there or something to fall into, and never the end of the ground.

Unlike the backdrop these chunks have collision. What nobody can climb is closed above as well, with planes marked `infill`.
"""
from __future__ import annotations

import functools

import numpy as np

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import kit
from .backdrop import ASPHALT, CALCADA, height
from .infra import gz
from .kit import DARK, ENAMEL, GALV, PRECAST, RAW, RENDER, SOIL, STONE, WHITE
from .plan import LINHA, ground

#: The cutting between its two walls, how deep its road lies below the street, and the wall that hides the rail yard.
WEST, EAST, DEEP, YARD = 1008.5, 1029.5, 6.5, 1069.4
#: Streets that cross it: name, axis, width.
BRIDGES = (("Rua do Sal", 156.0, 14.0), ("Rua do Telégrafo", 440.0, 14.0), ("Rua do Mirante", 562.0, 15.0))
SOUTH, NORTH = 6.0, 700.0


def street(y):
    return float(ground(0, y))


def _steps(y0, y1, length=8.75):
    """The street bends at these points, and walls are cast in bays."""
    y = np.unique(np.round([*np.arange(0.11, 700, length), 70, 180, 340, 560], 3))
    y = y[(y > y0) & (y < y1)]
    return list(zip([y0, *y], [*y, y1]))


def _ahead(b, x0, x1, ya, yb, z, mat, **kw):
    """Ground between two meridians that follows a height over y."""
    g.quad(b, [(x0, ya, z(ya)), (x1, ya, z(ya)), (x1, yb, z(yb)), (x0, yb, z(yb))], mat, **kw)


def closed(b, p, q, z, h=5.0):
    """Nobody gets over this, and nobody sees why: 5 m of nothing above a wall."""
    P = [(*p, z), (*q, z), (*q, z + h), (*p, z + h)]
    b.hit(P, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], PRECAST, infill=True)


def cutting(b: Builder, y0, y1):
    pave, road = (lambda y: street(y) + 0.12), (lambda y: street(y) - DEEP)
    over = lambda ya, yb: any(ya < y + w / 2 - 0.01 and yb > y - w / 2 + 0.01 for _, y, w in BRIDGES)
    cuts = sorted({c for _, y, w in BRIDGES for c in (y - w / 2, y + w / 2)} | {SOUTH})
    bays = [(a, c) for ya, yb in _steps(y0, y1) for a, c in zip([ya, *(k for k in cuts if ya < k < yb)], [*(k for k in cuts if ya < k < yb), yb])]
    with b.element():
        for ya, yb in bays:
            open_ = ya >= SOUTH - 0.01
            _ahead(b, 1000.0, WEST, ya, yb, pave, CALCADA)
            g.quad(b, [(1000.0, yb, street(yb) - 0.3), (1000.0, ya, street(ya) - 0.3), (1000.0, ya, pave(ya)), (1000.0, yb, pave(yb))], STONE, chart=False)
            _ahead(b, EAST, 1036.5, ya, yb, pave, ASPHALT)
            _ahead(b, 1036.5, YARD, ya, yb, pave, SOIL)
            if not open_:
                _ahead(b, WEST, EAST, ya, yb, pave, CALCADA)
                continue
            _ahead(b, WEST, EAST, ya, yb, road, ASPHALT)
            for x, d in ((WEST, 1), (EAST, -1)):
                P = [(x, ya, road(ya)), (x, yb, road(yb)), (x, yb, pave(yb)), (x, ya, pave(ya))]
                g.quad(b, P if d > 0 else P[::-1], RAW)
                g.box(b, min(x, x + 0.28 * d), ya - 0.22, road(ya), max(x, x + 0.28 * d), ya + 0.22, pave(ya) - 0.35, RAW, 0.02, "b", lods=(0, 1), chart=False)
                g.beam(b, (x + 0.1 * d, ya, pave(ya) - 0.2), (x + 0.1 * d, yb, pave(yb) - 0.2), 0.36, 0.3, PRECAST, 0.01, lods=(0, 1, 2))
                g.beam(b, (x + 0.45 * d, ya, road(ya) + 0.4), (x + 0.45 * d, yb, road(yb) + 0.4), 0.3, 0.8, PRECAST, 0.02, lods=(0, 1), chart=False)
                if not over(ya, yb):
                    g.beam(b, (x - 0.2 * d, ya, pave(ya) + 0.55), (x - 0.2 * d, yb, pave(yb) + 0.55), 0.36, 1.1, PRECAST, 0.01)
                    g.beam(b, (x - 0.2 * d, ya, pave(ya) + 1.14), (x - 0.2 * d, yb, pave(yb) + 1.14), 0.46, 0.09, STONE, 0.01, lods=(0, 1))
            mid = (WEST + EAST) / 2
            for w, z, h in ((0.62, 0.15, 0.3), (0.26, 0.6, 0.6)):  # barrier between the carriageways
                g.beam(b, (mid, ya, road(ya) + z), (mid, yb, road(yb) + z), w, h, PRECAST, 0.02, lods=(0, 1, 2), chart=False)
            for s in (-1, 1):
                for x in (mid + s * 1.1, mid + s * 8.6):
                    g.quad(b, [(x - 0.07, ya, road(ya) + 0.006), (x + 0.07, ya, road(ya) + 0.006), (x + 0.07, yb, road(yb) + 0.006), (x - 0.07, yb, road(yb) + 0.006)], ENAMEL, (0, 1), chart=False, col=False)
                x, yc = mid + s * 4.85, min(ya + 4.0, yb)
                g.quad(b, [(x - 0.07, ya, road(ya) + 0.006), (x + 0.07, ya, road(ya) + 0.006), (x + 0.07, yc, road(yc) + 0.006), (x - 0.07, yc, road(yc) + 0.006)], ENAMEL, (0, 1), chart=False, col=False)
        for ya, yb in _steps(y0, y1, 4.375):  # noise wall before the yard
            z = pave(ya)
            g.box(b, YARD - 0.16, ya - 0.12, z - 0.4, YARD + 0.16, ya + 0.12, z + 4.3, GALV, 0.006, "b", lods=(0, 1), chart=False)
            for k in range(4):
                g.beam(b, (YARD, ya + 0.12, pave(ya) + 0.5 + k), (YARD, yb - 0.12, pave(yb) + 0.5 + k), 0.14, 0.98, PRECAST, 0.012, lods=(0, 1, 2))
            closed(b, (YARD, ya), (YARD, yb), z + 4)
    for _, y, w in BRIDGES:
        if y0 <= y < y1:
            bridge(b, y, w)
    for y, kind, x, yaw in _along(y0, y1):
        b.prop(kind, x, y, pave(y), yaw=yaw)
    if y0 < SOUTH:
        portal(b, SOUTH, 1, street(SOUTH) - DEEP, pave(SOUTH))
        g.railing(b, [(1000.0, 0.15, pave(0)), (YARD, 0.15, pave(0))], 1.2, "bars", GALV, plates=False, spacing=2.4)
        closed(b, (1000.0, 0.15), (YARD, 0.15), pave(0))
    if y1 > NORTH - 1:
        portal(b, NORTH - 1.4, -1, street(NORTH - 1.4) - DEEP, 18.4)


def _along(y0, y1):
    """Trees, lamps and benches of the promenade, scrub on the far side, a few cars that were left on the closed motorway."""
    rng = np.random.default_rng([1801, int(y0)])
    clear = lambda y, m: all(abs(y - c) > w / 2 + m for _, c, w in BRIDGES) and abs(y - LINHA["y"]) > 6
    for y in np.arange(y0 + 6.0, y1 - 3, 13.0):
        if clear(y, 2.5) and y > 14:
            yield y, "tree_street", 1003.2, rng.uniform(0, 360)
        if clear(y + 6.5, 1.0) and y > 14:
            yield y + 6.5, "streetlamp", 1007.4, 90.0
            if rng.random() < 0.5:
                yield y + 3.5, "bench", 1006.9, 90.0
    for y in np.arange(y0 + 4.0, y1 - 3, 5.5):
        if clear(y, 2.0) and rng.random() < 0.75:
            yield y + rng.normal(), ("shrub", "shrub_b", "grass_tuft", "tree_olive", "tree_cypress")[int(rng.integers(5))], rng.uniform(1041, 1066), rng.uniform(0, 360)


def bridge(b: Builder, y, w):
    z = street(y) + 0.12
    with b.element():
        g.slab(b, kit.box(WEST - 0.4, y - w / 2, EAST + 0.4, y + w / 2), z - 0.55, z, ASPHALT, side=PRECAST, under=RAW, cell=4.0)
        for q in np.linspace(y - w / 2 + 0.8, y + w / 2 - 0.8, 6):
            g.beam(b, (WEST, q, z - 0.8), (EAST, q, z - 0.8), 0.5, 0.6, RAW, 0.02, lods=(0, 1, 2), chart=False)
        for q in (y - w / 2 + 0.2, y + w / 2 - 0.2):
            g.beam(b, (WEST - 0.4, q, z + 0.55), (EAST + 0.4, q, z + 0.55), 0.36, 1.1, PRECAST, 0.01)
            g.beam(b, (WEST - 0.4, q, z + 1.14), (EAST + 0.4, q, z + 1.14), 0.46, 0.09, STONE, 0.01, lods=(0, 1))
        for q in np.arange(y - w / 2 + 1.6, y + w / 2 - 1.2, 2.3):  # closed by the police: concrete blocks with a way through
            g.box(b, 1018.4, q - 0.75, z, 1019.0, q + 0.75, z + 0.85, PRECAST, 0.03, "b")


def portal(b: Builder, y, side, z, top):
    """End wall of the cutting with two dark bores. `side`: which way it looks along y."""
    back = y - side * 1.2
    ya, yb = min(y, back), max(y, back)
    with b.element():
        for x0, x1 in ((WEST, 1009.5), (1017.7, 1020.3), (1028.5, EAST)):
            g.box(b, x0, ya, z, x1, yb, z + 5.3, RAW, 0.03, "b")
        g.box(b, WEST - 0.3, ya, z + 5.3, EAST + 0.3, yb, top + 1.1, RAW, 0.03, "")
        g.box(b, WEST - 0.4, ya - 0.08, top + 1.1, EAST + 0.4, yb + 0.08, top + 1.22, STONE, 0.015)
        for x0, x1 in ((1009.5, 1017.7), (1020.3, 1028.5)):
            P = [(x0, back, z), (x1, back, z), (x1, back, z + 5.3), (x0, back, z + 5.3)]
            g.quad(b, P if side < 0 else P[::-1], DARK, chart=False)
            g.box(b, (x0 + x1) / 2 - 0.5, y - 0.02 if side > 0 else y - 0.1, z + 5.6, (x0 + x1) / 2 + 0.5, y + 0.1 if side > 0 else y + 0.02, z + 6.2, DARK, 0.02, lods=(0, 1), chart=False)


def depot(b: Builder):
    """The metro runs into its shed, whose doors are shut."""
    y, z = LINHA["y"], street(LINHA["y"])
    x0, top = LINHA["x1"] + 0.3, LINHA["top"] + 8.0
    with b.element():
        for f in kit.ring_faces(b, kit.box(x0, y - 13, YARD + 0.5, y + 13), z - 0.4, top, ENAMEL, 0.4):
            if f.side == "w":
                f.opening(f.len / 2, LINHA["top"] - 0.9, 8.6, 5.6, "garage", 0.25, sill=False, frame=GALV)
                for s in (3.0, f.len - 3.0):
                    f.opening(s, LINHA["top"] + 1.5, 2.4, 1.8, "fix", 0.12, sill=False, frame=DARK)
            f.close(arris=0)
        g.slab(b, kit.box(x0 - 0.2, y - 13.2, YARD + 0.5, y + 13.2), top, top + 0.2, kit.MEMBRANE, side=GALV, cell=5)
        g.box(b, x0 - 0.6, y - 4.6, z - 0.3, x0, y + 4.6, LINHA["under"], RAW, 0.03, "b")


def foot(b: Builder, x0, x1):
    """Retaining wall at the foot of the escarpment, with buttresses, a parapet and the lane on top."""
    x = np.linspace(x0, x1, max(2, int(round((x1 - x0) / 25)) + 1))
    top = height(x, np.full(len(x), 709.0)) + 6.5
    for a, c, za, zc in zip(x[:-1], x[1:], top[:-1], top[1:]):
        g.quad(b, [(a, 700.0, 17.4), (c, 700.0, 17.4), (c, 703.5, zc), (a, 703.5, za)], STONE if int(a / 125) % 3 else RAW, el=0.4)
        g.box(b, a - 0.5, 698.9, 17.4, a + 0.5, 702.6, (za + 17.4) / 2, STONE, 0.02, "b")
        g.box(b, a, 703.3, min(za, zc) - 0.1, c, 703.9, max(za, zc) + 0.95, RENDER, 0.012, "b")
        g.quad(b, [(a, 703.5, za), (c, 703.5, zc), (c, 712.0, zc), (a, 712.0, za)], CALCADA, chart=False)
        closed(b, (a, 703.6), (c, 703.6), max(za, zc) + 0.9)


def embankment(b: Builder, y0, y1):
    """This side of the canal: wall, coping and rail. Below lies water."""
    for y in np.arange(y0, y1 - 1, 25.0):
        t, t2 = street(y), street(y + 25)
        g.quad(b, [(0.0, y, t), (0.0, y + 25, t2), (0.0, y + 25, -3), (0.0, y, -3)], STONE, el=0.3)
        g.beam(b, (0.4, y, t + 0.15), (0.4, y + 25, t2 + 0.15), 0.8, 0.45, STONE, 0.02)
        g.railing(b, [(0.4, y, t + 0.37), (0.4, y + 25, t2 + 0.37)], 0.9, "bars", DARK, plates=False, spacing=2.5)
        closed(b, (0.1, y), (0.1, y + 25), min(t, t2))


def build(name: str) -> Builder:
    b = Builder(name, kind="infra")
    b.units = True  # one light texel a metre, thin members end sooner
    side, k = name[5], int(name[6])
    if side == "e":
        cutting(b, 175.0 * k, 175.0 * (k + 1))
        if k == 1:
            depot(b)
    elif side == "n":
        foot(b, 267.5 * k, 267.5 * (k + 1))
    else:
        embankment(b, 350.0 * k, 350.0 * (k + 1))
    return b


CHUNKS = {n: functools.partial(build, n) for n in ("edge_e0", "edge_e1", "edge_e2", "edge_e3", "edge_n0", "edge_n1", "edge_n2", "edge_n3", "edge_w0", "edge_w1")}
