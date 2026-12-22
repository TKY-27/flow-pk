"""The building site at work: material on pallets, props and formwork, a mixer, a saw, a hut, and what the crew left lying."""
from __future__ import annotations

import numpy as np

from props.kit import sdf as s

from .core import Skin, Thing, bar, box, grid, join, lathe, mesh, tube, unit
from .roof import FRONT, picture_quad, tone
from .sheets import Art, item, on, srgb
from .street import bolt, curve, thing

K, V = "sheet_kit", "sheet_vehicle"


def pallet_wood(t: Thing, z=0.0):
    """EUR-size pallet, 1.2 x 0.8 m: five top boards, nine blocks, three runners, nails, a broken corner."""
    rng = np.random.default_rng(4)
    for y, w in ((-.33, .145), (-.17, .10), (0, .145), (.17, .10), (.33, .145)):
        k = box((-.60 + rng.uniform(0, .006), y - w / 2, z + .122), (.60, y + w / 2, z + .144), .002, grain="x")
        t.add(k, "timber_deck", (0, 1, 2), wear=.5)
    for y in (-.35, 0, .35):
        t.add(box((-.60, y - .05, z), (.60, y + .05, z + .022), .002, grain="x"), "timber_deck", (0, 1))
        for x in (-.55, 0, .55):
            t.add(box((x - .05, y - .05, z + .022), (x + .05, y + .05, z + .10), .002, grain="x"), "timber_deck", (0, 1, 2))
    for x in (-.55, 0, .55):
        t.add(box((x - .072, -.40, z + .10), (x + .072, .40, z + .122), .002, grain="y"), "timber_deck", (0, 1))
    t.add(box((-.60, -.40, z), (.60, .40, z + .144)), "timber_deck", (3,))
    t.hit(box((-.60, -.40, z), (.60, .40, z + .144)), "timber_deck", 0)
    return z + .144


def pallet(b):
    t = thing(b)
    pallet_wood(t)
    return t.finish()


@item(K, "bag", 208, 136)
def bag(a: Art):
    """Cement sack, three plies of paper, printed in one colour."""
    a.mm = 2.7
    a.lay(np.ones((a.h, a.w)), (.42, .37, .28), .85, 0)
    a.lay(a.rect(0, 0, a.w, 24) + a.rect(0, a.h - 20, a.w, a.h), srgb("#33505f"), .7)
    a.lay(a.text("CIMENTO", a.w / 2, 56, 46, spacing=2), srgb("#33505f"))
    a.lay(a.text("Portland composto  32,5 N    25 kg", a.w / 2, 88, 17), srgb("#33505f"))
    a.lay(np.clip(a.noise(40, 4) - .1, 0, 1) * .6, (.44, .43, .41), .95)
    a.height = 1.6 * a.noise(46, 4)


def cement_pallet(b):
    """Sacks in crossed layers, some slumped, the top row begun and one burst."""
    t = thing(b)
    top = pallet_wood(t)
    rng = np.random.default_rng(6)
    sack = s.meet(s.box((0, 0, 0), (560, 360, 112), 46), s.ellipsoid((0, 0, 0), (420, 300, 92)), r=20)
    base = mesh(sack, (-285, -185, -60), (285, 185, 60), 14, 1.1)
    layers = 4
    for j in range(layers):
        spots = [(-.30, -.20, 0), (-.30, .20, 0), (.30, -.20, 0), (.30, .20, 0)] if j % 2 == 0 else [(-.40, 0, 90), (0, 0, 90), (.40, 0, 90)]
        if j == layers - 1:
            spots = spots[:2]
        for x, y, turn in spots:
            k = Skin(base.V.copy(), base.N, base.F)
            k.V[:, 2] += .010 * np.sin(k.V[:, 0] * 11 + rng.uniform(0, 6)) * np.cos(k.V[:, 1] * 9 + rng.uniform(0, 6))
            u = np.stack([.5 + k.V[:, 0] / .57 * np.where(k.N[:, 2] < 0, -1, 1), .5 + k.V[:, 1] / .37], 1)
            t.add(on(k, "bag", u).moved((x + rng.normal(0, .012), y + rng.normal(0, .010), top + .052 + j * .098), s.rot("z", turn + rng.normal(0, 3) + 180 * (rng.random() < .5))), K, (0, 1, 2), rate=1.8)
    t.add(tone(box((-.58, -.38, top), (.58, .38, top + .098 * 3)), "cream"), K, (3,))
    t.hit(box((-.58, -.38, top), (.58, .38, top + .098 * 3 + .01)), "render_warm", 0)
    # A split sack has dusted the boards.
    a, q = np.meshgrid(np.linspace(0, 2 * np.pi, 19), np.linspace(0, 1, 5), indexing="xy")
    P = np.stack([.52 + q * .24 * np.cos(a) * (1 + .3 * np.sin(3 * a)), -.44 + q * .20 * np.sin(a), .05 * (1 - q) ** 1.6 * (q < 1) + .001], -1)
    k = grid(P, uv=P[..., :2])
    t.add(k if k.N[:, 2].mean() > 0 else k.flipped(), "concrete_raw", (0, 1, 2), dirt=.2)
    return t.finish()


