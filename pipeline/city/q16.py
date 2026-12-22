"""East of Travessa do Tanoeiro: the Instituto de Cadastro with its open stair and furnished floor, and Obra 17."""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import fittings, kit
from .house import House, rect
from .kit import ALU, BRICK, CLEAR, COLOUR, DARK, DECK, ENAMEL, FABRIC, GALV, GLASS, MEMBRANE, OAK, PRECAST, RAW, RENDER, RUST, SCREED, STONE, WHITE
from .plan import Building, ground
from .q14 import grate

CARPET, BOARD, CEIL, TERRAZZO, PLY, RUBBER = (MAT[n] for n in ("carpet_office", "plasterboard", "ceiling_tile", "terrazzo", "plywood_form", "rubber_floor"))

# --- Instituto de Cadastro -----------------------------------------------------------------------------------------------------
#: Shaft of the open stair and the two rooms a runner can enter.
SHAFT = (502.0, 295.0, 505.0, 301.2)
LOBBY = (497.0, 301.4, 516.0, 323.4)
FLOOR = 4
BAY = 1.3
#: Openings in the glass wall of the fourth floor: (side, metres along the face, width).
TERRACE_DOOR = (489.0, 299.6, 302.2)
MISSING_PANEL = (500.6, 503.2)


def q16_1(r: Building, everyone):
    """1986 concrete frame, reclad in 2012: glass set back behind white fins that stop short of floor and parapet."""
    h = House(r, everyone).shell(1.1, 0.3, "alu", {1: 1.1, 2: 1.1}, mat=ENAMEL)
    b, z = h.b, r.top
    zf = r.level(FLOOR)
    for f in h.faces:
        if not f.street and f.region == 2 and f.side == "w":  # fresh air for the handlers on the deck above
            for k in (FLOOR, FLOOR + 1):
                for s in np.arange(2.0, f.len - 1.5, 2.7):
                    f.opening(s, r.level(k) + 0.8, 2.4, 2.3, "louvre", 0.14, sill=False, frame=ALU)
            continue
        if not f.street and f.region != 0:
            continue
        n = max(1, int(round((f.len - 0.6) / BAY)))
        S = 0.3 + (np.arange(n) + 0.5) * (f.len - 0.6) / n
        w = (f.len - 0.6) / n
        lv = [k for k in range(r.floors) if r.level(k) >= f.z0 - 0.7 and r.level(k + 1) <= f.top + 0.05]
        for k in lv:
            lo, hi = (r.level(k) if k else f.base + 0.12), r.level(k + 1)
            open_floor = k == FLOOR and f.region == 0
            for i, s in enumerate(S):
                rng = np.random.default_rng([k, i, "nesw".index(f.side), 16])
                blind = float(rng.choice([0, 0, 0, 0.25, 0.4, 0.7]))
                p = f.pt(s, 0)[:2]
                if k == 0:
                    if f.side == "n" and 503.0 < p[0] < 509.5:
                        continue
                    f.opening(s, lo + 0.05, w - 0.12, hi - lo - 0.75, "fix", 0.3, sill=False, frame=DARK)
                elif open_floor and f.side == "w" and TERRACE_DOOR[1] < p[1] < TERRACE_DOOR[2]:
                    continue
                elif open_floor and f.side == "s" and MISSING_PANEL[0] - 0.4 < p[0] < MISSING_PANEL[1] + 0.4:
                    continue
                else:
                    f.opening(s, lo + 0.72, w - 0.1, hi - lo - 1.32, "fix", 0.24, sill=False, frame=DARK, col=CLEAR if open_floor else GLASS, blind=None if open_floor else blind if blind else None)
            if k == 0 and f.side == "n":  # entrance under a thin canopy
                f.opening(f.len - (506.3 - f.q[0]), lo, 5.2, hi - lo - 0.8, "void", 0.32, sill=False)
            if open_floor and f.side == "w":
                f.opening(abs(sum(TERRACE_DOOR[1:]) / 2 - f.p[1]), lo + 0.12, 1.7, 2.35, "void", 0.32, sill=False)
            if open_floor and f.side == "s":
                f.opening(sum(MISSING_PANEL) / 2 - f.p[0], lo + 0.72, 2.3, hi - lo - 1.32, "void", 0.32, sill=False)
        # Fins, doubled at the corners and left out on the corner bay: that bay is all glass.
        q = S[:-1] + w / 2
        skip = (q > 1.7) & (q < f.len - 1.7)
        q = q[skip]
        for k in lv:
            if k == 0:
                continue
            lo, hi = r.level(k) + 0.16, r.level(k + 1) - 0.16
            o = f.pt(q, 0)
            keep = ~((k == FLOOR) & (((f.side == "w") & (o[:, 1] > TERRACE_DOOR[1] - 0.2) & (o[:, 1] < TERRACE_DOOR[2] + 0.2)) | ((f.side == "s") & (o[:, 0] > 500.4) & (o[:, 0] < 503.4))))
            f.blocks(q[keep] - 0.03, q[keep] + 0.03, lo, hi, 0.07, 0.36, ENAMEL, 0.008, "")
            f.blocks(q[keep] - 0.02, q[keep] + 0.02, np.array(lo + 0.3), np.array(lo + 0.36), 0, 0.07, DARK, 0, "k", lods=(0,), chart=False, col=False)
            f.blocks(q[keep] - 0.02, q[keep] + 0.02, np.array(hi - 0.36), np.array(hi - 0.3), 0, 0.07, DARK, 0, "k", lods=(0,), chart=False, col=False)
        for k in lv[1:] if lv and lv[0] == 0 else lv:
            f.block(0, f.len, r.level(k) - 0.06, r.level(k) + 0.06, 0, 0.16, ALU, 0.006, "k", lods=(0, 1, 2))
    n = h.face("n")
    c = n.len - (506.3 - n.q[0])
    with b.element():
        n.block(c - 4.2, c + 4.2, r.level(1) - 0.62, r.level(1) - 0.44, 0, 2.6, ENAMEL, 0.012, "k")
    for s in (c - 3.6, c + 3.6):
        g.tube(b, [n.pt(s, r.level(1) + 0.9, 0.05), n.pt(s, r.level(1) - 0.45, 2.3)], 0.014, ALU, lods=(0, 1))
    n.blocks(c - 3.4 + np.arange(20) * 0.34, c - 3.16 + np.arange(20) * 0.34, r.level(1) - 0.4, r.level(1) - 0.14, 2.4, 2.44, DARK, 0.004, "", lods=(0, 1), chart=False, col=False)
    h.close()
    top, wing, intake = h.roofs

    # Plant roof. The services rise beside the stair and everything is reached on gratings.
    hole = rect(SHAFT[0] - 0.1, SHAFT[1] - 0.1, SHAFT[2] + 0.1, SHAFT[3] + 0.1)
    kit.roof_surface(b, top.clear.difference(hole), z, "membrane", [(490.4, 288.4), (490.4, 322.0), (526.6, 271.6), (526.6, 322.0)], cell=1.8)
    stair_house(b, z)
    for x in (512.2, 518.4):
        b.prop("chiller", x, 310.6, z + 0.02, yaw=90)
    b.prop("ahu", 512.6, 296.4, z, yaw=0)
    b.prop("ahu", 512.6, 290.2, z, yaw=0)
    b.prop("ahu", 519.6, 283.2, z, yaw=90)
    riser = (508.0, 283.0, 510.0, 286.0)
    g.box(b, *riser[:2], z, *riser[2:], z + 1.9, ENAMEL, 0.015, "b")
    for y in (296.4, 290.2):
        g.duct(b, [(514.8, y, z + 1.0), (516.6, y, z + 1.0), (516.6, 285.4 if y > 292 else 286.6, z + 1.0)], 0.8, 0.7, foot=z)
    g.duct(b, [(516.9, 285.2, z + 1.0), (510.1, 285.2, z + 1.0)], 0.9, 0.8, foot=z)
    g.duct(b, [(519.6, 280.9, z + 1.0), (519.6, 279.2, z + 1.0), (509.0, 279.2, z + 1.0), (509.0, 282.9, z + 1.0)], 0.7, 0.6, foot=z)
    # Chilled water: flow and return of both chillers go into the riser under a sheet-metal hood, each with its valve.
    for i, x in enumerate((511.75, 512.65, 517.95, 518.85)):
        px = 509.72 + 0.34 * i
        g.pipe(b, [(x, 307.7, z + 0.42), (x, 304.6 - 0.34 * i, z + 0.42), (px, 304.6 - 0.34 * i, z + 0.42), (px, 299.24, z + 0.42)], 0.085, GALV, foot=z)
        with b.element(), b.at(px, 300.5 + 0.18 * (i % 2), z + 0.42):
            g.box(b, -0.07, -0.05, 0.05, 0.07, 0.05, 0.16, DARK, 0.01, lods=(0, 1), chart=False)
            g.tube(b, [(0, 0, 0.15), (0, 0, 0.29)], 0.012, GALV, lods=(0,), col=False)
            a = np.linspace(0, 2 * np.pi, 13)
            g.tube(b, np.column_stack([0.085 * np.cos(a), 0.085 * np.sin(a), 0 * a + 0.285]), 0.009, COLOUR, lods=(0, 1), col=False, sides=5)
    with b.element():
        g.box(b, 509.42, 298.2, z, 511.06, 299.3, z + 0.12, MEMBRANE, 0.012, "b")
        g.box(b, 509.47, 298.25, z + 0.12, 511.01, 299.25, z + 0.82, GALV, 0.006, "b")
        g.box(b, 509.4, 298.16, z + 0.82, 511.08, 299.36, z + 0.85, GALV, 0.004)
        for y in (298.55, 298.95):
            g.box(b, 511.01, y - 0.12, z + 0.35, 511.02, y + 0.12, z + 0.65, DARK, 0, "l", lods=(0, 1), chart=False)
    g.cable_tray(b, [(509.5, 298.7, z + 0.3), (507.6, 298.7, z + 0.3), (507.6, 319.0, z + 0.3), (521.6, 319.0, z + 0.3), (521.6, 288.0, z + 0.3)], 0.3, foot=z, cables=7)
    for x0, y0, x1, y1 in ((505.6, 302.0, 506.8, 320.4), (506.8, 319.4, 522.8, 320.4), (514.6, 306.4, 516.0, 319.4), (505.6, 288.0, 506.8, 294.6)):
        for i in range(int(max(x1 - x0, y1 - y0) / 1.5) + 1):
            if x1 - x0 > y1 - y0:
                a, c = x0 + i * 1.5, min(x1, x0 + i * 1.5 + 1.48)
                if c - a > 0.3:
                    grate(b, a, y0, c, y1, z + 0.24)
            else:
                a, c = y0 + i * 1.5, min(y1, y0 + i * 1.5 + 1.48)
                if c - a > 0.3:
                    grate(b, x0, a, x1, c, z + 0.24)
    # Louvred screen hides the chillers from the avenue.
    for x in np.arange(508.6, 524.0, 2.5):
        g.box(b, x - 0.04, 321.0, z, x + 0.04, 321.12, z + 2.9, GALV, 0.004, "b", lods=(0, 1, 2))
        g.beam(b, (x, 321.0, z + 2.4), (x, 319.9, z + 0.05), 0.05, 0.05, GALV, 0.003, lods=(0, 1))
    k = np.arange(22)
    R = np.array([[1, 0, 0], [0, 0.75, -0.66], [0, 0.66, 0.75]])
    g.boxes(b, np.column_stack([0 * k + 516.1, 0 * k + 321.18, z + 0.35 + k * 0.118]), (7.5, 0.055, 0.002), ENAMEL, 0, R=np.repeat(R[None], 22, 0), lods=(0, 1), col=False, chart=False)
    g.quad(b, [(523.6, 321.14, z + 0.3), (508.6, 321.14, z + 0.3), (508.6, 321.14, z + 2.95), (523.6, 321.14, z + 2.95)], ENAMEL, (2,), two_sided=True, chart=False)
    # Window cleaning rails on pads around the edge.
    for x in (491.6, 526.2):
        g.tube(b, [(x, 273.4 if x > 500 else 288.0, z + 0.22), (x, 320.6, z + 0.22)], 0.05, WHITE)
        for y in np.arange(274.0 if x > 500 else 288.6, 320.4, 1.8):
            g.box(b, x - 0.18, y - 0.18, z, x + 0.18, y + 0.18, z + 0.17, PRECAST, 0.01, "b", lods=(0, 1))
    with b.at(492.2, 306.0, z + 0.25, 90), b.element():  # the cradle's trolley, parked
        g.box(b, -1.3, -0.5, 0.1, 1.3, 0.5, 1.0, ENAMEL, 0.03)
        g.box(b, 0.2, -0.35, 1.0, 1.1, 0.35, 1.5, DARK, 0.03)
        g.beam(b, (-0.9, 0, 1.1), (0.4, 2.0, 2.3), 0.16, 0.2, ENAMEL, 0.01)
        for x in (-1.0, 1.0):
            g.tube(b, [(x, -0.55, 0.05), (x, 0.55, 0.05)], 0.09, RUBBER, lods=(0, 1))
    for x, y in ((498.0, 311.6), (498.0, 314.0), (498.0, 316.4), (511.0, 274.4), (514.0, 274.4)):
        b.prop("roof_fan", x, y, z, yaw=x * 11)
    for x, y in ((494.6, 304.6), (500.6, 306.8), (523.8, 294.0), (505.0, 276.2)):
        b.prop("vent_pipe", x, y, z)
    for x, y, a in ((510.6, 292.2, 180), (521.2, 288.2, 90), (516.8, 306.0, 0)):
        b.prop("switch_box", x, y, z, yaw=a)
    b.prop("dish", 508.0, 284.4, z + 1.2, yaw=-90)
    kit.rooflight(b, 497.6, 301.6, 1.2, 1.2, z, pitched=False)
    kit.rooflight(b, 497.6, 297.8, 1.2, 1.2, z, pitched=False)
    # Fall-arrest line: posts and one steel rope.
    P = [(524.9, y, z + 0.42) for y in np.arange(274.0, 321, 7.8)]
    for p in P:
        g.tube(b, [(p[0], p[1], z), p], 0.02, GALV, lods=(0, 1))
    g.tube(b, P, 0.004, ALU, lods=(0,), sides=4)

    # West wing: staff terrace level with the fourth floor.
    zt = wing.z
    kit.roof_surface(b, wing.clear, zt, "terrace", [(474.2, 271.6), (474.2, 322.6)])
    for x0, y0, x1, y1 in ((473.5, 274.4, 474.3, 284.0), (473.5, 287.0, 474.3, 296.6), (473.5, 309.0, 474.3, 318.6), (477.0, 322.5, 486.0, 323.4)):
        with b.element():
            g.box(b, x0, y0, zt, x1, y1, zt + 0.62, ENAMEL, 0.012, "b")
            g.box(b, x0 + 0.05, y0 + 0.05, zt + 0.5, x1 - 0.05, y1 - 0.05, zt + 0.63, kit.SOIL, 0, "b", lods=(0, 1))
        L = max(x1 - x0, y1 - y0)
        for t in np.arange(0.5, L, 0.8):
            x, y = ((x0 + t, (y0 + y1) / 2) if x1 - x0 > y1 - y0 else ((x0 + x1) / 2, y0 + t))
            b.prop("shrub", x, y, zt + 0.6, yaw=t * 91, scale=0.7 + 0.3 * ((t * 2.3) % 1))
    for x, y, a in ((478.2, 279.6, 92), (478.2, 291.8, 90), (481.0, 313.4, 88)):
        b.prop("bench", x, y, zt, yaw=a)
    for x, y in ((481.4, 281.0), (482.0, 293.6), (484.6, 306.8)):
        b.prop("table_round", x, y, zt)
        for i in range(3):
            a = i * 2.1 + x
            b.prop("chair_plastic" if y > 300 else "chair_wood", x + 0.8 * np.cos(a), y + 0.8 * np.sin(a), zt, yaw=float(np.degrees(a) - 90 + 14 * i))
    b.prop("bin_wheelie", 487.8, 297.6, zt, yaw=-90)
    kit.rooflight(b, 483.0, 275.4, 5.2, 1.8, zt)
    kit.rooflight(b, 483.0, 318.6, 5.2, 1.8, zt)
    kit.condenser_row(b, 486.4, 285.0, zt, 3, 1.2, 90, "ac_twin", to=(488.6, 285.2))
    for x, y in ((476.2, 300.8), (486.6, 281.6)):
        b.prop("vent_pipe", x, y, zt)
    # Intake deck: louvred plenum for the air handlers.
    zi = intake.z
    kit.roof_surface(b, intake.clear, zi, "membrane", [(490.2, 271.4)])
    b.prop("ahu", 492.4, 280.6, zi, yaw=90)
    b.prop("roof_fan", 494.6, 273.4, zi)
    return b


