"""The white coaches of the transport memo and the Directorate's van. Millimetres in the shapes, +Y forward, origin on the road under the middle."""
from __future__ import annotations

import numpy as np
from PIL import ImageDraw
from shapely.geometry import Polygon

from textures.core import smooth

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, rounded, sheet, solid
from ..kit.paint import base, dust, enamel, fabric, grime, label, over, plain, polymer, rubber, scratches, steel, tone, worn
from .gaivota.livery import Sheet

WHITE, NAVY, SKIRT = np.array([.66, .655, .635]), np.array([.012, .022, .055]), np.array([.10, .105, .11])
GLASS_BLACK = np.array([.010, .010, .012])


# --- shared pieces -----------------------------------------------------------------------------------------------------

def wheel(R, width, rim):
    """Tyre and steel rim, axis X, outer face towards +X, centre at the origin."""
    w = width / 2
    tyre = s.lathe([(rim - 6, -w + 14), (rim + 30, -w), (R - 46, -w - 4), (R - 12, -w + 14), (R, -w + 34), (R, w - 34), (R - 12, w - 14), (R - 46, w + 4), (rim + 30, w), (rim - 6, w - 14)], (0, 0, 0), (1, 0, 0), 2)
    tyre = s.cut(tyre, *[s.torus((x, 0, 0), "x", R, 5.5) for x in np.linspace(-w + 52, w - 52, 4)], r=1)
    disc = s.lathe([(0, w - 92), (rim * .42, w - 92), (rim * .52, w - 40), (rim * .74, w - 46), (rim * .86, w - 78), (rim, w - 78), (rim, w - 4), (rim - 12, w - 2), (rim - 18, w - 66), (rim - 20, -w + 10), (rim, -w + 10), (rim, -w + 2), (rim - 32, -w + 2), (rim - 32, w - 96), (0, w - 112)], (0, 0, 0), (1, 0, 0), 2)
    disc = s.cut(disc, s.around(s.cyl((w - 140, rim * .70, 0), (w + 20, rim * .70, 0), rim * .075, 1), "x", 10), r=2)
    hub = s.join(s.cyl((w - 96, 0, 0), (w - 30, 0, 0), rim * .30, 8), s.around(s.join(s.cyl((w - 60, rim * .43, 0), (w - 24, rim * .43, 0), 13, 2), s.cyl((w - 60, rim * .43, 0), (w - 56, rim * .43, 0), 20, 1)), "x", 10, phase=.3), r=2)
    return tyre, s.join(disc, hub, r=3)


def add_wheels(m, spec, places, coarse=1.0):
    tyre, rim = wheel(*spec)
    R, w = spec[0] + 12, spec[1] / 2 + 12
    for x, y in places:
        M = None if x > 0 else np.diag([-1.0, 1, 1])
        at = np.array([x, y, spec[0]]) / 1000
        m.add("body", solid(tyre, (-w, -R, -R), (w, R, R), "tyre", h=8, error=1.4 * coarse, R=M, t=at, name="tyre"), solid(rim, (-w, -spec[2] - 8, -spec[2] - 8), (w, spec[2] + 8, spec[2] + 8), "rim", h=6, error=1.1 * coarse, R=M, t=at, name="rim"))


def pane(m, node, corner, u, v, w, h, r=60, mat="glass_tinted", bow=0.0):
    """Flat or slightly bowed pane: centre in mm, unit directions u (width) and v (height)."""
    c, u, v = np.asarray(corner, float) / 1000, np.asarray(u, float), np.asarray(v, float)
    n = np.cross(u, v)
    P = Polygon(rounded(w / 1000, h / 1000, r / 1000))
    f = lambda p: (c + p[:, :1] * u + p[:, 1:] * v - n * (bow / 1000 * (p[:, :1] / (w / 2000)) ** 2), np.tile(n, (len(p), 1)))
    m.add(node, sheet(f, P, .25, mat))


def lamp(m, node, at, size, mat, name, depth=16, r=14, axis="y"):
    k = "xyz".index(axis[-1])
    d = np.array(size, float)
    d = np.insert(d, k, depth)
    m.add(node, solid(s.box(at, d, min(r, depth * .45)), np.asarray(at) - d / 2 - 3, np.asarray(at) + d / 2 + 3, f"{mat}#{name}" if name else mat, h=3.5, error=.6, name=name or mat))


