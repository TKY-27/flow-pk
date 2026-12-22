"""Quarteirão das Cordas, south half: municipal housing, two old houses, a cooperative, a point block, baths and a clinic."""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g

from . import facades as fc
from . import kit
from .house import House, bays, rect
from .kit import ALU, BRICK, DARK, DECK, ENAMEL, FELT, GALV, GLASS, OAK, PRECAST, RAW, RENDER, SCREED, STONE, WARM, WHITE


def q15_1(r, everyone):
    """1948: forty flats on four stairs, built cheap and kept by its tenants. One roof for all the washing."""
    h = House(r, everyone).shell(1.0, 0.18, "precast", {1: 1.0})
    b, z = h.b, r.top
    n = h.face("n")
    doors = (4.6, 14.2, 23.8, 33.4)
    for s in doors:
        n.opening(s, n.base + 0.12, 1.2, 2.3, "door", 0.35, sill=False, frame=DARK)
        n.block(s - 1.0, s + 1.0, n.base + 2.62, n.base + 2.74, 0, 0.9, PRECAST, 0.012, "k")
        for k in range(1, r.floors):  # half-landing lights of the stair
            n.opening(s, r.level(k) - 0.75, 0.9, 1.35, "fix", 0.12, frame=WHITE)
        n.prop("meter_box", s + 1.4, n.base + 0.6)
    for f in h.faces:
        if not f.street or f.party:
            continue
        for k in h.levels(f, 0):
            zf = r.level(k) if k else f.base + 0.12
            for i, s in enumerate(bays(f.len, 2.4, 0.2)):
                rng, shut = fc.household(h, k, i + 40 * "nesw".index(f.side))
                if f.opening(s, zf + 0.95, 1.15, 1.25, "casement", 0.14, blind=shut, frame=WHITE) and k:
                    if f.side in "sn" and rng.random() < 0.3:
                        fc.window_line(h, f, s, zf + 0.78, 1.6, k * 40 + i)
                    elif rng.random() < 0.12:
                        f.condenser(s + 1.15, zf + 0.35, "ac_old") if s + 1.8 < f.len else None
        f.band(r.level(1) - 0.16, [(0, 0), (0.03, 0), (0.03, 0.16), (0, 0.16)], PRECAST, lods=(0, 1))
    for f in h.faces:
        if f.side == "s" and f.street and f.region == 0:
            f.downpipe(f.len - 0.3 if f.p[0] < 400 else 0.3, f.base, f.top - 0.1)
    fc.street_services(h, n, pipes=(9.4, 28.6), cable_z=r.level(1) + 0.55)
    h.close()
    kit.roof_surface(b, h.roofs[0].clear, z, "terrace", [(387.0, 251.0), (423.0, 251.0), (405.0, 261.2)])
    for x in (393.6, 412.6):
        kit.stair_head(b, x, 256.6, x + 3.6, 261.4, z, 2.35, h.mat, door="s", at=0.3, el=h.tone, ladder="e")
    for x in (400.2, 410.0):
        kit.screen_wall(b, (x, 240.4), (x, 251.0), z, 1.5, 0.12, RENDER)
    # Concrete drying posts, one bay per stair, and the wash tanks in a row under a slab.
    for i, x0 in enumerate((388.0, 402.0, 411.4, 417.6)):
        y0 = 241.4 if i != 1 else 247.6
        kit.drying_frame(b, x0, y0, x0 + 4.6, y0 + 6.6, z, 2.0, 5, (0.8, 0.5, 0.9, 0.3)[i], seed=70 + 5 * i, mat=RAW)
    with b.element():
        g.box(b, 399.4, 259.6, z + 2.15, 408.6, 261.7, z + 2.27, RAW, 0.012)
        for x in (399.6, 404.0, 408.4):
            g.box(b, x - 0.09, 259.7, z, x + 0.09, 259.88, z + 2.15, RAW, 0.01, "tb")
    for x in (400.9, 402.9, 405.4, 407.4):
        kit.wash_tank(b, x, 261.2, z)
    for i, (n_, x, y, a) in enumerate((("bucket", 401.9, 260.2, 0), ("crate", 404.5, 260.4, 20), ("chair_plastic", 398.2, 259.2, 170), ("chair_plastic", 398.9, 258.2, 60), ("broom", 397.23, 258.6, 90),
                                       ("pot_agave", 386.9, 260.9, 0), ("pot_geranium", 387.5, 261.1, 0), ("pot_lemon", 422.9, 260.6, 0), ("pot_geranium", 422.2, 260.9, 0), ("bike", 420.0, 261.2, 0))):
        b.prop(n_, x, y, z, yaw=a)
    for i, (x, y) in enumerate(((391.6, 258.6), (409.4, 253.0), (418.8, 256.6), (396.4, 252.8))):
        b.prop("yagi", x, y, z, yaw=26 + 9 * i, scale=(1, 0.9, 1.08, 0.95)[i])
    for x, y in ((390.4, 253.2), (399.0, 249.6), (406.8, 254.4), (415.6, 251.6), (421.6, 250.0)):
        b.prop("vent_pipe", x, y, z)
    b.prop("tank_round", 416.9, 260.4, z, yaw=80)
    b.prop("tank_round", 418.4, 260.4, z, yaw=80)
    kit.pipe_run(b, [(416.4, 261.5), (409.0, 261.5)], z, 0.013, 1)
    low = h.roofs[1]
    kit.roof_surface(b, low.clear, low.z, "screed", [(402.6, 240.7)])
    b.prop("gas_bottle", 407.4, 240.8, low.z)
    b.prop("chair_wood", 404.0, 243.0, low.z, yaw=200)
    return b