def stair_house(b, z):
    """Glazed head of the open stair, its door pinned back."""
    x0, y0, x1, y1 = SHAFT
    t = 0.22
    zt = z + 2.7
    outer = rect(x0 - t, y0 - t, x1 + t, y1 + t)
    fs = {f.side: f for f in kit.ring_faces(b, outer, z - 0.05, zt, ENAMEL)}
    fs["n"].opening(1.1, z + 0.17, 1.0, 2.1, "void", t, sill=False)
    fs["e"].opening(3.2, z + 0.9, 3.4, 1.3, "fix", 0.12, frame=DARK, col=CLEAR)
    for f in fs.values():
        f.close()
    for f in kit.ring_faces(b, rect(x0, y0, x1, y1), z - 0.3, zt, RENDER, inward=True):
        if f.side == "s":  # the inner face of the north wall, seen from inside, looks south
            f.opening(abs(x1 + t - 1.1 - f.p[0]), z + 0.17, 1.0, 2.1, "void", 0.001, sill=False)
        if f.side == "w":
            f.opening(abs(y0 - t + 3.2 - f.p[1]), z + 0.9, 3.4, 1.3, "void", 0.001, sill=False)
        f.close(arris=0)
    with b.element():
        g.slab(b, outer.buffer(0.16, join_style="mitre"), zt, zt + 0.15, MEMBRANE, side=ENAMEL, cell=1.5)
    n = fs["n"]
    with b.element():  # leaf folded against the wall
        n.block(1.65, 2.6, z + 0.19, z + 2.25, 0.03, 0.075, GALV, 0.004)
        n.block(0.55, 1.65, z, z + 0.17, 0, 0.35, SCREED, 0.01, "kb")
    n.prop("lamp_bulkhead", 1.1, z + 2.38)