def body_paint(colour, outer, wall=34, lining=(.40, .40, .38), floor=(.10, .105, .115), dirt=1.0):
    """Coachwork outside, moulded lining inside. The same shell carries both."""
    def f(t):
        d = outer(t.w.astype(np.float32))
        inside = d < -wall
        r = enamel(colour, .22, wear=.10, dirt=.35)(t)
        z = t.w[:, 2]
        # Road film: thick below, in fans behind the wheels, thinning up; rain has drawn it down from ledges.
        low = np.exp(-np.clip(z - 260, 0, None) / 430)
        q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 1.0, 14.0])
        over(r, dirt * np.clip(low * (.55 + .5 * t.noise(260, 4, 5)), 0, 1) * .75, (.215, .195, .165), .72)
        pale = np.clip(r["color"][:, 1] / .4, .12, 1)      # a run of dust shows on white, hardly on black glass
        over(r, dirt * .22 * pale * smooth(.1, .8, q.noise(26, 4, 6)) * np.clip(1 - np.abs(t.n[:, 2]) * 1.6, 0, 1), (.24, .225, .20), .5)
        over(r, dust(t, .30), (.36, .335, .29), .75)
        i = np.nonzero(inside)[0]
        if len(i):
            u = t.sub(i)
            g = base(u, lining, .62, 0, .04 * u.noise(2.2, 2, 1))
            tone(g, .06 * u.noise(120, 3, 2))
            over(g, u.n[:, 2] > .7, floor, .7)
            over(g, (u.n[:, 2] > .7) * smooth(0, .7, u.noise(70, 4, 3)) * .6, (.20, .19, .17), .8)
            a, c = grime(u, .6)
            over(g, a, c, .85)
            for k in ("color", "rough", "metal", "height"):
                r[k][i] = g[k]
        return r
    return f


def common_paints():
    lens = lambda c: plain(c, .09, 0, .1)
    return dict(tyre=lambda t: over(rubber((.022, .022, .023), .82, .4)(t), smooth(-.2, .6, t.noise(40, 4, 3)) * .5, (.12, .11, .095), .92), rim=enamel((.42, .42, .415), .42, wear=.3, dirt=1.0), black=polymer((.026, .027, .028), .02, .52, 1.2, .3), trim=polymer((.045, .046, .048), .03, .6, 1.6, .3),
                chrome=steel((.55, .55, .54), .24), white_lens=lens((.60, .60, .58)), amber=lens((.70, .22, .005)), red=lens((.36, .010, .008)), blue=lens((.008, .035, .35)), sign=plain((.010, .010, .011), .25),
                cloth=coach_cloth, linen=fabric((.62, .61, .57), 1.0, (0, 2), .9, .05, .1, .3), rubber=rubber(), plate=plain((.62, .62, .60), .35, 0, .3))


def coach_cloth(t):
    """Moquette as coaches have it: small diamonds in navy and grey, bald on the front edge."""
    u, v = t.p[:, 0] / 34, (t.p[:, 1] + t.p[:, 2]) / 34
    k = np.mod(np.floor(u + v) + np.floor(u - v), 2)
    r = fabric((.030, .050, .105), 2.0, (0, 2), .92, .1, .25, .25)(t)
    over(r, (k > 0) * .8, (.085, .095, .12), .92)
    d = np.hypot(np.mod(u, 1) - .5, np.mod(v, 1) - .5) < .11
    return over(r, d * .8, (.42, .20, .05), .9)


def seat_shape():
    """Coach seat facing +Y, origin on the floor below the front of the cushion."""
    c = s.join(s.box((0, -210, 440), (440, 440, 120), 34), s.move(s.box((0, 0, 330), (440, 90, 690), 40), (0, -440, 440), s.rot("x", 13)), r=40)
    return c, s.move(s.box((0, 6, 640), (300, 98, 200), 34), (0, -440, 440), s.rot("x", 13))


# --- the coach ---------------------------------------------------------------------------------------------------------

L, W, H0, H1 = 12000.0, 2550.0, 330.0, 3420.0
AXLES = (3250.0, -2700.0, -4080.0)
WIN_Z, SILL, HEAD = 2290.0, 1720.0, 2880.0
DOORS = dict(front=(4330.0, 5330.0), middle=(-1010.0, 110.0))


def coach_outer(grow=0.0):
    b = s.box((0, 0, (H0 + H1) / 2), (W, L, H1 - H0), 130)
    b = s.meet(b, s.join(s.cyl((0, 6000 - 5600, -900), (0, 6000 - 5600, 4600), 5600, 1), s.half("y", 1500)),  # the round front must not trim the back
               s.cyl((0, -6000 + 9200, -900), (0, -6000 + 9200, 4600), 9200, 1), s.plane((0, 5960, 1250), (0, .988, .155)), s.mirror(s.plane((1275, 0, 1700), (.9985, 0, .055))), s.mirror(s.plane((1130, 6000, 1700), (.72, .69, .06))), r=150)
    return s.offset(b, grow)


def window_plan(side):
    """Centres and widths of the side windows. The doors are on the right."""
    if side < 0:
        return [(y, 1500.0) for y in (4350, 2800, 1250, -300, -1850, -3400)] + [(-4850.0, 1300.0)]
    return [(3440.0, 1560.0), (1890.0, 1420.0), (660.0, 940.0), (-1850.0, 1500.0), (-3400.0, 1500.0), (-4850.0, 1300.0)]