def outside_stair(b, x, y, z0, z1, yaw, width=0.95, mat=WARM, side=1):
    """Whitewashed masonry stair against a wall, solid to the ground, with a low parapet on its open side."""
    n = int(round((z1 - z0) / 0.19))
    with b.at(x, y, z0, yaw), b.element():
        rise, going = (z1 - z0) / n, 0.26
        g.stairs(b, n, rise, going, width, SCREED, waist=0.2, side_mat=mat)
        run = (n - 1) * going
        prof = np.array([(0, 0), (run, (n - 1) * rise), (run, 0)])
        for q, sg in ((0.0, -1), (width, 1)):  # solid spandrel below the flight
            P = np.column_stack([prof[:, 0], np.full(3, q), prof[:, 1]])
            b.put(P, (0, sg, 0), prof, [(0, 1, 2)], mat, (0, 1, 2), b.chart(run, z1 - z0), prof)
            b.hit(P, [(0, 1, 2)], mat)
        q = width if side > 0 else -0.12
        # Sloping parapet, its top rounded by a century of limewash.
        g.sweep(b, g.chamfer([(-0.12, -0.05), (0, -0.05), (0, 0.62), (-0.12, 0.62)], 0.03), [(-0.05, q, rise), (run, q, (n - 1) * rise + rise)], mat)
        g.box(b, -0.05, q, 0, run, q + 0.12, 0.05, mat, 0, "b", lods=(0,), chart=False)
    return (n - 1) * 0.26


def old_house(r, everyone, seed):
    h = House(r, everyone)
    h.shell(0.85, 0.26, "render", {1: 0.8})
    for f in h.faces:
        if not f.street:
            continue
        for k in h.levels(f, 0):
            zf = r.level(k) if k else f.base + 0.12
            for i, s in enumerate(bays(f.len, 3.1, 0.5)):
                rng, shut = fc.household(h, k, i + 10 * "nesw".index(f.side) + seed)
                if k == 0 and f.side == "w" and i % 3 == 1:
                    f.opening(s, zf, 1.05, 2.3, "door", 0.3, sill=False, frame=(OAK, DARK, GALV)[i % 3], surround=0.14)
                elif rng.random() < 0.72:
                    f.opening(s, zf + 0.95, 0.85, 1.25, "casement", 0.28, blind=None, frame=WHITE, surround=0.1 if f.side == "w" else 0)
        if f.side == "w":
            f.downpipe(f.len - 0.4, f.base, f.top - 0.05)
            fc.street_services(h, f, meters=(f.len * 0.62,), cable_z=f.base + 3.0)
    h.close()
    return h


def mirante(b, x0, y0, x1, y1, z, h, tone, gate):
    """The lookout: a white cube with a door, a niche window and a roof of its own. `gate` is cut out of the parapet for the stair."""
    fs = {f.side: f for f in kit.ring_faces(b, rect(x0, y0, x1, y1), z, z + h, WARM, tone)}
    fs["s"].opening(1.0, z + 0.12, 0.8, 1.95, "door", 0.15, sill=False, frame=OAK)
    fs["w"].opening(fs["w"].len / 2, z + 1.1, 0.6, 0.8, "casement", 0.24)
    for f in fs.values():
        f.close(arris=0)
    ring = shapely.box(x0, y0, x1, y1)
    floor = ring.buffer(-0.24, join_style="mitre").union(gate.intersection(ring))
    for f in kit.ring_faces(b, ring.difference(floor), z + h, z + h + 0.75, WARM, tone):
        f.close(arris=0)
    kit.coping(b, ring.difference(floor), z + h + 0.75, "render")
    g.floor(b, floor, SCREED, z + h, cell=1.2)


def q15_2(r, everyone):
    """1890: cube on cube, stairs outside. The lookout was for spotting the owner's ship."""
    h = old_house(r, everyone, 3)
    b, z = h.b, r.top
    top, low = h.roofs
    kit.roof_surface(b, top.clear, z, "screed", [(401.2, 237.2)])
    kit.roof_surface(b, low.clear, low.z, "screed", [(386.8, 222.8)])
    mirante(b, 386.0, 233.6, 389.8, 238.0, z, 2.35, h.tone, shapely.box(389.5, 236.7, 390, 237.65))
    outside_stair(b, 392.66, 237.65, z, z + 2.35 + 0.0, 180, 0.95, WARM, side=1)
    kit.chimney(b, 401.3, 230.0, 0.7, 0.7, z, z + 1.9, 1, WARM)
    kit.chimney(b, 395.4, 222.6, 1.1, 0.6, z, z + 1.7, 2, WARM)
    kit.washing(b, (395.0, 224.4, z + 1.85), (401.4, 228.6, z + 1.85), 0.75, 0.12, seed=81)
    kit.washing(b, (395.0, 225.4, z + 1.85), (401.4, 229.6, z + 1.85), 0.4, 0.12, seed=82)
    for x, y in ((395.0, 224.9), (401.45, 229.1)):
        g.tube(b, [(x, y, z), (x, y, z + 1.95)], 0.025, DECK)
    for i, (n_, x, y, a, s) in enumerate((("pot_lemon", 393.4, 236.2, 0, 1.0), ("pot_agave", 394.9, 236.6, 0, 1.0), ("pot_geranium", 390.3, 233.4, 0, 0.9), ("pot_geranium", 390.3, 232.9, 40, 0.8), ("pot_agave", 401.0, 236.0, 90, 0.9),
                                          ("chair_wood", 392.4, 231.4, 205, 1), ("chair_wood", 393.6, 231.0, 140, 1), ("table_round", 393.1, 232.0, 0, 1), ("lounger", 398.2, 235.0, 95, 1), ("dish", 389.8, 235.0, 90, 1))):
        b.prop(n_, x, y, z + (1.6 if n_ == "dish" else 0), yaw=a, scale=s)
    b.prop("solar_heater", 399.4, 224.8, z, yaw=0)
    b.prop("chair_plastic", 391.8, 226.4, low.z, yaw=160)
    b.prop("pot_lemon", 386.9, 228.0, low.z, scale=0.9)
    b.prop("crate", 393.0, 222.8, low.z, yaw=10)
    return b


