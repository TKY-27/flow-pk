"""The structures of structures.tbl that stand in the slice, and what a municipality puts in its streets."""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import kit, streets
from .kit import ALU, COLOUR, DARK, DECK, ENAMEL, GALV, PLASTIC, RUST, STONE, WHITE
from .plan import LINHA, Building, ground
from .q14 import escape_stair, grate

ASPHALT = MAT["asphalt"]


def gz(x, y, kerb=True):
    return float(ground(x, y)) + (streets.KERB if kerb else 0.0)


def evacuation_stair(b: Builder, x0, y0, x1, y1, side, roof=LINHA["top"] + 2.72, eaves=0.35):
    """Exit from the deck: a slim white tower with a perforated skin, a roof, and a gate at walkway level."""
    top = LINHA["top"]
    cy0, cy1 = (y0, y1 - 0.75) if side == "s" else (y0 + 0.75, y1)
    cx, cy, w, L = (x0 + x1) / 2, (cy0 + cy1) / 2, (x1 - x0) / 2 - 0.12, (cy1 - cy0) / 2 - 0.12
    z0 = gz(cx, cy1 - 1 if side == "s" else cy0 + 1, False)
    levels = [z0 + (top - z0) * k / 3 for k in (1, 2, 3)]
    with b.at(cx, cy, 0, 180 if side == "s" else 0):  # the last landing lies next to the deck
        escape_stair(b, -w, -L, w, L, z0, levels, GALV, ways=((top, "s"),))
    ya, yb = (cy1 - 0.12, y1) if side == "s" else (y0, cy0 + 0.12)
    grate(b, x0 + 0.1, ya, x1 - 0.1, yb, top)
    for x in (x0 + 0.1, x1 - 0.1):
        g.railing(b, [(x, min(yb, cy1), top), (x, max(yb, cy1), top)] if side == "s" else [(x, y0, top), (x, cy0, top)], 1.1, "bars", WHITE, plates=False)
    lid = roof - 0.12
    with b.element():
        for x in (x0, x1):
            for y in (cy0, cy1):
                g.box(b, x - 0.07, y - 0.07, z0 - 0.3, x + 0.07, y + 0.07, lid, WHITE, 0.008, "b")
        g.slab(b, shapely.box(x0 - 0.35, cy0 - (eaves if side == "s" else 0.35), x1 + 0.35, cy1 + (0.35 if side == "s" else eaves)), lid, lid + 0.12, MAT["membrane_white"], side=ENAMEL, cell=1.5)
        # Vertical slats leave the street side open to view, as the fire brigade asked.
        for x in (x0 - 0.06, x1 + 0.06):
            n = int((cy1 - cy0) / 0.16)
            y = np.linspace(cy0 + 0.1, cy1 - 0.1, n)
            g.boxes(b, np.column_stack([np.full(n, x), y, np.full(n, (z0 + 2.6 + lid) / 2)]), (0.012, 0.035, (lid - z0 - 2.6) / 2), WHITE, 0, "tb", lods=(0, 1), chart=False, col=False)
            for z in np.arange(z0 + 2.6, lid, 1.9):
                g.beam(b, (x, cy0, z), (x, cy1, z), 0.03, 0.06, WHITE, 0, lods=(0, 1), chart=False)
            P = [(x, cy0, z0 + 2.6), (x, cy1, z0 + 2.6), (x, cy1, lid), (x, cy0, lid)]
            b.hit(P, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], WHITE, infill=True)
            g.quad(b, P, WHITE, (2,), col=False, two_sided=True, chart=False)