def block_stack(b):
    """Hollow clay blocks, some courses already gone, strapped once and cut open."""
    t = thing(b)
    top = pallet_wood(t)
    rng = np.random.default_rng(8)
    L, W, H = .30, .195, .195
    core = s.box((0, 0, 0), (300, 195, 195), 2)
    holes = [s.box((0, y, z), (400, 50, 50), 3) for y in (-61, 0, 61) for z in (-61, 0, 61)]
    full = mesh(s.cut(core, *holes), (-152, -100, -100), (152, 100, 100), 9, 3.0, bend=4.0)
    plain = box((-L / 2, -W / 2, -H / 2), (L / 2, W / 2, H / 2), .003, grain="x")
    for k in range(4):
        for i in range(4):
            for j in range(4):
                if k == 3 and (i + j * 2) % 5 in (0, 2, 3) or k == 2 and i == 3 and j > 1:
                    continue
                at = (-.45 + i * .30 + rng.normal(0, .003), -.30 + j * .20 + rng.normal(0, .003), top + H / 2 + k * (H + .001))
                edge = i in (0, 3) or k >= 2 or j in (0, 3)
                if edge:
                    t.add(full.moved(at), "terracotta", (0,), rate=1.5)
                    t.add(plain.moved(at), "terracotta", (1, 2), rate=0)
    t.add(box((-.60, -.40, top), (.60, .40, top + 3 * H)), "terracotta", (3,))
    t.hit(box((-.60, -.40, top), (.60, .40, top + 3 * H)), "brick_common", 0)
    for x in (.02,):
        P = [(x, -.402, top), (x, -.402, top + 2 * H), (x + .02, -.46, top + 2 * H + .09), (x + .05, -.52, top + 2 * H + .02)]
        t.add(tone(tube(curve(P, 4), .004, 4), "black"), K, (0, 1))
    return t.finish()


def rebar_bundle(b, length=6.0):
    """Ribbed bars tied in a bundle on timber bearers, bent ends reaching past the rest."""
    t = Thing(b, errors=(.0004, .003, .008, .02), distances=(0, 5, 18, 55), dirt=lambda P, N, ao: np.clip(.2 + .6 * (1 - ao), 0, 1))
    rng = np.random.default_rng(3)
    for x in (-2.1, 0, 2.1):
        t.add(box((x - .05, -.35, 0), (x + .05, .35, .08), .004, grain="y"), "timber_deck", (0, 1, 2), hit=True)
    for row, m in enumerate((9, 8, 7, 5)):
        for i in range(m):
            r = .008
            y = (i - (m - 1) / 2) * .021 + rng.normal(0, .003)
            z = .08 + r + row * .0185
            x0, x1 = -length / 2 + rng.uniform(-.22, .12), length / 2 + rng.uniform(-.12, .30)
            xs = np.linspace(x0, x1, 9)
            P = np.stack([xs, y + .010 * np.sin(xs * 1.7 + i), z + .004 * np.sin(xs * 2.3 + row)], 1)
            t.add(tube(P, r, 6), "rust", (0, 1) if row == 3 or i in (0, m - 1) or row == 0 else (0,), rate=.6)
    for x in (-1.6, .4, 1.9):  # tying wire, twisted
        a = np.linspace(0, 2 * np.pi, 15)
        t.add(tone(tube(np.stack([x + .01 * np.sin(a * 2), .105 * np.cos(a), .118 + .040 * np.sin(a)], 1), .0022, 4, caps=False), "rust"), K, (0, 1), rate=0)
        t.add(tone(tube([(x, .02, .158), (x + .03, .03, .19), (x + .02, .05, .20)], .002, 4), "rust"), K, (0,), rate=0)
    mound = lathe([(.098, -length / 2 + .1), (.098, length / 2)], 6, axis="x").moved((0, 0, .118), np.diag([1, 1, .40]))
    t.add(mound, "rust", (2, 3), rate=0)
    t.hit(mound, "rust", 0)
    return t.finish()


