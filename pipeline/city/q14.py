"""Quarteirão das Cordas, north half. Eight neighbours between Avenida da Linha and Beco da Roupa."""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g

from . import facades as fc
from . import kit
from .house import House, bays, rect
from .kit import ALU, BRICK, DARK, DECK, ENAMEL, GALV, PRECAST, RENDER, STONE, WARM, WHITE


def q14_1(r, everyone):
    """1938 corner house over a pharmacy: granite, iron and a strict front. The roof belongs to the whole house."""
    h = House(r, everyone).shell(1.05, 0.22, "stone", {1: 1.0, 2: 1.0})
    b, z = h.b, r.top
    n, w = h.face("n"), h.face("w")
    fc.shopfronts(h, n, [(0.8, 7.6), (7.9, 12.0), (16.2, 23.4)], awnings=(2,), closed=(1,))
    n.opening(14.1, n.base + 0.14, 1.5, 2.9, "door", 0.3, sill=False, frame=kit.OAK, surround=0.22)
    fc.masonry(h, n, 3.35, balcony=(1, 5), run=(1,), quoins=(0, 1))
    for s in (3.2, 9.0, 15.4, 20.2):
        w.opening(s, w.base + 1.1, 1.3, 1.9, "transom", 0.24, frame=WHITE, surround=0.13)
    fc.masonry(h, w, 3.2, balcony=(0, 6), quoins=(0, 1))
    for f in h.faces:
        if f.side == "s" and f.street:
            fc.masonry(h, f, 2.9, w=0.95, surround=0, cornice=False, strings=False, lines=(2, 3, 4))
    fc.street_services(h, n, pipes=(0.35,), meters=(13.0,), cable_z=r.level(1) - 0.32)
    fc.street_services(h, w, pipes=(12.6,), cable_z=r.level(1) - 0.3)
    h.close()

    top, mid, low = h.roofs
    outs = [(388.2, 318.0), (406.5, 306.2)]
    kit.roof_surface(b, top.clear, z, "terrace", outs)
    # Stair head on the core, with the water tanks on its lid where the pressure is.
    kit.stair_head(b, 396.2, 311.2, 399.8, 316.0, z, 2.55, h.mat, door="e", at=0.3, el=h.tone, ladder="n")
    b.prop("tank_round", 397.1, 314.7, z + 2.68, yaw=90)
    b.prop("tank_round", 398.8, 314.7, z + 2.68, yaw=90)
    kit.pipe_run(b, [(399.95, 315.4), (401.2, 315.4), (401.2, 323.5), (408.9, 323.5)], z, 0.016, 2)
    # Wash place along the party wall: two tanks under a lean-to, then the lines in the wind.
    kit.lean_to(b, 405.6, 312.2, 409.7, 315.6, z, 2.05, 2.45)
    for x in (406.5, 408.4):
        kit.wash_tank(b, x, 315.1, z)
    b.prop("bucket", 405.9, 313.0, z)
    b.prop("crate", 409.2, 312.9, z, yaw=12)
    kit.drying_frame(b, 400.8, 317.0, 404.9, 322.6, z, lines=5, load=0.8, seed=2)
    kit.drying_frame(b, 387.8, 319.4, 394.6, 322.2, z, lines=4, load=0.45, seed=3)
    # Four kitchens' flues came up at the party wall, two more on the west side.
    for y, k in ((306.0, 2), (309.4, 3), (319.0, 3), (321.8, 2)):
        kit.chimney(b, 409.45, y, 0.55, 0.5 + 0.35 * k, z, z + 1.9 + 0.15 * k, k, h.mat, along="y")
    kit.chimney(b, 386.55, 313.6, 0.55, 1.5, z, z + 1.8, 3, h.mat, along="y")
    kit.screen_wall(b, (386.3, 317.4), (392.2, 317.4), z, 1.15, el=h.tone)  # the fifth floor's own corner
    for i, (x, y) in enumerate(((386.7, 318.2), (386.7, 319.0), (386.75, 325.2), (388.0, 325.4), (389.4, 325.35))):
        b.prop(("pot_lemon", "pot_agave", "pot_geranium", "pot_geranium", "pot_agave")[i], x, y, z, yaw=40 * i, scale=0.95)
    b.prop("table_round", 390.6, 324.1, z)
    for a, (x, y) in ((205, (389.9, 324.0)), (20, (391.3, 324.6)), (95, (390.9, 323.3))):
        b.prop("chair_plastic", x, y, z, yaw=a)
    b.prop("yagi", 404.2, 306.6, z, yaw=25)
    b.prop("yagi", 402.3, 324.6, z, yaw=60, scale=0.85)
    b.prop("vent_pipe", 407.0, 318.9, z)
    b.prop("cowl", 403.2, 309.6, z)
    b.prop("broom", 399.93, 313.9, z, yaw=90)
    kit.roof_surface(b, mid.clear, mid.z, "tile", [(386.9, 309.3)])
    kit.roof_surface(b, low.clear, low.z, "tile", [(386.9, 305.2)])
    kit.washing(b, (386.4, 311.4, mid.z + 1.9), (396.8, 311.8, mid.z + 1.95), 0.7, 0.1, seed=4)
    b.prop("chair_wood", 394.6, 306.9, low.z, yaw=150)
    b.prop("pot_geranium", 396.2, 304.9, low.z)
    b.prop("pot_geranium", 395.8, 305.0, low.z, scale=0.8)
    b.prop("bike", 389.0, 308.1, low.z, yaw=3, tilt=(7, 0))
    return b