def q15_3(r, everyone):
    """1885 tinsmith's house: cistern, yard roof over the workshop, outside stair to the terrace."""
    h = old_house(r, everyone, 8)
    b, z = h.b, r.top
    top, yard = h.roofs
    kit.roof_surface(b, top.clear, z, "screed", [(386.8, 198.9)])
    kit.roof_surface(b, yard.clear, yard.z, "felt", [(401.2, 198.9)])
    mirante(b, 397.6, 215.4, 402.0, 220.0, z, 2.2, h.tone, shapely.box(397.4, 218.95, 397.9, 219.9))
    outside_stair(b, 394.74, 218.95, z, z + 2.2, 0, 0.95, WARM, side=-1)
    with b.element():  # cistern: a long low vault with a hatch
        a = np.linspace(0, np.pi, 9)
        prof = np.column_stack([-0.9 * np.cos(a), 0.55 + 0.4 * np.sin(a)])
        g.sweep(b, np.vstack([[(0.9, 0)], prof[::-1], [(-0.9, 0)]])[::1], [(388.0, 200.6, z), (388.0, 206.6, z)], WARM, flat=0.4)
        g.box(b, 387.6, 203.0, z + 0.9, 388.4, 203.8, z + 1.02, OAK, 0.01, "b")
    kit.chimney(b, 393.6, 207.2, 0.9, 0.55, z, z + 1.8, 2, WARM)
    kit.washing(b, (390.4, 208.4, z + 1.9), (390.4, 217.6, z + 1.9), 0.7, 0.15, seed=90)
    for y in (208.4, 217.6):
        g.tube(b, [(390.4, y, z), (390.4, y, z + 1.98)], 0.025, DECK)
    for n_, x, y, a, s in (("tank_round", 387.4, 214.0, 90, 1), ("pot_agave", 386.9, 208.6, 0, 1.0), ("pot_geranium", 386.8, 209.4, 0, 1), ("pot_geranium", 393.4, 214.6, 0, 0.9), ("chair_plastic", 391.8, 212.0, 215, 1),
                           ("bucket", 388.9, 203.2, 0, 1), ("yagi", 396.6, 214.0, 30, 0.9), ("crate", 396.8, 219.2, 4, 1), ("broom", 397.55, 217.2, -90, 1), ("grass_tuft", 387.2, 199.3, 0, 1)):
        b.prop(n_, x, y, z, yaw=a, scale=s)
    for n_, x, y, a in (("pallet", 398.6, 200.2, 12), ("crate", 400.4, 203.6, 40), ("gas_bottle", 395.0, 199.4, 0), ("roof_fan", 399.6, 204.4, 0)):
        b.prop(n_, x, y, yard.z, yaw=a)
    return b