def q16_1_inside(r: Building, everyone):
    """Lobby, stair and the furnished fourth floor. A chunk of its own, with its own probe volume."""
    b = Builder("q16_1_in", kind="interior")
    b.density = 1.4
    z0, zf, zr = float(ground(0, 323.4)) + 0.13, r.level(FLOOR), r.top  # the lobby lies level with the avenue
    x0, y0, x1, y1 = SHAFT
    H = 2.85  # finished ceiling
    tone = 0.9  # painted years ago, see plasterboard in [tint]

    def room(poly, z, h, wall, openings=(), skip=()):
        """Inner faces of a room; openings are (x, y, width, height above the floor, sill)."""
        for i, f in enumerate(kit.ring_faces(b, poly, z, z + h, wall, tone, inward=True)):
            if i in skip:
                continue
            for ox, oy, w, hh, sill in openings:
                s = float(np.dot(np.array([ox, oy]) - f.p, f.d[:2]))
                if abs(np.dot(np.array([ox, oy]) - f.p, f.n[:2])) < 0.3 and 0 < s < f.len:
                    f.opening(s, z + sill, w, hh, "void", 0.0015, sill=False)
            f.close(arris=0)

    # --- shaft and stair ---
    levels = [r.level(k) for k in range(r.floors + 1)]
    levels[0] = z0
    shaft = rect(x0, y0, x1, y1)
    room(shaft, z0, zr - 0.3 - z0, BOARD, [(503.2, y1, 1.05, 2.1, 0.0), (503.2, y1, 1.05, 2.1, zf - z0)])
    w = (x1 - x0 - 0.16) / 2
    g.box(b, x0 - 0.05, y0 - 0.05, z0 - 0.2, x1 + 0.05, y1 + 0.05, z0, TERRAZZO, 0, "frklb")
    for k in range(r.floors):
        lo, hi = levels[k], levels[k + 1]
        n = 2 * int(round((hi - lo) / 0.172 / 2))
        rise, going = (hi - lo) / n, 0.285
        m = n // 2
        run = (m - 1) * going
        ya, yb = y1 - 1.45, y1 - 1.45 - run
        mid = lo + m * rise
        with b.element(tone):
            with b.at(x1 - w, ya, lo, -90):  # first flight runs south along the east wall
                g.stairs(b, m, rise, going, w, TERRAZZO, side_mat=BOARD)
            with b.at(x0, yb, mid, 90):  # second returns north along the west wall
                with b.at(0, -w, 0):
                    g.stairs(b, m, rise, going, w, TERRAZZO, side_mat=BOARD)
            g.box(b, x0, y0, mid - 0.18, x1, yb, mid, TERRAZZO, 0.006, "")
            g.box(b, x0, ya, hi - 0.18, x1, y1, hi, TERRAZZO, 0.006, "") if k < r.floors - 1 else g.box(b, x0, ya, hi - 0.18, x1, y1, hi + 0.02, SCREED, 0.006, "")
        cx = (x0 + x1) / 2
        for p, q in (((cx + 0.08, ya, lo), (cx + 0.08, yb, mid)), ((cx - 0.08, yb, mid), (cx - 0.08, ya, hi))):
            p, q = np.array(p), np.array(q)
            up = np.array([0, 0, 0.95])
            g.tube(b, [p + up, q + up], 0.021, OAK, lods=(0, 1, 2))
            t = np.linspace(0.04, 0.96, 20)[:, None]
            c = p + (q - p) * t
            g.boxes(b, c + up / 2 + (0, 0, 0.02), (0.006, 0.006, 0.47), DARK, 0, "tb", lods=(0, 1), col=False, chart=False)
            b.hit([p, q, q + up, p + up], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], DARK, infill=True)
        g.tube(b, [(cx + 0.08, yb, mid + 0.95), (cx + 0.08, yb - 0.08, mid + 0.95), (cx - 0.08, yb - 0.08, mid + 0.95), (cx - 0.08, yb, mid + 0.95)], 0.021, OAK, lods=(0, 1), bend=0.05)
        b.prop("lamp_bulkhead", x0 + 0.02, y1 - 0.8, lo + 2.5, yaw=90)
        # Door leaf at each landing: shut, except at the lobby, the open floor and the roof.
        if k not in (0, FLOOR):
            f = kit.Face(b, (x1, y1), (x0, y1), lo, lo + 2.5, BOARD)
            f.leaf(x1 - 503.72, x1 - 502.68, lo, lo + 2.1, 0.0, GALV, panels=0)
        else:
            f = kit.Face(b, (x1, y1), (x0, y1), lo, lo + 2.5, BOARD)
            f.blocks([x1 - 503.78, x1 - 502.68], [x1 - 503.72, x1 - 502.62], lo, lo + 2.16, 0, 0.03, GALV, 0.004, "k", lods=(0, 1), chart=False)
        f.blocks(0.35 + 0 * np.zeros(1), 0.62, lo + 1.5, lo + 1.77, 0, 0.012, COLOUR if k % 2 else ENAMEL, 0.003, "k", lods=(0,), chart=False, col=False)  # level number

    # --- lobby ---
    lx0, ly0, lx1, ly1 = LOBBY
    lobby = rect(*LOBBY)
    hall = r.level(1) - 0.55 - z0
    room(lobby, z0, hall, BOARD, [(503.2, ly0, 1.05, 2.1, 0.0), (506.3, ly1, 5.2, hall - 0.25, 0.0)])
    with b.element():
        g.floor(b, lobby, TERRAZZO, z0, cell=1.8)
        g.floor(b, lobby, CEIL, z0 + hall, cell=2.4, down=True)
    g.box(b, 502.68, y1, z0 - 0.02, 503.72, ly0, z0, TERRAZZO, 0, "")
    g.box(b, 503.4, ly1, z0 - 0.5, 509.2, ly1 + 0.62, z0, STONE, 0.004, "")
    for a, c in ((503.4, 503.7), (508.9, 509.2)):  # the cavity between the lobby wall and the facade is boxed in
        g.box(b, a, ly1 + 0.002, z0, c, ly1 + 0.58, z0 + hall, BOARD, 0, "tb")
    g.box(b, 503.4, ly1 + 0.002, z0 + hall - 0.25, 509.2, ly1 + 0.58, z0 + hall, BOARD, 0, "t")
    with b.element():  # reception desk, turned to the door
        g.box(b, 510.6, 311.4, z0, 511.2, 317.0, z0 + 1.08, OAK, 0.01, "b")
        g.box(b, 510.4, 311.2, z0 + 1.08, 511.4, 317.2, z0 + 1.13, STONE, 0.006)
        g.box(b, 511.2, 311.6, z0 + 0.7, 511.95, 316.8, z0 + 0.74, OAK, 0.004)
    b.prop("desk_set", 511.6, 314.4, z0 + 0.74, yaw=-90)
    b.prop("office_chair", 512.6, 314.2, z0, yaw=80)
    for y in (305.4, 307.4):  # lifts, dark since the maintenance began
        with b.element():
            g.box(b, lx0, y - 0.65, z0, lx0 + 0.04, y + 0.65, z0 + 2.25, ALU, 0.004, "l")
            g.box(b, lx0 + 0.04, y - 0.55, z0, lx0 + 0.055, y - 0.004, z0 + 2.15, ALU, 0.003, "l", lods=(0, 1))
            g.box(b, lx0 + 0.04, y + 0.004, z0, lx0 + 0.055, y + 0.55, z0 + 2.15, ALU, 0.003, "l", lods=(0, 1))
        g.box(b, lx0, y + 0.8, z0 + 1.0, lx0 + 0.015, y + 0.9, z0 + 1.2, DARK, 0.002, "l", lods=(0,), chart=False)
    for x in (500.2, 502.0):
        b.prop("bench", x, 321.4, z0, yaw=0)
    b.prop("ficus", 498.0, 322.4, z0, scale=1.2)
    b.prop("ficus", 515.2, 322.4, z0, yaw=80, scale=1.1)
    b.prop("extinguisher", 499.4, ly0 + 0.0, z0, yaw=180)
    skirting(b, lobby, z0, 0.1, [(503.2, ly0, 1.1), (506.3, ly1, 5.3)])

    # --- fourth floor ---
    fx0, fy0, fx1, fy1 = 489.32, 270.32, 527.68, 323.68
    notch = rect(489.0, 270.0, 496.32, 286.32)  # below the intake deck the floor is somebody else's archive
    core = rect(499.4, 293.0, 508.6, 301.4)
    plate = rect(fx0, fy0, fx1, fy1).difference(notch)
    area = plate.difference(core)
    with b.element():
        g.floor(b, area, CARPET, zf, cell=1.8)
        g.floor(b, area, CEIL, zf + H, cell=2.4, down=True)
    g.box(b, 502.68, y1, zf - 0.02, 503.72, 301.4, zf, CARPET, 0, "")
    wall_inside(b, plate, zf, H, tone)
    for f in kit.ring_faces(b, core, zf, zf + H, BOARD, tone):
        if f.side == "n":
            f.opening(508.6 - 503.2, zf + 0.0, 1.05, 2.1, "void", 0.2, sill=False)
            f.close(arris=0)
            for x, k in ((501.0, 0), (506.6, 1)):
                f.leaf(508.6 - x - 0.45, 508.6 - x + 0.45, zf, zf + 2.1, 0.0, OAK, panels=0)
        else:
            f.close(arris=0)
    columns = [(x, y) for x in (496.6, 504.1, 511.6, 519.1) for y in (277.8, 285.6, 306.8, 314.6)]
    for x, y in columns:
        if area.contains(shapely.Point(x, y)):
            with b.element():
                g.box(b, x - 0.28, y - 0.28, zf, x + 0.28, y + 0.28, zf + H, BOARD, 0.012, "tb", el=0.9)
            for i, (nx, ny) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):  # chairs and trolleys go round them
                if (int(x) + int(y) + i) % 3:
                    b.decal("hand_grime_" + "ab"[i % 2], (x + nx * 0.283, y + ny * 0.283, zf + 0.74 + 0.04 * i), (nx, ny, 0), kit.UP, (0.5, 0.16 + 0.05 * (i % 3)), 0.35 + 0.1 * i)
    skirting(b, core, zf, 0.09, [(503.2, 301.4, 1.1)], inward=False)
    furnish(b, zf, H, area)
    return b


def skirting(b, poly, z, h, gaps, inward=True):
    for f in kit.ring_faces(b, poly, z, z + h, BOARD, inward=inward):
        cuts = [0.0, f.len]
        for x, y, w in gaps:
            s = float(np.dot(np.array([x, y]) - f.p, f.d[:2]))
            if abs(np.dot(np.array([x, y]) - f.p, f.n[:2])) < 0.3 and 0 < s < f.len:
                cuts += [s - w / 2, s + w / 2]
        cuts.sort()
        for a, c in zip(cuts[::2], cuts[1::2]):
            f.block(a, c, z, z + h, 0, 0.012, BOARD, 0.003, "kb", lods=(0, 1), chart=False, col=False)


def wall_inside(b, plate, zf, H, tone):
    """Inner side of the glass wall: breast with a sill board and convectors, openings that line up with the facade."""
    for f in kit.ring_faces(b, plate, zf, zf + H, BOARD, tone, inward=True):
        outer = {"s": 323.68, "n": 270.32, "e": 489.32, "w": 527.68}  # the wall this inner face belongs to
        axis = 0 if f.side in "sn" else 1
        on_facade = abs((f.p[1 - axis]) - outer[f.side]) < 0.02
        if on_facade:
            if f.side == "s":  # north glass wall
                o0, o1 = 489.0, 528.0
            elif f.side == "n":
                o0, o1 = 496.0, 528.0
            elif f.side == "e":
                o0, o1 = 286.0, 324.0
            else:
                o0, o1 = 270.0, 324.0
            L = o1 - o0
            n = int(round((L - 0.6) / BAY))
            w = (L - 0.6) / n
            for i in range(n):
                c = o0 + 0.3 + (i + 0.5) * w
                if f.side == "e" and TERRACE_DOOR[1] < c < TERRACE_DOOR[2]:
                    continue
                if f.side == "n" and MISSING_PANEL[0] - 0.4 < c < MISSING_PANEL[1] + 0.4:
                    continue
                s = abs(c - f.p[axis])
                f.opening(s, zf + 0.72, w - 0.1, H - 0.8, "void", 0.08, sill=False)
            if f.side == "e":
                f.opening(abs(sum(TERRACE_DOOR[1:]) / 2 - f.p[1]), zf + 0.12, 1.7, 2.35, "void", 0.08, sill=False)
            if f.side == "n":
                f.opening(abs(sum(MISSING_PANEL) / 2 - f.p[0]), zf + 0.72, 2.3, H - 0.8, "void", 0.08, sill=False)
            f.close(arris=0)
            gaps = [abs(sum(TERRACE_DOOR[1:]) / 2 - f.p[1])] if f.side == "e" else []
            runs = [(0.05, gaps[0] - 1.0), (gaps[0] + 1.0, f.len - 0.05)] if gaps else [(0.05, f.len - 0.05)]
            for a, c in runs:
                if c - a > 0.5:
                    f.block(a, c, zf + 0.68, zf + 0.72, 0, 0.22, OAK, 0.006, "k", lods=(0, 1))
                    q = np.arange(a + 0.6, c - 1.3, 2.6)
                    f.blocks(q, q + 1.5, zf + 0.14, zf + 0.56, 0.03, 0.12, ENAMEL, 0.008, "", lods=(0, 1), chart=False)
        else:
            f.close(arris=0)