def q14_2(r, everyone):
    """1958 infill over a bank: a glazed-tile box with a concrete sunscreen, by the office that later drew Q03.3."""
    h = House(r, everyone).shell(0.5, 0.18, "precast", {1: 1.05, 2: 1.05})
    b, z = h.b, r.top
    n = h.face("n")
    n.opening(5.0, n.base + 0.5, 6.6, 2.35, "shop", 0.5, sill=False, frame=DARK)
    n.opening(11.3, n.base + 0.13, 1.7, 2.6, "shop", 0.9, sill=False, frame=DARK)
    with b.element():
        n.block(0, n.len, r.level(1) - 0.42, r.level(1) - 0.06, 0, 1.3, PRECAST, 0.015, "k")
    n.blocks(1.2 + np.arange(9) * 0.42, 1.5 + np.arange(9) * 0.42, r.level(1) - 0.36, r.level(1) - 0.12, 1.3, 1.33, ENAMEL, 0.004, "k", lods=(0, 1), chart=False)
    fc.sunscreen(h, n, 1, 0.0, n.len)
    for f in h.faces:
        if f.side == "e" and f.street:
            if f.region == 0:
                fc.lane_front(h, f, doors=(3.4,), vents=(1.4, 6.6, 8.2), windows=(10.4,), meters=(4.7, 5.3), dado=1.25)
            for k in h.levels(f, 1):
                for i, s in enumerate(bays(f.len, 2.95)):
                    rng, shut = fc.household(h, k, i)
                    if i % 3 == 1:
                        f.opening(s, r.level(k) + 1.5, 0.7, 0.55, "casement", 0.1, frame=ALU)
                        if rng.random() < 0.4:
                            f.condenser(s + 1.0, r.level(k) + 0.5)
                    else:
                        f.opening(s, r.level(k) + 0.95, 1.7, 1.35, "slide", 0.12, blind=shut, frame=WHITE)
        if f.side == "s" and f.street:
            for k in h.levels(f, 1):
                for i, s in enumerate(bays(f.len, 2.4, 0.3)):
                    f.opening(s, r.level(k) + 1.0, 1.1, 1.25, "slide", 0.12, blind=fc.household(h, k, i + 9)[1], frame=WHITE)
    fc.street_services(h, n, pipes=(), cable_z=None)
    h.face("e").downpipe(1.0, float(h.face("e").base), z - 0.2)
    h.close()

    top, bed, kitchen = h.roofs
    kit.roof_surface(b, top.clear, z, "gravel", [(421.8, 323.6), (412.0, 306.5)])
    head = kit.stair_head(b, 414.6, 303.4, 419.4, 308.6, z, 2.7, RENDER, door="n", at=0.25, ladder="w")
    g.box(b, 415.2, 304.0, z + 2.83, 418.8, 307.4, z + 4.7, RENDER, 0.02, "b")  # lift motor room on the stair
    g.box(b, 415.1, 303.9, z + 4.7, 418.9, 307.5, z + 4.8, PRECAST, 0.012)
    head["e"].condenser(2.2, z + 0.9, "ac_twin", drip=False)
    b.prop("tank_steel", 415.9, 310.6, z, yaw=0)
    b.prop("tank_steel", 417.4, 310.7, z, yaw=8)
    kit.walkway(b, [(415.8, 309.4), (415.8, 309.9), (420.6, 309.9), (420.6, 320.6)], z + 0.05)
    kit.condenser_row(b, 411.2, 318.2, z + 0.04, 5, 1.08, 0, "ac_small", to=(412.0, 309.2))
    b.prop("switch_box", 411.0, 317.6, z + 0.05, yaw=180)
    for i, y in enumerate((311.0, 314.6, 321.0)):
        b.prop("vent_pipe", 413.4 + 0.3 * i, y, z + 0.03)
    b.prop("roof_fan", 413.0, 321.9, z, yaw=15)
    b.prop("yagi", 422.6, 317.0, z + 0.03, yaw=30)
    b.prop("dish", 418.0, 303.3, z + 1.6, yaw=0)
    b.prop("grass_tuft", 412.4, 306.9, z + 0.03)
    kit.pipe_run(b, [(414.5, 305.6), (411.1, 305.6), (411.1, 312.0)], z + 0.03, 0.013, 3, 0.05)
    kit.roof_surface(b, bed.clear, bed.z, "tile", [(423.4, 300.7)])
    for i, (x, y) in enumerate(((420.5, 312.4), (420.6, 311.6), (423.5, 312.4))):
        b.prop(("pot_lemon", "pot_geranium", "pot_agave")[i], x, y, bed.z, scale=0.9)
    b.prop("lounger", 422.4, 307.2, bed.z, yaw=172)
    b.prop("chair_plastic", 421.0, 303.4, bed.z, yaw=230)
    kit.washing(b, (420.1, 302.0, bed.z + 1.9), (423.7, 302.0, bed.z + 1.9), 0.9, 0.05, seed=9)
    kit.roof_surface(b, kitchen.clear, kitchen.z, "tile", [])
    b.prop("gas_bottle", 410.6, 303.9, kitchen.z)
    b.prop("gas_bottle", 411.0, 303.9, kitchen.z)
    b.prop("ac_old", 412.6, 304.2, kitchen.z)
    return b