def q15_4(r, everyone):
    """2009 housing cooperative: white precast, sliding timber screens, and a garden on every level that could take one."""
    h = House(r, everyone).shell(0.45, 0.2, "alu", {1: 0.45, 2: 0.45})
    b, z = h.b, r.top
    for f in h.faces:
        if not f.street and f.region != 0:
            continue
        for k in h.levels(f, 0):
            zf = r.level(k) if k else f.base + 0.12
            hh = r.level(k + 1) - r.level(k)
            for i, s in enumerate(bays(f.len, 2.5, 0.0)):
                rng, _ = fc.household(h, k, i + 20 * "nesw".index(f.side))
                if f.side == "s" and k == 4 and abs(f.pt(s, 0)[0] - 411.5) < 2.2:
                    continue  # the footbridge lands here
                if k == 0 and f.side == "s":
                    f.opening(s, zf + (0.0 if i == 3 else 0.35), 2.0, 2.7 if i == 3 else 2.4, "shop", 0.3, sill=False, frame=DARK)
                    continue
                if (i + k) % 4 == 3 and f.side in "ns":
                    continue
                if f.opening(s, zf + 0.12, 1.9, hh - 0.62, "slide", 0.22, sill=False, frame=DARK):
                    g.railing(b, [f.pt(s - 0.93, zf + 0.12, -0.05), f.pt(s + 0.93, zf + 0.12, -0.05)], 1.0, "flat", WHITE, plates=False)
                    # Screen of larch battens on a rail; each household has pushed it somewhere else.
                    o = float(rng.choice([-1.0, -0.45, 0.0, 0.55, 1.0]))
                    c = s + o * 1.22
                    if 0.7 < c < f.len - 0.7:
                        with b.element():
                            q = c - 0.55 + np.arange(16) * 0.073
                            f.blocks(q - 0.02, q + 0.02, zf + 0.05, zf + hh - 0.45, 0.03, 0.07, DECK, 0, "kb", lods=(0,), chart=False, col=False)
                            f.blocks(c - 0.58, c + 0.58, np.array([zf + 0.25, zf + hh - 0.75]), np.array([zf + 0.31, zf + hh - 0.69]), 0.015, 0.03, DECK, 0, "kb", lods=(0,), chart=False, col=False)
                            f.block(c - 0.56, c + 0.56, zf + 0.05, zf + hh - 0.45, 0.04, 0.06, DECK, 0, "", lods=(1, 2), chart=False, col=False)
                            b.hit([f.pt(c - 0.56, zf + 0.05, 0.07), f.pt(c + 0.56, zf + 0.05, 0.07), f.pt(c + 0.56, zf + hh - 0.45, 0.07), f.pt(c - 0.56, zf + hh - 0.45, 0.07)], [(0, 1, 2), (0, 2, 3)], DECK, infill=True)
            if f.side == "s" and k == 4:
                f.opening(411.5 - f.p[0], zf + 0.02, 1.9, 2.35, "void", 0.9, sill=False)
                back = kit.Face(b, f.pt(411.5 - f.p[0] - 0.95, 0, -0.9)[:2], f.pt(411.5 - f.p[0] + 0.95, 0, -0.9)[:2], zf + 0.02, zf + 2.37, DARK)
                back.leaf(0.05, 1.0, zf + 0.02, zf + 2.3, 0.0, DECK, panels=0)
                g.panes(b, back.pt([1.04], [zf + 0.05], [0.0]), back.d, [0.82], [2.25], GLASS)
                back.close(arris=0)
            f.block(0.0, f.len, zf + hh - 0.42, zf + hh - 0.36, 0, 0.09, ALU, 0.004, "k", lods=(0, 1), chart=False)
            f.block(0.0, f.len, zf - 0.02, zf + 0.0, 0, 0.004, DARK, 0, "k", lods=(0,), chart=False, col=False)  # open panel joint
        s = np.arange(2.5, f.len - 1, 5.0)
        f.blocks(s - 0.008, s + 0.008, f.z0, f.z1, 0, 0.0035, DARK, 0, "kb", lods=(0,), chart=False, col=False)
    h.close()
    top, com, gard = h.roofs
    # Main roof: boards, beds, a tool shed and the photovoltaics.
    kit.roof_surface(b, top.clear, z, "membrane", [(422.8, 199.2), (422.8, 236.8)])
    decks = [rect(411.0, 200.0, 422.6, 214.0), rect(411.0, 221.6, 417.0, 236.6)]
    for d in decks:
        x0, y0, x1, y1 = d.bounds
        n = int((x1 - x0) / 0.145)
        q = x0 + (np.arange(n) + 0.5) * (x1 - x0) / n
        with b.element():
            g.boxes(b, np.column_stack([q, np.full(n, (y0 + y1) / 2), np.full(n, z + 0.12)]), (0.068, (y1 - y0) / 2, 0.014), DECK, 0.003, "b", lods=(0, 1, 2), el=0.2 + 0.6 * b.rng.random(n))
        for y in np.arange(y0 + 0.3, y1, 1.2):
            g.beam(b, (x0, y, z + 0.06), (x1, y, z + 0.06), 0.05, 0.09, DECK, 0, lods=(0,), chart=False, col=False)
    kit.stair_head(b, 411.6, 215.4, 415.6, 220.8, z, 2.6, PRECAST, door="n", at=0.3, cap="felt", ladder="s")
    for x0, y0, x1, y1, tall in ((417.4, 222.0, 418.6, 229.4, 1), (419.6, 222.0, 420.8, 229.4, 0), (411.4, 211.2, 418.0, 212.4, 1), (404.6, 200.6, 405.6, 212.0, 1), (421.4, 201.0, 422.4, 209.6, 0)):
        zz = z + (0.13 if 411 < x0 < 419 and y0 < 214 else 0.0)
        with b.element():
            for a in ((x0, y0, x1, y0 + 0.05), (x0, y1 - 0.05, x1, y1), (x0, y0, x0 + 0.05, y1), (x1 - 0.05, y0, x1, y1)):
                g.box(b, a[0], a[1], zz, a[2], a[3], zz + 0.48, DECK, 0.006, "b")
            g.box(b, x0 + 0.05, y0 + 0.05, zz + 0.3, x1 - 0.05, y1 - 0.05, zz + 0.42, kit.SOIL, 0, "b", lods=(0, 1, 2))
        L = max(x1 - x0, y1 - y0)
        for t in np.arange(0.5, L - 0.2, 0.72 if tall else 0.5):
            x, y = ((x0 + t, (y0 + y1) / 2) if x1 - x0 > y1 - y0 else ((x0 + x1) / 2, y0 + t))
            b.prop("shrub" if tall else ("grass_tuft", "pot_geranium")[int(t * 10) % 2], x, y, zz + (0.4 if tall else 0.18), yaw=t * 133, scale=(0.65 + 0.4 * ((t * 3.7) % 1)) if tall else 1.4)
    for i in range(5):
        for j in range(2):
            b.prop("pv_panel", 406.6 + j * 1.85, 202.0 + i * 1.9, z, yaw=0)
    b.prop("switch_box", 409.2, 211.4, z, yaw=0)
    kit.pipe_run(b, [(408.4, 211.6), (408.4, 216.6), (411.4, 216.6)], z, 0.012, 2, 0.05)
    for n_, x, y, a in (("table_round", 415.4, 205.0, 0), ("chair_wood", 414.6, 204.6, 250), ("chair_wood", 416.2, 205.6, 70), ("chair_wood", 415.2, 206.0, 160), ("lounger", 419.4, 204.2, 185), ("lounger", 420.4, 204.4, 178), ("parasol", 418.2, 206.4, 0),
                        ("bench", 414.0, 231.6, 90), ("pot_lemon", 412.0, 235.6, 0), ("pot_lemon", 416.2, 235.8, 80)):
        b.prop(n_, x, y, z + 0.134, yaw=a)
    for n_, x, y, a in (("barrow", 419.2, 231.6, 200), ("crate", 418.4, 230.6, 15), ("bucket", 419.9, 230.4, 0), ("broom", 413.4, 220.83, 180), ("roof_fan", 420.8, 233.4, 0), ("cowl", 422.0, 218.0, 0), ("vent_pipe", 419.4, 217.4, 0), ("vent_pipe", 409.4, 206.2, 0)):
        b.prop(n_, x, y, z, yaw=a)
    kit.roof_surface(b, com.clear, com.z, "terrace", [(404.8, 237.2)])
    kit.roof_surface(b, gard.clear, gard.z, "membrane", [(404.8, 219.6)])
    for n_, x, y, a in (("bench", 407.6, 236.6, 180), ("pot_lemon", 409.2, 237.2, 0), ("bike", 405.0, 229.6, 88), ("bike", 405.5, 229.9, 86), ("chair_plastic", 406.8, 233.2, 30)):
        b.prop(n_, x, y, com.z, yaw=a)
    for t in np.arange(0, 8):
        b.prop("shrub", 404.9 + (t % 4) * 1.35, 222.6 + 1.7 * (t // 4), gard.z - 0.05, yaw=t * 77, scale=0.75 + 0.09 * (t % 3))
    return b


def q15_5(r, everyone):
    """1965 point block. Corner balconies, a stair behind glass blocks, a quiet gravel roof."""
    h = House(r, everyone).shell(0.5, 0.16, "precast", {1: 1.0})
    b, z = h.b, r.top
    for f in h.faces:
        if not f.street:
            continue
        cols = bays(f.len, 3.3, 0.0)
        for k in h.levels(f, 0):
            zf = r.level(k) if k else f.base + 0.12
            for i, s in enumerate(cols):
                rng, shut = fc.household(h, k, i + 9 * "nesw".index(f.side))
                if f.side == "w" and i == 3:
                    f.opening(s, zf + 0.25, 1.9, 2.35 if k else 2.2, "fix" if k else "door", 0.08, sill=False, frame=ALU if k else DARK)
                    if k:  # glass blocks: a grid of mortar over the pane
                        q, v = s - 0.9 + np.arange(1, 9) * 0.2, zf + 0.3 + np.arange(1, 12) * 0.2
                        f.blocks(q - 0.006, q + 0.006, zf + 0.3, zf + 2.55, -0.05, -0.02, RENDER, 0, "ktb", lods=(0,), chart=False, col=False)
                        f.blocks(s - 0.9, s + 0.9, v - 0.006, v + 0.006, -0.05, -0.021, RENDER, 0, "klr", lods=(0,), chart=False, col=False)
                elif k and (i == 0 and f.side in "ws" or i == len(cols) - 1 and f.side in "sw"):
                    f.opening(s, zf + 0.02, 2.2, 2.25, "slide", 0.12, blind=shut, sill=False, frame=WHITE)
                    f.balcony(s - 1.55, s + 1.55, zf, 1.2, "solid" if (k + i) % 3 else "half", PRECAST, 0.16)
                    fc.balcony_life(h, f, s - 1.35, s + 1.35, zf, 1.2, rng)
                else:
                    f.opening(s, zf + 0.95, 1.5, 1.35, "slide", 0.12, blind=shut, frame=WHITE)
                    if k and rng.random() < 0.28 and s + 1.7 < f.len:
                        f.condenser(s + 1.2, zf + 0.35)
        f.band(r.level(1) - 0.1, fc.SLABBAND, PRECAST, lods=(0, 1))
    w = h.face("w")
    fc.street_services(h, w, pipes=(0.3,), meters=(12.4,), cable_z=r.level(1) - 0.35)
    h.close()
    kit.roof_surface(b, h.roofs[0].clear, z, "gravel", [(428.8, 260.8), (438.8, 237.2)])
    kit.stair_head(b, 434.8, 243.4, 439.4, 248.4, z, 2.6, RENDER, door="s", at=0.7, el=h.tone, ladder="e")
    g.box(b, 435.4, 244.0, z + 2.73, 438.4, 247.6, z + 4.4, RENDER, 0.018, "b")
    g.box(b, 435.3, 243.9, z + 4.4, 438.5, 247.7, z + 4.5, PRECAST, 0.012)
    b.prop("yagi", 439.0, 243.9, z + 2.73, yaw=33)
    b.prop("tank_steel", 433.2, 246.2, z + 0.04)
    kit.walkway(b, [(438.0, 242.8), (438.0, 240.4), (431.6, 240.4)], z + 0.05)
    for x, y in ((430.6, 254.6), (436.4, 256.2), (441.6, 241.2), (430.0, 243.0)):
        b.prop("vent_pipe", x, y, z + 0.02)
    b.prop("cowl", 433.8, 252.6, z)
    b.prop("ac_twin", 431.2, 239.4, z + 0.06, yaw=180)
    b.prop("dish", 434.8, 246.4, z + 1.7, yaw=-90)
    b.prop("grass_tuft", 429.1, 260.4, z + 0.03)
    low = h.roofs[1]
    kit.roof_surface(b, low.clear, low.z, "felt", [(445.3, 246.8)])
    kit.washing(b, (440.4, 254.6, low.z + 1.9), (445.8, 254.6, low.z + 1.9), 0.8, 0.06, seed=100)
    b.prop("chair_plastic", 443.2, 258.2, low.z, yaw=170)
    b.prop("pot_agave", 445.2, 261.2, low.z)
    b.prop("ac_small", 440.6, 249.6, low.z + 0.02, yaw=90)
    return b


def vault(b, x0, x1, y, w, z, rise, mat=ENAMEL, glazed=True):
    """Barrel rooflight along X: curb, steel ribs, glass between, solid haunches."""
    n = 14
    a = np.linspace(0, np.pi, n + 1)
    py, pz = -np.cos(a) * w / 2, np.sin(a) * rise
    curb = 0.45
    with b.element():
        for s in (-1, 1):
            g.box(b, x0, y + s * w / 2 - 0.09, z, x1, y + s * w / 2 + 0.09, z + curb, RENDER, 0.015, "b")
        N = g.unit(np.column_stack([0 * a, py / (w / 2) ** 2, np.maximum(pz, 0) / rise**2]))
        s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(py), np.diff(pz)))])
        for lo, hi, m in ((0, 3, RENDER), (3, n - 3, GLASS), (n - 3, n, RENDER)):
            k = np.arange(lo, hi + 1)
            P = np.concatenate([np.column_stack([np.full(len(k), x), y + py[k], z + curb + pz[k]]) for x in (x0, x1)])
            T = np.concatenate([np.column_stack([np.full(len(k), q), s[k]]) for q in (0, x1 - x0)])
            c = len(k)
            F = [(i, i + c, i + c + 1) for i in range(c - 1)] + [(i, i + c + 1, i + 1) for i in range(c - 1)]
            b.put(P, np.concatenate([N[k], N[k]]), T, F, m, (0, 1, 2), b.chart(x1 - x0, s[-1]) if m == RENDER else -1, T)
            b.hit(P, F, m)
        ribs = np.linspace(x0 + 0.02, x1 - 0.02, int((x1 - x0) / 0.9) + 1)
        for x in ribs:
            pts = np.column_stack([np.full(n + 1, x), y + py * 1.012, z + curb + pz * 1.02])
            for p, q in zip(pts[2:-3], pts[3:-2]):
                g.beam(b, p, q, 0.04, 0.03, DARK, 0, lods=(0,) if b.units else (0, 1), chart=False, col=False)
        for x, s_ in ((x0, -1), (x1, 1)):  # end walls with a louvre
            P = np.vstack([[x, y, z + curb], np.column_stack([np.full(n + 1, x), y + py, z + curb + pz])])
            uv = P[:, 1:] - (y - w / 2, z)
            F = [(0, i, i + 1) for i in range(1, n + 1)]
            b.put(P, (s_, 0, 0), uv, F, RENDER, (0, 1, 2), b.chart(w, rise + curb), uv)
            b.hit(P, F, RENDER)
            g.box(b, x - 0.09, y - w / 2, z, x + 0.09, y + w / 2, z + curb, RENDER, 0.012, "b")