def furnish(b, z, H, area):
    """The register of land titles: twelve desks, shelves of files, a meeting room, a kitchen by the terrace door."""
    rng = np.random.default_rng(1616)

    def desk(x, y, yaw, used=True):
        a = np.radians(yaw)
        b.prop("desk", x, y, z, yaw=yaw)
        if used:
            b.prop("desk_set", x, y, z + 0.735, yaw=yaw + float(rng.normal() * 2))
        back = np.array([np.sin(a), -np.cos(a)]) * float(rng.uniform(0.55, 0.95))
        b.prop("office_chair", x + back[0] + rng.normal() * 0.08, y + back[1], z, yaw=yaw + 180 + float(rng.normal() * 28))

    # Open plan to the north-east: pairs of desks face to face with a screen between.
    for i, y in enumerate((305.6, 310.6, 315.6, 320.6)):
        for j, x in enumerate((512.6, 514.25, 522.6, 524.25)):
            if y > 319 and x < 515:
                continue
            desk(x, y + 0.42, 180, used=(i + j) % 5 != 4)
            desk(x, y - 0.42, 0, used=(i * 2 + j) % 7 != 3)
        for x0 in (511.8, 521.8):
            if y > 319 and x0 < 515:
                continue
            g.box(b, x0, y - 0.02, z + 0.74, x0 + 3.25, y + 0.02, z + 1.2, CARPET, 0.008, "", lods=(0, 1, 2), chart=False)
    # Files along the core and across the south: the reason the ministry pays for this floor.
    for i in range(10):
        x = 499.9 + i * 0.86
        if x > 508.4:
            break
        b.prop("shelf", x, 292.98, z, yaw=0)
        for k, zz in enumerate((0.1, 0.47, 0.84, 1.21, 1.58)):
            if (i * 3 + k) % 7 != 5:
                b.prop("binders", x, 292.98, z + zz, yaw=0)
    for row, y in enumerate((274.2, 276.6, 279.0, 281.4)):
        for i in range(9):
            x = 509.2 + i * 0.82
            for s in (0, 180):
                b.prop("shelf", x, y + (0.01 if s else -0.01), z, yaw=s)
                for k, zz in enumerate((0.1, 0.47, 0.84, 1.21, 1.58)):
                    if (i * 5 + k * 2 + row + s // 90) % 9 not in (4, 7):
                        b.prop("binders", x, y + (0.01 if s else -0.01), z + zz, yaw=s)
    # Meeting room in the north-west corner behind glass.
    mx0, my0, mx1, my1 = 489.4, 316.4, 497.6, 323.6
    for p, q in (((mx1, my1), (mx1, my0)), ((mx1, my0), (mx0, my0))):
        f = kit.Face(b, p, q, z, z + H, BOARD)
        L, door = f.len, (0.9, 1.95) if p[0] == mx1 and q[0] == mx1 else (0, 0)
        n = int(round((L - door[1]) / 1.25))
        xs = np.linspace(door[1], L, n + 1)
        g.panes(b, f.pt(xs[:-1] + 0.02, z + 0.06, 0), f.d, np.diff(xs) - 0.04, H - 0.12, CLEAR, back=True)
        f.blocks(xs - 0.02, xs + 0.02, z, z + H, -0.03, 0.03, DARK, 0.003, "tb", lods=(0, 1), chart=False)
        f.blocks(np.array([door[1]]), np.array([L]), np.array([z]), np.array([z + 0.06]), -0.03, 0.03, DARK, 0.003, "b", lods=(0, 1), chart=False)
        f.block(0, L, z + H - 0.06, z + H, -0.03, 0.03, DARK, 0.003, "t", lods=(0, 1), chart=False)
        if door[1]:
            g.panes(b, f.pt([0.02], [z + 0.06], [0.0]), f.d, [door[0] - 0.06], [H - 0.12], CLEAR, back=True)
            f.block(door[0] - 0.04, door[0], z, z + H, -0.03, 0.03, DARK, 0.003, "tb", lods=(0, 1), chart=False)
    with b.element():
        g.box(b, 491.4, 319.0, z + 0.71, 495.6, 320.8, z + 0.745, OAK, 0.006)
        for x in (492.2, 494.8):
            g.box(b, x - 0.06, 319.5, z, x + 0.06, 320.3, z + 0.71, DARK, 0.005, "tb")
    for i in range(4):
        b.prop("office_chair", 491.9 + i * 1.08, 318.5, z, yaw=180 + float(rng.normal() * 14))
        b.prop("office_chair", 491.9 + i * 1.08, 321.4, z, yaw=float(rng.normal() * 14))
    # Kitchen and sofa corner where the terrace door stands open.
    with b.element():
        g.box(b, 494.0, 293.1, z, 498.6, 293.75, z + 0.88, ENAMEL, 0.005, "b")
        g.box(b, 493.98, 293.08, z + 0.88, 498.62, 293.78, z + 0.92, STONE, 0.005)
        g.box(b, 494.0, 293.1, z + 1.45, 498.6, 293.45, z + 2.15, ENAMEL, 0.005)
        g.box(b, 493.98, 292.95, z, 499.4, 293.08, z + H, BOARD, 0.004, "tb")
        for x in np.arange(494.0, 498.6, 0.6):
            g.box(b, x + 0.01, 293.75, z + 0.1, x + 0.59, 293.77, z + 0.86, ENAMEL, 0.003, "f", lods=(0,), chart=False)
        g.box(b, 495.6, 293.2, z + 0.921, 496.3, 293.62, z + 0.925, ALU, 0, "b", lods=(0,), chart=False)
        g.tube(b, [(495.95, 293.18, z + 0.92), (495.95, 293.18, z + 1.2), (495.95, 293.4, z + 1.2), (495.95, 293.4, z + 1.12)], 0.011, ALU, bend=0.05, lods=(0, 1))
    b.prop("table_round", 492.6, 296.4, z)
    for a in (0.4, 2.3, 4.5):
        b.prop("chair_wood", 492.6 + 0.75 * np.cos(a), 296.4 + 0.75 * np.sin(a), z, yaw=float(np.degrees(a) - 90))
    with b.element():  # sofa
        g.box(b, 490.0, 305.4, z + 0.12, 490.85, 308.0, z + 0.42, CARPET, 0.04, "b")
        g.box(b, 489.75, 305.4, z + 0.3, 490.05, 308.0, z + 0.82, CARPET, 0.05, "b")
        for y in (305.3, 307.9):
            g.box(b, 489.8, y, z + 0.12, 490.85, y + 0.18, z + 0.6, CARPET, 0.04, "b")
    b.prop("ficus", 490.2, 304.4, z, scale=1.05)
    b.prop("ficus", 526.6, 303.0, z, yaw=130, scale=1.15)
    b.prop("ficus", 498.4, 315.4, z, yaw=60, scale=0.95)
    b.prop("printer", 509.4, 303.4, z, yaw=0)
    for i in range(5):
        b.prop("cabinet", 509.0 + 0.0 * i, 294.2 + i * 0.82, z, yaw=90)
    for x, y, a in ((500.2, 301.42, 180), (520.0, 270.34, 180)):
        b.prop("extinguisher", x, y, z, yaw=a)
    # Traces of the people who left when the lifts went off.
    n = [f for f in kit.ring_faces(b, shapely.box(499.4, 293.0, 508.6, 301.4), z, z + H, BOARD) if f.side == "n"][0]
    e = [f for f in kit.ring_faces(b, shapely.box(499.4, 293.0, 508.6, 301.4), z, z + H, BOARD) if f.side == "e"][0]
    with b.element():  # whiteboard with a tray, half wiped
        e.block(2.4, 5.0, z + 0.95, z + 2.15, 0, 0.02, ENAMEL, 0.004, "k")
        e.block(2.4, 5.0, z + 0.9, z + 0.95, 0, 0.07, ALU, 0.003, "k", lods=(0, 1), chart=False)
    f = e
    f.blocks(5.6 + np.arange(5) * 0.24, 5.62 + np.arange(5) * 0.24, z + 1.62, z + 1.7, 0, 0.09, DARK, 0.002, "k", lods=(0, 1), chart=False, col=False)
    f.block(5.45, 6.75, z + 1.6, z + 1.72, 0, 0.018, OAK, 0.003, "k", lods=(0, 1), chart=False)
    for i in (0, 1, 3):
        c = f.pt(5.61 + i * 0.24, z + 1.62, 0.1)
        b.prop("cloth_shirt", *c, yaw=90 + 8 * i, scale=0.95)
    for s, zz, name in ((1.1, z + 1.55, "paper_notice"), (1.36, z + 1.5, "paper_notice"), (1.2, z + 1.1, "sign_back_soon"), (4.1, z + 1.6, "sign_lift_out_of_service")):
        b.decal(name, n.pt(s, zz, 0.004), n.n, kit.UP, (0.21, 0.297) if name == "paper_notice" else (0.297, 0.21) if "lift" in name else (0.21, 0.148))
    for x, y, a in ((511.4, 304.2, 20), (520.6, 312.2, 140), (513.6, 317.9, 75), (497.4, 303.6, 200)):
        b.prop("office_chair", x, y, z, yaw=a)
    for x, y in ((510.9, 309.6), (521.2, 314.4), (525.9, 306.0), (509.8, 302.6)):
        b.prop("bucket", x, y, z, scale=0.95)  # waste bins
    for x, y, w, d in ((524.6, 297.4, 0.4, 0.3), (524.9, 298.0, 0.4, 0.3), (498.9, 304.4, 0.42, 0.32), (510.2, 318.8, 0.4, 0.3)):  # archive boxes on the floor
        with b.at(x, y, z, x * 29 % 50), b.element():
            g.box(b, -w / 2, -d / 2, 0, w / 2, d / 2, 0.26, PLY, 0.004, "b", lods=(0, 1))
            g.box(b, -w / 2 - 0.01, -d / 2 - 0.01, 0.2, w / 2 + 0.01, d / 2 + 0.01, 0.28, PLY, 0.004, "b", lods=(0, 1))
    # South bay: refit in progress. Panel out, sheet down, tools where they stopped.
    b.prop("pallet", 498.6, 274.6, z, yaw=8)
    b.prop("cement_pallet", 505.6, 273.6, z, yaw=94)
    b.prop("bucket", 500.2, 276.2, z)
    b.prop("crate", 504.0, 276.6, z, yaw=35)
    b.prop("barrow", 507.0, 277.6, z, yaw=130)
    for x, y in ((521.4, 296.8), (523.4, 291.6), (521.6, 287.0)):
        desk(x, y, 90, used=x != 523.4)
    # Ceiling grid: lights in rows, some of them out.
    for x in np.arange(491.4, 527, 3.0):
        for y in np.arange(272.0, 323, 3.0):
            p = shapely.Point(x, y)
            if area.buffer(-0.5).contains(p):
                b.prop("ceiling_light", x, y, z + H, yaw=0)
    fittings.ceiling(b, area, z + H, 3.0, 491.4, 272.0)


# --- Obra 17 -------------------------------------------------------------------------------------------------------------------
def q16_2(r: Building, everyone):
    """Hotel under construction, level 9 of 14: flat slabs on columns, two cores, the last floor still in its formwork."""
    b = Builder(r.slug)
    x0, y0, x1, y1 = r.rect
    zs = [r.level(k) for k in range(r.floors + 1)]
    cols_x, cols_y = np.linspace(x0 + 0.9, x1 - 0.9, 11), np.linspace(y0 + 0.9, y1 - 0.9, 10)
    cores = [rect(496.0, 224.0, 504.0, 233.6), rect(520.4, 224.0, 528.4, 233.6)]
    void = rect(508.6, 206.0, 515.6, 213.2)  # atrium
    plate = rect(*r.rect).difference(shapely.unary_union([rect(497.0, 225.0, 503.0, 232.6), rect(521.4, 225.0, 527.4, 232.6), void]))
    b.density = 0.5
    g.floor(b, rect(*r.rect), SCREED, r.base, cell=7)
    for f in kit.ring_faces(b, rect(*r.rect), r.low, r.base, RAW):
        f.close(arris=0)
    # The lanes climb above the ground slab, so the pit has a retaining wall up to them: seen from inside and from its top.
    X0, Y0, X1, Y1 = r.rect
    high = float(max(ground(0, Y0), ground(0, Y1))) + 0.32
    if high > r.base:
        pit = rect(X0 + 0.02, Y0 + 0.02, X1 - 0.02, Y1 - 0.02)
        well = pit.buffer(-0.22, join_style="mitre")
        for f in kit.ring_faces(b, well, r.base, high, RAW, inward=True) + kit.ring_faces(b, pit, r.base, high, RAW):
            f.close(arris=0)
        g.floor(b, pit.difference(well), RAW, high, cell=0, band=0)
    for k, z in enumerate(zs[1:], 1):
        with b.element():
            g.slab(b, plate, z - 0.26, z, SCREED, side=RAW, under=RAW, bevel=0.01, cell=7.2 if k < 7 else 3.6, band=0.0 if k < 7 else 0.5)
    X, Y = (q.ravel() for q in np.meshgrid(cols_x, cols_y))
    ok = np.array([not any(c.buffer(0.6).contains(shapely.Point(p)) for c in (*cores, void)) for p in zip(X, Y)])
    X, Y = X[ok], Y[ok]
    for a, c in zip([r.base, *zs[1:-1]], zs[1:]):
        g.boxes(b, np.column_stack([X, Y, np.full(len(X), (a + c - 0.26) / 2)]), (0.25, 0.25, (c - 0.26 - a) / 2), RAW, 0.018, "tb", lods=(0, 1, 2))
    # Cores rise ahead of the slabs, with their climbing form on top.
    for core in cores:
        cx0, cy0, cx1, cy1 = core.bounds
        top = zs[-1] + 3.4
        for inner, sgn in ((core, False), (core.buffer(-0.3, join_style="mitre"), True)):
            for f in kit.ring_faces(b, inner, r.base, top, RAW, 0.4, inward=sgn):
                if (f.side == "s" and not sgn) or (f.side == "n" and sgn):
                    south = abs(f.p[1] - (cy0 if not sgn else cy0 + 0.3)) < 0.01
                    if south:
                        for z in [r.base, *zs[1:]]:
                            f.opening(f.len / 2, z + 0.0, 1.1, 2.2, "void", 0.3 if not sgn else 0.001, sill=False)
                f.close(arris=0.008 if not sgn else 0)
        g.slab(b, core.difference(core.buffer(-0.3, join_style="mitre")), top - 0.02, top, RAW, bevel=0.008, cell=0, band=0, bottom=False)
        rng = np.random.default_rng(int(cx0))
        ring = shapely.segmentize(core.buffer(-0.15, join_style="mitre").exterior, 0.3)
        for x, y in np.asarray(ring.coords)[:-1]:
            L = 0.8 + rng.normal() * 0.05
            g.tube(b, [(x, y, top - 0.02), (x + rng.normal() * 0.03, y + rng.normal() * 0.03, top + L)], 0.008, RUST, caps=False, lods=(0, 1), col=False, sides=4)
        # Working stair inside the shaft.
        for a, c in zip([r.base, *zs[1:-1]], zs[1:]):
            n = int(round((c - a) / 0.18 / 2)) * 2
            m, rise = n // 2, (c - a) / n
            xa = (cx0 + cx1) / 2
            sy = cy0 + 1.7
            with b.element():
                with b.at(xa + 1.35, sy, a, 90):
                    g.stairs(b, m, rise, 0.28, 1.25, RAW)
                with b.at(xa - 0.1 + 0.0, sy + (m - 1) * 0.28, a + m * rise, -90):
                    with b.at(0, -1.25 + 0.0, 0):
                        g.stairs(b, m, rise, 0.28, 1.25, RAW)
                g.box(b, xa - 1.4, sy + (m - 1) * 0.28, a + m * rise - 0.16, xa + 1.4, cy1 - 0.3, a + m * rise, RAW, 0.008)
                g.box(b, xa - 1.4, cy0 + 0.3, c - 0.16, xa + 1.4, sy, c, RAW, 0.008)
            # The core is wider than its stair, so the shaft stands open on both sides: a guard of site timber all the way up.
            far, half = sy + (m - 1) * 0.28, a + m * rise
            for way in ([(xa + 1.36, sy, a), (xa + 1.36, far, half), (xa + 1.36, cy1 - 0.32, half)], [(xa - 1.36, cy1 - 0.32, half), (xa - 1.36, far, half), (xa - 1.36, sy, c)],
                        [(xa + 1.36, cy0 + 0.32, c), (xa + 1.36, sy, c)], [(xa - 1.36, cy0 + 0.32, c), (xa - 1.36, sy, c)],
                        [(xa + 0.06, sy, a), (xa + 0.06, far, half)], [(xa - 0.06, far, half), (xa - 0.06, sy, c)]):
                g.railing(b, way, 1.05, "bars", DECK, plates=False, spacing=1.3)
    site_edges(b, r, zs, void)
    site_work(b, r, zs, X, Y, [*cores, void])
    top_deck(b, r, zs, X, Y, cores)
    scaffold(b, r, zs)
    crane(b, 512.1, 209.6, r.base, 62.0)
    # Site cabins on their gantry over the lane, and the hoist platform toward Q16.1.
    cabins(b, 469.7, 234.0, 474.5, 250.0, float(ground(0, 242)))
    zp = 23.5
    with b.element():
        for x in (500.2, 502.0, 503.8):
            g.beam(b, (x, 259.0, zp - 0.12), (x, 266.6, zp - 0.12), 0.1, 0.2, GALV, 0.004)
        g.boxes(b, np.column_stack([np.full(16, 502.0), 262.9 + np.arange(16) * 0.235, np.full(16, zp - 0.02)]), (2.0, 0.112, 0.02), DECK, 0.004, lods=(0, 1, 2), el=np.linspace(0.1, 0.9, 16))
        for x in (500.05, 503.95):
            g.railing(b, [(x, 263.0, zp), (x, 266.5, zp)], 1.1, "bars", GALV, plates=False)
    # Hoarding toward the street, painted by the school.
    hoarding(b, r)
    return b


def site_edges(b, r, zs, void):
    """Edge protection where no scaffold stands, props and stacked material on the floors below the top."""
    x0, y0, x1, y1 = r.rect
    vx0, vy0, vx1, vy1 = void.bounds
    for k, z in enumerate(zs[1:-1], 1):
        g.railing(b, [(vx0 - 0.15, vy0 - 0.15, z), (vx1 + 0.15, vy0 - 0.15, z), (vx1 + 0.15, vy1 + 0.15, z), (vx0 - 0.15, vy1 + 0.15, z), (vx0 - 0.15, vy0 - 0.15, z)], 1.1, "bars", DECK if k % 3 else GALV, plates=False, spacing=2.3)
    for z in zs[1:]:  # the two faces without scaffold
        g.railing(b, [(x1 - 0.15, y1 - 0.2, z), (x1 - 0.15, y0 + 0.15, z), (x0 + 0.2, y0 + 0.15, z)], 1.1, "bars", GALV, plates=False, spacing=2.4)
        g.beam(b, (x1 - 0.12, y0 + 0.2, z + 0.09), (x1 - 0.12, y1 - 0.2, z + 0.09), 0.03, 0.18, DECK, 0, lods=(0, 1), chart=False)
    rng = np.random.default_rng(17)
    # Material is landed near the hoist and the cores, in the order the trades need it, and never in the middle of a bay.
    trades = {1: ("block_stack", "cement_pallet"), 2: ("block_stack", "cement_pallet", "barrow"), 3: ("block_stack", "block_stack", "saw_bench"), 4: ("block_stack", "site_box"), 5: ("block_stack", "cement_pallet", "barrow"),
              6: ("pallet", "site_box", "crate"), 7: ("rebar_bundle", "pallet", "bucket"), 8: ("rebar_bundle", "pallet", "site_box")}
    for k, z in enumerate(zs[1:-1], 1):
        for cx, cy, n in ((502.0, 256.6, 5), (500.0, 219.6, 4), (524.4, 219.6, 4), (483.0, 250.0, 3), (538.0, 240.0, 3), (483.0, 206.0, 3)):
            row = trades[k]
            for j in range(n):
                name = row[int(rng.integers(len(row)))]
                b.prop(name, cx + (j - n / 2) * 1.9 + rng.normal() * 0.2, cy + rng.normal() * 0.35, z, yaw=float(rng.normal() * 9 + (90 if name == "rebar_bundle" else 0)))
        for x, y in ((494.2, 234.0), (506.4, 226.0), (530.4, 230.0), (486.0, 222.0)):
            b.prop(("bucket", "crate", "broom", "bucket")[int(rng.integers(4))], x + rng.normal(), y + rng.normal(), z, yaw=float(rng.uniform(0, 360)))
        # Temporary lighting: one cable per floor looped from column to column, a lamp in every bay.
        zc = zs[k + 1] - 0.3
        ys = 229.0 if k % 2 else 214.0
        P = [(x, ys, zc - (0.28 if i % 2 else 0.02)) for i, x in enumerate(np.linspace(x0 + 2, x1 - 2, 21))]
        g.tube(b, P, 0.008, RUBBER, caps=False, lods=(0, 1), col=False, sides=4)
        for p in P[1::2]:
            b.prop("site_lamp", p[0], p[1], p[2])
    for k in (1, 2, 3, 4, 5):  # corridor walls of the hotel, further along on the lower floors
        z, done = zs[k], 6 - k
        clay = RENDER if k == 1 else BRICK  # hollow brick; the plasterers have reached the first floor
        for y in (236.4, 238.2):
            run = 6.5 * done
            f = kit.Face(b, (478.0, y), (478.0 + run, y), z, z + 3.24, clay) if y < 237 else kit.Face(b, (478.0 + run, y), (478.0, y), z, z + 3.24, clay)
            for s in np.arange(3.0, run - 1, 6.5):
                f.opening(s, z + 0.01, 1.0, 2.1, "void", 0.14, sill=False)
            f.close(arris=0)
            e = kit.Face(b, (478.0 + run, y + 0.14), (478.0, y + 0.14), z, z + 3.24, clay) if y < 237 else kit.Face(b, (478.0, y - 0.14), (478.0 + run, y - 0.14), z, z + 3.24, clay)
            for s in np.arange(3.0, run - 1, 6.5):
                e.opening(run - s, z + 0.01, 1.0, 2.1, "void", 0.001, sill=False)
            e.close(arris=0)
        for i in range(int(done)):  # room walls, half height where the masons stopped
            x = 478.0 + 6.5 * (i + 1)
            g.box(b, x - 0.07, 239.6 if i % 2 else 224.0, z, x + 0.07, 255.0 if i % 2 else 236.2, z + (3.24 if i < done - 1 else 1.4), clay, 0.004, "b")
    # Rubble chute down the south face, hung from the eighth floor into a skip's reach of the ground.
    head = zs[-2] + 0.95
    b.prop("chute_hopper", 491.0, y0 - 0.62, head, yaw=180)
    for i in range(int(head - r.base - 1.6)):
        b.prop("chute_section", 491.0, y0 - 0.62, head - 0.02 - i, yaw=float(rng.normal() * 5))


def site_work(b, r, zs, X, Y, holes):
    """What each floor is waiting for. Walls rise on 1 to 5, shores carry the young slabs of 6 to 8, and everywhere lies what
    the last shift left: leads, rubble swept together, a tower on wheels, chalk on the slab, dried slurry."""
    from . import marks

    x0, y0, x1, y1 = r.rect
    rng = np.random.default_rng(1917)
    keep = shapely.unary_union([shapely.buffer(h, 1.2) for h in holes] + [rect(498.4, 252.0, 505.6, y1)])  # the way to the hoist
    clear = rect(x0 + 1.5, y0 + 1.5, x1 - 1.5, y1 - 1.5).difference(keep)
    shapely.prepare(clear)

    def spot(m=0.0):
        while True:
            x, y = rng.uniform(x0 + 2, x1 - 2), rng.uniform(y0 + 2, y1 - 2)
            if clear.contains(shapely.Point(x, y).buffer(m) if m else shapely.Point(x, y)):
                return float(x), float(y)

    for k, z in enumerate(zs[1:-1], 1):
        for _ in range(60):  # slurry, wheel tracks, shrinkage cracks
            x, y = spot()
            kind = ("puddle_stain", "crack_floor", "tyre_marks", "puddle_stain", "oil_stain")[int(rng.integers(5))]
            w, h = marks.SIZE[kind]
            big = rng.uniform(1.0, 2.6) if kind != "crack_floor" else rng.uniform(0.9, 1.4)
            marks.floor_mark(b, rng, kind, x, y, z + 0.004, w * big, h * big, opacity=rng.uniform(0.45, 1.0))
        for _ in range(9):  # barrows come and go between the hoist and the work
            marks.floor_mark(b, rng, "tyre_marks", 502.0 + rng.normal() * 1.6, rng.uniform(232.0, 258.0), z + 0.005, 4.2, 1.0, yaw=90 + float(rng.normal() * 9), opacity=rng.uniform(0.5, 1.0))
        for i in rng.choice(len(X), 5, replace=False):  # the surveyor writes beside the columns
            name = ("chalk_cross", "chalk_axis_c4", "chalk_datum", "chalk_level_n9")[int(rng.integers(3 if k < 8 else 4))]
            b.decal(name, (X[i] + 0.55, Y[i] - 0.1, z + 0.004), kit.UP, (0, 1, 0), (0.5, 0.35) if name != "chalk_cross" else (0.4, 0.4))
        for _ in range(8):  # leads from the board to wherever someone was cutting
            x, y = spot(1.0)
            n = 26
            t = np.linspace(0, 1, n)[:, None]
            end, bow = np.array([rng.uniform(-9, 9), rng.uniform(-9, 9)]), rng.normal(0, 0.9, (3, 2))
            q = np.array([x, y]) + t * end + sum(bow[i] * np.sin(np.pi * (i + 1) * t) / (i + 1) for i in range(3))  # a lead lies in slow bends
            if clear.contains(shapely.LineString(q)):
                g.tube(b, np.column_stack([q, np.full(n, z + 0.009)]), 0.008, (RUBBER, COLOUR)[k % 2], caps=False, lods=(0, 1), col=False, sides=4, service=False)
        for _ in range(7):  # rubble swept into a heap
            x, y = spot(1.2)
            m = 46
            rad = np.abs(rng.normal(0, 0.42, m))
            ang = rng.uniform(0, 6.3, m)
            H = rng.uniform(0.02, 0.09, (m, 3)) * (1.4, 1.0, 0.7)
            C = np.column_stack([x + rad * np.cos(ang), y + rad * np.sin(ang), z + H[:, 2] + np.clip(0.24 - rad * 0.4, 0, 1) * rng.random(m)])
            a = rng.uniform(0, 6.3, m)
            R = np.stack([np.stack([np.cos(a), -np.sin(a), 0 * a], 1), np.stack([np.sin(a), np.cos(a), 0 * a], 1), np.tile([0, 0, 1.0], (m, 1))], 1)
            g.boxes(b, C, H, (BRICK, RAW)[int(rng.integers(2))], 0, "b", R=R, lods=(0, 1), col=False, chart=False)
            b.prop("broom", x + 0.9, y, z, yaw=float(rng.uniform(0, 360)))
        if k in (2, 3, 5, 6):  # tower on wheels under a ceiling somebody is drilling
            x, y = spot(2.0)
            with b.at(x, y, z, float(rng.uniform(0, 90))):
                rolling_tower(b, 2.0)
        if k >= 6:  # shores under slabs younger than four weeks, closer the younger
            step = {6: 5.0, 7: 3.4, 8: 2.2}[k]
            for x in np.arange(x0 + 4, x1 - 3, step):
                for y in np.arange(y0 + 4, y1 - 3, step):
                    if clear.contains(shapely.Point(x, y)) and rng.random() < 0.8 and np.hypot(X - x, Y - y).min() > 0.8:
                        b.prop("prop_jack", x + rng.normal() * 0.06, y + rng.normal() * 0.06, z, yaw=float(rng.uniform(0, 360)))
        for _ in range({1: 9, 2: 8, 3: 8, 4: 6, 5: 5}.get(k, 0)):  # bays of blockwork, raised as far as the mortar lasted
            x, y = spot(3.0)
            L, high = rng.uniform(2.4, 5.2), rng.choice([0.6, 1.0, 1.4, 2.2])
            along = rng.random() < 0.5
            half = (L / 2, 0.07) if along else (0.07, L / 2)
            g.box(b, x - half[0], y - half[1], z, x + half[0], y + half[1], z + high, BRICK, 0.004, "b")
            c = (x - half[0] * 0.4, y - 0.0) if along else (x, y - half[1] * 0.4)
            g.box(b, c[0] - half[0] * 0.6, c[1] - half[1] * (1 if along else 0.6), z + high, c[0] + half[0] * 0.6, c[1] + half[1] * (1 if along else 0.6), z + high + 0.2, BRICK, 0.004, "b")
            b.prop("block_stack", x + (0 if along else 1.3), y + (1.3 if along else 0), z, yaw=float(rng.normal() * 8 + (0 if along else 90)))
            b.prop("bucket", x + 0.8, y - 0.9, z)


def rolling_tower(b, h):
    """Aluminium tower 1.9 x 0.8 m on castors, one platform, braces, an open rail."""
    with b.element():
        for x in (-0.95, 0.95):
            for y in (-0.4, 0.4):
                g.tube(b, [(x, y, 0.16), (x, y, h + 1.05)], 0.024, ALU, lods=(0, 1, 2))
                g.lathe(b, [(0.0, -0.03), (0.075, -0.03), (0.075, 0.03), (0.0, 0.03)], RUBBER, sides=10, x=x, y=y, z=0.08, lods=(0, 1))
            for z in np.arange(0.45, h + 1.0, 0.45):
                g.tube(b, [(x, -0.4, z), (x, 0.4, z)], 0.018, ALU, caps=False, lods=(0, 1))
        for y in (-0.4, 0.4):
            g.tube(b, [(-0.95, y, 0.4), (0.95, y, h - 0.1)], 0.016, ALU, caps=False, lods=(0, 1))
            for z in (h + 0.5, h + 1.0):
                g.tube(b, [(-0.95, y, z), (0.95, y, z)], 0.018, ALU, caps=False, lods=(0, 1))
        g.box(b, -0.93, -0.36, h - 0.03, 0.93, 0.36, h, PLY, 0.004)


def top_deck(b, r, zs, X, Y, cores):
    """Level 9: half cast, half plywood with steel laid out, starter bars at every column, props under it."""
    z = zs[-1]
    x0, y0, x1, y1 = r.rect
    rng = np.random.default_rng(19)
    for x, y in zip(X, Y):
        for dx in (-0.18, 0.0, 0.18):
            for dy in (-0.18, 0.18):
                g.tube(b, [(x + dx, y + dy, z), (x + dx + rng.normal() * 0.02, y + dy + rng.normal() * 0.02, z + 1.1 + rng.normal() * 0.04)], 0.01, RUST, caps=False, lods=(0, 1), col=False, sides=4)
        b.hit([(x - 0.2, y, z), (x + 0.2, y, z), (x + 0.2, y, z + 1.1), (x - 0.2, y, z + 1.1)], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], RUST, infill=True)
        if rng.random() < 0.6:
            for q in (0.3, 0.7):
                g.tube(b, [(x - 0.2, y - 0.2, z + q), (x + 0.2, y - 0.2, z + q), (x + 0.2, y + 0.2, z + q), (x - 0.2, y + 0.2, z + q), (x - 0.2, y - 0.2, z + q)], 0.005, RUST, caps=False, lods=(0,), col=False, sides=4)
    # Column forms standing in the north-west corner.
    for i, (x, y) in enumerate(((x0 + 0.9, y1 - 0.9), (x0 + 8.0, y1 - 0.9), (x0 + 15.1, y1 - 0.9), (x0 + 0.9, y1 - 8.0))):
        with b.element():
            g.box(b, x - 0.32, y - 0.32, z, x + 0.32, y + 0.32, z + 3.1, PLY, 0.01, "b")
            for q in np.arange(0.35, 3.0, 0.6):
                g.box(b, x - 0.42, y - 0.42, z + q, x + 0.42, y + 0.42, z + q + 0.09, COLOUR, 0.006, "", lods=(0, 1), chart=False)
            g.tube(b, [(x + 0.3, y - 0.3, z + 2.2), (x + 2.0, y - 1.6, z + 0.05)], 0.025, GALV)
    # North-west third: plywood deck with the first mat of steel, waiting for concrete. The rest was cast last week.
    form = shapely.box(x0 + 0.2, 236.0, 494.6, y1 - 0.2)
    with b.element():
        g.floor(b, form, PLY, z + 0.02, cell=2.44, band=0)
        for p, q in (((x0 + 0.2, 236.0), (494.6, 236.0)), ((494.6, 236.0), (494.6, y1 - 0.2))):
            g.beam(b, (*p, z + 0.13), (*q, z + 0.13), 0.05, 0.26, PLY, 0.003)
    n = np.arange(x0 + 1.0, 487.0, 0.2)
    m = np.arange(247.0, y1 - 0.8, 0.2)
    g.boxes(b, np.column_stack([n, np.full(len(n), 254.0), np.full(len(n), z + 0.07)]), (0.006, 7.2, 0.006), RUST, 0, "b", lods=(0,), chart=False, col=False, el=0.4)
    g.boxes(b, np.column_stack([np.full(len(m), 481.8), m, np.full(len(m), z + 0.083)]), (5.0, 0.006, 0.006), RUST, 0, "b", lods=(0,), chart=False, col=False, el=0.5)
    # Concrete line from the pump: steel pipes with couplings on trestles.
    line = [(495.4, 197.6, z + 0.45), (495.4, 233.0, z + 0.45), (490.0, 239.0, z + 0.45)]
    g.pipe(b, line, 0.0625, GALV, bend=0.5, flange=3.0, foot=z)
    for x, y, a, name in ((498.6, 250.2, 4, "site_box"), (500.4, 246.0, 92, "saw_bench"), (508.0, 240.4, 12, "block_stack"), (518.0, 236.6, 30, "pallet"), (532.0, 252.0, 80, "rebar_bundle"), (538.0, 240.4, 85, "rebar_bundle"), (514.6, 250.0, 6, "site_box"),
                          (528.0, 214.4, 0, "pallet"), (540.6, 206.0, 90, "cement_pallet"), (520.4, 204.6, 14, "saw_bench"), (506.4, 220.4, 0, "bucket"), (506.9, 220.9, 0, "bucket"), (536.0, 226.0, 200, "barrow")):
        b.prop(name, x, y, z, yaw=a)
    for x, y in ((512.0, 244.0), (521.6, 246.4), (533.4, 218.0)):  # timber and bars left on bearers
        with b.at(x, y, z, x * 13 % 40), b.element():
            for q in (-1.4, 0.0, 1.4):
                g.box(b, q - 0.04, -0.5, 0, q + 0.04, 0.5, 0.08, DECK, 0.003, "b", lods=(0, 1), chart=False)
            for i in range(3):
                for j in range(5):
                    if i * 5 + j < 12:
                        g.box(b, -2.0 + (j % 2) * 0.1, -0.45 + j * 0.19, 0.08 + i * 0.05, 2.0, -0.28 + j * 0.19, 0.127 + i * 0.05, DECK, 0, "b", lods=(0, 1), chart=False)
    # Stacks a runner has to read: ply, bars, props, a skip.
    for i, (x, y, a) in enumerate(((486.0, 252.0, 3), (488.8, 246.0, 92), (483.2, 238.0, -4))):
        with b.at(x, y, z, a):
            n = (9, 14, 6)[i]
            for j in range(n):
                g.box(b, -1.22 + rng.normal() * 0.02, -0.61 + rng.normal() * 0.02, 0.1 + j * 0.022, 1.22, 0.61, 0.12 + j * 0.022, PLY, 0.002, "", lods=(0, 1), chart=False)
            for q in (-0.9, 0.9):
                g.box(b, q - 0.05, -0.6, 0, q + 0.05, 0.6, 0.1, DECK, 0.004, "b", lods=(0, 1))
    for x, y, a in ((492.0, 256.2, 2), (479.6, 229.0, 88), (493.0, 214.0, 20), (481.2, 214.6, 91)):
        b.prop("rebar_bundle", x, y, z, yaw=a)
    for x, y, a in ((489.6, 238.6, 12), (480.0, 245.0, 100), (491.6, 221.0, 4), (484.6, 206.0, 60)):
        b.prop("cement_pallet" if x > 485 else "pallet", x, y, z, yaw=a)
    with b.at(494.0, 246.0, z, 15), b.element():  # concrete skip
        g.lathe(b, [(0.12, 0.35), (0.75, 1.15), (0.78, 1.75), (0.72, 1.75), (0.7, 1.18), (0.1, 0.4)], COLOUR, sides=16)
        for a in (0.4, 2.0, 3.55, 5.1):
            g.tube(b, [(0.7 * np.cos(a), 0.7 * np.sin(a), 1.0), (0.75 * np.cos(a), 0.75 * np.sin(a), 0.0)], 0.03, COLOUR, lods=(0, 1))
    b.prop("barrow", 486.4, 242.0, z, yaw=200)
    b.prop("bucket", 487.4, 241.4, z)
    b.prop("crate", 481.4, 253.6, z, yaw=20)
    # Props under the last two slabs.
    for zz in zs[-3:-1]:
        gx, gy = np.meshgrid(np.arange(x0 + 2.4, 500, 1.8), np.arange(y0 + 2.4, y1 - 1, 3.6))
        for x, y in zip(gx.ravel(), gy.ravel()):
            if not any(c.buffer(0.3).contains(shapely.Point(x, y)) for c in cores):
                b.prop("prop_jack", x + rng.normal() * 0.05, y + rng.normal() * 0.05, zz, yaw=float(rng.uniform(0, 90)), scale=(zs[2] - zs[1] - 0.26) / 3.05)