def q14_3(r, everyone):
    """1908: tiled front, iron balconies, five kitchens on one wall. The roof was never meant to be seen."""
    h = House(r, everyone).shell(0.95, 0.24, "stone", {1: 1.0})
    b, z = h.b, r.top
    w = h.face("w")
    for i, s in enumerate(bays(w.len, 3.35)):
        if i in (2, 7):
            w.opening(s, w.base + 0.12, 1.15, 3.0, "door", 0.3, sill=False, frame=kit.OAK, surround=0.18)
        elif i in (4, 5):
            w.opening(s, w.base + 0.14, 2.3, 2.8, "garage", 0.2, blind=1.0 if i == 4 else 0.45, sill=False, surround=0.18, frame=GALV)
        else:
            w.opening(s, w.base + 1.0, 1.15, 2.0, "transom", 0.26, surround=0.14)
    fc.masonry(h, w, 3.35, w=1.15, tall=2.45, balcony=(1, 4, 7), run=(2,))
    for f in h.faces:
        if f.side in "ns" and f.street and f.region == 0:
            fc.masonry(h, f, 3.6, w=1.0, surround=0.12, cornice=f.side == "s", strings=f.side == "s")
        if f.side == "e" and f.z1 - f.z0 > 5:
            fc.masonry(h, f, 3.0, w=0.9, tall=2.1, surround=0, cornice=False, strings=False, lines=(1, 2, 3))
    fc.street_services(h, w, pipes=(0.3, 17.0), meters=(8.0,), cable_z=r.level(1) - 0.35)
    h.close()
    kit.back_room(b, w, bays(w.len, 3.35)[5], 3.1, 6.0, w.base + 0.14, 3.2, things=(("pallet", 0.5, 2.0, 0), ("crate", 0.6, 3.4, 20), ("gas_bottle", -1.1, 2.4, 0), ("shelf", -0.6, 5.9, 180), ("shelf", 0.5, 5.9, 180), ("broom", 1.4, 1.2, 90)))

    top, gallery = h.roofs
    kit.roof_surface(b, top.clear, z, "tile", [(388.0, 268.0), (388.0, 297.5)])
    kit.stair_head(b, 393.4, 281.0, 396.8, 285.6, z, 2.35, h.mat, door="s", at=0.62, cap="felt", el=h.tone, ladder="w")
    for y, k in ((269.2, 3), (275.4, 4), (289.6, 3), (295.2, 4)):
        kit.chimney(b, 399.0, y, 0.6, 0.45 + 0.33 * k, z, z + 1.55 + 0.2 * (k % 3), k, h.mat, along="y")
    kit.chimney(b, 391.0, 299.45, 1.7, 0.6, z, z + 1.7, 3, h.mat)
    # The terrace was divided between floors in 1951 and the walls never matched.
    kit.screen_wall(b, (386.3, 279.2), (393.4, 279.2), z, 1.35, 0.14, WARM)
    kit.screen_wall(b, (386.3, 290.4), (398.6, 290.4), z, 1.05, 0.12, RENDER)
    kit.lean_to(b, 386.4, 291.0, 390.6, 294.6, z, 2.3, 1.95, axis="y")
    g.box(b, 386.35, 294.5, z, 390.6, 294.62, z + 1.85, DECK, 0.004, "b")
    kit.wash_tank(b, 389.0, 292.0, z, 180)
    kit.wash_tank(b, 392.2, 280.0, z, 0)
    kit.drying_frame(b, 388.2, 270.4, 391.4, 277.6, z, lines=4, load=0.7, seed=12, mat=GALV)
    kit.drying_frame(b, 393.4, 292.6, 397.4, 298.0, z, lines=5, load=0.55, seed=13, mat=GALV)
    for i, (x, y, t) in enumerate(((387.0, 288.8, "yagi"), (396.4, 287.4, "yagi"), (392.0, 268.6, "yagi"))):
        b.prop(t, x, y, z, yaw=35 + 11 * i, scale=(1.0, 0.9, 1.1)[i], tilt=(float(i - 1) * 1.5, 0))
    b.prop("pigeon_loft", 388.0, 283.4, z, yaw=-90)
    b.prop("tank_round", 395.0, 288.6, z, yaw=20)
    for x, y in ((387.0, 278.6), (387.5, 278.5), (392.9, 278.4), (391.2, 289.8), (390.7, 289.9), (398.1, 291.2)):
        b.prop(("pot_geranium", "pot_agave")[int(x * 10) % 2], x, y, z, yaw=x * 77, scale=0.9)
    b.prop("chair_wood", 390.6, 287.6, z, yaw=200)
    b.prop("chair_plastic", 391.8, 287.0, z, yaw=130)
    b.prop("crate", 390.2, 281.6, z, yaw=15)
    b.prop("crate", 390.2, 281.6, z + 0.29, yaw=8)
    b.prop("broom", 394.9, 280.95, z)
    b.prop("bucket", 393.6, 279.8, z)
    kit.pipe_run(b, [(395.6, 288.6), (397.8, 288.6), (397.8, 276.0)], z, 0.013, 1)
    kit.roof_surface(b, gallery.clear, gallery.z, "tile", [(403.4, 268.7)])
    kit.lean_to(b, 400.2, 270.0, 401.9, 276.0, gallery.z, 2.0, 2.3, axis="x")
    b.prop("bike", 402.6, 283.2, gallery.z, yaw=88, tilt=(6, 0))
    b.prop("gas_bottle", 400.6, 284.6, gallery.z)
    kit.washing(b, (402.6, 277.0, gallery.z + 1.9), (402.6, 285.6, gallery.z + 1.85), 0.6, 0.12, seed=15)
    return b


