"""Street and terrace: benches, lamps, bins, café furniture, and what people leave outside. Base at z = 0."""
from __future__ import annotations

import numpy as np

from props.kit import sdf as s

from .core import Skin, Thing, bar, box, grid, join, lathe, mesh, tube, unit
from .roof import FRONT, picture_quad, tone
from .sheets import Art, item, on, srgb

K, C = "sheet_kit", "sheet_cloth"


def used(amount=1.0, foot=.12):
    """Kicked and splashed at the foot, dusty on top, dirty where nobody wipes."""
    return lambda P, N, ao: np.clip((.10 + .45 * np.exp(-np.clip(P[:, 2], 0, None) / foot) + .12 * np.clip(N[:, 2], 0, 1) + .5 * (1 - ao)) * amount, 0, 1)


def thing(b, distances=(0, 5, 16, 45), errors=(.0004, .002, .007, .022), amount=1.0):
    return Thing(b, errors=errors, distances=distances, dirt=used(amount))


def curve(points, n=5):
    return s.smooth_path(np.asarray(points, float), n)


def bolt(t, at, R=None, r=.007, name="zinc"):
    t.add(tone(lathe([(r, 0), (r * .92, r * .45), (0, r * .6)], 8).moved(at, R), name), K, (0,), ao=.9)


# --- street -------------------------------------------------------------------------------------------------------------------------
def bench(b):
    """Slatted municipal bench: cast legs, five boards with rounded edges, bolts, one board newer than the rest."""
    t = thing(b)
    for x in (-.70, .70):
        leg = s.join(s.prism([(-215, 0), (-150, 0), (-120, 210), (-95, 330), (95, 330), (120, 210), (150, 0), (215, 0), (170, 300), (205, 395), (205, 420), (-205, 420), (-205, 395), (-170, 300)], "x", -28, 28, 6), s.box((0, 0, 12), (90, 460, 24), 6), r=8)
        k = mesh(s.move(leg, (x * 1000, 0, 0)), (x * 1000 - 50, -235, -2), (x * 1000 + 50, 235, 424), 9, .8)
        t.add(k, "steel_painted_dark", hit=True)
    rng = np.random.default_rng(2)
    for i in range(5):
        y = -.23 + i * .096
        k = box((-.95, y, .42), (.95, y + .080, .455), .006, grain="x")
        k.V[:, 2] += .0035 * rng.normal() * np.cos(k.V[:, 0] * 1.6)
        t.add(k, "timber_deck", (0, 1, 2), wear=.4)
        for x in (-.70, .70):
            bolt(t, (x, y + .04, .455))
    t.add(box((-.95, -.23, .42), (.95, .234, .455)), "timber_deck", (3,))
    t.hit(box((-.95, -.23, .42), (.95, .234, .455)), "timber_deck", 0)
    return t.finish()


def bollard(b):
    """Cast iron bollard, paint chipped by bumpers, leaning a little."""
    t = thing(b)
    k = lathe([(.082, 0), (.082, .03), (.070, .055), (.062, .09), (.0615, .12), (.052, .14), (.050, .66), (.058, .675), (.058, .70), (.052, .715), (.056, .74), (.066, .765), (.066, .80), (.050, .845), (.022, .872), (0, .876)], 28, flat=.8)
    t.add(k, "steel_painted_dark", wear=.6, hit=True, bend=.3)
    return t.finish()


def bin_wheelie(b):
    """120 l wheeled bin: ribbed body, hinged lid not quite shut, axle and tyres, handle bar, council number."""
    t = thing(b, amount=1.3)
    f = lambda z: (z - 60) / 900
    shape = lambda p: np.maximum(s._round_max(np.abs(p[:, 0]) - (205 + 32 * f(p[:, 2])).astype(np.float32), np.abs(p[:, 1] + 10) - (200 + 48 * f(p[:, 2])).astype(np.float32), np.float32(34)), np.maximum(60 - p[:, 2], p[:, 2] - 960)) * .97
    body = s.cut(shape, s.box((0, 230, 190), (330, 170, 280), 30), r=4)
    body = s.join(body, s.box((0, -8, 945), (506, 520, 34), 10), r=3)
    k = mesh(body, (-260, -280, 50), (260, 262, 970), 12, .9)
    t.add(k, "paint_colour", hit=True)
    lid = s.move(s.join(s.box((0, -285, 22), (512, 580, 26), 12), s.box((0, -300, 40), (410, 430, 24), 12), s.cyl((-225, 0, 14), (225, 0, 14), 16, 3), r=10), (0, 262, 965), s.rot("x", 3.2))
    t.add(mesh(lid, (-262, -330, 930), (262, 300, 1070), 9, .8), "paint_colour")
    t.add(tube([(-.21, .285, .955), (.21, .285, .955)], .013, 10), "polymer_black", (0, 1, 2))
    t.add(tone(tube([(-.25, .20, .10), (.25, .20, .10)], .010, 8), "zinc"), K, (0, 1))
    for sg in (1, -1):
        t.add(lathe([(0, 0), (.055, .0), (.060, .008), (.098, .010), (.100, .016), (.100, .040), (.096, .046), (0, .046)], 26, axis="x", flat=.5).moved((sg * .235 - (.023 if sg < 0 else .023), .20, .10)), "polymer_black", (0, 1, 2), dirt=1.4)
    t.add(picture_quad("council_tag", .17, .085, .001).moved((0, -.2475, .74), s.rot("x", -3) @ FRONT), K, (0, 1, 2), ao=1.0)
    return t.finish()