def coach_shell(hollow=True):
    outer = coach_outer()
    f = outer
    if hollow:
        room = s.meet(coach_outer(-75), s.box((0, 100, 2130), (4000, 11500, 2320), 60), r=20)     # floor at 970
        wells = [s.box((1000, (a + b) / 2, 1100), (1100, b - a - 60, 1330), 20) for a, b in DOORS.values()]
        f = s.cut(f, room, *wells, r=8)
    for sg in (1, -1):
        f = s.cut(f, *[s.box((sg * 1275, y, WIN_Z), (420, w - 60, HEAD - SILL), 55) for y, w in window_plan(sg)], r=6) if hollow else f
    if hollow:
        f = s.cut(f, s.box((0, 5900, 2190), (2300, 900, 1720), 150), *[s.box((1275, (a + b) / 2, 1690), (460, b - a, 2560), 45) for a, b in DOORS.values()], r=8)
        steps = s.join(*[s.box((880, (a + b) / 2, z), (w, b - a - 40, 60), 8) for a, b in DOORS.values() for z, w in ((420, 760), (610, 520), (790, 270))], *[s.box((730 - 0, (a + b) / 2, 660), (40, b - a - 40, 640), 8) for a, b in DOORS.values()])
        f = s.join(f, steps)
    arch = [s.cyl((sg * 1500, y, 480), (sg * 830, y, 480), 575, 20) for y in AXLES for sg in (1, -1)]
    f = s.cut(f, *arch, r=8)
    f = s.cut(f, s.box((0, -3400, 250), (1500, 3000, 700), 30), s.box((0, 800, 230), (1700, 3600, 300), 30), r=8)
    # Bumpers, lamp recesses, roof plant.
    f = s.groove(f, s.join(s.box((0, 6000, 1010), (4000, 900, 9), 2), s.box((0, -6000, 1130), (4000, 900, 9), 2)), 9, 3)
    f = s.cut(f, s.mirror(s.box((930, 5900, 800), (430, 420, 190), 40)), s.mirror(s.box((1090, -5960, 1010), (170, 240, 560), 30)), r=8)
    ac = s.join(s.box((0, -900, 3440), (1900, 2500, 230), 70), s.box((0, 3300, 3420), (700, 900, 110), 40))
    return s.join(f, ac, r=26), outer


def coach_drawing(port):
    sh = Sheet(-6.1, 6.1, .30, 3.55, 430)
    sh.flip = port
    for y0, y1 in ((2.45, 1.35), (1.35, .20), (-1.10, -2.05)) if not port else ((2.45, 1.35), (1.35, .20), (.20, -.95), (-.95, -2.05)):
        sh.box((y0 + y1) / 2, .97, abs(y0 - y1) - .03, .78, .03)
        sh.box((y0 + y1) / 2, .66, .11, .035, .008)
    for y in (4.05, -4.72) if not port else (4.05, 5.05, -4.72):
        sh.box(y, 1.0, .50, .72, .03)
    sh.box(-5.35, 1.12, .84, .86, .03)
    for i in range(11):
        sh.seam([(-5.70, .80 + i * .055), (-5.02, .80 + i * .055)], 12, 235)
    sh.seam([(5.75, 1.62), (-5.85, 1.62)], 3, 120)
    sh.seam([(5.6, 3.05), (-5.85, 3.05)], 3, 120)
    for y in np.arange(-5.2, 5.3, 1.55):
        sh.seam([(y, 3.05), (y, 3.38)], 1.6, 90)
    navy = tuple(NAVY)
    sh.text("DIREÇÃO DO INTERIOR", 1.05 if port else 2.45, 1.485, .105, weight=700, ink=navy, track=.008)
    sh.text("TRANSPORTE ESPECIAL   SPECIAL TRANSPORT", 1.05 if port else 2.45, 1.345, .043, weight=500, ink=navy, track=.004)
    sh.text("DI 041", -5.35, 3.20, .13, weight=700, ink=navy)
    sh.text("49 LUGARES  SEATS", 3.95 if not port else 3.95, 1.20, .030, weight=600, ink=navy)
    sh.text("SAÍDA DE EMERGÊNCIA  EMERGENCY EXIT", -1.85, 1.665, .030, weight=600, ink=(.55, .03, .015))
    return sh.stamp()


def coach_colour(t):
    y, z, x = t.w[:, 1], t.w[:, 2], np.abs(t.w[:, 0])
    c = np.tile(WHITE, (len(y), 1)).astype(np.float32)
    band = (z > SILL - 55) & (z < HEAD + 55) & (y < 5400) & (y > -5620) & (x > 900)
    front = (y > 5300) & (z > 1210) & (z < 3130)
    c[band | front] = GLASS_BLACK
    c[z < 455] = SKIRT
    line = (z > 1585) & (z < 1612) & (y < 5300)
    c[line] = NAVY
    return c