def sign_gantry(b: Builder, x0, y0, x1, y1, lo, hi):
    """Grandella's old sign frame across the avenue: two lattice towers and a truss with the ghosts of letters."""
    xm = (x0 + x1) / 2
    with b.element():
        for y in (y0 + 0.4, y1 - 0.4):
            zg = gz(xm, y)
            for sx in (x0 + 0.1, x1 - 0.1):
                for sy in (-0.35, 0.35):
                    g.box(b, sx - 0.05, y + sy - 0.05, zg - 0.3, sx + 0.05, y + sy + 0.05, hi, GALV, 0.004, "b")
            zz = np.arange(zg, hi - 1.5, 1.6)
            for i, z in enumerate(zz):
                for sy in (-0.35, 0.35):
                    a, c = ((x0 + 0.1, x1 - 0.1) if i % 2 else (x1 - 0.1, x0 + 0.1))
                    g.beam(b, (a, y + sy, z), (c, y + sy, z + 1.6), 0.05, 0.05, GALV, 0, lods=(0, 1), chart=False)
                    g.beam(b, (x0 + 0.1, y + sy, z), (x1 - 0.1, y + sy, z), 0.05, 0.05, GALV, 0, lods=(0, 1), chart=False)
        for x in (x0 + 0.1, x1 - 0.1):
            for z in (lo + 2.6, hi):
                g.beam(b, (x, y0, z), (x, y1, z), 0.12, 0.12, GALV, 0.004)
            n = int((y1 - y0) / 2.4)
            q = np.linspace(y0, y1, n + 1)
            for i, (a, c) in enumerate(zip(q[:-1], q[1:])):
                za, zb = (lo + 2.6, hi) if i % 2 else (hi, lo + 2.6)
                g.beam(b, (x, a, za), (x, c, zb), 0.07, 0.07, GALV, 0, lods=(0, 1, 2), chart=False)
                g.beam(b, (x, c, lo + 2.6), (x, c, hi), 0.06, 0.06, GALV, 0, lods=(0, 1), chart=False)
        for y in np.arange(y0 + 0.6, y1 - 1.4, 1.5):
            grate(b, x0 + 0.2, y, x1 - 0.2, y + 1.48, lo + 2.75)
        for y in np.linspace(y0 + 4, y1 - 5, 9):  # letter frames, letters gone
            for dy in (0.0, 1.3):
                g.beam(b, (x0 + 0.02, y + dy, lo + 3.4), (x0 + 0.02, y + dy, hi + 0.9), 0.05, 0.05, RUST, 0, lods=(0, 1), chart=False)
            for z in (lo + 3.6, hi + 0.7):
                g.beam(b, (x0, y - 0.1, z), (x0, y + 1.4, z), 0.04, 0.04, RUST, 0, lods=(0, 1), chart=False)


def iron_bridge(b: Builder, x0, y0, x1, y1, z):
    """Ponte das Cordas, 1887: two riveted plate girders and a boarded deck."""
    with b.element():
        for y in (y0 + 0.1, y1 - 0.1):
            g.box(b, x0, y - 0.012, z - 0.75, x1, y + 0.012, z + 0.95, DARK, 0.002)
            for zz in (z - 0.75, z + 0.95):
                g.box(b, x0, y - 0.11, zz - 0.012, x1, y + 0.11, zz + 0.012, DARK, 0.003)
            q = np.arange(x0 + 0.5, x1, 1.2)
            for s in (-1, 1):
                g.boxes(b, np.column_stack([q, np.full(len(q), y + s * 0.05), np.full(len(q), z + 0.1)]), (0.04, 0.04, 0.83), DARK, 0.002, lods=(0, 1), chart=False)
        q = np.arange(x0 + 0.1, x1, 0.2)
        g.boxes(b, np.column_stack([q, np.full(len(q), (y0 + y1) / 2), np.full(len(q), z - 0.03)]), (0.095, (y1 - y0) / 2 - 0.12, 0.03), DECK, 0.004, lods=(0, 1, 2), el=b.rng.random(len(q)))


def foot_bridge(b: Builder, x0, y0, x1, y1, z):
    """Ponte da Cooperativa, 2009: a steel trough with glass sides, landing on brackets."""
    with b.element():
        for x in (x0 + 0.15, x1 - 0.15):
            g.beam(b, (x, y0, z - 0.25), (x, y1, z - 0.25), 0.18, 0.4, WHITE, 0.008)
        for y in np.arange(y0 + 0.6, y1, 2.2):
            g.beam(b, (x0 + 0.15, y, z - 0.2), (x1 - 0.15, y, z - 0.2), 0.1, 0.2, WHITE, 0, lods=(0, 1), chart=False)
        q = np.arange(y0 + 0.07, y1, 0.147)
        g.boxes(b, np.column_stack([np.full(len(q), (x0 + x1) / 2), q, np.full(len(q), z - 0.016)]), ((x1 - x0) / 2 - 0.1, 0.068, 0.016), DECK, 0.003, lods=(0, 1, 2), el=b.rng.random(len(q)))
        for x in (x0 + 0.12, x1 - 0.12):
            g.railing(b, [(x, y0 + 0.1, z), (x, y1 - 0.1, z)], 1.1, "glass", WHITE, plates=False)