@item(K, "council_tag", 128, 64)
def council_tag(a: Art):
    a.lay(np.ones((a.h, a.w)), (.48, .48, .45), .4, 0)
    a.lay(a.text("CM ALVAR", 64, 18, 21, spacing=1), srgb("#1f3f35"))
    a.lay(a.text("RSU 2 0417", 64, 44, 24, "StardosStencil-Bold"), (.03, .03, .03))
    a.rgb *= (1 - .3 * np.clip(a.noise(18, 3), 0, 1))[..., None]


def streetlamp(b, arm=2.05):
    """Tapered galvanised column, 7 m, with a door for the fuse, a bent arm along -Y and a lantern full of dead moths."""
    t = Thing(b, errors=(.0006, .003, .010, .03), distances=(0, 9, 30, 90), dirt=used(1.0, .4))
    P = curve([(0, 0, 0), (0, 0, 2.5), (0, 0, 5.4), (0, -.10, 6.3), (0, -.55, 6.86), (0, -1.45, 7.0)], 6)
    r = np.interp(P[:, 2], [0, 6.2, 7.0], [.082, .046, .032])
    t.add(tube(P, r, 18), "galvanised", (0, 1), rate=.5)
    t.add(tube(P[::4], r[::4], 7), "galvanised", (2, 3), rate=0)
    c = tube(P[::6], r[::6], 8)
    t.hit(c, "galvanised", 0)
    b.rod((0, 0, .3), (0, 0, 5.4), .07, 14)
    t.add(lathe([(.16, 0), (.16, .012), (.105, .016), (.10, .06), (.083, .07)], 24, flat=.4), "galvanised", (0, 1, 2))
    for i in range(4):
        a = np.pi / 4 + i * np.pi / 2
        bolt(t, (.135 * np.cos(a), .135 * np.sin(a), .012), r=.014)
    door = box((-.045, -.088, .55), (.045, -.070, .95), .006)
    t.add(door, "galvanised", (0, 1), ao=.8)
    t.add(tone(lathe([(.009, 0), (.009, .004), (0, .004)], 3).moved((0, -.0885, .90), FRONT), "black"), K, (0,))
    t.add(picture_quad("lamp_no", .055, .075, .001).moved((0, -.0785, 1.70), FRONT), K, (0, 1), ao=1.0)
    head = s.join(s.meet(s.ellipsoid((0, -1760, 7010), (150, 330, 95)), lambda p: 6990 - p[:, 2], r=6), s.cyl((0, -1500, 7000), (0, -1380, 7000), 40, 8), r=20)
    t.add(mesh(head, (-160, -2100, 6950), (160, -1370, 7110), 12, 1.0), "enamel_white")
    a, q = np.meshgrid(np.linspace(0, 2 * np.pi, 21), np.linspace(0, 1, 5), indexing="xy")
    bowl = grid(np.stack([.125 * q * np.cos(a), -1.76 + .29 * q * np.sin(a), 6.99 - .075 * np.sqrt(np.clip(1 - q ** 2, 0, 1))], -1))
    bowl = bowl if bowl.N[:, 2].mean() < 0 else bowl.flipped()
    t.add(tone(bowl, "ceramic"), K, (0, 1, 2), dirt=1.2)
    return t.finish()


@item(K, "lamp_no", 44, 60)
def lamp_no(a: Art):
    a.lay(np.ones((a.h, a.w)), srgb("#d7b13a"), .45, 0)
    a.lay(a.text("418", 22, 20, 21), (.03, .03, .03))
    a.lay(a.text("07", 22, 42, 21), (.03, .03, .03))