def coach_glass(m, node="body"):
    for sg in (1, -1):
        for y, w in window_plan(sg):
            x = 1275 - (WIN_Z - 1700) * .055 - 10
            pane(m, node, (sg * x, y, WIN_Z), (0, sg, 0), np.array([-sg * .055, 0, .9985]), w - 40, HEAD - SILL + 20, mat="glass_privacy")
    n = np.array([0, .988, .155])
    v = np.array([0, -.155, .988])
    pane(m, node, (0, 5990 - (2190 - 1250) * .157 - 60, 2190), (-1.0, 0, 0), v, 2330, 1740, 170, "glass_tinted", bow=112)


def coach():
    m = Model("coach")
    mesh.coarse[0] = 1.8
    shell, outer = coach_shell()
    m.add("body", solid(shell, (-1290, -6020, 320), (1290, 6010, 3570), "body", h=26, error=3.2, name="shell", bend=.9, span=.9))
    coach_glass(m)
    add_wheels(m, (505, 295, 285), [(sg * 1105, y) for y in AXLES for sg in (1, -1)])
    # Doors: plug leaves that swing out and stand along the side.
    for n, (a, b) in DOORS.items():
        mid = (a + b) / 2
        m.node(f"door_{n}", pivot=(0, 0, 0), slide=[0, 0, 1 if n == "front" else -1], travel=(b - a - 40) / 1000, out=[.115, 0, 0])
        lean = s.move(s.cut(s.box((0, 0, 0), (46, b - a - 16, 2520), 14), s.box((0, 0, 250), (100, b - a - 190, 1700), 50), s.box((0, 0, -930), (100, b - a - 190, 420), 40), r=6), (1240, mid, 1690), s.rot("y", -3.1))
        m.add(f"door_{n}", solid(lean, (1120, a, 400), (1330, b, 2980), "leaf", h=11, error=1.6, name="leaf"))
        for z, h in ((1940, 1700), (760, 420)):
            pane(m, f"door_{n}", (1240 - (z - 1690) * .054 + 6, mid, z), (0, 1.0, 0), (-.054, 0, .9985), b - a - 180, h + 10, 45)
        for y in (a + 60, b - 60):
            m.add("body", pipe(np.array([(1130, y, 1050), (1090, y, 1500), (980, y, 1980)]) / 1000, .015, "yellow", sides=8, bend=4, name="rail", levels=2))
    # Seats: four across, an aisle, a bench across the back. 49 with the courier's.
    cu, he = seat_shape()
    rows = [y for y in np.arange(3950, -4300, -760)]
    lo, hi = (-226, -760, 370), (226, 40, 1330)
    count = 0
    for i, y in enumerate(rows):
        for x in (-985, -535, 535, 985):
            if x > 0 and any(a - 330 < y < b + 480 for a, b in DOORS.values()):
                continue
            at = np.array([x, y, 970]) / 1000
            m.add("body", solid(cu, lo, hi, "cloth", h=16, error=5.0, t=at, name="seat", density=.55, levels=2), solid(he, (-160, -720, 1000), (160, -480, 1330), "linen", h=16, error=5.0, t=at, name="headrest", density=.55, levels=2))
            count += 1
    for x in np.linspace(-940, 940, 5):
        at = np.array([x, -4760, 970]) / 1000
        m.add("body", solid(cu, lo, hi, "cloth", h=16, error=5.0, t=at, name="seat", density=.55, levels=2), solid(he, (-160, -720, 1000), (160, -480, 1330), "linen", h=16, error=5.0, t=at, name="headrest", density=.55, levels=2))
    m.extras["seats"] = count + 5
    # Racks and lamps along the ceiling.
    for sg in (1, -1):
        rack = s.join(s.box((sg * 930, -400, 2985), (430, 9000, 34), 14), s.capsule((sg * 712, -4880, 3010), (sg * 712, 4080, 3010), 20), r=10)
        m.add("body", solid(rack, (min(sg * 690, sg * 1150), -4910, 2960), (max(sg * 690, sg * 1150), 4110, 3035), "trim", h=12, error=2, name="rack", density=.5, levels=2))
        m.add("body", solid(s.box((sg * 380, -400, 3222), (110, 8800, 20), 6), (sg * 380 - 60, -4810, 3208), (sg * 380 + 60, 4010, 3236), "white_lens#cabin", h=9, error=1.5, name="tube", density=.4, levels=2))
    # The driver's place on the left.
    D = np.array([-690.0, 4760, 830])
    ds = s.join(s.box(D + [0, -60, 330], (500, 480, 130), 50), s.move(s.box((0, 0, 370), (480, 120, 760), 50), D + [0, -300, 340], s.rot("x", 10)), s.box(D + [0, -60, 140], (320, 320, 260), 20), s.move(s.box((0, 10, 800), (290, 100, 180), 40), D + [0, -300, 340], s.rot("x", 10)), r=30)
    m.add("body", solid(ds, D + [-270, -580, 0], D + [270, 210, 1360], "cloth", h=11, error=2, name="driver_seat"))
    dash = s.join(s.box((-180, 5480, 1160), (2050, 420, 260), 70), s.box((-690, 5290, 1240), (760, 220, 190), 60), r=50)
    m.add("body", solid(dash, (-1230, 5150, 1010), (880, 5720, 1360), "trim", h=13, error=2.2, name="dash"))
    w = np.array([-690.0, 5130, 1300]); T = s.rot("x", -62)
    m.node("steering", pivot=w / 1000, axis=[0, float((T @ [0, 0, 1.0])[2]), float(-(T @ [0, 0, 1.0])[1])], range=[-6, 6])
    wh = s.move(s.join(s.torus((0, 0, 0), "z", 225, 15), s.cyl((0, 0, -30), (0, 0, 14), 70, 14), *[s.capsule((0, 0, -6), (215 * np.cos(q), 215 * np.sin(q), 0), 12) for q in (.3, np.pi - .3, -np.pi / 2)], r=14), w, T)
    m.add("steering", solid(wh, w - 260, w + 260, "black", h=8, error=1.0, name="wheel_rim"))
    m.add("body", pipe(np.array([w, w + [0, 190, -330]]) / 1000, .032, "trim", sides=10, name="column"))
    # Mirrors on long arms, wipers, lamps, number plates, sign.
    for sg in (1, -1):
        arm = np.array([(sg * 1120, 5700, 3030), (sg * 1290, 6010, 3010), (sg * 1370, 6150, 2820), (sg * 1370, 6150, 2660)]) / 1000
        m.add("body", pipe(arm, .021, "black", sides=8, bend=5, name="mirror_arm"), solid(s.box((sg * 1370, 6140, 2430), (250, 110, 470), 45), (sg * 1370 - 130, 6080, 2190), (sg * 1370 + 130, 6200, 2670), "black", h=8, error=1.2, name="mirror"))
        pane(m, "body", (sg * 1370, 6083, 2430), (1.0, 0, 0), (0, 0, 1.0), 215, 430, 40, "glass_dark")
        lamp(m, "body", (sg * 915, 5905, 800), (300, 150), "white_lens", f"head_{'r' if sg > 0 else 'l'}", 40, 18)
        lamp(m, "body", (sg * 1110, 5862, 800), (70, 150), "amber", "", 40, 14)
        for z, mat, nm in ((1195, "red", "brake"), (1010, "amber", ""), (830, "red", "tail")):
            lamp(m, "body", (sg * 1090, -5930, z), (120, 150), mat, nm if not nm else f"{nm}_{'r' if sg > 0 else 'l'}", 40, 16)
        p = np.array([(sg * 160, 5975, 1300), (sg * 330, 5930, 1500), (sg * 760, 5770, 2120)]) / 1000
        m.add("body", pipe(p, [.013, .009, .007], "black", sides=6, bend=4, name="wiper", levels=2))
    m.add("body", solid(s.box((0, 5700, 3010), (1500, 60, 200), 12), (-760, 5660, 2900), (760, 5740, 3120), "sign#sign", h=9, error=1.2, name="sign"))
    m.stamps.append(Stamp((0, 5735, 3010), (0, 1, 0), (0, 0, 1), depth=30, parts=["sign"], **label([("SERVIÇO ESPECIAL", "BarlowCondensed-SemiBold", None, 118, (0, 0))], (1420, 170), px=.8, ink=(.80, .42, .03))))
    for y, n in ((5985, 1), (-5990, -1)):
        m.stamps.append(Stamp((0, y, 640), (0, n, 0), (0, 0, 1), depth=140, parts=["shell"], **label([("DI-041-AL", "Inter", 700, 78, (0, 0))], (520, 112), px=.8, ink=(.02, .02, .02), paper=(.62, .62, .60), corner=10)))
    for port in (False, True):
        m.stamps.append(Stamp((-1230 if port else 1230, 0, 1925), (-1 if port else 1, 0, 0), (0, 0, 1), depth=170, facing=.5, parts=["shell"], **coach_drawing(port)))
    shell_paint = body_paint(coach_colour, outer)

    def leaf(t):
        return over(enamel(WHITE, .24, wear=.05, dirt=.5)(t), np.abs(t.p[:, 2] - 1690) > 1180, (.03, .03, .032), .6)
    m.paints = common_paints() | dict(body=shell_paint, leaf=leaf, yellow=enamel((.62, .36, .01), .35, wear=.4))
    m.atlases = dict(coach=dict(res=4096, reach=1.2, edge_scale=14.0, rays=6, quality=(56, 56)))
    m.errors = (.008, .025, .08)
    r = lambda x, y, z: [x / 1000, z / 1000, -y / 1000]
    m.extras |= dict(lod=[14, 45, 120], points=dict(driver_eye=r(-690, 4720, 2010), driver_seat=r(-690, 4720, 1230), wheel_left=r(-890, 5110, 1330), wheel_right=r(-490, 5110, 1330), door_front=r(1000, 4830, 440), door_middle=r(1000, -450, 440), aisle=r(0, 0, 970)))
    return m