def scaffold_bridge(b: Builder, x0, y0, x1, y1, z):
    """Training scaffold of the trade school across Rua do Sal, tubes and boards on two towers."""
    with b.element():
        for y in (y0 + 0.4, y0 + 1.6, y1 - 1.6, y1 - 0.4):
            for x in (x0 + 0.2, x1 - 0.2):
                g.tube(b, [(x, y, gz(x, y)), (x, y, z + 1.2)], 0.024, GALV, caps=False, lods=(0, 1, 2))
        for x in (x0 + 0.2, x1 - 0.2):
            for zz in (z - 1.2, z - 0.05, z + 0.55, z + 1.1):
                g.tube(b, [(x, y0, zz), (x, y1, zz)], 0.024, GALV, lods=(0, 1, 2))
            q = np.linspace(y0 + 1.6, y1 - 1.6, 5)
            for i, (a, c) in enumerate(zip(q[:-1], q[1:])):
                g.tube(b, [(x, a, z - 1.2 if i % 2 else z - 0.05), (x, c, z - 0.05 if i % 2 else z - 1.2)], 0.024, GALV, lods=(0, 1))
            for y in (y0 + 0.4, y1 - 1.6):
                for i, zz in enumerate(np.arange(gz(x, y) + 0.4, z - 2.4, 2.0)):
                    g.tube(b, [(x, y, zz), (x, y + 1.2, zz + 2.0)] if i % 2 else [(x, y + 1.2, zz), (x, y, zz + 2.0)], 0.024, GALV, lods=(0, 1))
        for y in np.arange(y0 + 0.2, y1, 1.2):
            g.tube(b, [(x0 + 0.05, y, z - 0.08), (x1 - 0.05, y, z - 0.08)], 0.024, GALV, lods=(0, 1))
        n = 11
        for i in range(n):
            x = x0 + 0.32 + i * (x1 - x0 - 0.64) / (n - 1)
            for a in np.arange(y0, y1 - 0.5, 3.6):
                g.box(b, x - 0.112, a, z - 0.04, x + 0.112, min(a + 3.75, y1), z, DECK, 0.003, lods=(0, 1, 2), chart=False)


def workshop_stair(b: Builder, x0, y0, x1, y1, lo, hi):
    """Iron stair in the two-metre slot between Q14.3 and the workshop."""
    n = 3
    escape_stair(b, x0 + 0.15, y0 - 0.4, x1 - 0.15, y1 + 0.6, lo, [lo + (hi - lo) * (k + 1) / n for k in range(n)], RUST)


def slice_structures(name: str) -> Builder:
    b = Builder(name, kind="infra")
    evacuation_stair(b, 461.0, 329.2, 464.0, 335.4, "s")
    sign_gantry(b, 400.0, 326.0, 403.0, 356.0, 25.0, 31.0)
    iron_bridge(b, 372.0, 236.0, 386.0, 238.5, 15.6)
    foot_bridge(b, 410.0, 184.0, 413.0, 198.0, 18.98)
    for k in range(3):  # mounting step: the workshops' roof is a storey higher
        g.box(b, 410.4, 184.02, 18.98 + k * 0.2, 412.6, 185.4 - k * 0.4, 19.16 + k * 0.2, GALV, 0.004, "b", chart=False)
    scaffold_bridge(b, 496.0, 184.0, 499.0, 194.8, 20.5)
    workshop_stair(b, 404.0, 286.0, 406.0, 290.0, gz(404.5, 286.4), 17.8)
    levels = [7.66 + 4.5 + 3.7 * k for k in range(4)]
    # The jump from the cafe roof arrives on the landing half-way to the last level.
    escape_stair(b, 470.6, 306.0, 472.9, 312.0, gz(471, 309, False), levels, ways=(((levels[2] + levels[3]) / 2, "w"),))
    return b