def q14_4(r, everyone):
    """1921 sail loft. North lights on steel trusses; the gutters between the teeth are the way across."""
    h = House(r, everyone).shell(0.28, 0.26, "tile")
    b, z = h.b, r.top
    for f in h.faces:
        if not f.street:
            continue
        S = bays(f.len, 5.0, 0.3)
        with b.element():
            f.blocks(np.append(S - 2.5, S[-1] + 2.5) - 0.2, np.append(S - 2.5, S[-1] + 2.5) + 0.2, f.base - 0.4, f.top - 0.35, 0, 0.12, h.mat, 0.012, "kb")
        for i, s in enumerate(S):
            if f.side == "e" and i == 2:
                f.opening(s, f.base + 0.05, 3.0, 3.2, "garage", 0.2, blind=0.55, sill=False, frame=GALV)
                shop = f, s
                continue
            f.opening(s, f.base + 1.3, 3.2, 3.6, "shop", 0.18, frame=DARK)
            f.blocks(s - 1.55, s + 1.55, f.base + 1.3 + np.array([0.9, 1.8, 2.7]) - 0.015, f.base + 1.3 + np.array([0.9, 1.8, 2.7]) + 0.015, -0.13, -0.09, DARK, 0, "k", lods=(0, 1), chart=False)
    h.close()
    f, s = shop
    kit.back_room(b, f, s, 5.4, 6.5, f.base + 0.05, 3.6, things=(("saw_bench", -1.6, 2.6, 90), ("crate", 1.9, 1.6, 10), ("crate", 1.7, 2.5, 40), ("pallet", 1.5, 4.6, 0), ("chair_wood", -0.4, 3.9, 200), ("shelf", 2.0, 6.4, 180), ("shelf", 1.0, 6.4, 180)))
    clear = h.roofs[0].clear
    kit.roof_surface(b, clear, z, "felt", [(407.0, 270.0), (423.0, 270.0)])
    x0, y0, x1, y1 = clear.bounds
    teeth = 5
    run = (y1 - y0 - 1.4) / teeth
    for i in range(teeth):  # each tooth: glass to the north, sheet falling south, a felt gutter to walk in
        ya, yb = y0 + 0.7 + i * run, y0 + 0.7 + (i + 1) * run - 0.75
        hi = 1.75
        xa, xb = x0 + 0.9, x1 - 0.9
        with b.element():
            g.box(b, xa, yb - 0.12, z, xb, yb, z + 0.4, h.mat, 0.01, "b")
            kit.corrugated(b, (xa - 0.05, ya, z + 0.12), (xb - xa + 0.1, 0, 0), (0, yb - ya + 0.12, hi - 0.1), GALV)
            n = int((xb - xa) / 0.62)
            face = kit.Face(b, (xb, yb), (xa, yb), z + 0.4, z + hi, kit.GLASS)
            g.quad(b, [(xb, yb - 0.02, z + 0.4), (xa, yb - 0.02, z + 0.4), (xa, yb - 0.02, z + hi - 0.02), (xb, yb - 0.02, z + hi - 0.02)], kit.GLASS, chart=False)
            q = np.linspace(0, xb - xa, n + 1)
            face.blocks(q - 0.02, q + 0.02, z + 0.4, z + hi, -0.03, 0.03, DARK, 0.003, "k", lods=(0, 1), chart=False)
            face.block(0, xb - xa, z + hi - 0.06, z + hi + 0.04, -0.06, 0.05, GALV, 0.006, chart=False)
            face.block(0, xb - xa, z + 0.36, z + 0.42, -0.04, 0.09, GALV, 0.006, "k", chart=False)
            for x, s in ((xa, -1), (xb, 1)):  # brick cheeks
                tri = np.array([(x, ya, z), (x, yb, z), (x, yb, z + hi - 0.02), (x, ya, z + 0.12)])
                g.quad(b, tri if s > 0 else tri[::-1], h.mat)
    b.prop("turbine_vent", 407.0, 279.4, z)
    b.prop("turbine_vent", 423.1, 285.0, z)
    b.prop("roof_fan", 407.1, 296.6, z, yaw=30)
    b.prop("grass_tuft", 407.4, 270.3, z)
    b.prop("grass_tuft", 422.9, 270.5, z, yaw=70)
    return b


def q14_5(r, everyone):
    """1972 slab over four shops: loggias to the avenue, kitchens and drying lines to the yard, an escape stair on the gable."""
    h = House(r, everyone).shell(0.55, 0.16, "precast", {1: 1.05})
    b, z = h.b, r.top
    n = h.face("n")
    fc.shopfronts(h, n, [(0.5 + i * 7.55, 7.3 + i * 7.55) for i in range(4)], awnings=(0, 3), closed=(2,))
    fc.loggias(h, n)
    with b.element():
        n.block(0, n.len, r.level(1) - 0.3, r.level(1), 0, 0.12, PRECAST, 0.012, "k")
        for k in range(2, r.floors + 1):
            n.band(r.level(k) - 0.2, [(0, 0), (0.035, 0), (0.035, 0.2), (0, 0.2)], PRECAST, lods=(0, 1))
        S = np.arange(1, 6) * 5.08
        n.blocks(S - 0.09, S + 0.09, r.level(1), z, 0, 0.05, PRECAST, 0.01, "kb")
    for f in h.faces:
        if f.side == "s" and f.street:
            for k in h.levels(f, 1):
                for i, s in enumerate(bays(f.len, 2.54, 0.2)):
                    rng, shut = fc.household(h, k, i + 20)
                    zf = r.level(k)
                    if i % 2 == 0:
                        f.opening(s, zf + 1.05, 1.15, 1.2, "slide", 0.1, blind=None, frame=ALU)
                        if rng.random() < 0.7:
                            fc.window_line(h, f, s, zf + 0.85, 1.7, k * 20 + i)
                        elif rng.random() < 0.6:
                            f.condenser(s, zf + 0.25, "ac_small")
                    else:
                        f.opening(s, zf + 1.45, 0.6, 0.7, "casement", 0.1, frame=ALU)
                        if rng.random() < 0.3:
                            f.condenser(s + 0.1, zf + 0.5, "ac_old")
            f.downpipe(0.35, f.base if f.region == 0 else f.z0, f.top - 0.1, 0.055, kit.PLASTIC)
            f.downpipe(f.len / 2 + 0.3, f.base if f.region == 0 else f.z0, f.top - 0.1, 0.055, kit.PLASTIC)
        if f.side == "w" and f.street and f.region == 0:
            fc.lane_front(h, f, doors=(4.2,), vents=(1.6, 9.8), windows=(7.4, 11.8), meters=(5.6, 6.2, 2.6))
            for k in h.levels(f, 1):
                f.opening(f.len * 0.6, r.level(k) + 1.0, 1.2, 1.3, "slide", 0.1, blind=fc.household(h, k, 40)[1], frame=WHITE)
        if f.side == "w" and f.region == 1:
            f.opening(f.len / 2, r.level(1) + 1.0, 1.2, 1.3, "slide", 0.1, frame=WHITE)
        if f.side == "e" and f.street and f.party is None and f.z0 < r.level(3):
            for k in h.levels(f, 1):
                f.opening(1.5, r.level(k) + 0.02, 0.9, 2.05, "door", 0.1, sill=False, frame=GALV)
    fc.street_services(h, n, pipes=(), cable_z=None)
    h.close()

    top, serv = h.roofs
    kit.roof_surface(b, top.clear, z, "gravel", [(431.0, 324.4), (446.0, 324.4), (455.6, 307.4)])
    for x in (436.0, 449.6):
        kit.stair_head(b, x, 307.0, x + 4.6, 311.8, z, 2.6, RENDER, door="n", at=0.7, el=h.tone, ladder="e" if x < 440 else "w")
        g.box(b, x + 0.6, 307.5, z + 2.73, x + 3.4, 310.6, z + 4.3, RENDER, 0.018, "b")
        g.box(b, x + 0.5, 307.4, z + 4.3, x + 3.5, 310.7, z + 4.4, PRECAST, 0.012)
    b.prop("yagi", 440.2, 311.2, z + 2.73, yaw=30)
    b.prop("dish", 436.0, 309.0, z + 1.5, yaw=-90)
    for i in range(4):
        b.prop("solar_heater", 431.2 + i * 2.75, 316.6 + 0.05 * (i % 2), z + 0.05, yaw=float((-1, 2, 0, 1)[i]))
    kit.pipe_run(b, [(429.6, 318.2), (441.6, 318.2), (441.6, 312.4), (440.8, 312.4)], z + 0.04, 0.016, 2)
    kit.condenser_row(b, 443.6, 320.4, z + 0.04, 6, 1.06, 0, "ac_small", to=(443.2, 313.2))
    kit.condenser_row(b, 451.4, 317.2, z + 0.04, 2, 1.25, 90, "ac_twin", to=(450.8, 312.6))
    kit.walkway(b, [(439.4, 312.6), (439.4, 314.2), (453.6, 314.2), (453.6, 320.0)], z + 0.05)
    for x, y in ((430.2, 312.6), (434.4, 322.8), (446.6, 316.2), (449.8, 322.6), (455.4, 312.0)):
        b.prop("vent_pipe", x, y, z + 0.02, tilt=(float(x % 3 - 1), 0))
    b.prop("cowl", 433.2, 311.0, z)
    b.prop("cowl", 456.4, 318.4, z)
    b.prop("roof_fan", 447.8, 311.9, z, yaw=10)
    b.prop("grass_tuft", 430.6, 324.7, z + 0.03)
    kit.roof_surface(b, serv.clear, serv.z, "tile", [(428.0, 306.6)])
    b.prop("bike", 430.8, 311.5, serv.z, yaw=2, tilt=(5, 0))
    b.prop("crate", 433.2, 307.0, serv.z, yaw=30)
    kit.washing(b, (427.9, 308.4, serv.z + 1.9), (433.9, 308.6, serv.z + 1.9), 0.8, 0.08, seed=30)
    b.prop("pot_agave", 428.1, 311.4, serv.z)
    from .infra import gz
    z0 = gz(458.6, 303.6)  # the shop storey is so high that its stair turns twice
    escape_stair(b, 458.0, 303.0, 460.4, 306.0, z0, [(z0 + r.level(1)) / 2, *(r.level(k) for k in range(1, r.floors + 1))])
    return b


