"""Records Annex, where the game begins: a precast archive of 1974 with a glass top floor of 2016.

Enterable: the archive room half a storey below the top floor, a stair around a lift shaft, and the stair head whose door opens east.
Storey and shot numbers follow docs/story/script.md, intro shots 5 to 9.
"""
from __future__ import annotations

import numpy as np

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import facades as fc
from . import kit
from .house import House, rect
from .kit import ALU, CLEAR, DARK, ENAMEL, GALV, MEMBRANE, OAK, PRECAST, RAW, RUBBER, SCREED, WHITE
from .plan import Building
from .q15 import chimney_stack

BOARD, TERRAZZO = MAT["plasterboard"], MAT["terrazzo"]
#: Inner faces of the stairwell and of the archive room, and its floor: five metres and a half below the roof.
WELL = (86.0, 405.7, 91.4, 412.1)
ROOM = (86.0, 400.6, 92.0, 405.45)
FLUE = 33.2  # mouth of the boiler flue, 7 degrees above the eye of someone at the drawer
LIFT = (87.65, 407.35, 89.75, 410.45)
FLIGHT = 1.5
FLOOR = 28.48
DOOR_Y, DOOR_W, DOOR_H = 411.25, 1.0, 2.1
ROOM_DOOR = 87.3
WINDOW = (89.0, 1.7, FLOOR + 1.05, 1.27)  # centre x, width, sill, height


def annex(r: Building, everyone):
    h = House(r, everyone).shell(1.0, 0.3, "precast")
    b, z = h.b, r.top
    glass = r.level(5)
    for f in h.faces:
        n = max(2, int(round(f.len / 3.8)))
        S = (np.arange(n) + 0.5) * f.len / n
        w = f.len / n
        for k in range(r.floors):
            lo, hi = r.level(k), r.level(k + 1)
            for i, s in enumerate(S):
                if f.side == "s" and k == 4 and abs(f.pt(s, 0)[0] - WINDOW[0]) < 4.4:
                    continue
                if k == 5:
                    f.opening(s, lo + 0.35, w - 0.5, hi - lo - 0.8, "shop", 0.45, sill=False, frame=DARK)
                elif k == 0 and f.street and i % 3 == 1:
                    f.opening(s, f.base + 0.3, 2.4, 3.6, "garage" if i % 2 else "louvre", 0.3, blind=1.0, sill=False, frame=GALV)
                elif (i * 2 + k) % 5 == 0:
                    f.opening(s, lo + 1.7, 0.5, 1.6, "fix", 0.4, sill=False, frame=DARK)
        at = None
        if f.side == "s":
            at = abs(WINDOW[0] - f.p[0]) / abs(f.d[0])
            if 1.5 < at < f.len - 1.5:
                if not f.opening(at, WINDOW[2], WINDOW[1], WINDOW[3], "void", 0.08, sill=False):
                    raise ValueError("the archive window does not fit its wall")
                f.band(WINDOW[2] - 0.2, [(0, 0), (0.12, 0), (0.12, 0.12), (0, 0.16)], PRECAST, s0=at - 1.1, s1=at + 1.1, lods=(0, 1))
            else:
                at = None
        q = np.append(S - w / 2, f.len)
        q = q[(q > 0.2) & (q < f.len - 0.2)]
        with b.element():  # precast ribs run past the blind stack floors and stop under the glass
            f.blocks(q - 0.16, q + 0.16, f.z0 + 0.3, glass - 0.15, 0, 0.32, PRECAST, 0.015, "kb")
        for k in range(1, 6):
            # The archive window stands taller than its storey, so the top cornice stops at its surround.
            for s0, s1 in [(0, at - 1.1), (at + 1.1, f.len)] if at and k == 5 else [(0, f.len)]:
                f.block(s0, s1, r.level(k) - 0.18, r.level(k) + 0.02, 0, 0.2 if k < 5 else 0.5, PRECAST, 0.012, "k")
    fc.street_services(h, max((f for f in h.faces if f.side == "w"), key=lambda f: f.len), pipes=(2.0, 22.0), meters=(4.0,), cable_z=r.level(1) - 0.6)
    h.close()
    clear = h.roofs[0].clear
    x0, y0, x1, y1 = WELL
    kit.roof_surface(b, clear.difference(rect(x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15)), z, "membrane", [(90.0, 402.4), (22.0, 406.0), (22.0, 446.0), (60.0, 444.4)], cell=1.8)
    stair_head(b, z)
    # Plant for the stacks: dry, cool air is what an archive buys. It stands west, so the way east is open.
    b.prop("ahu", 74.0, 404.6, z, yaw=0)
    b.prop("ahu", 65.0, 404.8, z, yaw=0)
    g.duct(b, [(76.3, 404.6, z + 1.0), (79.6, 404.6, z + 1.0), (79.6, 407.6, z + 1.0)], 0.7, 0.6, foot=z)
    g.box(b, 78.9, 407.2, z, 80.3, 408.6, z + 1.6, GALV, 0.012, "b")
    kit.condenser_row(b, 52.0, 404.0, z, 4, 1.25, 0, "ac_twin", to=(50.6, 407.4))
    g.cable_tray(b, [(84.6, 408.8, z + 0.3), (81.0, 408.8, z + 0.3), (81.0, 403.0, z + 0.3), (57.0, 403.0, z + 0.3)], 0.25, foot=z)
    for x, y in ((40.0, 405.6), (30.0, 407.4), (22.0, 420.0), (20.0, 436.0), (88.6, 432.0), (89.4, 440.4)):
        b.prop("roof_fan", x, y, z, yaw=x * 7)
    for x, y in ((92.8, 403.4), (87.2, 420.6), (91.4, 427.0), (34.0, 443.4), (78.0, 443.0)):
        b.prop("vent_pipe", x, y, z)
    kit.walkway(b, [(92.6, DOOR_Y), (94.0, DOOR_Y), (94.0, 444.6), (88.0, 444.6)], z)
    kit.rooflight(b, 88.8, 424.0, 2.4, 1.4, z)
    kit.rooflight(b, 88.8, 436.0, 2.4, 1.4, z)
    b.prop("switch_box", 77.4, 406.4, z, yaw=180)
    b.prop("dish", 84.95, 409.6, z + 1.5, yaw=-90)
    b.prop("yagi", 86.4, 416.2, z, yaw=20)
    b.prop("chair_plastic", 92.7, 407.4, z, yaw=100)  # where the guards smoke
    b.prop("bucket", 93.2, 406.6, z)
    # The flue that shot 5 sees through the wired glass: the boilers stand in the motor pool below.
    chimney_stack(b, 90.4, 380.0, everyone["Q01.3"].top, FLUE)
    b.fact("places", "boiler_flue", pos=(90.4, 380.0, FLUE), toward=(0, 1, 0))
    b.fact("places", "annex_roof_door", pos=(x1 + 0.22, DOOR_Y, z + 0.17), toward=(1, 0, 0))
    b.fact("doors", "roof", pos=(x1 + 0.22, DOOR_Y, z + 0.17), toward=(1, 0, 0), hinge=(x1 + 0.12, DOOR_Y - DOOR_W / 2, z + 0.17), prop="door_roof_bar", width=DOOR_W, height=DOOR_H)
    return b