def prop_jack(b, h=3.05):
    """Telescopic slab prop: painted outer tube, zinc inner tube with pin holes, collar nut, base and head plates."""
    t = Thing(b, errors=(.0003, .0015, .005, .012), distances=(0, 5, 16, 45), dirt=lambda P, N, ao: np.clip(.12 + .6 * np.exp(-P[:, 2] / .25) + .5 * (1 - ao), 0, 1))
    for z in (0, h - .008):
        t.add(box((-.06, -.06, z), (.06, .06, z + .008), .002), "rust", (0, 1, 2), wear=.5)
        for x in (-.042, .042):
            t.add(tone(lathe([(.008, z + .0085 if z == 0 else z - .0005), (0, z + .0085 if z == 0 else z - .0005)][:: 1 if z else -1], 8).moved((x, x, 0)), "black"), K, (0,))
    t.add(tube([(0, 0, .008), (0, 0, 1.72)], .030, 14), "paint_colour", (0, 1, 2), wear=.5)
    t.add(tube([(0, 0, 0), (0, 0, h)], .029, 4), "paint_colour", (3,), rate=0)
    t.add(tube([(0, 0, 1.70), (0, 0, h - .008)], .0242, 12), "galvanised", (0, 1, 2))
    t.add(tone(lathe([(.030, 1.60), (.0325, 1.602)] + [(.0325 - .0018 * (i % 2), 1.605 + i * .006) for i in range(20)] + [(.030, 1.73)], 14), "steel"), K, (0,))
    nut = lathe([(.030, 1.715), (.044, 1.718), (.046, 1.75), (.030, 1.755)], 16)
    t.add(nut, "rust", (0, 1), wear=.6)
    t.add(tube([(-.10, 0, 1.735), (.10, 0, 1.735)], .0075, 8), "rust", (0, 1))
    t.add(tone(tube(curve([(-.05, .0, 1.80), (.055, 0, 1.80), (.075, .01, 1.76), (.05, .035, 1.70), (0, .04, 1.72)], 4), .0055, 6), "zinc"), K, (0, 1))
    for i in range(9):
        z = 1.88 + i * .12
        for sg in (1, -1):
            t.add(tone(lathe([(0, 0), (.0075, 0)][::-1], 8, axis="x").moved((sg * .0245, 0, z), np.diag([float(sg), 1, 1])), "black"), K, (0,), ao=1.0)
    k = tube([(0, 0, 0), (0, 0, h)], .03, 6)
    t.hit(k, "steel_painted_dark", 0)
    b.rod((0, 0, .1), (0, 0, h - .1), .028, 16)
    return t.finish()


def barrow(b):
    """Builder's barrow crusted with old mortar, a half-flat tyre, one grip lost. Wheel towards +X."""
    t = thing(b, amount=1.6)
    sh = lambda grow: (lambda p: np.maximum(s._round_max(np.abs(p[:, 1]) - (.52 * (p[:, 2] - 300) + 165 - .12 * p[:, 0] + grow).astype(np.float32), np.maximum(p[:, 0] - (1.05 * (p[:, 2] - 300) + 250 + grow), -p[:, 0] - (.42 * (p[:, 2] - 300) + 230 + grow)).astype(np.float32), np.float32(60)), 300 - grow - p[:, 2]) * .72)
    tray = s.cut(s.meet(sh(0), lambda p: p[:, 2] - 580 - .08 * p[:, 0], r=2), sh(-11))
    k = mesh(tray, (-420, -360, 290), (640, 360, 640), 7, 1.6, bend=1.5)
    t.add(k, "paint_colour", (0, 1, 2, 3), wear=.6)
    t.hit(k, "steel_painted_dark", .015)
    crust = mesh(lambda p: np.maximum(sh(-11)(p), p[:, 2] - 322 - 12 * np.sin(p[:, 0] * .03) * np.cos(p[:, 1] * .041)), (-300, -200, 296), (330, 200, 350), 14, 2.5, bend=2.0)
    t.add(crust, "concrete_raw", (0, 1), dirt=.4)
    for sg in (1, -1):
        P = curve([(-.78, sg * .27, .60), (-.40, sg * .24, .40), (.05, sg * .19, .285), (.45, sg * .10, .22), (.56, sg * .065, .19)], 4)
        t.add(tube(P, .0165, 10), "steel_painted_dark", (0, 1, 2), wear=.7, hit=True)
        leg = curve([(-.14, sg * .21, .32), (-.24, sg * .23, .12), (-.27, sg * .235, .018), (-.40, sg * .235, .018), (-.38, sg * .235, .10), (-.36, sg * .235, .38)], 3)
        t.add(tube(leg, .0125, 8), "steel_painted_dark", (0, 1, 2), wear=.7)
        if sg > 0:
            t.add(tube([P[0], P[2]], .0205, 10), "polymer_black", (0, 1))
    wheel = lathe([(.115, -.028), (.135, -.040), (.175, -.036), (.190, -.018), (.192, 0), (.190, .018), (.175, .036), (.135, .040), (.115, .028)], 30, axis="y", flat=1)
    wheel.V[:, 2] = np.maximum(wheel.V[:, 2], -.182)
    t.add(wheel.moved((.56, 0, .183)), "polymer_black", dirt=1.4)
    t.add(tone(lathe([(.02, -.045), (.022, -.030), (.10, -.022), (.117, -.028), (.117, .028), (.10, .022), (.022, .030), (.02, .045)], 22, axis="y").moved((.56, 0, .183)), "yellow"), K, (0, 1, 2), dirt=1.5)
    t.add(tube([(.56, -.075, .183), (.56, .075, .183)], .008, 8), "rust", (0, 1))
    return t.finish()