def escape_stair(b, x0, y0, x1, y1, z0, levels, mat=GALV, ways=()):
    """Open steel stair: switchback flights between landings at each level, on four posts, with guards round every landing:
    a runner overshoots. Landings at the levels lie at y0, those half-way at y1. `ways` lists the guards left out for a way on, as
    (height, side "s", "e", "n" or "w")."""
    guard = lambda z, side, p, q: any(side == w and abs(z - h) < 0.01 for h, w in ways) or \
        g.railing(b, [(*p, z), (*q, z)], 1.05, "bars", mat, plates=False, post=0.016, rail=0.019)
    w = (x1 - x0) / 2 - 0.05
    L = y1 - y0
    with b.element():
        for x in (x0, x1):
            for y in (y0, y1):
                g.box(b, x - 0.05, y - 0.05, z0 - 0.3, x + 0.05, y + 0.05, levels[-1] + 1.05, mat, 0.006, "b", lods=(0, 1, 2))
        prev = z0
        for lv in levels:
            mid = (prev + lv) / 2
            land = 0.85
            for z, ya, yb in ((mid, y1 - land, y1), (lv, y0, y0 + land)):
                grate(b, x0, ya, x1, yb, z)
            n = max(4, int(np.ceil((mid - prev) / 0.18)))  # a body takes two open treads at once for a wall from 0.4 m on
            run = (L - 2 * land) / n
            for (za, zb), x, d in (((prev, mid), x0, 1), ((mid, lv), x0 + w + 0.1, -1)):
                dz = (zb - za) / n
                ys = y0 + land if d > 0 else y1 - land
                b.flight((x + w / 2, ys, za), (x + w / 2, ys + d * n * run, zb), w / 2)
                k = np.arange(1, n + 1)  # the last tread lies level with the landing and ends where it begins
                nose = np.where(k < n, 0.03, 0.015)
                g.boxes(b, np.column_stack([np.full(n, x + w / 2), ys + d * ((k - 0.5) * run - 0.03 + nose), za + k * dz - 0.015]),
                        np.column_stack([np.full(n, w / 2), run / 2 + nose, np.full(n, 0.015)]), mat, 0.002, lods=(0, 1, 2), chart=False)
                for q in (x, x + w):
                    g.beam(b, (q, ys, za + 0.02), (q, ys + d * n * run, zb + 0.02), 0.012, 0.2, mat, 0, lods=(0, 1, 2), chart=False)
                q = x if d > 0 else x + w
                g.tube(b, [(q, ys, za + 1.0), (q, ys + d * n * run, zb + 1.0)], 0.019, mat, lods=(0, 1))
            guard(mid, "n", (x0, y1), (x1, y1))
            guard(lv, "s", (x0, y0), (x1, y0))
            for side, x in (("w", x0), ("e", x1)):
                guard(mid, side, (x, y1 - land), (x, y1))
                guard(lv, side, (x, y0), (x, y0 + land))
            prev = lv