def coach_far():
    """The same coach as one closed mesh without panes, for instancing in the long queue. Doors stand open as dark openings."""
    m = Model("coach_far")
    mesh.coarse[0] = 1.0
    shell, outer = coach_shell(hollow=False)
    shell = s.cut(shell, *[s.box((1275, (a + b) / 2, 1690), (700, b - a, 2560), 30) for a, b in DOORS.values()], r=8)
    leaves = [s.box((1385, y, 1690), (46, b - a - 30, 2520), 14) for (a, b), y in zip(DOORS.values(), (4330 - 480, -450 + 1080))]
    mir = s.mirror(s.join(s.box((1370, 6140, 2430), (250, 110, 470), 45), s.capsule((1120, 5700, 3030), (1370, 6150, 2700), 24)))
    m.add("body", solid(s.join(shell, *leaves, mir), (-1500, -6020, 320), (1500, 6210, 3570), "body", h=36, error=11, name="shell", bend=1.5, span=2.0))
    add_wheels(m, (505, 295, 285), [(sg * 1105, y) for y in AXLES for sg in (1, -1)], 9)
    for port in (False, True):
        m.stamps.append(Stamp((0, 0, 1925), (-1 if port else 1, 0, 0), (0, 0, 1), depth=1400, facing=.5, parts=["shell"], **coach_drawing(port)))
    painted = body_paint(coach_colour, outer, wall=1e6)

    def far(t):
        r = painted(t)
        x, y, z = t.w[:, 0], t.w[:, 1], t.w[:, 2]
        for sg in (1, -1):
            for yc, w in window_plan(sg):
                glass = (x * sg > 1100) & (np.abs(y - yc) < w / 2 - 25) & (z > SILL) & (z < HEAD)
                over(r, glass, (.016, .019, .022), .06)
                rowy = np.abs(np.mod(y - 3950 + 400, 795) - 400) < 190
                over(r, glass & rowy & (z < 2180) & (z > 1700), (.030, .036, .052), .08)
        over(r, (y > 5300) & (z > 1330) & (z < 3060) & (np.abs(x) < 1130), (.016, .019, .022), .06)
        hole = np.zeros(len(x), bool)
        for a, b in DOORS.values():
            hole |= (y > a) & (y < b) & (x > 700) & (x < 1225) & (z > 430) & (z < 2960)
        over(r, hole, (.05, .05, .052), .8)
        over(r, (x > 1350) & (z < 3000), WHITE, .3)
        over(r, (x > 1350) & (z > 1080) & (z < 2780) & (np.abs(np.mod(y, 1)) >= 0) & (np.abs(t.n[:, 0]) > .7), (.02, .024, .028), .08)
        for zc, c in ((1195, (.36, .01, .008)), (1010, (.70, .22, .005)), (830, (.36, .01, .008))):
            over(r, (y < -5820) & (np.abs(np.abs(x) - 1090) < 60) & (np.abs(z - zc) < 75), c, .1)
        return over(r, (y > 5700) & (np.abs(np.abs(x) - 930) < 190) & (np.abs(z - 800) < 80), (.55, .55, .53), .1)
    m.paints = common_paints() | dict(body=far)
    m.atlases = dict(coach_far=dict(res=1024, reach=.8, edge_scale=20.0, rays=8))
    m.errors = (.03, .08, .2)
    m.extras = dict(lod=[60, 140, 320])
    return m