def scaffold(b, r, zs):
    """Tube-and-coupler scaffold on the west and north faces: standards, ledgers, boards, ladders, ties, torn netting."""
    x0, y0, x1, y1 = r.rect
    G, W = 0.35, 0.95  # gap to the slab edge, width of the lift
    lift = 2.0
    top = zs[-1] + 1.4
    z0 = r.base - 0.3
    lifts = np.arange(z0 + 2.1, top - 0.6, lift)
    for (p, q) in (((x0, y1 + 1.2), (x0, y0)), ((524.0, y1), (x0 - 1.2, y1))):
        f = kit.Face(b, p, q, z0, top, GALV)
        if f.side != "w" and f.side != "n":
            raise ValueError(f.side)
        n = int(f.len / 2.4)
        S = np.linspace(0.0, f.len, n + 1)
        rng = np.random.default_rng(len(S))
        # Nobody walks bent double under a deck: the lifts begin 2 m clear of the highest ground along this face.
        foot = np.array([[float(ground(*f.pt(s, 0, o)[:2])) + 0.1 for o in (G, G + W)] for s in S])
        clear = lifts > foot.max() + 1.95
        with b.element():
            for s, feet in zip(S, foot):
                for o, zg in zip((G, G + W), feet):
                    jog = rng.normal() * 0.01
                    g.tube(b, [f.pt(s + jog, zg, o), f.pt(s, top + rng.uniform(-0.3, 0.5), o)], 0.024, GALV, caps=False, lods=(0, 1, 2), sides=6)
                    f.block(s - 0.1, s + 0.1, zg - 0.03, zg, o - 0.1, o + 0.1, DECK, 0.004, "", lods=(0,), chart=False)
            for z in lifts[clear]:
                # The hoist bay on Rua da Cordoaria stays open: panels come in over the landing.
                bay = (524.0 - 504.2, 524.0 - 499.8) if f.side == "n" and abs(z + 0.5 - 23.9) < 1.3 else None
                for dz, o in ((0, G), (0, G + W), (0.5, G + W + 0.03), (1.02, G + W + 0.03)):
                    for a, c in ((0, bay[0]), (bay[1], f.len)) if bay and dz else ((0, f.len),):
                        g.tube(b, [f.pt(a, z + dz, o), f.pt(c, z + dz, o)], 0.024, GALV, lods=(0, 1, 2) if dz != 0.5 else (0, 1), sides=6)
                for s in S:
                    g.tube(b, [f.pt(s, z - 0.03, G - 0.08), f.pt(s, z - 0.03, G + W + 0.08)], 0.024, GALV, lods=(0, 1), sides=6)
        for z in lifts[clear]:  # boards in 2.4 m lengths, four abreast, never quite tight
            m = len(S) - 1
            for j in range(4):
                miss = rng.random(m) < 0.035
                a = S[:-1][~miss]
                o = G + 0.06 + j * 0.225
                L = (S[1] - S[0]) + 0.06
                f.blocks(a + rng.normal(size=len(a)) * 0.03, a + L, z + 0.022, z + 0.06, o, o + 0.215, DECK, 0, "", lods=(0,), el=rng.random(len(a)), chart=False)
            with b.aside():  # from a distance a lift is one deck
                f.block(0, f.len, z + 0.022, z + 0.06, G + 0.06, G + 0.95, DECK, 0, "", lods=(1, 2), chart=False)
            shut = ~((f.side == "n") & (abs(z + 0.5 - 23.9) < 1.3) & (S[1:] > 19.8) & (S[:-1] < 24.2))
            f.blocks(S[:-1][shut], S[1:][shut], z + 0.06, z + 0.21, G + W - 0.03, G + W, DECK, 0, "b", lods=(0, 1), chart=False)
        for i in range(0, len(S) - 2, 5):  # raking braces, the outside plane only
            for z in lifts[::3]:
                g.tube(b, [f.pt(S[i], z, G + W + 0.05), f.pt(S[i + 2], min(z + 3 * lift, top), G + W + 0.05)], 0.024, GALV, lods=(0, 1), sides=6)
        for li, z in enumerate(lifts[:-1]):  # ladder in alternate ends of one bay
            if not clear[li]:
                continue
            s = S[4] + (0.4 if li % 2 else 1.4)
            for e in (-0.2, 0.2):
                g.beam(b, f.pt(s + e, z + 0.06, G + 0.2), f.pt(s + e, z + lift + 1.0, G + 0.75), 0.03, 0.06, ALU, 0.002, lods=(0, 1), chart=False)
            for t in np.arange(0.12, 0.98, 0.1):
                g.tube(b, [f.pt(s - 0.2, z + 0.06 + t * (lift + 0.94), G + 0.2 + 0.55 * t), f.pt(s + 0.2, z + 0.06 + t * (lift + 0.94), G + 0.2 + 0.55 * t)], 0.013, ALU, caps=False, lods=(0, 1), sides=5)
        for li, z in enumerate(lifts[clear]):  # bricks and clips left on the boards, a step to clear every five bays
            for s in S[3 + 2 * (li % 2):-2:5]:
                f.prop("crate", s + 1.0, z + 0.06, G + W / 2, yaw=90)
        # Debris netting, laced to the standards bay by bay and lift by lift.
        for i0, i1, k0, k1 in ((8, 14, 6, 15), (15, 18, 9, 15), (1, 3, 11, 15)):
            for i in range(i0, min(i1, len(S) - 1)):
                for z in lifts[k0 + 1: k1]:
                    f.prop("net_panel", (S[i] + S[i + 1]) / 2, z, G + W + 0.08)