def grate(b, x0, y0, x1, y1, z, mat=GALV):
    """Open grating: bearing bars, cross rods and a frame. Collision is a plate."""
    k = max(2, int((y1 - y0) / 0.035))
    y = np.linspace(y0, y1, k)
    g.boxes(b, np.column_stack([np.full(k, (x0 + x1) / 2), y, np.full(k, z - 0.015)]), ((x1 - x0) / 2, 0.002, 0.015), mat, 0, "lrb", lods=(0,), col=False, chart=False)
    m = max(2, int((x1 - x0) / 0.1))
    x = np.linspace(x0, x1, m)
    g.boxes(b, np.column_stack([x, np.full(m, (y0 + y1) / 2), np.full(m, z - 0.006)]), (0.003, (y1 - y0) / 2, 0.003), mat, 0, "fkb", lods=(0,), col=False, chart=False)
    for a, c in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        g.beam(b, (*a, z - 0.05), (*c, z - 0.05), 0.012, 0.1, mat, 0, lods=(0, 1), col=False, chart=False)
    for lod in (1, 2):
        g.quad(b, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat, (lod,), col=False, two_sided=True, chart=False)
    P = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    b.hit(P, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], mat, infill=True)


def q14_6(r, everyone):
    """1931 corner house, Café Cordoaria. The lowest roof on the avenue, and the owner lives on it."""
    h = House(r, everyone).shell(0.95, 0.2, "stone")
    b, z = h.b, r.top
    n, e = h.face("n"), h.face("e")
    fc.shopfronts(h, n, [(0.5, 9.5)], awnings=(0,))
    fc.masonry(h, n, 3.0, w=1.1, balcony=(1,), quoins=(1,))
    for i, s in enumerate(bays(e.len, 3.2)):
        if i in (0, 1):
            e.opening(s, e.base + 0.55, 2.2, 2.6, "shop", 0.14, frame=DARK)
        elif i == 4:
            e.opening(s, e.base + 0.12, 1.1, 2.5, "door", 0.25, sill=False, frame=kit.OAK, surround=0.15)
        else:
            e.opening(s, e.base + 1.1, 1.1, 1.8, "transom", 0.24, surround=0.12)
    fc.masonry(h, e, 3.2, w=1.05, balcony=(0,), quoins=(0,))
    fc.street_services(h, e, pipes=(9.8,), meters=(12.4,), cable_z=r.level(1) - 0.35)
    for f in h.faces:
        if f.side == "s" and f.street:
            fc.masonry(h, f, 3.0, w=0.9, surround=0, cornice=False, strings=False, lines=(1, 2))
    h.close()
    kit.roof_surface(b, h.roofs[0].clear, z, "terrace", [(459.0, 324.9)])
    kit.stair_head(b, 458.35, 306.6, 461.6, 311.0, z, 2.35, h.mat, door="n", at=0.35, el=h.tone)
    # Pergola with the vine over the table; the runner's way out is the open corner beside it.
    with b.element():
        for x in (462.6, 467.2):
            for y in (312.4, 317.6):
                g.box(b, x - 0.05, y - 0.05, z, x + 0.05, y + 0.05, z + 2.3, WHITE, 0.006, "b", lods=(0, 1, 2))
        for y in (312.4, 317.6):
            g.beam(b, (462.2, y, z + 2.35), (467.6, y, z + 2.35), 0.06, 0.1, WHITE, 0.005)
        for x in np.linspace(462.6, 467.2, 7):
            g.beam(b, (x, 312.0, z + 2.44), (x, 318.0, z + 2.44), 0.045, 0.07, DECK, 0.005)
    for i, x in enumerate((463.6, 465.4, 466.6)):
        b.prop("vine", x, 313.6 + i * 1.3, z + 2.5, yaw=80 + 9 * i)
        b.prop("vine", x - 0.4, 315.6 + i * 0.7, z + 2.5, yaw=100 - 12 * i)
    b.prop("pot_lemon", 467.2, 311.6, z, scale=1.05)
    b.prop("table_round", 464.8, 315.0, z)
    for a, x, y in ((250, 464.0, 314.7), (60, 465.5, 315.4), (165, 464.7, 315.9)):
        b.prop("chair_wood", x, y, z, yaw=a)
    b.prop("lounger", 465.2, 321.6, z, yaw=18)
    b.prop("parasol", 466.6, 320.6, z)
    b.prop("roof_fan", 459.8, 320.4, z, yaw=5)  # kitchen extract of the cafe
    g.duct(b, [(459.8, 319.9, z + 0.45), (459.8, 313.2, z + 0.45)], 0.4, 0.3, foot=z)
    b.prop("ac_twin", 460.9, 317.0, z + 0.02, yaw=-90)
    for i, (x, y) in enumerate(((458.8, 312.2), (459.2, 312.0), (467.5, 308.0), (467.5, 309.0), (467.5, 325.2))):
        b.prop(("pot_geranium", "pot_geranium", "pot_agave", "pot_geranium", "pot_agave")[i], x, y, z, yaw=i * 50)
    kit.washing(b, (462.0, 307.4, z + 1.9), (467.6, 307.8, z + 1.9), 0.8, 0.08, seed=40)
    b.prop("dish", 461.6, 308.5, z + 1.6, yaw=90)
    b.prop("bucket", 462.0, 309.4, z)
    b.prop("broom", 461.63, 309.9, z, yaw=90)
    return b