def q15_6(r, everyone):
    """1932 municipal baths. Pilasters, high windows, three glass barrels over the pools, and the boiler house chimney."""
    h = House(r, everyone).shell(0.75, 0.24, "stone")
    b, z = h.b, r.top
    for f in h.faces:
        if not f.street:
            continue
        S = bays(f.len, 5.5, 0.4)
        e = np.append(S - (f.len - 0.8) / len(S) / 2, S[-1] + (f.len - 0.8) / len(S) / 2)
        with b.element():
            f.blocks(e - 0.35, e + 0.35, f.base + 0.9, f.top + 0.3, 0, 0.14, RENDER, 0.012, "kb")
        f.block(0, f.len, f.base - 0.3, f.base + 0.9, 0, 0.17, STONE, 0.015, "kb")
        for i, s in enumerate(S):
            if f.side == "s" and i in (2, 4):
                f.opening(s, f.base + 0.92, 2.2, 3.2, "door", 0.45, sill=False, frame=OAK, surround=0.25)
                for t in range(5):
                    f.block(s - 1.6 + t * 0.12, s + 1.6 - t * 0.12, f.base + t * 0.18, f.base + (t + 1) * 0.18, 0.17, 1.7 - t * 0.3, STONE, 0.012, "kb")
                f.opening(s, r.level(1) + 0.4, 2.4, 2.4, "shop", 0.2, frame=DARK)
            else:
                f.opening(s, f.base + 2.0, 2.6, 1.9, "shop", 0.2, frame=DARK)
                f.opening(s, r.level(1) + 0.4, 2.6, 2.4, "shop", 0.2, frame=DARK)
        f.band(f.top + 0.05, fc.CORNICE, STONE, lods=(0, 1, 2))
    s = h.face("s")
    with b.element():
        s.block(10.4, 26.0, r.level(1) - 0.62, r.level(1) - 0.02, 0.14, 0.24, PRECAST, 0.012, "k")
        q = 11.2 + np.arange(22) * 0.65
        s.blocks(q, q + 0.42, r.level(1) - 0.5, r.level(1) - 0.14, 0.24, 0.27, DARK, 0.005, "k", lods=(0, 1), chart=False, col=False)
    fc.street_services(h, h.face("w"), pipes=(6.0,), cable_z=r.level(1) + 3.2)
    h.close()
    clear = h.roofs[0].clear
    kit.roof_surface(b, clear, z, "membrane", [(429.0, 231.0), (464.6, 231.0), (464.6, 199.2)])
    for y in (203.6, 211.0, 218.4):
        vault(b, 440.4, 462.0, y, 5.0, z, 1.7)
    # Boiler house at the west end: flues, chimney, softener tanks, a stair head.
    fs = {f.side: f for f in kit.ring_faces(b, rect(428.6, 199.4, 436.6, 208.8), z, z + 3.0, RENDER)}
    fs["e"].opening(2.2, z + 0.16, 0.95, 2.05, "door", 0.12, sill=False, frame=GALV)
    fs["e"].opening(6.2, z + 1.4, 2.4, 1.0, "louvre", 0.14, sill=False, frame=GALV)
    fs["n"].opening(4.0, z + 1.2, 2.6, 1.2, "shop", 0.14, frame=DARK)
    for f in fs.values():
        f.close()
    with b.element():
        g.slab(b, rect(428.4, 199.2, 436.8, 209.0), z + 3.0, z + 3.16, FELT, side=PRECAST, cell=1.6)
    chimney_stack(b, 431.4, 212.4, z, 25.6)
    g.tube(b, [(431.4, 208.8, z + 2.2), (431.4, 211.6, z + 2.2)], 0.38, GALV)
    kit.stair_head(b, 428.9, 214.6, 432.4, 219.4, z, 2.5, RENDER, door="e", at=0.4, ladder="n")
    b.prop("tank_steel", 434.4, 213.6, z)
    b.prop("tank_steel", 434.4, 215.2, z, yaw=5)
    g.duct(b, [(438.2, 201.2, z + 0.62), (438.2, 224.2, z + 0.62), (456.0, 224.2, z + 0.62)], 0.7, 0.5, foot=z)
    for y in (203.6, 211.0, 218.4):
        g.duct(b, [(438.2, y, z + 0.62), (440.3, y, z + 0.62)], 0.5, 0.4)
    b.prop("ahu", 459.4, 225.6, z, yaw=180)
    for x, y in ((446.0, 229.6), (451.0, 229.6), (456.0, 229.8), (434.0, 228.8)):
        b.prop("roof_fan", x, y, z, yaw=x * 7)
    kit.pipe_run(b, [(433.6, 212.2), (436.0, 212.2), (436.0, 227.6), (463.4, 227.6)], z, 0.035, 3, 0.14, GALV)
    kit.condenser_row(b, 440.6, 230.6, z, 3, 1.1, 0, "ac_small", to=(440.2, 228.4))
    for x, y in ((430.4, 224.6), (445.0, 200.2), (464.2, 214.6)):
        b.prop("vent_pipe", x, y, z)
    b.prop("crate", 437.4, 200.6, z, yaw=20)
    b.prop("grass_tuft", 464.2, 200.0, z)
    return b