def saw_bench(b):
    """Contractor's table saw: sheet-metal stand, blade under a riving knife and guard, fence, sawdust below, off-cuts."""
    t = thing(b, amount=1.2)
    for x in (-.52, .52):
        for y in (-.34, .34):
            t.add(bar((x * 1.06, y * 1.06, 0), (x, y, .80), .045, .045, .004, up=(1, 0, 0)), "paint_colour", (0, 1, 2), hit=True, wear=.5)
        t.add(bar((x, -.35, .25), (x, .35, .25), .03, .03, .003), "paint_colour", (0, 1))
    for y in (-.35, .35):
        t.add(bar((-.54, y, .27), (.54, y, .27), .03, .03, .003), "paint_colour", (0, 1))
    slot = s.cut(s.box((0, 0, 822), (1250, 820, 44), 6), s.box((60, 0, 830), (420, 9, 80), 2))
    top = mesh(slot, (-630, -415, 798), (630, 415, 846), 10, .6)
    t.add(top, "galvanised", hit=True, wear=.6)
    t.add(box((-.30, -.22, .50), (.34, .24, .80), .01), "paint_colour", (0, 1, 2))
    t.add(tone(lathe([(0, 0), (.09, 0), (.095, .02), (.095, .17), (.07, .20), (0, .20)], 22, axis="y").moved((.02, .22, .64)), "grey"), K, (0, 1, 2))
    a = np.linspace(0, 2 * np.pi, 61)
    teeth = .158 + .006 * (np.arange(61) % 3 == 0)
    ring = np.stack([.06 + teeth * np.cos(a), 0 * a, .80 + teeth * np.sin(a)], 1)
    for sg in (1, -1):
        disc = Skin(np.vstack([[.06, sg * .0014, .80], ring + (0, sg * .0014, 0)]), np.tile([0, sg * 1.0, 0], (62, 1)), np.array([(0, i, i + 1) for i in range(1, 61)]))
        t.add(tone(disc, "steel"), K, (0, 1), dirt=.4)
    t.add(tone(box((-.13, -.0016, .82), (-.10, .0016, 1.02)), "zinc"), K, (0, 1))
    t.add(tone(mesh(s.box((55, 0, 1000), (330, 26, 74), 11), (-115, -16, 960), (225, 16, 1040), 6, .7), "yellow"), K, (0, 1, 2))
    t.add(box((-.60, .19, .846), (.60, .225, .915), .004), "aluminium_brushed", (0, 1, 2), hit=True)
    t.add(box((.62, -.40, .806), (.90, .40, .840), .003, grain="y"), "plywood_form", (0, 1, 2), hit=True)
    rng = np.random.default_rng(1)
    q, w = np.meshgrid(np.linspace(0, 1, 6), np.linspace(0, 2 * np.pi, 21), indexing="ij")
    P = np.stack([.05 + q * .46 * np.cos(w) * (1 + .2 * np.sin(2 * w)), q * .36 * np.sin(w), .15 * (1 - q) ** 1.4 + .001], -1)
    k = grid(P)
    t.add(tone(k if k.N[:, 2].mean() > 0 else k.flipped(), "sawdust"), K, (0, 1, 2), dirt=.2)
    for i in range(8):
        x, y = rng.uniform(-.7, .8), rng.choice([-1, 1]) * rng.uniform(.42, .7)
        ln = rng.uniform(.06, .24)
        t.add(box((-ln / 2, -.045, 0), (ln / 2, .045, .024), .002, grain="x").moved((x, y, .001), s.rot("z", rng.uniform(0, 180))), "plywood_form" if i % 3 else "timber_oak", (0, 1))
    t.add(tone(tube(curve([(.02, .40, .64), (.10, .52, .30), (.3, .6, .012), (.9, .5, .010), (1.3, .7, .010)], 6), .006, 6), "wire"), K, (0, 1))
    return t.finish()