def crane(b, x, y, z0, h):
    """Tower crane: lattice mast 2 m square through the atrium, slewing unit, 42 m jib over the block, counterweights."""
    with b.element(0.75):
        half = 0.95
        top = z0 + h
        for sx in (-1, 1):
            for sy in (-1, 1):
                g.box(b, x + sx * half - 0.08, y + sy * half - 0.08, z0, x + sx * half + 0.08, y + sy * half + 0.08, top, COLOUR, 0.006, "tb", lods=(0, 1, 2))
        zz = np.arange(z0, top - 0.5, 1.5)
        c = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) * half + (x, y)
        for i, z in enumerate(zz):
            for k in range(4):
                p, q = c[k], c[(k + 1) % 4]
                if i % 2:
                    p, q = q, p
                g.beam(b, (*p, z), (*q, z + 1.5), 0.06, 0.06, COLOUR, 0, lods=(0, 1, 2), chart=False)
                g.beam(b, (*c[k], z), (*c[(k + 1) % 4], z), 0.06, 0.06, COLOUR, 0, lods=(0, 1), chart=False)
        g.box(b, x - 1.7, y - 1.7, z0 - 0.1, x + 1.7, y + 1.7, z0 + 0.7, RAW, 0.02, "b")
        with b.at(x + 0.45, y - 0.55, 0, 0):
            for q in (-0.2, 0.2):
                g.tube(b, [(q, 0, z0 + 0.8), (q, 0, top)], 0.018, GALV, lods=(0, 1))
            for z in np.arange(z0 + 1, top, 0.3):
                g.tube(b, [(-0.2, 0, z), (0.2, 0, z)], 0.011, GALV, caps=False, lods=(0, 1), sides=5)
        with b.at(x, y, top, -28):  # jib parked with the wind
            g.lathe(b, [(1.3, 0), (1.35, 0.1), (1.35, 0.8), (1.2, 0.9), (0, 0.9)], COLOUR)
            g.box(b, -0.9, -2.3, 0.4, 0.9, -1.2, 2.6, ENAMEL, 0.05)
            g.quad(b, [(-0.8, -2.31, 1.0), (0.8, -2.31, 1.0), (0.8, -2.31, 2.4), (-0.8, -2.31, 2.4)], GLASS, chart=False)
            z1 = 3.0
            for L, d in ((42.0, 1), (-13.0, -1)):
                hh = 1.5 if d > 0 else 0.9
                for yy in (-0.65, 0.65):
                    g.beam(b, (0, yy, z1), (L, yy, z1), 0.12, 0.12, COLOUR, 0, lods=(0, 1, 2), chart=False)
                g.beam(b, (0, 0, z1 + hh), (L * 0.98, 0, z1 + hh), 0.12, 0.12, COLOUR, 0, lods=(0, 1, 2), chart=False)
                n = int(abs(L) / 1.5)
                q = np.linspace(0, L, n + 1)
                for a, e in zip(q[:-1], q[1:]):
                    for yy in (-0.65, 0.65):
                        g.beam(b, (a, yy, z1), ((a + e) / 2, 0, z1 + hh), 0.05, 0.05, COLOUR, 0, lods=(0, 1), chart=False, col=False)
                        g.beam(b, ((a + e) / 2, 0, z1 + hh), (e, yy, z1), 0.05, 0.05, COLOUR, 0, lods=(0, 1), chart=False, col=False)
                    g.beam(b, (a, -0.65, z1), (a, 0.65, z1), 0.05, 0.05, COLOUR, 0, lods=(0, 1), chart=False)
            g.box(b, -0.5, -0.5, 0.9, 0.5, 0.5, 9.0, COLOUR, 0.01, "b", lods=(0, 1, 2))
            for e in (28.0, -12.4):
                g.tube(b, [(0, 0, 8.9), (e, 0, z1 + (1.5 if e > 0 else 0.9))], 0.03, GALV, lods=(0, 1, 2))
            for i in range(4):
                g.box(b, -12.6 + i * 0.75, -1.1, z1 - 2.3, -11.9 + i * 0.75, 1.1, z1 - 0.1, RAW, 0.02)
            g.box(b, 23.4, -0.8, z1 - 0.35, 25.0, 0.8, z1 - 0.1, DARK, 0.02)
            for yy in (-0.3, 0.3):
                g.tube(b, [(24.2, yy, z1 - 0.3), (24.2, yy * 0.5, -12.0)], 0.008, GALV, lods=(0, 1, 2), sides=4)
            g.box(b, 23.9, -0.3, -13.0, 24.5, 0.3, -12.0, COLOUR, 0.04)