def q14_7(r, everyone):
    """1926: rendered in three different whites, one per decade of repair. Everyone dries their washing on the lane."""
    h = House(r, everyone).shell(0.98, 0.22, "render", {1: 1.05})
    b, z = h.b, r.top
    w = h.face("w")
    for i, s in enumerate(bays(w.len, 3.5)):
        if i in (3, 8):
            w.opening(s, w.base + 0.12, 1.15, 2.8, "door", 0.28, sill=False, frame=kit.OAK if i == 3 else DARK, surround=0.15)
        else:
            w.opening(s, w.base + 1.05, 1.1, 1.75, "transom", 0.24, blind=fc.household(h, 0, i)[1], surround=0.0)
    fc.masonry(h, w, 3.5, w=1.08, balcony=(1, 5, 8), surround=0.11, lines=(1, 2, 3, 4), strings=False)
    for f in h.faces:
        if f.side == "s" and f.street:
            fc.masonry(h, f, 3.4, w=1.05, balcony=(2,), surround=0.11, lines=(2,))
            f.downpipe(0.4, f.base, f.top - 0.1)
        elif f.side in "en" and f.z1 - f.z0 > 4 and f.party is None:
            fc.masonry(h, f, 3.3, w=0.95, surround=0, cornice=False, strings=False, lines=(2, 4))
    # Patches of three campaigns, each with a visible edge.
    for s, zz, ww, hh, m in ((6.2, r.level(1) + 0.3, 2.6, 3.4, RENDER), (20.5, r.level(2) + 1.6, 4.2, 2.1, RENDER), (29.0, w.base + 0.2, 3.4, 3.1, kit.SCREED), (13.1, r.level(3) + 0.2, 1.3, 2.6, RENDER)):
        if all(s + ww / 2 < q[0] or s - ww / 2 > q[2] or zz + hh < q[1] or zz > q[3] for q in w.holes):
            w.block(s - ww / 2, s + ww / 2, zz, zz + hh, 0, 0.006, m, 0.003, "k", lods=(0, 1), col=False)
    fc.street_services(h, w, pipes=(0.35, 18.4), meters=(12.0,), cable_z=r.level(1) - 0.3)
    h.close()

    top, rear = h.roofs
    kit.roof_surface(b, top.clear, z, "tile", [(428.6, 267.6), (428.6, 300.6)])
    kit.stair_head(b, 434.2, 281.4, 437.6, 286.4, z, 2.4, h.mat, door="w", at=0.3, cap="felt", el=h.tone, ladder="n")
    for y, k in ((286.0, 3), (293.0, 4), (299.0, 2)):
        kit.chimney(b, 445.3, y, 0.55, 0.45 + 0.33 * k, z, z + 1.7 + 0.12 * k, k, h.mat, along="y")
    kit.chimney(b, 433.0, 266.5, 1.4, 0.55, z, z + 1.6, 3, h.mat)
    kit.screen_wall(b, (427.8, 287.6), (434.4, 287.6), z, 1.2, el=h.tone)
    kit.screen_wall(b, (437.6, 283.0), (445.6, 283.0), z, 1.0, 0.12, RENDER)
    # A room somebody built in 1974 and somebody else roofed in 1990.
    shed = rect(440.6, 296.4, 445.0, 301.4)
    fs = {f.side: f for f in kit.ring_faces(b, shed, z, z + 2.1, RENDER)}
    fs["w"].opening(2.9, z + 0.05, 0.85, 1.95, "door", 0.08, sill=False, frame=GALV)
    fs["s"].opening(2.2, z + 0.9, 1.1, 0.9, "slide", 0.08, frame=ALU)
    for f in fs.values():
        f.close()
    kit.corrugated(b, (440.35, 296.1, z + 2.16), (4.9, 0, 0), (0, 5.6, 0.35), GALV)
    for i, x in enumerate((441.0, 443.1, 444.4)):  # held down by what was at hand
        g.box(b, x, 297.2 + i * 1.1, z + 2.27 + 0.07 * i, x + 0.4, 297.4 + i * 1.1, z + 2.45 + 0.07 * i, BRICK, 0.008, "b", lods=(0, 1), chart=False)
    kit.drying_frame(b, 429.2, 289.4, 432.2, 298.6, z, lines=4, load=0.8, seed=50, mat=GALV)
    kit.drying_frame(b, 429.4, 269.4, 432.4, 279.6, z, lines=4, load=0.6, seed=51, mat=GALV)
    kit.wash_tank(b, 436.2, 288.6, z, 180)
    b.prop("tank_round", 436.4, 278.4, z)
    b.prop("tank_round", 438.2, 278.6, z, yaw=30)
    for i, (x, y) in enumerate(((434.6, 270.0), (440.4, 288.6), (432.6, 300.4))):
        b.prop("yagi", x, y, z, yaw=28 + 8 * i, scale=(0.95, 1.05, 0.9)[i], tilt=((2, 0, -1.5)[i], 0))
    for i, (x, y) in enumerate(((433.6, 282.0), (433.6, 282.6), (433.5, 285.4), (441.0, 283.6), (441.6, 283.6), (444.4, 284.2), (428.2, 286.9))):
        b.prop(("pot_geranium", "pot_geranium", "pot_lemon", "pot_agave", "pot_geranium", "pot_agave", "pot_agave")[i], x, y, z, yaw=70 * i, scale=0.85 + 0.05 * (i % 4))
    for a, x, y in ((190, 431.4, 285.6), (100, 432.4, 284.6)):
        b.prop("chair_plastic", x, y, z, yaw=a)
    b.prop("crate", 440.0, 299.0, z, yaw=80)
    b.prop("bucket", 440.2, 297.4, z)
    b.prop("gas_bottle", 440.35, 300.6, z)
    kit.pipe_run(b, [(438.4, 279.6), (438.4, 281.6), (444.9, 281.6), (444.9, 285.0)], z, 0.013, 2)
    kit.roof_surface(b, rear.clear, rear.z, "tile", [(445.0, 268.7)])
    kit.lean_to(b, 441.2, 275.6, 445.7, 279.4, rear.z, 1.95, 2.45)
    b.prop("bike", 443.6, 278.6, rear.z, yaw=-3, tilt=(6, 0))
    b.prop("crate", 445.1, 276.4, rear.z, yaw=5)
    b.prop("chair_wood", 442.0, 271.4, rear.z, yaw=60)
    kit.washing(b, (440.4, 270.0, rear.z + 1.9), (445.7, 270.4, rear.z + 1.95), 0.9, 0.06, seed=55)
    return b