# --- streets -------------------------------------------------------------------------------------------------------------------
def car(b: Builder, body=COLOUR, L=4.1, W=1.72, H=1.46, van=False):
    """A parked car lofted through cross-sections. Good to look at from a roof or across a street."""
    x = np.linspace(-L / 2, L / 2, 33)
    u = (x + L / 2) / L
    if van:
        top = np.interp(u, [0, .02, .06, .72, .84, .95, 1], [.9, 1.75, 1.86, 1.88, 1.12, .98, .62]) * H / 1.88
        belt = np.interp(u, [0, .05, .8, 1], [.95, 1.0, 1.0, .72]) * H / 1.88
    else:
        top = np.interp(u, [0, .03, .10, .22, .42, .60, .735, .93, .985, 1], [.62, .90, 1.02, 1.40, 1.46, 1.42, .98, .84, .66, .50]) * H / 1.46
        belt = np.interp(u, [0, .04, .2, .7, .95, 1], [.62, .86, .92, .90, .74, .50]) * H / 1.46
    half = W / 2 * np.interp(u, [0, .04, .15, .8, .95, 1], [.80, .93, 1, 1, .92, .74])
    sill = np.interp(u, [0, .05, .95, 1], [.36, .24, .22, .34])
    arch = np.zeros_like(x)
    for c in (-L * 0.31, L * 0.315):
        arch = np.maximum(arch, np.sqrt(np.clip(0.345**2 - (x - c) ** 2, 0, None)) + 0.0)
    low = np.maximum(sill, np.where(arch > 0, arch + 0.30, 0))
    rows = []
    for t, wf in ((0, .96), (.25, .995), (.6, 1.0), (1.0, .955)):  # side panel up to the belt line
        rows.append((half * wf, low + (np.maximum(belt, low + 0.02) - low) * t))
    house = top > belt + 0.04
    roof = np.where(house, half * np.interp(top - belt, [0, .5], [.95, .74]), half * .93)
    rows += [(roof + 0.02, np.where(house, top - 0.05, belt + (top - belt) * 0.5 + 0.0)), (roof * 0.86, top + 0.0), (0 * half, top + 0.02)]
    pts = np.array([np.stack([x, r[0], r[1]], -1) for r in rows])  # rows, stations, xyz
    glassy = (3, 4)
    for sg in (1, -1):
        P = pts * (1, sg, 1)
        for i in range(len(rows) - 1):
            A = P[i:i + 2]
            du = np.gradient(A, axis=1)
            dv = np.repeat((A[1] - A[0])[None], 2, 0)
            N = g.unit(np.cross(du, dv))
            N *= np.sign((N * np.stack([0 * x + 0.0, 0 * x + sg, 0 * x + 0.6], -1)).sum(-1, keepdims=True) + 1e-9)
            k = np.arange(len(x) - 1)
            n = len(x)
            F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
            isg = np.zeros(len(k), bool)
            if i == glassy[0]:
                isg = house[:-1] & house[1:] & (np.abs(np.diff(top)) < 0.03) & (k % 9 != 4)
            if van and i == glassy[0]:
                isg &= u[:-1] > 0.66
            if i >= 4:  # screens front and rear
                isg = house[:-1] & house[1:] & (np.abs(np.diff(top)) > 0.045)
            m = np.concatenate([isg, isg])
            T = np.stack([A[..., 0], A[..., 1] * sg + A[..., 2]], -1)
            for mask, mat in ((~m, body), (m, MAT["solar_glass"])):
                if mask.any():
                    b.put(A, N.reshape(-1, 3), T.reshape(-1, 2), F[mask], mat, (0, 1, 2), el=0.5)
            b.hit(A, F, body)
        for c in (-L * 0.31, L * 0.315):
            y = sg * (W / 2 - 0.12)
            g.tube(b, [(c, y - 0.1, 0.31), (c, y + 0.1, 0.31)], 0.31, kit.RUBBER, sides=20)
            g.tube(b, [(c, y + sg * 0.095, 0.31), (c, y + sg * 0.106, 0.31)], 0.2, ALU, lods=(0, 1), sides=14)
            a = np.linspace(0, np.pi, 11)
            g.tube(b, np.column_stack([c + 0.36 * np.cos(a), np.full(11, sg * (W / 2 - 0.02)), 0.3 + 0.36 * np.sin(a)]), 0.02, DARK, caps=False, lods=(0,), col=False, sides=5)
        g.box(b, L * 0.17, sg * (W / 2 + 0.02), 0.92, L * 0.17 + 0.12, sg * (W / 2 + 0.2), 1.05, body, 0.03, lods=(0, 1), col=False)
        for e, m in ((L / 2 - 0.1, ALU), (-L / 2 + 0.06, COLOUR)):
            g.box(b, e - 0.09, sg * W * 0.27, 0.62, e + 0.05, sg * W * 0.41, 0.74, m, 0.02, lods=(0, 1), col=False)
        for q in (-0.05, 1.0):
            g.box(b, q - 0.004, sg * (W / 2 - 0.02), 0.34, q + 0.004, sg * (W / 2 + 0.0015), 0.9, DARK, 0, lods=(0,), col=False)
    for e in (-L / 2 + 0.02, L / 2 - 0.02):
        g.box(b, e - 0.07, -W * 0.42, 0.3, e + 0.07, W * 0.42, 0.5, body if van else DARK, 0.03, lods=(0, 1), col=False)
        g.box(b, e + np.sign(e) * 0.072 - 0.004, -0.26, 0.42, e + np.sign(e) * 0.072 + 0.004, 0.26, 0.53, PLASTIC, 0.002, lods=(0,), col=False)
    g.box(b, -L * 0.45, -W * 0.44, 0.2, L * 0.45, W * 0.44, 0.34, DARK, 0.02, lods=(0, 1, 2))