def cabins(b, x0, y0, x1, y1, z0):
    """Site offices in two storeys on a steel gantry, so the lane stays open below."""
    deck = 14.2 - 5.2 - 0.0
    with b.element():
        for y in np.arange(y0 + 0.3, y1, 3.85):
            for x in (x0 + 0.15, x1 - 0.15):
                g.box(b, x - 0.1, y - 0.1, z0, x + 0.1, y + 0.1, deck - 0.3, GALV, 0.006, "b")
            g.beam(b, (x0, y, deck - 0.15), (x1, y, deck - 0.15), 0.16, 0.3, GALV, 0.005)
        for x in (x0 + 0.15, x1 - 0.15):
            g.beam(b, (x, y0, deck - 0.42), (x, y1, deck - 0.42), 0.14, 0.26, GALV, 0.005)
    for lv in range(2):
        for i in range(2):
            a, c = y0 + 0.1 + i * 7.9, y0 + 7.8 + i * 7.9
            zb, zt = deck + lv * 2.6, deck + lv * 2.6 + 2.55
            with b.element():
                fs = {f.side: f for f in kit.ring_faces(b, rect(x0 + 0.95, a, x1 - 0.2, c), zb, zt, ENAMEL)}
                fs["w"].opening(1.4, zb + 0.14, 0.95, 2.05, "door", 0.05, sill=False, frame=GALV)
                for s in (3.4, 5.8):
                    fs["w"].opening(s, zb + 1.0, 1.3, 1.05, "slide", 0.05, blind=(0.4, 0.0, 0.9, 0.2)[lv * 2 + i], frame=WHITE)
                fs["n" if i else "s"].opening(1.8, zb + 1.0, 1.3, 1.05, "slide", 0.05, frame=WHITE)
                for f in fs.values():
                    f.close(arris=0.006)
                    for s in (0.06, f.len - 0.06):
                        f.block(s - 0.06, s + 0.06, zb, zt, 0, 0.012, COLOUR, 0.004, "k", lods=(0, 1), chart=False)
                    f.block(0, f.len, zt - 0.16, zt, 0, 0.012, COLOUR, 0.004, "k", lods=(0, 1), chart=False)
                    f.block(0, f.len, zb, zb + 0.14, 0, 0.012, COLOUR, 0.004, "k", lods=(0, 1), chart=False)
                g.slab(b, rect(x0 + 0.95, a, x1 - 0.2, c), zt - 0.02, zt + 0.0, GALV, bevel=0.005, cell=2, bottom=False)
            fs["w"].condenser(7.0, zb + 1.6, "ac_small")
        grate(b, x0, y0, x0 + 0.95, y1, deck + lv * 2.6)
        g.railing(b, [(x0 + 0.03, y0, deck + lv * 2.6), (x0 + 0.03, y1, deck + lv * 2.6)], 1.05, "bars", GALV, plates=False)