def site_box(b):
    """Tool vault: ribbed steel chest on skids, padlocks, a radio and somebody's jacket on top."""
    t = thing(b, amount=1.3)
    for y in (-.26, .26):
        t.add(bar((-.90, y, .04), (.90, y, .04), .08, .08, .006), "steel_painted_dark", (0, 1, 2))
    d = s.box((0, 0, 420), (1840, 840, 680), 8)
    d = s.cut(d, *(s.box((x, sg * 420, 400), (170, 14, 520), 5) for x in (-700, -420, -140, 140, 420, 700) for sg in (1, -1)), r=5)
    k = mesh(d, (-925, -425, 78), (925, 425, 764), 14, .8)
    t.add(k, "paint_colour", hit=True, wear=.5)
    lid = mesh(s.box((0, 0, 786), (1872, 872, 60), 9), (-940, -440, 754), (940, 440, 820), 16, .8)
    t.add(lid, "paint_colour", hit=True, wear=.6)
    for x in (-.55, .55):
        t.add(tone(box((x - .035, -.452, .69), (x + .035, -.436, .80), .004), "zinc"), K, (0, 1))
        t.add(tone(mesh(s.join(s.box((0, 0, 0), (48, 20, 40), 6), s.torus((0, 0, 24), "y", 15, 4), r=2), (-28, -14, -24), (28, 14, 46), 4, .5).moved((x, -.462, .665)), "brass"), K, (0, 1))
    t.add(picture_quad("site_tag", .42, .16, .001).moved((0, -.4275, .60), FRONT), K, (0, 1, 2), ao=1.0)
    radio = mesh(s.join(s.box((0, 0, 0), (250, 95, 140), 16), s.tube([(-90, 0, 66), (-80, 0, 102), (80, 0, 102), (90, 0, 66)], 8), r=5), (-130, -52, -74), (130, 52, 116), 7, .8)
    t.add(tone(radio.moved((.45, .05, .887), s.rot("z", 14)), "yellow"), K, (0, 1, 2))
    for sg in (1, -1):
        t.add(tone(lathe([(.044, .0), (.040, .004), (0, .002)], 18).moved((.45 + sg * .062, .05 - .049 + sg * .015, .885), s.rot("z", 14) @ FRONT), "black"), K, (0, 1))
    helmet(t, (-.35, .02, .816), 40)
    return t.finish()


@item(K, "site_tag", 200, 76)
def site_tag(a: Art):
    a.lay(np.ones((a.h, a.w)), srgb("#d8d3c2"), .5, 0)
    a.lay(a.text("OBRA 17", 58, 38, 44, "StardosStencil-Bold"), srgb("#2a3b47"))
    a.lay(a.text("FERRAMENTA", 150, 26, 19), srgb("#2a3b47"))
    a.lay(a.text("chave: M. Seabra", 150, 52, 15), srgb("#2a3b47"))
    a.rgb *= (1 - .3 * np.clip(a.noise(20, 3), 0, 1))[..., None]


def helmet(t: Thing, at, turn=0, colour="white"):
    d = s.join(s.meet(s.ellipsoid((0, 0, 0), (142, 112, 128)), lambda p: -p[:, 2]), s.meet(s.ellipsoid((36, 0, 0), (160, 118, 12)), lambda p: -p[:, 2] - 2), *(s.meet(s.torus((0, y, 0), "y", 134 - abs(y) * .1, 7), lambda p: -p[:, 2]) for y in (-22, 0, 22)), r=6)
    k = mesh(d, (-160, -125, -6), (205, 125, 140), 7, .7)
    t.add(tone(k.moved(at, s.rot("z", turn)), colour), K, (0, 1, 2), dirt=.8)


def site_lamp(b):
    """Festoon lamp in its cage, hanging from the cable at z = 0."""
    t = Thing(b, errors=(.0003, .0015, .005, .015), distances=(0, 3.5, 12, 35), dirt=lambda P, N, ao: .2 + .5 * (1 - ao), ground=False)
    t.add(tone(lathe([(0, -.075), (.022, -.075), (.026, -.06), (.024, -.012), (.012, -.004), (0, -.002)], 16), "black"), K)
    t.add(tone(lathe([(0, -.205), (.018, -.200), (.030, -.180), (.032, -.155), (.020, -.105), (.017, -.075)], 16), "ceramic"), K, ao=1.0, dirt=.3)
    for i in range(6):
        a = i * np.pi / 3
        r = np.array([.026, .050, .055, .046, .020, 0])
        z = np.array([-.070, -.105, -.160, -.205, -.232, -.236])
        t.add(tone(tube(curve(np.stack([r * np.cos(a), r * np.sin(a), z], 1), 3), .0016, 4, caps=False), "zinc"), K, (0,), rate=.4)
    c = np.linspace(0, 2 * np.pi, 17)
    t.add(tone(tube(np.stack([.0555 * np.cos(c), .0555 * np.sin(c), 0 * c - .16], 1), .0016, 4, caps=False), "zinc"), K, (0,), rate=.4)
    return t.finish()