def dress_streets(b: Builder, buildings: list[Building]):
    """Lamps, trees, drains, covers, markings, vehicles and the café's tables, each where the street needs it."""
    rng = np.random.default_rng(1755)
    plots = shapely.unary_union([x.poly for x in buildings])
    free = lambda x, y, r=0.5: plots.distance(shapely.Point(x, y)) > r
    for i, x in enumerate(np.arange(388.0, 562.0, 23.0)):
        if not 455 < x < 468:
            b.prop("streetlamp", x, 328.9, gz(x, 328.9), yaw=180)
        b.prop("streetlamp", x + 8, 351.1, gz(x, 351.1), yaw=0)
    for x in (394.5, 416.0, 438.5, 480.0, 492.0, 520.0, 535.0):  # street trees in iron grids
        y = 328.4
        b.prop("tree_street", x, y, gz(x, y) - 0.02, yaw=x * 37, scale=float(rng.uniform(0.75, 0.98)))
        for d in ((-0.7, -0.7, 0.7, -0.62), (-0.7, 0.62, 0.7, 0.7), (-0.7, -0.62, -0.62, 0.62), (0.62, -0.62, 0.7, 0.62)):
            g.box(b, x + d[0], y + d[1] * 0.75, gz(x, y) - 0.05, x + d[2], y + d[3] * 0.75, gz(x, y) + 0.012, STONE, 0.004, "b", lods=(0, 1))
        g.box(b, x - 0.62, y - 0.46, gz(x, y) - 0.05, x + 0.62, y + 0.46, gz(x, y) + 0.004, kit.SOIL, 0, "b", lods=(0, 1))
    b.prop("tree_olive", 382.6 + 1.6, 266.0, gz(384, 266), yaw=70)
    b.prop("tree_olive", 384.2, 290.0, gz(384, 290), yaw=200, scale=0.9)
    for y in np.arange(204.0, 326.0, 26.0):
        b.prop("streetlamp", 383.2, y, gz(383, y), yaw=90)
    # Lane mouths: bollards keep cars out.
    for x in (424.4, 425.7, 427.0):
        b.prop("bollard", x, 326.8, gz(x, 326.8))
        b.prop("bollard", x, 197.0, gz(x, 197))
    for y in (262.6, 263.9, 265.2):
        b.prop("bollard", 385.4, y, gz(385, y))
    for x in (468.7, 470.4, 472.2):
        b.prop("bollard", x, 326.8, gz(x, 327))
    # Paint. Worn by the wheels, so the strokes are thin plates of road paint with gaps.
    for x in np.arange(302.0, 618.0, 6.0):
        for y in (332.7, 347.3):
            road_mark(b, x, y - 0.05, x + 2.6, y + 0.05)
    for y0 in (329.9, 344.5):
        for i in range(7):
            road_mark(b, 469.6, y0 + i * 0.82, 474.4, y0 + i * 0.82 + 0.45)
    for x in np.arange(302.0, 618.0, 9.0):
        road_mark(b, x, 190.75, x + 3.0, 190.85)
    for y in np.arange(100.0, 326.0, 7.0):
        road_mark(b, 378.55, y, 378.65, y + 2.6)
    # Gullies at the kerb every 25 m and covers where the services run.
    for x in np.arange(312.0, 615.0, 25.0):
        for y in (329.85, 335.55, 344.45, 350.15):
            gully(b, x, y)
    for x, y in ((398.0, 332.0), (447.0, 333.4), (489.0, 331.6), (531.0, 333.0), (425.7, 280.0), (425.8, 243.0), (470.4, 288.0), (470.6, 240.0), (404.0, 264.0), (446.0, 264.2), (378.0, 240.0), (379.8, 300.0), (520.0, 266.2), (436.0, 190.0), (506.0, 191.6)):
        cover(b, x, y)
    for x0, y0, x1, y1 in ((409.0, 330.4, 417.6, 331.5), (502.0, 333.4, 503.1, 335.8), (376.0, 271.0, 377.1, 283.0), (452.0, 188.6, 466.0, 189.7)):  # trench patches
        with b.element():
            g.floor(b, shapely.box(x0, y0, x1, y1), ASPHALT, lambda x, y: ground(x, y) + 0.006, cell=3, band=0.12, lods=(0, 1), col=False)
    # Vehicles: two rows on the avenue, delivery on the side street, scooters by the doors.
    spots = [(390.0, 330.7, 0), (395.4, 330.7, 0), (401.2, 330.6, 180), (419.0, 330.7, 0), (430.2, 330.7, 0), (441.6, 330.75, 0), (447.2, 330.7, 180), (482.6, 330.7, 0), (494.2, 330.65, 0), (509.0, 330.7, 180), (515.0, 330.7, 0), (527.4, 330.7, 0),
             (408.0, 349.4, 180), (425.0, 349.4, 180), (454.0, 349.4, 0), (486.0, 349.4, 180), (381.5, 210.0, 90), (381.5, 215.6, 90), (381.5, 229.0, 90), (381.5, 249.6, 90), (381.5, 276.4, 90), (381.5, 281.9, 90), (381.4, 306.0, 90),
             (398.0, 193.5, 0), (420.0, 193.5, 0), (440.0, 193.5, 180), (446.0, 193.5, 0), (470.0, 193.5, 0), (515.0, 267.2, 0)]
    for i, (x, y, a) in enumerate(spots):
        b.prop("car_van" if i % 9 == 4 else "car_small", x + rng.normal() * 0.12, y + rng.normal() * 0.05, float(ground(x, y)), yaw=a + float(rng.normal() * 0.8))
    for x, y, a in ((414.2, 328.7, 80), (415.0, 328.7, 84), (455.6, 328.8, 95), (469.6, 303.0, 5), (384.9, 256.0, 90), (426.9, 284.0, 88), (424.6, 254.6, 92), (427.0, 256.0, 268)):
        b.prop("scooter", x, y, gz(x, y) - (0.06 if 424 < x < 474 else 0), yaw=a, tilt=(5, 0))
    for x, y, a in ((424.45, 277.0, 90), (424.5, 279.2, 91), (427.0, 309.0, 90), (468.5, 283.0, 89), (430.0, 262.5, 1), (411.0, 265.5, 0), (452.0, 262.45, 2)):
        b.prop("bike", x, y, gz(x, y) - 0.06, yaw=a, tilt=(7 if a < 80 else -7, 0))
    for x, y, a in ((385.2, 243.0, 90), (385.2, 243.8, 88), (424.6, 239.0, 90), (424.6, 239.8, 93), (424.6, 240.6, 90), (445.2, 262.6, 0), (446.0, 262.6, 4), (472.4, 272.4, -90), (472.4, 273.2, -90), (412.6, 327.0, 180), (413.4, 327.0, 184), (463.2, 197.3, 180), (464.0, 197.3, 180)):
        if free(x, y, 0.2):
            b.prop("bin_wheelie", x, y, gz(x, y) - (0.06 if 424 <= x <= 474 and 198 < y < 326 else 0), yaw=a)
    for x in (433.0, 436.5, 502.0, 512.5):
        b.prop("bench", x, 328.3, gz(x, 328.3), yaw=0)
    for i, x in enumerate((459.4, 461.2, 463.0)):  # tables of Café Cordoaria, chairs left as people got up
        z = gz(x, 327.5)
        b.prop("table_round", x, 327.4, z)
        for a in (0.3 + i, 2.5 + i * 0.6):
            b.prop("chair_wood", x + 0.62 * np.cos(a), 327.4 + 0.55 * np.sin(a), z, yaw=float(np.degrees(a) - 90 + rng.normal() * 15))
    for x, y in ((386.6, 263.0), (423.6, 262.4), (430.2, 265.7), (440.6, 265.7), (428.0, 270.4), (428.0, 293.0), (472.7, 281.0), (424.4, 221.0), (467.6, 262.5)):
        b.prop(("pot_lemon", "pot_agave", "pot_geranium")[int(x) % 3], x, y, gz(x, y) - 0.06, yaw=x * 31)
    for x, y in ((424.05, 300.6), (427.45, 250.2), (468.05, 292.0), (386.05, 330.0), (424.1, 233.0)):
        b.prop("grass_tuft", x, y, gz(x, y) - 0.06, yaw=x * 53)
    # Cables across the lanes, wall to wall, and one line of washing that both sides share.
    for x0, y0, z0, x1, y1, z1 in ((424.0, 288.4, 12.6, 427.5, 289.0, 12.9), (424.0, 246.0, 10.8, 427.5, 245.0, 10.4), (468.0, 294.0, 14.2, 473.0, 296.0, 13.9), (404.0, 262.0, 11.6, 403.6, 266.0, 11.8)):
        t = np.linspace(0, 1, 7)
        for k in range(3):
            P = np.array([x0, y0, z0]) + (np.array([x1, y1, z1]) - (x0, y0, z0)) * t[:, None] - np.array([0, 0, 1]) * (0.5 * t * (1 - t) * (1 + 0.3 * k))[:, None] + (0, 0.05 * k, 0)
            g.tube(b, P, 0.007, kit.RUBBER, lods=(0, 1), col=False, sides=4)
    kit.washing(b, (423.95, 270.8, 14.4), (427.5, 271.2, 14.4), 0.9, 0.05, seed=300)
    kit.washing(b, (423.95, 252.6, 13.0), (427.5, 252.4, 13.0), 0.9, 0.05, seed=301)