def hoarding(b, r):
    """Plywood hoarding 2.4 m high on the lane and Rua da Cordoaria, with a gate, notices and mesh above."""
    x0, y0, x1, y1 = r.rect
    for p, q in (((x0 - 1.42, y1 + 1.42), (x0 - 1.42, y0 - 1.0)), ((x1, y1 + 1.42), (x0 - 1.42, y1 + 1.42)), ((x0 - 1.42, y0 - 1.0), (x1, y0 - 1.0))):
        p, q = np.array(p), np.array(q)
        L = np.linalg.norm(q - p)
        n = int(L / 1.22)
        d = (q - p) / L
        for i in range(n):
            a, c = p + d * (i * L / n + 0.003), p + d * ((i + 1) * L / n - 0.003)
            m = (a + c) / 2
            z = float(ground(0, m[1])) + 0.08
            if p[0] == q[0] and abs(m[1] - 222.0) < 3.0:
                continue  # gate stands open
            f = kit.Face(b, a, c, z, z + 2.44, PLY)
            f.block(0, f.len, z, z + 2.44, -0.018, 0, WHITE if i % 7 else PLY, 0.002, "", lods=(0, 1, 2), chart=True)
            if i % 2 == 0:
                f.block(0.0, 0.09, z, z + 2.5, -0.1, -0.02, DECK, 0.004, "", lods=(0, 1), chart=False)
            if i % 9 == 4:
                f.block(0.25, 0.95, z + 1.2, z + 2.0, 0, 0.004, ENAMEL if i % 2 else COLOUR, 0.001, "k", lods=(0, 1), chart=False, col=False)


BUILDERS = {"Q16.1": q16_1, "Q16.2": q16_2}