def _openings(face, spots, sides):
    """Cut spots (axis coordinate, z, width, height) into a face."""
    axis = 0 if face.side in "ns" else 1
    for at, z, w, h in spots.get(sides[face.side], ()):
        face.opening(abs(at - face.p[axis]), z, w, h, "void", 0.001 if face.z0 < 0 else face.reveal, sill=False)


def stair_head(b, z):
    """Head of the stair: door to the east, a north window and a rooflight, so light grows on the way up."""
    x0, y0, x1, y1 = WELL
    t, top = 0.22, z + 2.75
    outer, inner = rect(x0 - t, y0 - t, x1 + t, y1 + t), rect(*WELL)
    spots = {"e": [(DOOR_Y, z + 0.17, DOOR_W, DOOR_H)], "n": [((x0 + x1) / 2, z + 1.1, 3.2, 1.1)]}
    for f in kit.ring_faces(b, outer, z - 0.05, top, ENAMEL):
        f.reveal = t
        _openings(f, spots, {k: k for k in "nesw"})
        if f.side == "n":
            f.fill[-1].update(kind="fix", depth=0.1, frame=DARK, col=CLEAR)
            f.holes[-1] = (*f.holes[-1][:4], 0.1)
        f.close()
        if f.side == "e":
            s = abs(DOOR_Y - f.p[1])
            f.block(s - 0.6, s + 0.6, z, z + 0.17, -0.05, 0.35, SCREED, 0.01, "b")
            f.prop("lamp_bulkhead", s, z + 2.4)
            b.decal("sign_keep_this_door_closed", f.pt(s - 0.85, z + 1.6, 0.004), f.n, kit.UP, (0.3, 0.14))
    for f in kit.ring_faces(b, inner, z - 0.3, top, BOARD, inward=True):
        f.reveal = 0.001
        _openings(f, spots, dict(zip("nesw", "swne")))
        f.close(arris=0)
    glass = rect(x0 + 1.7, y0 + 1.2, x1 - 0.5, y1 - 0.5)
    with b.element():
        g.slab(b, outer.buffer(0.15, join_style="mitre").difference(glass), top, top + 0.16, MEMBRANE, side=ENAMEL, under=BOARD, cell=1.6)
    a = np.array(glass.bounds)
    P = [(a[0], a[1], top + 0.2), (a[2], a[1], top + 0.2), (a[2], a[3], top + 0.2), (a[0], a[3], top + 0.2)]
    g.quad(b, P, CLEAR, chart=False, two_sided=True)
    for q in np.linspace(a[0], a[2], 5):
        g.beam(b, (q, a[1] - 0.05, top + 0.2), (q, a[3] + 0.05, top + 0.2), 0.05, 0.07, ALU, 0.004, lods=(0, 1, 2), chart=False)