# --- café -----------------------------------------------------------------------------------------------------------------------------
def table_round(b):
    """Bistro table: spun aluminium top with a pressed rim, cast three-footed base, ring marks from cups."""
    t = thing(b)
    top = lathe([(0, .700), (.335, .700), (.348, .704), (.352, .714), (.348, .726), (.338, .730), (.330, .727), (0, .727)], 44, flat=.8)
    t.add(top, "aluminium_brushed", hit=True, bend=.3)
    t.add(lathe([(.09, .694), (.09, .700)], 16), "steel_painted_dark", (0, 1))
    t.add(tube([(0, 0, .05), (0, 0, .70)], .024, 14), "steel_painted_dark", hit=True)
    for i in range(3):
        a = i * 2.0944 + .4
        d = np.array([np.cos(a), np.sin(a), 0])
        t.add(tube(np.stack([d * .012 + (0, 0, .13), d * .10 + (0, 0, .075), d * .21 + (0, 0, .032), d * .27 + (0, 0, .016)]), [.022, .020, .016, .013], 10), "steel_painted_dark", (0, 1, 2), wear=.5)
        t.add(tone(lathe([(.017, 0), (.017, .010), (0, .012)], 12).moved(d * .268), "black"), K, (0, 1))
    return t.finish()


def chair_cafe(b, seat="slats"):
    """Folding café chair: steel strip frame, beech slats worn pale in the middle."""
    t = thing(b)
    for sg in (1, -1):
        x = sg * .185
        front = [(x, -.21, .012), (x, .02, .43), (x * .97, .20, .70), (x * .92, .255, .895)]
        back = [(x * .92, .25, .012), (x * .92, -.02, .30), (x * .92, -.17, .435)]
        for P in (front, back):
            k = tube(curve(P, 3), .0105, 8)
            t.add(k, "steel_painted_dark", hit=True, wear=.5)
        t.add(bar((x, -.20, .438), (x, .17, .438), .010, .022, .002), "steel_painted_dark", (0, 1, 2))
        for q in (front[0], back[0]):
            t.add(tone(lathe([(.0135, 0), (.0135, .018), (0, .02)], 10).moved((q[0], q[1], 0)), "black"), K, (0, 1))
        bolt(t, (x * 1.06, -.03, .345), np.array([[0, 0, sg], [0, 1.0, 0], [-sg, 0, 0]]), .006)
    t.add(tube([(-.17, .16, .17), (.17, .16, .17)], .006, 8), "steel_painted_dark", (0, 1))
    for i in range(6):
        y = -.205 + i * .066
        t.add(box((-.205, y, .447), (.205, y + .052, .462), .004, grain="x"), "timber_oak", (0, 1, 2), wear=.7)
    t.hit(box((-.205, -.205, .447), (.205, .18, .462)), "timber_oak", 0)
    lean = s.rot("x", -17)
    for z in (.66, .755, .85):
        k = box((-.20, -.008, -.03), (.20, .006, .03), .004, grain="x")
        k.V[:, 1] += .022 * (1 - (k.V[:, 0] / .2) ** 2)
        t.add(k.moved((0, .18 + (z - .66) * .30, z), lean), "timber_oak", (0, 1, 2), wear=.6)
    t.hit(bar((0, .19, .63), (0, .245, .88), .40, .02), "timber_oak", 0)
    return t.finish()