def mixer(b):
    """Tilting drum mixer on two wheels, 150 l: ring gear, paddles, motor hood, crust of years."""
    t = thing(b, distances=(0, 6, 20, 60), amount=1.6)
    lean = s.rot("y", -38)
    at = np.array([.02, 0, .86])
    drum = lathe([(0, -.33), (.17, -.33), (.285, -.20), (.30, -.10), (.30, .04), (.20, .30), (.205, .31), (.195, .312), (.185, .30), (.285, .03), (.285, -.10), (.27, -.19), (.16, -.315), (0, -.315)], 40, flat=.6)
    t.add(drum.moved(at, lean), "paint_colour", hit=True, wear=.6)
    a = np.linspace(0, 2 * np.pi, 145)
    r = .306 + .014 * ((np.arange(145) // 2) % 2)
    P = np.stack([np.stack([r * np.cos(a), r * np.sin(a), 0 * a + z], 1) for z in (-.022, .022)])
    g_ = grid(P)
    g_ = g_ if (g_.N * P.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else g_.flipped()
    t.add(g_.moved(at + lean @ (0, 0, -.03), lean), "rust", (0, 1), rate=.5)
    for z, sg in ((-.052, -1), (-.008, 1)):
        q = lathe([(.30, z), (.318, z)][:: -sg], 40)
        t.add(q.moved(at, lean), "rust", (0, 1))
    crust = lathe([(.150, -.300), (.262, -.18), (.275, -.06), (0, -.10)][::-1], 24).moved(at, lean)
    t.add(crust, "concrete_raw", (0, 1, 2))
    for i in range(3):
        w = i * 2.094
        t.add(bar((.27 * np.cos(w), .27 * np.sin(w), -.18), (.18 * np.cos(w + .5), .18 * np.sin(w + .5), .20), .07, .006).moved(at, lean), "rust", (0, 1))
    for sg in (1, -1):  # yoke and frame
        t.add(tube(curve([(.02, sg * .345, .86), (-.02, sg * .345, .55), (-.10, sg * .30, .30), (-.42, sg * .26, .045), (-.46, sg * .26, .02)], 4), .020, 10), "steel_painted_dark", (0, 1, 2), hit=True)
        t.add(tube([(-.05, sg * .33, .42), (.34, sg * .31, .19)], .018, 10), "steel_painted_dark", (0, 1, 2))
        w = lathe([(.05, -.03), (.10, -.03), (.115, -.045), (.165, -.042), (.18, -.02), (.18, .02), (.165, .042), (.115, .045), (.10, .03), (.05, .03)], 26, axis="y")
        t.add(w.moved((.34, sg * .37, .18)), "polymer_black", (0, 1, 2, 3))
    t.add(tube([(.34, -.40, .18), (.34, .40, .18)], .014, 8), "rust", (0, 1))
    t.add(mesh(s.box((-330, 0, 640), (300, 300, 400), 34), (-485, -155, 435), (-175, 155, 845), 13, 1.0), "paint_colour", hit=True)
    for i in range(7):
        t.add(tone(box((-.482, -.10, .56 + i * .028), (-.4785, .10, .572 + i * .028)), "black"), K, (0, 1), ao=.6)
    c = np.linspace(0, 2 * np.pi, 33)
    t.add(tone(tube(np.stack([.02 + .26 * np.cos(c), 0 * c - .40, .86 + .26 * np.sin(c)], 1), .011, 8, caps=False), "black"), K, (0, 1, 2))
    for i in range(3):
        w = i * 2.094 + .3
        t.add(tone(tube([(.02, -.38, .86), (.02 + .26 * np.cos(w), -.40, .86 + .26 * np.sin(w))], .008, 6), "black"), K, (0, 1))
    return t.finish()


def site_hut(b):
    """Second-hand site cabin, 4.0 x 2.3 x 2.4 m on blocks: ribbed walls, a barred window, a door with a step, flat roof."""
    t = Thing(b, errors=(.0008, .004, .012, .035), distances=(0, 10, 34, 100), dirt=lambda P, N, ao: np.clip(.14 + .45 * np.exp(-(P[:, 2] - .2) / .22) + .25 * np.clip((P[:, 2] - 2.2) / .4, 0, 1) + .5 * (1 - ao), 0, 1))
    L, W, H, z0 = 2.0, 1.15, 2.60, .20
    for x in (-1.8, 0, 1.8):
        for y in (-.95, .95):
            t.add(box((x - .2, y - .1, 0), (x + .2, y + .1, .20), .006), "concrete_raw", (0, 1, 2))
    # Ribbed sheet: a profile run round four sides, interrupted by the door and the window.
    def ribs(p, q, o, z, zt, lv):
        p, q, o = (np.asarray(v, float) for v in (p, q, o))
        n = max(2, int(np.linalg.norm(q - p) / .15))
        d = (q - p) / np.linalg.norm(q - p)
        s_ = []
        for i in range(n):
            a = np.linalg.norm(q - p) * i / n
            w = np.linalg.norm(q - p) / n
            s_ += [(a, 0), (a + w * .55, 0), (a + w * .65, .018), (a + w * .90, .018)]
        s_.append((np.linalg.norm(q - p), 0))
        A = np.array(s_)
        hs = np.unique(np.clip([z, z + .16, (z + zt) / 2, zt - .16, zt], z, zt))  # occlusion sits at vertices: keep some off the frame
        P = np.stack([np.append(p + d * a[0] + o * a[1], h) for h in hs for a in A]).reshape(len(hs), len(A), 3)
        k = grid(P, np.tile([*o, 0.0], (len(hs), len(A), 1)) + 0 * P)
        t.add(k, "enamel_white", lv, rate=0)
    sides = [((-L, -W), (L, -W), (0, -1)), ((L, -W), (L, W), (1, 0)), ((L, W), (-L, W), (0, 1)), ((-L, W), (-L, -W), (-1, 0))]
    for i, (p, q, o) in enumerate(sides):
        if i == 0:
            for a, e, lo, hi in ((-L, -1.55, z0, H), (-1.55, -.70, 2.24, H), (-.70, .25, z0, H), (.25, 1.35, z0, 1.10), (.25, 1.35, 2.05, H), (1.35, L, z0, H)):
                ribs((a, -W), (e, -W), o, lo, hi, (0, 1))
        else:
            ribs(p, q, o, z0, H, (0, 1))
    t.add(box((-L, -W, z0), (L, W, H)), "enamel_white", (2, 3))
    t.hit(box((-L, -W, z0), (L, W, H + .05)), "enamel_white", 0)
    for x in (-L, L):
        for y in (-W, W):
            t.add(box((x - .05, y - .05, z0), (x + .05, y + .05, H + .02), .006), "steel_painted_dark", (0, 1, 2))
    for z in (z0, H):
        for p, q in (((-L, -W), (L, -W)), ((-L, W), (L, W)), ((-L, -W), (-L, W)), ((L, -W), (L, W))):
            t.add(bar((*p, z), (*q, z), .10, .10, .006), "steel_painted_dark", (0, 1, 2))
    t.add(box((-L, -W, H), (L, W, H + .06), .01), "bitumen_mineral", (0, 1, 2, 3))
    t.add(box((-1.53, -W - .015, z0 + .04), (-.72, -W + .02, 2.22), .006), "steel_painted_white", (0, 1, 2))
    t.add(tone(tube([(-.80, -W - .02, 1.22), (-.80, -W - .06, 1.22), (-.90, -W - .06, 1.22)], .009, 8), "steel"), K, (0, 1))
    t.add(box((-1.6, -W - .55, 0), (-.65, -W - .08, .20), .008), "galvanised", hit=True)
    t.add(box((.25, -W - .012, 1.10), (1.35, -W + .02, 2.05), .004), "steel_painted_white", (0, 1))
    P = np.array([[.31, -W - .016, 1.16], [1.29, -W - .016, 1.16], [1.29, -W - .016, 1.99], [.31, -W - .016, 1.99]])
    pane = Skin(P, np.tile([0, -1.0, 0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]))
    t.add(on(pane, "sw_glass", np.full((4, 2), .5)), V, ao=1.0)
    for x in np.linspace(.38, 1.22, 7):
        t.add(tube([(x, -W - .05, 1.08), (x, -W - .05, 2.07)], .007, 6), "steel_painted_dark", (0, 1), rate=0)
    t.add(picture_quad("site_board", .62, .62, .003).moved((-.22, -W - .02, 1.62), FRONT), K, (0, 1, 2), ao=1.0)
    return t.finish()


@item(K, "site_board", 176, 176)
def site_board(a: Art):
    """Rules of the site: helmet, boots, no entry for others."""
    a.lay(np.ones((a.h, a.w)), srgb("#e4e1d4"), .4, 0)
    a.lay(a.rect(0, 0, a.w, 34), srgb("#28506b"))
    a.lay(a.text("OBRA 17", 88, 18, 28), (.72, .72, .69))
    for i, (words, sub) in enumerate((("CAPACETE OBRIGATÓRIO", "helmets must be worn"), ("BOTAS DE PROTECÇÃO", "safety boots"), ("PROIBIDA A ENTRADA", "to persons not at work here"))):
        y = 58 + i * 42
        a.lay(a.disc(22, y, 14), srgb("#28506b") if i < 2 else srgb("#8a2a2a"))
        a.lay(a.disc(22, y, 14) - a.disc(22, y, 12.4), (.6, .6, .58)) if i < 2 else a.lay(a.rect(13, y - 3, 31, y + 3, 0), (.72, .72, .69))
        if i == 0:
            a.lay(a.disc(22, y + 1, 7) * (a.y < y + 2) + a.rect(13, y + 1, 32, y + 4, 1), (.72, .72, .69))
        if i == 1:
            a.lay(a.poly([(17, y - 8), (24, y - 8), (24, y + 2), (31, y + 5), (31, y + 8), (17, y + 8)]), (.72, .72, .69))
        a.lay(a.text(words, 42, y - 6, 17, anchor="lm"), (.03, .03, .035))
        a.lay(a.text(sub, 42, y + 9, 11, "Inter", anchor="lm"), (.12, .12, .13))


def formwork(b):
    """Used shutter panels leaning on each other flat, with battens, nails and slurry."""
    t = thing(b)
    rng = np.random.default_rng(9)
    for x in (-.8, .8):
        t.add(box((x - .04, -.6, 0), (x + .04, .6, .07), .003, grain="y"), "timber_deck", (0, 1, 2))
    z = .07
    for i in range(7):
        a = rng.normal(0, 1.6)
        t.add(box((-1.22, -.61, 0), (1.22, .61, .021), .002, grain="x").moved((rng.normal(0, .03), rng.normal(0, .02), z), s.rot("z", a)), "plywood_form", (0, 1, 2) if i > 4 or i == 0 else (0, 1), wear=.6)
        z += .0225
        if i in (1, 3, 5):
            for y in (-.45, 0, .45):
                t.add(box((-1.2, -.035, 0), (1.2, .035, .045), .003, grain="x").moved((0, y, z), s.rot("z", a)), "timber_deck", (0, 1))
            z += .046
    k = box((-1.22, -.61, 0), (1.22, .61, z))
    t.add(k, "plywood_form", (3,))
    t.hit(k, "plywood_form", 0)
    return t.finish()


def leftovers(b, kind=0):
    """What a crew leaves at ten o'clock: gloves, level, trowel and bucket, a coil of hose, a coffee."""
    t = thing(b, distances=(0, 3.5, 12, 35))
    if kind == 0:
        k = mesh(s.box((0, 0, 0), (800, 24, 56), 4), (-405, -14, -30), (405, 14, 30), 8, .6)
        t.add(tone(k.moved((0, .10, .013), s.rot("z", 12) @ s.rot("x", 90)), "yellow"), K, (0, 1, 2))
        t.add(tone(lathe([(0, 0), (.036, 0), (.040, .088), (.036, .090), (.033, .010), (0, .010)], 20).moved((.30, -.16, 0)), "cream"), K)
        blade_ = Skin(np.array([[0, 0, .012], [.17, .055, .003], [.17, -.055, .003], [.02, .035, .010], [.02, -.035, .010]]), np.tile([0, 0, 1.0], (5, 1)), np.array([[0, 4, 3], [3, 4, 2], [3, 2, 1]]))
        for q in (blade_, blade_.pushed(-.0012).flipped()):
            t.add(tone(q.moved((-.20, -.15, 0), s.rot("z", 200)), "steel"), K, (0, 1))
        t.add(tube([(-.21, -.153, .012), (-.16, -.135, .040), (-.04, -.092, .045)], .010, 8), "timber_oak", (0, 1))
        for i, (x, y, r) in enumerate(((.02, -.10, 20), (.10, -.16, 80))):
            g_ = mesh(s.join(s.box((0, 0, 0), (110, 90, 26), 12), *(s.capsule((50, -34 + j * 22, 0), (112 - abs(j - 1.5) * 8, -40 + j * 26, -2), 10) for j in range(4)), s.capsule((-10, 42, 0), (34, 78, -2), 11), s.box((-75, 0, 0), (60, 84, 22), 10), r=9), (-110, -65, -16), (130, 92, 16), 6, .7)
            t.add(tone(g_.moved((x, y, .015), s.rot("z", r)), "yellow" if i else "cream"), K, (0, 1), dirt=2)
        helmet(t, (.34, .14, .001), 210)
    else:  # hose, coiled by somebody in a hurry
        a = np.linspace(0, 2 * np.pi * 6.4, 210)
        r = .27 + .035 * np.sin(a * .37) + .02 * np.sin(a * 1.3)
        z = .012 + .020 * (np.sin(a * .51) + 1) + .010 * np.floor(a / 6.283) * .8
        P = np.stack([r * np.cos(a), r * np.sin(a) * .92, z], 1)
        P = np.vstack([P, curve([P[-1], P[-1] + (.12, .10, -.03), (.62, .30, .012), (.95, .12, .012)], 6)[1:]])
        t.add(tone(tube(P, .0115, 8), "green"), K, (0, 1), rate=.8)
        t.add(tone(lathe([(.225, .003), (.31, .003), (.32, .05), (.225, .07)], 20, flat=1), "green"), K, (2, 3))
        t.add(tone(lathe([(.013, 0), (.017, .004), (.017, .034), (.011, .05), (.007, .09), (0, .09)], 12, axis="x").moved((.94, .12, .013)), "brass"), K, (0, 1))
    return t.finish()