# --- the van -----------------------------------------------------------------------------------------------------------

VAN_AXLES = (1720.0, -1680.0)


def van_outer():
    prof = [(-2790, 330, 60), (2690, 330, 90), (2745, 640, 120), (2700, 1010, 140), (2230, 1190, 160), (1500, 2060, 330), (1180, 2440, 260), (-2700, 2480, 110), (-2800, 1500, 200)]
    b = s.side(prof, -1010, 1010, 60)
    return s.meet(b, s.mirror(s.plane((1010, 0, 1180), (.9945, 0, .105))), s.mirror(s.plane((880, 2760, 700), (.42, .90, 0))), s.cyl((0, 2760 - 4200, -900), (0, 2760 - 4200, 3600), 4200, 1), r=90)


VAN_WIN = [(1890, 1240), (1450, 1255), (690, 1255), (690, 2010), (1235, 2010)]


def van():
    """Panel van, white with a navy band. Rear doors and the right side door open."""
    m = Model("van")
    mesh.coarse[0] = 2.0
    outer = van_outer()
    room = s.meet(s.offset(outer, -55), s.join(s.box((0, -900, 1530), (3000, 3740, 1800), 30), s.box((0, 1240, 1500), (3000, 700, 1500), 60), s.side([(900, 1080), (2050, 1080), (1330, 2380), (900, 2380)], -1500, 1500, 40)), r=15)
    f = s.cut(outer, room, r=5)
    glass = s.mirror(s.side([(y, z, 60) for y, z in VAN_WIN], 700, 1300, 5))
    f = s.cut(f, glass, s.move(s.box((0, 0, 0), (1560, 700, 990), 90), (0, 1900, 1620), s.rot("x", 40)), s.box((990, -230, 1420), (560, 1290, 1760), 60), s.box((0, -2800, 1420), (1540, 500, 1780), 60), r=5)
    f = s.cut(f, *[s.cyl((sg * 1200, y, 365), (sg * 700, y, 365), 425, 15) for y in VAN_AXLES for sg in (1, -1)], s.box((0, 0, 280), (1300, 3000, 220), 20), r=6)
    f = s.cut(f, s.mirror(s.move(s.box((0, 0, 0), (330, 260, 190), 40), (760, 2640, 850))), s.mirror(s.box((935, -2790, 1130), (110, 160, 520), 20)), s.box((0, 2790, 800), (900, 160, 130), 20), r=6)
    f = s.groove(f, s.box((0, 2700, 560), (3000, 700, 8), 1), 8, 3)
    m.add("body", solid(f, (-1030, -2820, 320), (1030, 2790, 2500), "body", h=16, error=2.0, name="shell", bend=.8, span=.6))
    pane(m, "body", (0, 1905, 1625), (-1.0, 0, 0), np.array([0, -.643, .766]), 1600, 1010, 90, "glass", bow=60)
    for sg in (1, -1):
        c = np.array([1420.0, 1625])
        poly = Polygon(s.round_poly([((y - c[0]) / 1000, (z - c[1]) / 1000, .06) for y, z in VAN_WIN]))
        n = np.array([sg * .9945, 0, .105])
        S = lambda p, sg=sg, n=n: (np.column_stack([sg * (1.010 - (p[:, 1] + c[1] / 1000 - 1.18) * .1056 - .012), p[:, 0] + c[0] / 1000, p[:, 1] + c[1] / 1000]), np.tile(n, (len(p), 1)))
        m.add("body", sheet(S, poly, .2, "glass_tinted"))
    add_wheels(m, (345, 215, 205), [(sg * 890, y) for y in VAN_AXLES for sg in (1, -1)])
    # Side door on its rails, two leaves behind.
    m.node("door_side", pivot=(0, 0, 0), slide=[0, 0, 1], travel=1.25, out=[.07, 0, 0])
    leaf = s.meet(s.cut(outer, s.offset(outer, -50)), s.box((990, -230, 1420), (560, 1278, 1748), 54), r=4)
    leaf = s.join(leaf, s.move(s.join(s.box((0, 0, 0), (26, 160, 34), 8)), (1022, 330, 1190)), r=3)
    m.add("door_side", solid(leaf, (740, -880, 530), (1060, 420, 2310), "body", h=11, error=1.6, name="leaf"))
    for sg, nm in ((1, "r"), (-1, "l")):
        m.node(f"door_rear_{nm}", pivot=(sg * .765, -2.775, 1.42), axis=[0, 1, 0], range=[0, sg * 1.75])
        q = s.meet(s.cut(outer, s.offset(outer, -50)), s.box((sg * 383, -2800, 1420), (756, 500, 1768), 40), r=4)
        q = s.cut(q, s.box((sg * 385, -2800, 1830), (520, 500, 480), 50), r=4)
        m.add(f"door_rear_{nm}", solid(q, (min(0, sg * 780), -2830, 520), (max(0, sg * 780), -2560, 2320), "body", h=11, error=1.6, name="leaf"))
        pane(m, f"door_rear_{nm}", (sg * 385, -2778, 1830), (1.0, 0, 0), (0, 0, 1.0), 530, 490, 50, "glass_dark")
        lamp(m, "body", (sg * 760, 2660, 850), (300, 160), "white_lens", f"head_{nm}", 60, 26)
        lamp(m, "body", (sg * 935, -2745, 1230), (90, 230), "red", f"tail_{nm}", 50, 18)
        lamp(m, "body", (sg * 935, -2745, 980), (90, 150), "amber", "", 50, 18)
        mir = s.join(s.box((sg * 1130, 1640, 1370), (200, 110, 290), 40), s.capsule((sg * 960, 1690, 1300), (sg * 1100, 1660, 1310), 26), r=14)
        m.add("body", solid(mir, (min(sg * 930, sg * 1240), 1570, 1210), (max(sg * 930, sg * 1240), 1740, 1530), "black", h=7, error=1.0, name="mirror"))
        pane(m, "body", (sg * 1130, 1583, 1370), (1.0, 0, 0), (0, 0, 1.0), 165, 250, 30, "glass_dark")
        # Benches along the load space, one each side, with belts.
        m.add("body", solid(s.join(s.box((sg * 660, -1000, 1000), (380, 2400, 70), 24), s.box((sg * 830, -1000, 1290), (60, 2400, 420), 24), s.box((sg * 660, -1000, 840), (320, 2300, 260), 12), r=8), (min(sg * 460, sg * 870), -2210, 700), (max(sg * 460, sg * 870), 210, 1510), "trim", h=12, error=2, name="bench", density=.6, levels=2))
        cu, he = seat_shape()
        m.add("body", solid(s.join(cu, he), (-226, -760, 370), (226, 40, 1330), "cloth", h=14, error=3, t=(sg * .43, 1.42, .72 - .22), name="seat", density=.7, levels=2))
    m.add("body", solid(s.join(s.box((0, 2010, 1120), (1650, 420, 190), 60), r=1), (-840, 1790, 1010), (840, 2230, 1230), "trim", h=11, error=1.8, name="dash"))
    w = np.array([-430.0, 1700, 1210]); T = s.rot("x", -48)
    m.add("body", solid(s.move(s.join(s.torus((0, 0, 0), "z", 182, 14), s.cyl((0, 0, -30), (0, 0, 10), 60, 12), *[s.capsule((0, 0, -6), (175 * np.cos(q), 175 * np.sin(q), 0), 11) for q in (.2, np.pi - .2, -np.pi / 2)], r=10), w, T), w - 210, w + 210, "black", h=7, error=1.0, name="wheel_rim"))
    # Light bar, grille, plates.
    bar = s.box((0, 980, 2530), (1240, 210, 90), 34)
    m.add("body", solid(s.box((0, 980, 2478), (1080, 160, 40), 8), (-550, 890, 2450), (550, 1070, 2505), "black", h=8, error=1.2, name="bar_foot"))
    for i, (x, n) in enumerate(((-465, "blue_l"), (0, ""), (465, "blue_r"))):
        m.add("body", solid(s.meet(bar, s.box((x, 980, 2530), (300 if n else 620, 400, 300), 2)), (x - 320, 870, 2480), (x + 320, 1090, 2580), f"blue#{n}" if n else "white_lens", h=6, error=.9, name=n or "bar_middle"))
    grille = s.join(*[s.box((0, 2745 - 12 * abs(i - 2), 742 + i * 29), (880, 30, 11), 4) for i in range(5)])
    m.add("body", solid(grille, (-450, 2690, 725), (450, 2775, 875), "black", h=5, error=.8, name="grille", levels=2))
    for port in (False, True):
        sh = Sheet(-2.9, 2.9, .30, 2.60, 620)
        sh.flip = port
        sh.seam([(1.98, 1.02), (1.92, .50), (.60, .42), (.60, 2.12), (1.22, 2.12), (1.98, 1.22), (1.98, 1.02)], 4, 200)
        sh.box(.86, 1.14, .16, .030, .01)
        sh.seam([(.45, .60), (-2.45, .60)], 3, 120)
        if port:
            sh.box(-2.25, 1.0, .17, .20, .03)
        else:
            sh.seam([(-.95, 1.33), (-2.45, 1.33)], 14, 150)
        sh.text("DIREÇÃO DO INTERIOR", -.90 if port else -1.62, 1.765, .115 if port else .062, weight=800, ink=(.75, .75, .72), track=.008)
        sh.text("INTERIOR DIRECTORATE", -.90 if port else -1.62, 1.60 if port else 1.66, .045 if port else .030, weight=500, ink=(.75, .75, .72), track=.004)
        sh.text("DI 207", 1.05, .92, .075, weight=700, ink=NAVY)
        m.stamps.append(Stamp((-960 if port else 960, 0, 1450), (-1 if port else 1, 0, 0), (0, 0, 1), depth=170, facing=.45, parts=["shell", "leaf"], **sh.stamp()))
    for y, n in ((2760, 1), (-2800, -1)):
        m.stamps.append(Stamp((0, y, 470), (0, n, 0), (0, 0, 1), depth=120, parts=["shell"], **label([("DI-207-AL", "Inter", 700, 76, (0, 0))], (520, 110), px=.9, ink=(.02, .02, .02), paper=(.62, .62, .60), corner=10)))

    def colour(t):
        y, z = t.w[:, 1], t.w[:, 2]
        c = np.tile(WHITE, (len(y), 1)).astype(np.float32)
        band = (z > 1560 - np.clip(y - 300, 0, 900) * .25) & (z < 1890) & (y < 560)
        c[band] = NAVY
        c[z < 430] = SKIRT
        return c
    m.paints = common_paints() | dict(body=body_paint(colour, outer, 26))
    m.atlases = dict(van=dict(res=2048, reach=.9, edge_scale=10.0, rays=8))
    m.errors = (.005, .018, .06)
    r = lambda x, y, z: [x / 1000, z / 1000, -y / 1000]
    m.extras = dict(lod=[10, 32, 90], points=dict(side_step=r(1000, -230, 560), rear_step=r(0, -2790, 560), driver_seat=r(-430, 1360, 1000)))
    return m