def chair_plastic(b, colour="plastic_white"):
    """The monobloc: one shot of polypropylene, ribs under the seat, slots in the back, chalky with sun."""
    t = thing(b, amount=1.2)
    seat = s.meet(lambda p: np.abs(p[:, 2] - 425 - 22 * (p[:, 0] / 210) ** 2 + 18 * (p[:, 1] / 210)) - 3.2, s.box((0, 0, 425), (440, 430, 160), 60), r=2)
    lean = lambda p: p[:, 1] - 205 - (p[:, 2] - 425) * .24 - 26 * (1 - (p[:, 0] / 215) ** 2) + 26
    outline = lambda p: np.maximum(np.abs(p[:, 0]) - 205 + 70 * np.clip((p[:, 2] - 690) / 150, 0, 1) ** 2, np.maximum(400 - p[:, 2], p[:, 2] - 838 + 24 * (p[:, 0] / 120) ** 2))
    back = s.meet(lambda p: np.abs(lean(p)) - 3.2, outline, r=2)
    slots = [s.box((x, 270, 640), (17, 260, 270), 8) for x in (-125, -75, -25, 25, 75, 125)]
    back = s.cut(back, *slots, r=1.5)
    arm = [s.move(s.meet(lambda p: np.abs(p[:, 2]) - 3.4, s.box((0, 0, 0), (52, 420, 60), 22), r=2), (sg * 238, 20, 648), s.rot("x", 3)) for sg in (1, -1)]
    legs = []
    for sx in (1, -1):
        for y0, y1 in ((-190, -245), (200, 300)):
            legs.append(s.cone((sx * 205, y0, 430), (sx * 245, y1, 4), 34, 21))
            legs.append(s.cone((sx * 222, y0 * .9, 425), (sx * 240, y0 * .75 + 10, 645), 26, 20) if y0 < 0 else s.cone((sx * 215, 208, 425), (sx * 236, 215, 648), 24, 20))
    shell_legs = s.shell(s.join(*legs, r=8), 6)
    open_in = [lambda p, sg=sg: (150 + 60 * np.clip((430 - p[:, 2]) / 430, 0, 1) - sg * p[:, 0]) for sg in (1, -1)]
    legs_ = s.join(*(s.meet(shell_legs, o) for o in open_in))
    k = mesh(s.join(seat, back, *arm, legs_, r=5), (-290, -290, 0), (290, 370, 850), 4.2, .7)
    t.add(k, colour, rate=3.5, bend=1.2)
    t.hit(k, "plastic_white", .012)
    return t.finish()