def chimney_stack(b, x, y, z0, top):
    """Round brick stack, rendered once, banded with iron, with a ladder and an aviation lamp."""
    with b.element():
        g.box(b, x - 1.0, y - 1.0, z0, x + 1.0, y + 1.0, z0 + 1.6, BRICK, 0.015, "b")
        g.lathe(b, [(0.86, z0 + 1.6), (0.62, top - 0.7), (0.74, top - 0.55), (0.76, top - 0.1), (0.7, top), (0.48, top), (0.46, top - 1.5)], WARM, sides=24, x=x, y=y, flat=0.2)
        for z in np.arange(z0 + 3, top - 1, 2.2):
            r = np.interp(z, [z0 + 1.6, top - 0.7], [0.86, 0.62])
            g.lathe(b, [(r + 0.002, z), (r + 0.016, z), (r + 0.016, z + 0.07), (r + 0.002, z + 0.07)], kit.RUST, sides=24, x=x, y=y, flat=0.05, lods=(0, 1))
    with b.at(x + 0.98, y, 0, 90):
        for q in (-0.2, 0.2):
            g.tube(b, [(q, -0.12, z0 + 1.7), (q, 0.12, top - 0.6)], 0.019, GALV, lods=(0, 1, 2))
        n = int((top - z0 - 2.4) / 0.28)
        t = np.arange(n) / n
        for k in t:
            g.tube(b, [(-0.2, -0.12 + 0.24 * k, z0 + 1.8 + k * (top - z0 - 2.5)), (0.2, -0.12 + 0.24 * k, z0 + 1.8 + k * (top - z0 - 2.5))], 0.011, GALV, caps=False, lods=(0, 1), sides=5)