def annex_inside(r: Building, everyone):
    b = Builder("q01_1_in", kind="interior")
    b.density = 1.5
    x0, y0, x1, y1 = WELL
    z, zr = FLOOR, r.top
    tone = 0.45
    lx0, ly0, lx1, ly1 = LIFT

    def walls(poly, lo, hi, mat, spots=None):
        out = []
        for f in kit.ring_faces(b, poly, lo, hi, mat, tone, inward=True):
            f.reveal = 0.001
            _openings(f, spots or {}, dict(zip("nesw", "swne")))
            f.close(arris=0)
            out.append(f)
        return out

    # --- stairwell: three flights around the lift ---
    walls(rect(*WELL), z, zr - 0.3, BOARD, {"s": [(ROOM_DOOR, z, 0.95, 2.1)]})
    total = zr + 0.02 - z
    n = (12, 11, 11)
    rise, going = total / sum(n), 0.285
    south, north = ly0, ly1
    with b.element(tone):
        g.box(b, x0, y0, z - 0.2, x1, y1, z, TERRAZZO, 0, "frklb")
        level = z
        ends = []
        for k, m in enumerate(n):
            run = (m - 1) * going
            up_north = k != 1
            x = x0 if up_north else x1 - FLIGHT
            if up_north:
                with b.at(x + FLIGHT, north - run, level, 90):
                    g.stairs(b, m, rise, going, FLIGHT, TERRAZZO, side_mat=BOARD)
                if north - run - south > 0.02 and k:
                    g.box(b, x, south, level - 0.18, x + FLIGHT, north - run, level, TERRAZZO, 0.004, "")
            else:
                with b.at(x, south + run, level, -90):
                    g.stairs(b, m, rise, going, FLIGHT, TERRAZZO, side_mat=BOARD)
                g.box(b, x, south + run, level - 0.18, x1, north, level, TERRAZZO, 0.004, "")
            level += m * rise
            ends.append(level)
            ya, yb = (north, y1) if up_north else (y0, south)
            g.box(b, x0, ya, level - 0.18, x1, yb, level, TERRAZZO, 0.006, "")
    for k, m in enumerate(n):  # handrails on the lift side, one on the wall
        lo, hi = ([z] + ends)[k], ends[k]
        run = (m - 1) * going
        up = np.array([0, 0, 0.95])
        if k != 1:
            p, q = np.array([x0 + FLIGHT + 0.06, north - run, lo]), np.array([x0 + FLIGHT + 0.06, north, hi])
            wall = x0 + 0.07
        else:
            p, q = np.array([x1 - FLIGHT - 0.06, south + run, lo]), np.array([x1 - FLIGHT - 0.06, south, hi])
            wall = x1 - 0.07
        g.tube(b, [p + up, q + up], 0.022, OAK, lods=(0, 1, 2))
        g.tube(b, [(wall, p[1], lo + 0.95), (wall, q[1], hi + 0.95)], 0.022, OAK, lods=(0, 1, 2))
        t = np.linspace(0.04, 0.96, 18)[:, None]
        g.boxes(b, p + (q - p) * t + up / 2, (0.006, 0.006, 0.46), DARK, 0, "tb", lods=(0, 1), col=False, chart=False)
        b.hit([p, q, q + up, p + up], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], DARK, infill=True)
    # Guard along the open edge of the top landing, over the second flight.
    g.railing(b, [(x1 - FLIGHT - 0.05, north + 0.03, ends[2]), (x1, north + 0.03, ends[2])], 1.0, "balusters", DARK, plates=False)
    # Lift shaft with its door on the middle landing, dark since the maintenance began.
    mid = ends[1]
    for f in kit.ring_faces(b, rect(*LIFT), z, zr + 2.7, RAW, tone):
        f.close()
        if f.side == "s":
            c = f.len / 2
            f.blocks([c - 0.62, c + 0.54, c - 0.62], [c - 0.54, c + 0.62, c + 0.62], [mid, mid, mid + 2.12], [mid + 2.12, mid + 2.12, mid + 2.22], 0, 0.05, ALU, 0.004, "k")
            f.blocks([c - 0.54, c + 0.004], [c - 0.004, c + 0.54], [mid, mid], [mid + 2.12, mid + 2.12], 0, 0.02, ALU, 0.003, "k")
            f.block(c + 0.72, c + 0.82, mid + 1.0, mid + 1.2, 0, 0.015, DARK, 0.002, "k", lods=(0,), chart=False)
            b.decal("sign_lift_out_of_service", f.pt(c - 0.27, mid + 1.5, 0.024), f.n, kit.UP, (0.297, 0.21))
    # The way down is locked: a mesh gate across the lower flight.
    e = kit.Face(b, (x1 - FLIGHT, south), (x1, south), z, z + 1.86, BOARD, tone)
    e.leaf(0.28, 1.22, z, z + 1.8, 0.0, GALV, panels=0)
    e.close(arris=0)
    b.decal("sign_no_entry_except_site_staff", e.pt(0.75, z + 1.45, 0.04), e.n, kit.UP, (0.36, 0.18))
    east = kit.Face(b, (x1, y1), (x1, y0), zr - 0.3, zr + 2.7, BOARD)
    s = abs(DOOR_Y - east.p[1])
    east.block(s + 0.72, s + 0.92, zr + 1.35, zr + 1.62, 0, 0.05, ENAMEL, 0.006, "k", lods=(0, 1), chart=False)  # speaker beside the door
    k = np.arange(6)
    east.blocks(s + 0.745 + 0 * k, s + 0.895, zr + 1.39 + k * 0.034, zr + 1.402 + k * 0.034, 0.05, 0.053, DARK, 0, "k", lods=(0,), chart=False, col=False)
    b.decal("sign_roof_access", east.pt(s + 0.82, zr + 1.85, 0.004), east.n, kit.UP, (0.3, 0.2))
    for zz, x, y, yaw in ((z + 2.3, x0 + 0.02, y0 + 0.8, 90), (ends[0] + 2.2, x0 + 0.02, y1 - 0.8, 90), (mid + 1.75, x1 - 0.02, y0 + 0.8, -90)):
        b.prop("lamp_bulkhead", x, y, zz, yaw=yaw)

    # --- archive room ---
    rx0, ry0, rx1, ry1 = ROOM
    H = 2.6
    wx, ww, ws, wh = WINDOW
    walls(rect(*ROOM), z, z + H, BOARD, {"n": [(ROOM_DOOR, z, 0.95, 2.1)], "s": [(wx, ws, ww, wh)]})
    with b.element(tone):
        g.floor(b, rect(*ROOM), RUBBER, z, cell=1.2)
        g.floor(b, rect(*ROOM), RAW, z + H, cell=1.5, down=True)
    g.box(b, ROOM_DOOR - 0.48, ry1, z - 0.02, ROOM_DOOR + 0.48, y0, z, TERRAZZO, 0, "")
    for a, c in ((ROOM_DOOR - 0.475, ry1), (ROOM_DOOR + 0.475, ry1)):  # jambs through the wall
        g.quad(b, [(a, ry1, z), (a, y0, z), (a, y0, z + 2.1), (a, ry1, z + 2.1)], BOARD, two_sided=True)
    g.quad(b, [(ROOM_DOOR - 0.48, ry1, z + 2.1), (ROOM_DOOR + 0.48, ry1, z + 2.1), (ROOM_DOOR + 0.48, y0, z + 2.1), (ROOM_DOOR - 0.48, y0, z + 2.1)][::-1], BOARD)
    # Deep reveal of the south wall and wired glass near its outer face.
    ye = 399.87  # the outer wall runs a little askew: 399.81 to 399.89 across the window
    a0, a1 = wx - ww / 2, wx + ww / 2
    for P in ([(a0, ry0, ws), (a1, ry0, ws), (a1, ye, ws), (a0, ye, ws)][::-1], [(a0, ry0, ws + wh), (a1, ry0, ws + wh), (a1, ye, ws + wh), (a0, ye, ws + wh)], [(a0, ye, ws), (a0, ry0, ws), (a0, ry0, ws + wh), (a0, ye, ws + wh)][::-1], [(a1, ye, ws), (a1, ry0, ws), (a1, ry0, ws + wh), (a1, ye, ws + wh)]):
        g.quad(b, P, BOARD, two_sided=True)
    out = kit.Face(b, (a0, ye + 0.08), (a1, ye + 0.08), ws, ws + wh, CLEAR)
    g.ring_frame(b, out.pt([0.0], [ws], [0.0]), out.d, [ww], [wh], [(0, 0.03), (0.05, 0.03), (0.05, -0.03)], DARK, lods=(0, 1, 2))
    g.panes(b, out.pt([0.05], [ws + 0.05], [0.0]), out.d, [ww - 0.1], [wh - 0.1], CLEAR, back=True, lods=(0, 1, 2))
    q, v = np.arange(0.06, ww - 0.05, 0.025), np.arange(0.06, wh - 0.05, 0.025)
    for flip in (0.002, -0.002):  # the wire, seen from both sides
        out.blocks(q - 0.0004, q + 0.0004, ws + 0.05, ws + wh - 0.05, flip, flip + 0.0004, GALV, 0, "tb", lods=(0,), chart=False, col=False)
        out.blocks(0.05, ww - 0.05, ws + v - 0.0004, ws + v + 0.0004, flip, flip + 0.0004, GALV, 0, "lr", lods=(0,), chart=False, col=False)
    # Shelving on both sides, floor clear before the window where the drawer cabinet stands.
    rng = np.random.default_rng(1974)
    for side, x, yaw in (("w", rx0 + 0.01, 90), ("e", rx1 - 0.01, -90)):
        for i in range(5):
            y = ry0 + 0.45 + i * 0.84
            if side == "w" and i == 4:
                continue  # the door swings here
            b.prop("shelf", x, y, z, yaw=yaw)
            for zz in (0.1, 0.47, 0.84, 1.21, 1.58):
                if rng.random() < 0.88:
                    b.prop("binders", x, y, z + zz, yaw=yaw)
    b.prop("cabinet", 90.9, ry1 - 0.01, z, yaw=0)
    b.prop("cabinet", 90.05, ry1 - 0.01, z, yaw=0)
    for x, y in ((88.4, 403.0), (90.4, 403.0)):
        b.prop("ceiling_light", x, y, z + H)
    g.tube(b, [(rx0 + 0.1, ry1 - 0.12, z + H - 0.12), (rx1 - 0.1, ry1 - 0.12, z + H - 0.12)], 0.03, WHITE, lods=(0, 1))
    b.prop("extinguisher", 88.6, ry1, z, yaw=180)
    b.prop("bucket", 86.4, 404.9, z, scale=0.95)
    n_ = kit.Face(b, (rx1, ry1), (rx0, ry1), z, z + H, BOARD)
    b.decal("sign_maximum_load_400_kg_m2", n_.pt(rx1 - 88.2, z + 1.7, 0.004), n_.n, kit.UP, (0.32, 0.12))

    b.fact("places", "annex_drawer", pos=(wx, ry0 + 0.35, z), toward=(0, -1, 0))
    b.fact("places", "annex_stair_foot", pos=(ROOM_DOOR, y0 + 0.5, z), toward=(0, 1, 0))
    b.fact("places", "annex_landing", pos=((lx0 + lx1) / 2, y0 + 0.8, mid), toward=(0, 1, 0))
    b.fact("doors", "room", pos=(ROOM_DOOR, y0, z), toward=(0, 1, 0), hinge=(ROOM_DOOR - 0.475, ry1, z), prop="door_street", width=0.95, height=2.1)
    return b


BUILDERS = {"Q01.1": annex}
#: The stair a runner climbs, for city.routes: from the drawer to the first step outside.
WALK = [(89.0, 401.6), (89.0, 403.6), (ROOM_DOOR, 404.6), (ROOM_DOOR, 406.4), (86.75, 406.6), (86.75, 411.3), (90.65, 411.3), (90.65, 406.5), (86.75, 406.5), (86.75, 411.3), (90.6, DOOR_Y), (93.4, DOOR_Y)]