def road_mark(b, x0, y0, x1, y1):
    z = lambda x, y: ground(x, y) + 0.004
    with b.element():
        P = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)
        g.quad(b, np.column_stack([P, z(P[:, 0], P[:, 1])]), ENAMEL, (0, 1), col=False, chart=False)


def gully(b, x, y):
    z = float(ground(x, y))
    g.box(b, x - 0.3, y - 0.17, z - 0.03, x + 0.3, y + 0.17, z + 0.008, DARK, 0.004, "b", lods=(0, 1), col=False, chart=False)
    k = np.arange(8)
    g.boxes(b, np.stack([x - 0.245 + k * 0.07, 0 * k + y, 0 * k + z + 0.012], 1), (0.018, 0.14, 0.004), RUST, 0, "b", lods=(0,), col=False, chart=False)


def cover(b, x, y, at=None):
    """Cast-iron cover. `at`: road level where the plan's own rectangles do not know it."""
    z = max(float(ground(x, y)) + (0.06 if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in streets.SHARED.values()) else 0.0), 0) + 0.002
    if not any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in (*streets.SHARED.values(), *streets.ROADS.values())):
        z += streets.KERB
    z = z if at is None else at + 0.002
    g.lathe(b, [(0.36, 0.0), (0.36, 0.008), (0.31, 0.008), (0.305, 0.004), (0.30, 0.008), (0, 0.008)], RUST, sides=24, x=x, y=y, z=z, lods=(0, 1), col=False, flat=0.02)
    k = np.stack(np.meshgrid(np.arange(-3, 4), np.arange(-3, 4)), -1).reshape(-1, 2) * 0.078
    k = k[np.hypot(*k.T) < 0.27]
    g.boxes(b, np.column_stack([k + (x, y), np.full(len(k), z + 0.0095)]), (0.022, 0.022, 0.0025), RUST, 0, "b", lods=(0,), col=False, chart=False)