def q14_8(r, everyone):
    """1965 block with an attic of 2002 set back behind a planted terrace."""
    h = House(r, everyone).shell(0.28, 0.16, "alu", {1: 1.0, 2: 1.0, 3: 1.0})
    b, z = h.b, r.top
    deck = r.level(4)
    for f in h.faces:
        if f.region == 0:  # attic walls stand on the terrace
            f.mat = ENAMEL
            for i, s in enumerate(bays(f.len, 3.4, 0.3)):
                f.opening(s, deck + 0.12, 2.4, 2.25, "slide", 0.1, sill=False, frame=DARK)
            continue
        if not f.street:
            continue
        for k in range(1, 4):
            zf = r.level(k)
            for i, s in enumerate(bays(f.len, 4.0, 0.2)):
                rng, shut = fc.household(h, k, i + 7 * "nesw".index(f.side))
                if f.side == "e" and i % 2 == 0:
                    f.opening(s, zf + 0.03, 2.2, 2.25, "slide", 0.12, blind=shut, sill=False, frame=WHITE)
                    f.balcony(s - 1.6, s + 1.6, zf, 1.15, "solid" if (i // 2 + k) % 2 else "half", PRECAST, 0.17)
                    fc.balcony_life(h, f, s - 1.4, s + 1.4, zf, 1.15, rng)
                else:
                    f.opening(s, zf + 0.95, 1.6, 1.35, "slide", 0.12, blind=shut, frame=WHITE)
                    if rng.random() < 0.3:
                        f.condenser(s + 1.35, zf + 0.3)
        for i, s in enumerate(bays(f.len, 4.0, 0.2)):
            if f.side == "e" and i in (1, 5):
                f.opening(s, f.base + 0.1, 3.0, 2.4, "garage", 0.2, blind=1.0, sill=False, frame=GALV)
            elif f.side == "e" and i == 3:
                f.opening(s, f.base + 0.12, 1.6, 2.4, "shop", 0.6, sill=False, frame=DARK)
            else:
                f.opening(s, f.base + 1.3, 1.4, 1.0, "louvre" if i % 2 else "slide", 0.12, frame=GALV)
        f.band(deck - 0.22, [(0, 0), (0.05, 0), (0.05, 0.22), (0, 0.22)], PRECAST)
    e = [f for f in h.faces if f.side == "e" and f.street][0]
    fc.street_services(h, e, pipes=(0.4,), meters=(14.0,), cable_z=r.level(1) - 0.4)
    h.close()

    kit.roof_surface(b, h.roofs[0].clear, z, "membrane", [(454.2, 267.4)])
    n = 6
    for i in range(n):  # solar panels with a flat's worth of cable
        for j in range(2):
            b.prop("pv_panel", 455.2 + j * 1.9, 270.6 + i * 1.75, z, yaw=0)
    kit.pipe_run(b, [(459.6, 270.2), (459.6, 281.6), (460.9, 281.6)], z, 0.012, 2, 0.05)
    b.prop("ac_twin", 461.6, 285.4, z + 0.02, yaw=90)
    b.prop("ac_twin", 461.6, 287.0, z + 0.02, yaw=90)
    b.prop("switch_box", 460.9, 288.2, z, yaw=90)
    kit.rooflight(b, 456.6, 285.0, 1.2, 1.2, z, pitched=False)
    kit.rooflight(b, 456.6, 290.4, 1.2, 1.2, z, pitched=False)
    b.prop("vent_pipe", 459.2, 292.8, z)
    b.prop("roof_fan", 454.6, 293.6, z)
    b.prop("dish", 462.9, 294.0, z + 0.1, yaw=90)
    terrace = [h.roofs[i] for i in (1, 2, 3)]
    ring = shapely.unary_union([t.clear for t in terrace]).buffer(0.001)
    kit.roof_surface(b, max(shapely.get_parts(ring), key=lambda p: p.area), deck, "terrace", [(448.8, 266.9), (467.2, 300.8)])
    # Long planters behind the parapet, a hedge on the lane side.
    for x0, y0, x1, y1 in ((467.15, 267.4, 467.75, 277.6), (467.15, 280.2, 467.75, 291.0), (448.25, 284.0, 448.8, 296.4)):
        with b.element():
            g.box(b, x0, y0, deck, x1, y1, deck + 0.5, PRECAST, 0.012, "bt")
            g.box(b, x0 + 0.05, y0 + 0.05, deck + 0.3, x1 - 0.05, y1 - 0.05, deck + 0.44, kit.SOIL, 0.0, "b", lods=(0, 1))
        for y in np.arange(y0 + 0.45, y1 - 0.2, 0.75):
            b.prop("shrub", (x0 + x1) / 2, y, deck + 0.42, yaw=y * 97, scale=0.7 + 0.25 * ((y * 7) % 1))
    b.prop("lounger", 465.4, 270.2, deck, yaw=8)
    b.prop("lounger", 466.4, 270.0, deck, yaw=4)
    b.prop("parasol", 466.0, 272.2, deck)
    b.prop("table_round", 465.6, 286.6, deck)
    for a, x, y in ((250, 464.9, 286.2), (70, 466.4, 287.0), (170, 465.5, 287.5)):
        b.prop("chair_wood", x, y, deck, yaw=a)
    for i, (x, y) in enumerate(((449.3, 270.0), (449.3, 271.0), (452.4, 301.0), (453.6, 301.3), (466.6, 300.2))):
        b.prop(("pot_lemon", "pot_agave", "pot_agave", "pot_geranium", "pot_lemon")[i], x, y, deck, yaw=i * 61)
    b.prop("bike", 451.2, 279.0, deck, yaw=88, tilt=(5, 0))
    kit.washing(b, (449.0, 273.4, deck + 1.9), (449.0, 282.8, deck + 1.9), 0.55, 0.1, seed=60)
    return b


BUILDERS = {"Q14.1": q14_1, "Q14.2": q14_2, "Q14.3": q14_3, "Q14.4": q14_4, "Q14.5": q14_5, "Q14.6": q14_6, "Q14.7": q14_7, "Q14.8": q14_8}