def q15_7(r, everyone):
    """1979 health centre: ribbon windows between precast bands, and more ventilation than building."""
    h = House(r, everyone).shell(0.55, 0.2, "alu", {1: 0.55})
    b, z = h.b, r.top
    for f in h.faces:
        if not f.street:
            continue
        for k in h.levels(f, 0):
            zf = r.level(k) if k else f.base + 0.12
            hh = r.level(k + 1) - r.level(k)
            for i, s in enumerate(bays(f.len, 1.95, 0.35)):
                if k == 0 and f.side == "e" and i in (4, 5, 6):
                    if i == 5:
                        f.opening(s, zf, 5.0, 2.9, "void", 2.2, sill=False)
                        back = kit.Face(b, f.pt(s - 2.5, 0, -2.2)[:2], f.pt(s + 2.5, 0, -2.2)[:2], zf, zf + 2.9, PRECAST)
                        back.opening(2.5, zf + 0.02, 3.0, 2.5, "shop", 0.1, sill=False, frame=ALU)
                        back.close(arris=0)
                    continue
                f.opening(s, zf + 1.05, 1.78, 1.5, "slide", 0.14, blind=[0.0, 0.3, 0.0, 0.6, 1.0][(i * 3 + k) % 5] * 0.9, frame=ALU, sill=False)
            f.block(0, f.len, zf + 0.96, zf + 1.02, 0, 0.06, ALU, 0.004, "k", lods=(0, 1), chart=False)
            q = np.arange(3.9, f.len - 0.5, 3.9)
            f.blocks(q - 0.009, q + 0.009, zf + 0.0, zf + 0.95, 0, 0.004, DARK, 0, "k", lods=(0,), chart=False, col=False)
        f.band(r.level(1) - 0.35, [(0, 0), (0.06, 0), (0.06, 0.35), (0, 0.35)], PRECAST)
    e = h.face("e")
    with b.element():
        e.block(5.4, 12.6, r.level(1) - 0.75, r.level(1) - 0.55, 0, 1.5, ENAMEL, 0.012, "k")
    h.close()
    clear = h.roofs[0].clear
    kit.roof_surface(b, clear, z, "gravel", [(449.0, 237.2), (467.0, 260.8)])
    kit.stair_head(b, 453.8, 237.6, 457.6, 242.8, z, 2.6, PRECAST, door="n", at=0.6, cap="felt", ladder="w")
    b.prop("ahu", 461.4, 246.4, z + 0.05, yaw=0)
    b.prop("ahu", 461.4, 251.6, z + 0.05, yaw=0)
    for y in (246.4, 251.6):  # supply and return dive into one riser box
        g.duct(b, [(463.6, y, z + 1.15), (465.6, y, z + 1.15), (465.6, 249.0, z + 1.15)], 0.7, 0.6, foot=z)
    g.box(b, 464.9, 248.3, z, 466.3, 249.7, z + 1.5, GALV, 0.012, "b")
    g.duct(b, [(458.9, 246.4, z + 1.0), (457.6, 246.4, z + 1.0), (457.6, 254.6, z + 1.0), (459.2, 254.6, z + 1.0)], 0.5, 0.5, foot=z)
    b.prop("roof_fan", 460.0, 254.6, z + 0.03)
    kit.condenser_row(b, 449.4, 243.0, z + 0.04, 3, 1.15, 90, "ac_twin", to=(453.4, 243.6))
    kit.walkway(b, [(455.4, 243.4), (455.4, 244.0), (463.8, 244.0), (463.8, 253.8)], z + 0.05)
    g.cable_tray(b, [(457.8, 240.6, z + 0.35), (466.2, 240.6, z + 0.35), (466.2, 247.6, z + 0.35)], 0.2, foot=z)
    for x, y in ((451.6, 246.6), (464.6, 238.6), (459.8, 258.8), (463.0, 257.6)):
        b.prop("vent_pipe", x, y, z + 0.02)
    for x, y in ((458.6, 257.8), (465.6, 256.4)):
        b.prop("cowl", x, y, z)
    b.prop("switch_box", 459.0, 248.9, z + 0.04, yaw=0)
    kit.rooflight(b, 461.6, 259.6, 1.2, 1.2, z, pitched=False)
    low = h.roofs[1]
    kit.roof_surface(b, low.clear, low.z, "felt", [(448.8, 250.8)])
    kit.rooflight(b, 452.0, 254.4, 2.4, 1.6, low.z)
    b.prop("ac_small", 455.0, 251.0, low.z + 0.02, yaw=0)
    b.prop("vent_pipe", 449.8, 259.6, low.z)
    return b


BUILDERS = {"Q15.1": q15_1, "Q15.2": q15_2, "Q15.3": q15_3, "Q15.4": q15_4, "Q15.5": q15_5, "Q15.6": q15_6, "Q15.7": q15_7}