def parasol(b, opened=False):
    """Parasol in a cast foot: shut and tied, or open with its ribs and a scalloped edge."""
    t = Thing(b, errors=(.0006, .003, .010, .03), distances=(0, 7, 22, 65), dirt=used(1.0))
    t.add(lathe([(0, 0), (.235, 0), (.24, .01), (.24, .05), (.225, .062), (.06, .085), (.034, .11), (.034, .33), (.026, .335)], 32, flat=.6), "concrete_raw", hit=True)
    pole = tube([(0, 0, .1), (0, 0, 2.42)], .0185, 14)
    t.add(pole, "timber_oak", hit=True)
    b.rod((0, 0, .35), (0, 0, 2.3), .0185, 20)
    t.add(tone(tube([(.03, 0, .27), (.075, 0, .27)], .006, 8), "zinc"), K, (0, 1))
    a = np.linspace(0, 2 * np.pi, 65)
    if not opened:
        v = np.linspace(0, 1, 15)
        r = np.interp(v, [0, .06, .25, .45, .52, .60, .85, 1], [.018, .055, .082, .078, .058, .080, .105, .125])
        A, V = np.meshgrid(a, v)
        fold = 1 + (.10 + .30 * V) * np.sin(A * 8 + 1.8 * np.sin(V * 5)) + .06 * np.sin(A * 3 + V * 9)
        P = np.stack([r[:, None] * fold * np.cos(A), r[:, None] * fold * np.sin(A), 2.40 - 1.32 * V + .02 * np.sin(A * 8) * V], -1)
        k = grid(P)
        k = k if (k.N * P.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else k.flipped()
        t.add(k, "fabric_awning")
        t.add(tone(lathe([(.060, 1.70), (.066, 1.704), (.066, 1.722), (.060, 1.726)], 24), "cream"), K, (0, 1))
    else:
        n, R = 8, 1.25
        q = np.linspace(0, 1, 9)
        A, Q = np.meshgrid(a, q)
        c = np.cos(np.pi / n) / np.cos((A % (2 * np.pi / n)) - np.pi / n)  # straight between the ribs
        sag = .05 * np.sin((A % (2 * np.pi / n)) * n / 2) * Q
        Z = 2.40 - .42 * Q ** 1.25 - sag
        P = np.stack([R * Q * c * np.cos(A), R * Q * c * np.sin(A), Z], -1)
        k = grid(P)
        k = k if k.N[:, 2].mean() > 0 else k.flipped()
        t.add(k, "fabric_awning", rate=1.5)
        t.add(k.pushed(-.002).flipped(), "fabric_awning", rate=1.5)
        drop = np.stack([P[-1], P[-1] - np.stack([0 * a, 0 * a, .13 + .03 * np.abs(np.sin(a * 16))], -1)])
        e = grid(drop)
        e = e if (e.N * drop.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else e.flipped()
        for w in (e, e.pushed(-.0015).flipped()):
            t.add(w, "fabric_awning", (0, 1, 2))
        for i in range(n):
            d = np.array([np.cos(i * 2 * np.pi / n), np.sin(i * 2 * np.pi / n), 0])
            t.add(bar(d * .03 + (0, 0, 2.385), d * R * .99 + (0, 0, 1.965), .010, .016, .001), "timber_oak", (0, 1))
            t.add(bar(d * .04 + (0, 0, 1.93), d * R * .52 + (0, 0, 2.185), .010, .014, .001), "timber_oak", (0, 1))
        t.add(lathe([(.02, 1.90), (.045, 1.90), (.045, 1.95), (.02, 1.95)], 16), "timber_oak", (0, 1))
        t.hit(reduce_cone(R), "fabric_awning", 0, two=True)
    t.add(lathe([(.018, 2.40), (.030, 2.41), (.030, 2.43), (.012, 2.47), (0, 2.475)], 14), "timber_oak", (0, 1, 2))
    return t.finish()


def reduce_cone(R):
    k = lathe([(R, 1.96), (0, 2.40)], 12)
    return k


def lounger(b):
    """Slatted sun bed with a raised back, one slat gone."""
    t = thing(b)
    for x in (-.30, .30):
        k = bar((x, -.95, .30), (x, .42, .30), .032, .055, .004)
        t.add(k, "timber_deck", hit=True)
        for y in (-.85, .32):
            t.add(bar((x, y, 0), (x, y, .275), .045, .040, .004, up=(1, 0, 0)), "timber_deck", (0, 1, 2), hit=True)
        t.add(bar((x * .86, .40, .32), (x * .86, .88, .82), .028, .045, .004), "timber_deck", (0, 1, 2), hit=True)
        t.add(bar((x * .86, .80, .70), (x * .86, .60, .30), .02, .03, .003), "timber_deck", (0, 1))
    for i in range(14):
        if i != 9:
            t.add(box((-.32, -.94 + i * .095, .328), (.32, -.872 + i * .095, .345), .003, grain="x"), "timber_deck", (0, 1, 2) if i % 2 else (0, 1), wear=.5)
    d = unit(np.array([0, .48, .50]))
    for i in range(7):
        p = np.array([0, .43, .345]) + d * i * .098
        t.add(bar(p + (-.29, 0, 0), p + (.29, 0, 0), .068, .015, .003, up=np.cross((1, 0, 0), d)), "timber_deck", (0, 1, 2) if i % 2 else (0, 1), wear=.5)
    t.hit(box((-.32, -.94, .328), (.32, .38, .345)), "timber_deck", 0)
    t.hit(bar((0, .42, .34), (0, .90, .84), .58, .02), "timber_deck", 0)
    return t.finish()


# --- small things ------------------------------------------------------------------------------------------------------------------------
def crate(b, goods=False):
    """Moulded bottle and fruit crate with slotted sides and hand holes, sometimes with oranges left in it."""
    t = thing(b, distances=(0, 4, 13, 38))
    outer = s.box((0, 0, 140), (500, 340, 280), 12)
    d = s.cut(outer, s.box((0, 0, 160), (484, 324, 300), 9), r=1)
    cuts = [s.box((x, 0, z), (52, 400, 46), 5) for x in (-186, -124, -62, 0, 62, 124, 186) for z in (62, 122, 182)]
    cuts += [s.box((0, y, z), (560, 44, 46), 5) for y in (-108, -54, 0, 54, 108) for z in (62, 122)] + [s.box((0, 0, 222), (560, 120, 34), 14)]
    cuts += [s.box((x, y, 0), (38, 38, 60), 4) for x in np.arange(-200, 201, 50) for y in np.arange(-125, 126, 50)]
    d = s.cut(d, *cuts, r=1.5)
    k = mesh(d, (-255, -175, -2), (255, 175, 284), 6, 1.4, bend=1.5)
    t.add(k, "paint_colour", (0, 1), rate=1.3)
    for lo, hi in (((-.25, -.17, 0), (.25, -.162, .28)), ((-.25, .162, 0), (.25, .17, .28)), ((-.25, -.162, 0), (-.242, .162, .28)), ((.242, -.162, 0), (.25, .162, .28)), ((-.242, -.162, 0), (.242, .162, .008))):
        q = box(lo, hi)
        t.add(q, "paint_colour", (2, 3) if hi[2] > .1 else (2,), rate=0)
        t.hit(q, "plastic_white", 0)
    if goods:
        from .plants import rind
        ball = mesh(s.sphere((0, 0, 0), 38), (-42, -42, -42), (42, 42, 42), 10, .9)
        rng = np.random.default_rng(3)
        for i in range(22):
            t.add(rind(ball.moved(((i % 6) * .078 - .195 + rng.normal(0, .006), (i // 6 % 4) * .078 - .115 + rng.normal(0, .006), .05 + (.055 if i > 14 else 0) + rng.uniform(0, .012))), "fruit"), "sheet_leaf", (0, 1, 2), rate=1.6)
    return t.finish()


def bucket(b):
    t = thing(b, distances=(0, 4, 13, 38))
    k = lathe([(0, .004), (.098, .004), (.102, .0), (.108, .004), (.142, .262), (.152, .266), (.154, .280), (.146, .284), (.140, .280), (.105, .012), (0, .012)], 36, flat=.7)
    t.add(k, "paint_colour", hit=True, rate=.7)
    a = np.linspace(0, np.pi, 15)
    t.add(tone(tube(np.stack([.150 * np.cos(a), -.10 * np.sin(a), .268 - .05 * np.sin(a)], 1), .0024, 6), "zinc"), K, (0, 1))
    t.add(tone(tube([(-.045, -.0995, .2185), (.045, -.0995, .2185)], .008, 8), "cream"), K, (0, 1))
    return t.finish()


def broom(b):
    """Leaning broom, foot out by 0.35 m, the wall behind at y = 0. Bristles splayed by years of the same stroke."""
    t = thing(b, distances=(0, 4, 13, 38))
    p, q = np.array([0, -.35, .115]), np.array([.03, -.018, 1.45])
    t.add(tube([p, q], .0115, 10), "timber_oak", (0, 1, 2, 3))
    t.add(mesh(s.box((0, -362, 92), (300, 62, 42), 12), (-155, -396, 68), (155, -328, 116), 7, .7), "paint_colour", (0, 1, 2))
    rng = np.random.default_rng(7)
    for i in range(20):
        for j in range(3):
            x, y = -.138 + i * .0145, -.382 + j * .020
            e = np.array([x * 1.18 + rng.normal(0, .004), y - .018 + rng.normal(0, .006), .004])
            t.add(tone(tube([(x, y, .075), ((x * 1.05 + e[0]) / 2, (y + e[1]) / 2 - .004, .035), e], [.0052, .0058, .0075], 5), ("green", "blue", "cream")[j]), K, (0,), rate=0, ao=.6)
    t.add(tone(box((-.155, -.405, .004), (.155, -.335, .075), .004), "green"), K, (1, 2, 3), ao=.6)
    return t.finish()


def gas_bottle(b):
    """13 kg butane bottle: two pressed shells with a weld, foot ring, guard with handles, valve, dents, a stencilled number."""
    t = thing(b, amount=1.3)
    prof = [(.112, 0), (.116, .002), (.118, .035), (.100, .045), (.128, .060), (.148, .10), (.151, .14), (.151, .286), (.1535, .290), (.1535, .300), (.151, .304), (.151, .42), (.146, .465), (.120, .505), (.075, .525), (.045, .53), (.036, .55), (0, .55)]
    k = lathe(prof, 40, flat=.85)
    a = np.arctan2(k.V[:, 1], k.V[:, 0])
    k.V *= (1 - .018 * np.exp(-((a - 1.0) / .3) ** 2 - ((k.V[:, 2] - .22) / .06) ** 2))[:, None] ** np.array([1, 1, 0])
    t.add(k, "paint_colour", hit=True, bend=.3, wear=.5)
    for i in range(3):
        c = i * 2.0944
        w = np.linspace(c - .72, c + .72, 9)
        P = np.stack([np.stack([.088 * np.cos(w), .088 * np.sin(w), np.full(9, z)], 1) for z in (.505, .60, .632)])
        P[2, :, :2] *= 1.04
        g_ = grid(P)
        g_ = g_ if (g_.N * P.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else g_.flipped()
        for q in (g_, g_.pushed(-.003).flipped()):
            t.add(q, "paint_colour", (0, 1, 2), wear=.5)
    t.add(tone(lathe([(.017, .55), (.017, .575), (.012, .578), (.012, .60), (.019, .602), (.019, .612), (0, .614)], 12), "brass"), K, (0, 1))
    w = np.linspace(-1.95, -1.15, 7)
    lab = np.stack([np.stack([.1522 * np.cos(w), .1522 * np.sin(w), np.full(7, z)], 1) for z in (.325, .40)])
    q = grid(lab)
    q = q if (q.N * lab.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else q.flipped()
    t.add(on(q, "gas_no", np.stack([np.tile(np.linspace(0, 1, 7), 2), np.repeat([0, 1.0], 7)], 1)), K, (0, 1, 2), ao=1.0)
    return t.finish()


@item(K, "gas_no", 96, 56)
def gas_no(a: Art):
    a.lay(np.ones((a.h, a.w)), srgb("#d9d5c6"), .4, 0)
    a.lay(a.text("BUTANO", 48, 18, 24, "StardosStencil-Bold"), srgb("#27343f"))
    a.lay(a.text("13 kg  T 12,8", 48, 42, 17), srgb("#27343f"))


def a_board(b):
    """Folding menu board of a café, chalk on slate paint."""
    t = thing(b)
    for sg in (1, -1):
        k = box((-.30, -.012, 0), (.30, .012, 1.0), .004, grain="z")
        t.add(k.moved((0, sg * -.19, 0), s.rot("x", -11 * sg)), "timber_oak", hit=True)
        q = picture_quad("menu", .52, .86, .0125)
        t.add(q.moved((0, sg * -.19 + np.sin(np.radians(11)) * .50 * sg, .50 * np.cos(np.radians(11))), s.rot("x", -11 * sg) @ (FRONT if sg > 0 else s.rot("z", 180) @ FRONT)), K, ao=1.0, dirt=.5)
    return t.finish()


@item(K, "menu", 208, 344)
def menu(a: Art):
    a.lay(np.ones((a.h, a.w)), (.020, .026, .024), .85, 0)
    a.lay(np.clip(.25 + .35 * a.noise(60, 4), 0, 1) * .5, (.10, .11, .105))
    chalk = np.zeros((a.h, a.w))
    for y, w, z in ((36, "Café Cordoaria", 36), (84, "sopa de peixe   3,20", 26), (122, "bacalhau à lota   8,50", 26), (160, "polvo assado   9,80", 26), (198, "tosta mista   3,00", 26), (246, "sumo de laranja   2,10", 26), (300, "aberto até às 18", 30)):
        chalk = np.maximum(chalk, a.text(w, a.w / 2, y, z, "Caveat"))
    a.lay(chalk * np.clip(.75 + .4 * a.noise(3, 2, 6), 0, 1), (.62, .61, .56), .95)


def ball(b):
    """A child's football, going flat."""
    t = thing(b, distances=(0, 5, 14, 40))
    k = mesh(s.sphere((0, 0, 100), 105), (-108, -108, -8), (108, 108, 208), 9, .5)
    k.V[:, 2] = np.maximum(k.V[:, 2], .001)
    n = unit(k.V - (0, 0, .1))
    from itertools import product
    phi = (1 + 5 ** .5) / 2
    ico = unit(np.array([q for a, c in product((1, -1), (phi, -phi)) for q in ((0, a, c), (a, c, 0), (c, 0, a))], float))
    dark = (n[k.F].mean(1) @ ico.T).max(1) > .945
    t.add(tone(k.take(dark), "black"), K, rate=.5)
    t.add(tone(k.take(~dark), "cream"), K, rate=.5)
    t.hit(k, "plastic_white", .015)
    return t.finish()


def cat_bowl(b):
    """Two enamel bowls and what is left of the fish."""
    t = thing(b, distances=(0, 3, 9, 25))
    for x, c in ((-.10, "white"), (.09, "blue")):
        k = lathe([(0, .002), (.060, .002), (.085, .034), (.090, .036), (.091, .040), (.084, .040), (.060, .008), (0, .008)], 28, flat=.7).moved((x, 0, 0))
        t.add(tone(k, c), K)
    t.add(tone(lathe([(.074, .024), (0, .024)], 20).moved((-.10, 0, 0)), "motor"), K, (0, 1), ao=.9)
    return t.finish()


def kiosk(b):
    """Newspaper and coffee kiosk of the quay sort: panelled octagon, folded shutters, zinc roof with a finial. 2.2 m across."""
    t = Thing(b, errors=(.0006, .003, .010, .03), distances=(0, 9, 30, 90), dirt=used(1.0, .3))
    n, R = 8, 1.10
    a = np.arange(n + 1) * 2 * np.pi / n + np.pi / n
    V = np.stack([R * np.cos(a), R * np.sin(a)], 1)
    t.add(lathe([(R * 1.06, 0), (R * 1.06, .10), (R * 1.02, .12), (0, .12)], 8, flat=0).moved(R=s.rot("z", 22.5)), "granite_kerb", hit=True)
    for i in range(n):
        p, q = V[i], V[i + 1]
        m, d = (p + q) / 2, unit(q - p)
        o = np.array([d[1], -d[0]])
        Rm = np.stack([[*d, 0], [*-o, 0], [0, 0, 1.0]], 1)
        w = np.linalg.norm(q - p)
        put = lambda k, mat, lv=(0, 1, 2), **kw: t.add(k.moved((*m, 0), Rm), mat, lv, **kw)
        put(box((-w / 2 - .02, -.05, .12), (-w / 2 + .05, .05, 2.45), .006), "paint_colour", (0, 1, 2))
        put(box((-w / 2, -.02, .12), (w / 2, .02, 1.02), .004), "paint_colour", (0, 1, 2, 3))
        put(box((-w / 2 + .10, -.032, .22), (w / 2 - .10, -.018, .92), .008), "paint_colour", (0, 1))
        front = m[1] < -R * .8
        if front:  # open side with a counter and a lifted shutter
            put(box((-w / 2, -.24, 1.02), (w / 2, .06, 1.06), .008), "timber_oak", (0, 1, 2))
            put(bar((0, -.02, 2.12), (0, -.62, 2.42), w - .10, .022, .004), "paint_colour", (0, 1, 2))
            for x in (-w / 2 + .10, w / 2 - .10):
                put(tube([(x, -.02, 1.75), (x, -.52, 2.35)], .008, 6), "galvanised", (0, 1))
        else:
            for j in range(11):
                put(bar((-w / 2 + .06, -.005, 1.12 + j * .095), (w / 2 - .06, -.005, 1.12 + j * .095), .085, .012, .002, up=(0, -.5, 1)), "paint_colour", (0, 1))
            put(box((-w / 2, -.01, 1.02), (w / 2, .02, 2.14)), "paint_colour", (2, 3))
        put(box((-w / 2, -.03, 2.12), (w / 2, .03, 2.45), .006), "paint_colour", (0, 1, 2, 3))
    prof = [(R * 1.28, 2.45), (R * 1.30, 2.47), (R * 1.29, 2.50), (R * .95, 2.66), (R * .55, 2.92), (R * .22, 3.22), (.10, 3.34), (0, 3.36)]
    t.add(lathe(prof, 8, flat=.6).moved(R=s.rot("z", 22.5)), "galvanised", hit=True)
    t.add(lathe([(R * 1.27, 2.44), (0, 2.44)][::-1], 8).moved(R=s.rot("z", 22.5)), "paint_colour", (0, 1, 2))
    t.add(lathe([(.05, 3.33), (.07, 3.38), (.03, 3.43), (.05, 3.47), (.02, 3.52), (.006, 3.72), (0, 3.73)], 12), "galvanised", (0, 1, 2))
    inner = lathe([(R * .90, .12), (R * .90, 2.44)], 8, flat=0).moved(R=s.rot("z", 22.5))
    t.add(tone(inner, "black"), K, (0, 1), ao=.3)  # nobody looks through a closed kiosk
    t.hit(lathe([(R, .12), (R, 2.45)], 8, flat=0).moved(R=s.rot("z", 22.5)), "paint_colour", 0)
    for i, (x, z) in enumerate(((-.22, 1.066), (0, 1.066), (.22, 1.066))):
        q = Skin(np.array([[x - .10, -R - .11, z], [x + .10, -R - .11, z], [x + .10, -R + .15, z + .002], [x - .10, -R + .15, z + .002]]), np.tile([0, 0, 1.0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]))
        t.add(on(q, "newspaper", np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]])), K, (0, 1, 2), ao=1.0, dirt=.2)
    return t.finish()


@item(K, "newspaper", 112, 144)
def newspaper(a: Art):
    a.lay(np.ones((a.h, a.w)), (.58, .56, .50), .9, 0)
    ink = (.07, .07, .07)
    a.lay(a.text("O Correio de Alvar", 56, 13, 17, "PlayfairDisplay"), ink)
    a.lay(a.text("REDES DESLIGADAS", 56, 33, 16), ink)
    a.lay(a.text("ATÉ ÀS 18 HORAS", 56, 47, 14), ink)
    a.lay(a.rect(8, 58, 62, 98, 1), (.26, .26, .25))
    a.lay(a.rect(8, 58, 62, 98, 1) * (a.noise(14, 3) > 0), (.40, .40, .38))
    for y in np.arange(60, 138, 4):
        for x0, x1 in ((66, 104),) if y < 100 else ((8, 36), (40, 68), (72, 104)):
            a.lay(a.rect(x0, y, x1 - (a.rng.random() < .2) * 9, y + 1.6) * .6, ink)
