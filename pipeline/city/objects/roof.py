"""Machines and fittings of roofs and walls. Base at z = 0; wall props face -Y with their back at y = 0.

Wire guards are real wires within a few metres. Beyond that a picture of the same model takes over, rendered once from the
same geometry, so that a wire thinner than a pixel becomes grey instead of a crawling line.
"""
from __future__ import annotations



import numpy as np

from props.kit import sdf as s

from .core import Skin, Thing, bar, box, grid, join, lathe, mesh, tube, unit
from .sheets import Art, flat, item, on, srgb

K = "sheet_kit"
#: Flat finishes: linear colour, roughness, metalness.
TONES = {
    "black": ((.012, .012, .013), .6, 0), "wire": ((.030, .031, .033), .45, 0), "wire_white": ((.52, .52, .50), .42, 0), "blade": ((.050, .052, .056), .5, 0), "blade_pale": ((.36, .37, .37), .5, 0),
    "motor": ((.08, .08, .082), .5, 0), "label": ((.60, .60, .57), .4, 0), "brass": ((.52, .36, .13), .35, 1), "copper": ((.52, .24, .13), .45, 1), "foam": ((.028, .028, .029), .9, 0), "foam_white": ((.50, .49, .46), .85, 0),
    "steel": ((.42, .43, .44), .42, 1), "zinc": ((.40, .41, .41), .5, 1), "cream": ((.55, .52, .43), .5, 0), "grey": ((.24, .25, .255), .55, 0), "green": ((.045, .12, .07), .45, 0), "blue": ((.04, .10, .20), .45, 0),
    "ceramic": ((.56, .55, .50), .3, 0), "rust": ((.13, .058, .028), .92, 0), "yellow": ((.50, .32, .04), .5, 0), "white": ((.66, .66, .64), .45, 0), "sawdust": ((.44, .32, .18), .95, 0)}
for _n, _t in TONES.items():
    flat(K, "kt_" + _n, *_t)


def tone(k: Skin, name) -> Skin:
    return on(k, "kt_" + name, np.full((len(k.V), 2), .5))


def grime(amount=1.0, foot=.25):
    """Rain splash at the foot, dust on top, dirt where parts meet."""
    return lambda P, N, ao: np.clip((.08 + .40 * np.exp(-np.clip(P[:, 2], 0, None) / foot) * (np.abs(N[:, 2]) < .7) + .22 * np.clip(N[:, 2], 0, 1) + .55 * (1 - ao)) * amount, 0, 1)


# --- fans -----------------------------------------------------------------------------------------------------------------------
def fan(r, style=0, pale=False):
    """Fan in its bell mouth behind a wire guard, radius r, facing +Z in the XY plane with the panel at z = 0: (skin, tone) pairs."""
    out = []
    a = np.linspace(0, 2 * np.pi, 37)
    out.append((lathe([(r * .99, -.085), (r * .99, -.02), (r * 1.03, -.004), (r * 1.09, .001)], 36, flat=1).flipped(), "wire" if not pale else "wire_white"))
    out.append((Skin(np.vstack([[0, 0, -.085], np.stack([r * np.cos(a), r * np.sin(a), 0 * a - .085], 1)]), np.tile([0, 0, 1.0], (38, 1)), np.array([(0, i, i + 1) for i in range(1, 37)])), "black"))
    n = 3 if style != 2 else 5
    for k in range(n):  # broad blades with a twist
        q, w = np.meshgrid(np.linspace(.24, .96, 6), np.linspace(-.5, .5, 5), indexing="ij")
        th = k * 2 * np.pi / n + .5 + w * (1.55 - .55 * q) * (3 / n) + .35 * q
        leaf = grid(np.stack([q * r * np.cos(th), q * r * np.sin(th), -.045 + w * .045 * (1.2 - .5 * q)], -1))
        out.append((leaf if leaf.N[:, 2].mean() > 0 else leaf.flipped(), "blade_pale" if pale else "blade"))
    out.append((lathe([(r * .27, -.075), (r * .27, -.03), (r * .22, -.018), (0, -.014)], 20), "blade_pale" if pale else "motor"))
    wire = "wire_white" if pale else "wire"
    bow = lambda q: .010 + .014 * (1 - q ** 2)
    rings = np.linspace(.16, 1.04, 11 if style != 1 else 8)
    for q in rings:
        out.append((tube(np.stack([q * r * np.cos(a), q * r * np.sin(a), np.full_like(a, bow(min(q, 1)))], 1), .00135, 4, caps=False), wire))
    m = 8 if style == 0 else 14
    for k in range(m):
        q = np.linspace(.16, 1.06, 7)
        th = k * 2 * np.pi / m + (.0 if style == 0 else 1.1 * (q - .16))
        out.append((tube(np.stack([q * r * np.cos(th), q * r * np.sin(th), bow(np.minimum(q, 1)) - .003], 1), .0017, 4, caps=False), wire))
    out.append((lathe([(r * .17, .014), (r * .17, .024), (r * .14, .027), (0, .027)], 18), "label" if style == 0 else wire))
    return out


def shoot(parts, half, a: Art):
    """Fills a picture with the parts seen from +Z, `half` metres from the centre to each edge."""
    from .cards import picture
    k = join(*(Skin(p.V, p.N, p.F) for p, _ in parts))
    C = np.concatenate([np.tile([*TONES[c][0], TONES[c][1], TONES[c][2]], (len(p.V), 1)) for p, c in parts])
    ratio = a.h / a.w
    rgb, alpha, n, rough, metal = picture(k.V + (0, half * ratio, 0), k.N, C, k.F, (2 * half, 2 * half * ratio), a.w / (2 * half), 5)
    m = alpha[..., None]
    back = np.array(TONES["white"][0])
    a.rgb[:] = rgb * m + back * (1 - m)
    a.rough[:], a.metal[:] = rough * alpha + .45 * (1 - alpha), metal * alpha
    a.normal = n * m + np.array([0, 0, 1.0]) * (1 - m)
    return a


for _i, _pale in ((0, False), (1, False), (2, True)):
    @item(K, f"fan_{_i}", 176, 176, style=_i, pale=_pale)
    def _fan_picture(a, style, pale):
        shoot(fan(.21, style, pale), .24, a)


@item(K, "coil", 128, 128)
def coil(a: Art):
    """Aluminium fins between the bends of the pipe, clogged and bent in places, behind a stamped grid."""
    a.mm = 3
    fins = .5 + .5 * np.sin(a.x * 2.6 + .8 * a.noise(18, 2))
    tubes = np.exp(-((a.y % 21 - 10) / 3.5) ** 2)
    a.lay(np.ones((a.h, a.w)), (.16, .165, .17), .55, .5)
    a.rgb *= (.55 + .6 * fins)[..., None]
    a.lay(tubes * .35, (.10, .10, .10))
    a.lay(np.clip(a.noise(24, 3) - .3, 0, 1) * .8, (.17, .155, .13), .95, 0)
    a.lay(np.maximum(np.abs(a.x % 32 - 16) < 1.3, np.abs(a.y % 32 - 16) < 1.3) * 1.0, (.42, .42, .40), .45, 0, 2)


@item(K, "louvre", 128, 160)
def louvre(a: Art):
    """Pressed slots of an old housing."""
    a.mm = 3
    t = a.y % 20
    a.lay(np.ones((a.h, a.w)), (.50, .48, .42), .5, 0)
    slot = a.rect(6, 0, a.w - 6, a.h, 2) * np.clip(1.5 - np.abs(t - 12) / 3.4, 0, 1)
    a.lay(slot, (.018, .018, .018), .8, 0)
    a.height = 5 * a.rect(6, 0, a.w - 6, a.h, 4) * np.clip(t / 9, 0, 1) * (t < 9)
    a.rgb *= (1 - .3 * np.clip(a.noise(30, 3), 0, 1))[..., None]


@item(K, "rating", 96, 64)
def rating(a: Art):
    """Rating plate of a machine, too small to read in passing and right when you do."""
    a.lay(np.ones((a.h, a.w)), (.56, .56, .54), .35, 0)
    ink = (.05, .05, .06)
    a.lay(a.text("UNIDADE EXTERIOR", 48, 9, 9), ink)
    for i, q in enumerate(("230 V ~ 50 Hz   7,2 A", "R410A  1,15 kg", "2,6 / 3,4 kW", "IPX4   34 kg", "Nº 04 2291 7")):
        a.lay(a.text(q, 6, 20 + i * 9, 7.5, anchor="lm"), ink)


@item(K, "warning", 48, 44)
def warning(a: Art):
    a.lay(np.ones((a.h, a.w)), (.50, .50, .47), .4, 0)
    a.lay(a.poly([(24, 3), (45, 40), (3, 40)]), srgb("#d9a91c"))
    a.lay(a.poly([(24, 3), (45, 40), (3, 40)]) - a.poly([(24, 9), (40, 37), (8, 37)]), (.02, .02, .02))
    a.lay(a.poly([(26, 14), (19, 27), (24, 27), (21, 35), (30, 23), (25, 23)]), (.02, .02, .02))


@item(K, "dial_meter", 96, 64)
def dial_meter(a: Art):
    a.lay(np.ones((a.h, a.w)), (.50, .50, .48), .3, 0)
    a.lay(a.rect(10, 14, 86, 32, 2), (.02, .02, .02), .1)
    a.lay(a.text("048217", 44, 23, 18, "CourierPrime-Regular", spacing=1), (.7, .7, .66))
    a.lay(a.disc(48, 46, 9) - a.disc(48, 46, 7.6), (.1, .1, .1))
    a.lay(a.text("kWh", 76, 48, 9), (.05, .05, .05))


def picture_quad(name, w, h, z=0.0, turn=0.0):
    """Quad in the XY plane facing +Z that carries a picture."""
    q = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1.0]])
    c, s_ = np.cos(turn), np.sin(turn)
    P = np.column_stack([q[:, 0] * w / 2 * c - q[:, 1] * h / 2 * s_, q[:, 0] * w / 2 * s_ + q[:, 1] * h / 2 * c, np.full(4, z)])
    return on(Skin(P, np.tile([0, 0, 1.0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]])), name, (q + 1) / 2)


FRONT = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])  # the XY plane seen from +Z becomes a front seen from -Y
LEFT, RIGHT = s.rot("z", -90) @ FRONT, s.rot("z", 90) @ FRONT  # towards -X, +X
BACK = s.rot("z", 180) @ FRONT


def put_fan(t: Thing, at, r, style=0, pale=False, R=FRONT, near=(0,), far=(1, 2, 3), index=None):
    for k, c in fan(r, style, pale):
        t.add(tone(k, c).moved(at, R), K, near, rate=.5, dirt=.8)
    i = (2 if pale else style) if index is None else index
    t.add(picture_quad(f"fan_{i}", 2 * r * .24 / .21, 2 * r * .24 / .21, .0015).moved(at, R), K, far, ao=.95, dirt=.6)


# --- condensers -------------------------------------------------------------------------------------------------------------------
def condenser(b, w=.765, h=.55, d=.285, fans=1, style=0, body="plastic_white", age=.8, old=False, cover=True, plinth=False):
    """Outdoor unit on rubber feet: pressed case with a lid, fan behind a guard, coil behind and on the left, valves on the right."""
    t = Thing(b, errors=(.0004, .002, .006, .02), distances=(0, 3.4, 14, 45), dirt=grime(age, .16))
    z0 = .035
    # Case: a front with a round opening, sides, a lid with a lip.
    r = min(w * .285, (h - .06) / fans * .44)
    cx = -w * .115
    face = [(cx, z0 + (h - z0) * (i + .5) / fans) for i in range(fans)]
    shape = s.box((0, -d * 500, (z0 + h) * 500), (w * 1000, d * 1000, (h - z0) * 1000), 14 if not old else 7)
    lid = s.box((0, -d * 500, h * 1000 - 11), (w * 1000 + 9, d * 1000 + 9, 24), 7)
    holes = [s.cyl((x * 1000, -d * 1000 - 40, z * 1000), (x * 1000, -d * 1000 + 95, z * 1000), r * 1000 * 1.085, 1) for x, z in face]
    seam = s.box((w * 1000 * .30, -d * 1000, 300), (2.4, 8, 2000), .4)
    k = mesh(s.cut(s.join(shape, lid), *holes, seam, r=2.5), (-w * 510, -d * 1020, 20), (w * 510, 8, h * 1020), 7, .35)
    t.add(k, body, (0,), bend=.4)
    far = join(box((-w / 2, -d, z0), (w / 2, 0, h - .022), .012), box((-w / 2 - .0045, -d - .0045, h - .024), (w / 2 + .0045, .0045, h), .006))
    t.add(far, body, (1, 2))
    t.add(box((-w / 2, -d, z0), (w / 2, 0, h)), body, (3,))
    t.hit(box((-w / 2, -d, 0), (w / 2, 0, h)), "plastic_white", 0)
    for x, z in face:
        put_fan(t, (x, -d - .001, z), r, style, pale=style == 2)
    # Coil on the back and the left side, louvred cover over the valves.
    coil_ = lambda at, a, c, R, lv: t.add(picture_quad("coil", a, c, .0015).moved(at, R), K, lv, dirt=1.2)
    coil_((-.03, .001, (z0 + h) / 2), w * .80, (h - z0) * .84, BACK, (0, 1, 2))
    coil_((-w / 2 - .001, -d * .5, (z0 + h) / 2), d * .66, (h - z0) * .84, LEFT, (0, 1, 2, 3))
    if old:
        t.add(picture_quad("louvre", w * .20, h * .55, .002).moved((w * .39, -d - .001, h * .55), FRONT), K, (0, 1, 2))
    if cover:
        q = mesh(s.box((w * 500 + 22, -d * 1000 * .30, h * 1000 * .30), (56, d * 1000 * .40, h * 1000 * .38), 16), (w * 500 - 8, -d * 1000, 20), (w * 500 + 54, 0, h * 600), 6, .6)
        t.add(q, body, (0, 1, 2))
    else:  # cover lost: brass valves and flare nuts in the weather
        for z in (h * .20, h * .32):
            t.add(tone(lathe([(0, 0), (.011, 0), (.011, .03), (.017, .032), (.017, .052), (.008, .055), (.008, .075), (0, .076)], 12, (w / 2, -d * .3, z), "x"), "brass"), K, (0, 1), dirt=.8)
    t.add(picture_quad("rating", .085, .057, .002).moved((w * .5 + (.052 if cover else .001), -d * .30, h * .36) if cover else (w * .40, -d - .001, h * .82), RIGHT if cover else FRONT), K, (0, 1), ao=1.0)
    t.add(picture_quad("warning", .04, .037, .0018).moved((w * .42, -d - .001, h * .24), FRONT), K, (0, 1), ao=1.0)
    for x in np.linspace(-w / 2 + .03, w / 2 - .03, 5):
        t.add(tone(lathe([(.0045, 0), (.004, .0025), (0, .003)], 8).moved((x, -d - .001, z0 + .022), FRONT), "zinc"), K, (0,))
    # Feet on rubber, and on blocks where somebody could not find a bracket.
    for x in (-w / 2 + .11, w / 2 - .11):
        t.add(box((x - .024, -d - .025, .012), (x + .024, .02, z0 + .004), .003), "galvanised", (0, 1), dirt=1.3)
        for y in (-d - .005, -.01):
            t.add(tone(box((x - .026, y - .022, 0), (x + .026, y + .022, .014), .004), "black"), K, (0, 1))
    # Insulated pair of pipes and its cable, taped together, leaving behind.
    a = np.array([w / 2 + .03, -d * .3, h * .15])
    p = s.smooth_path([a, a + (.035, .02, -.02), a + (.045, d * .3 - .012, .02), a + (.040, d * .3 - .004, .10)], 6)
    t.add(tone(tube(p, .019, 10), "foam" if not old else "foam_white"), K, (0, 1, 2))
    t.add(tone(tube(p + (.022, 0, .008), .005, 6), "wire"), K, (0,))
    if old:  # rust has eaten the foot of the case
        t.add(box((-w / 2 + .01, -d - .0016, z0 + .002), (w / 2 - .01, -d + .001, z0 + .030), 0), "rust", (0, 1), dirt=1.5)
    if plinth:
        for x in (-w / 2 + .11, w / 2 - .11):
            t.add(box((x - .10, -d - .05, -.20), (x + .10, .03, 0), .01), "concrete_raw", (0, 1, 2))
    return t.finish()


# --- roof outlets ------------------------------------------------------------------------------------------------------------------
def roof_fan(b):
    """Extract fan: insulated curb with a lapped collar, spun aluminium cowl over a bird guard, isolator and cable."""
    t = Thing(b, errors=(.0004, .002, .008, .03), distances=(0, 7, 24, 70), dirt=grime(1.0))
    t.add(box((-.36, -.36, 0), (.36, .36, .28), .012), "galvanised", hit=True)
    for sg, ax in ((1, 0), (-1, 0), (1, 1), (-1, 1)):  # felt turned up against the curb
        lo, hi = np.array([-.375, -.375, 0]), np.array([.375, .375, .14])
        lo[ax], hi[ax] = (sg * .362, sg * .372) if sg > 0 else (sg * .372, sg * .362)
        t.add(box(lo, hi, .002), "bitumen_mineral", (0, 1))
    t.add(box((-.385, -.385, .275), (.385, .385, .305), .008), "galvanised", (0, 1, 2))
    t.add(lathe([(.30, .30), (.30, .43)], 40), "galvanised", (0, 1), ao=.5)
    for i in range(48):
        a = i * np.pi / 24
        t.add(tone(tube([(.405 * np.cos(a), .405 * np.sin(a), .345), (.415 * np.cos(a), .415 * np.sin(a), .475)], .0016, 3, caps=False), "steel"), K, (0,), rate=0)
    prof = [(.30, .335), (.43, .335), (.455, .345), (.468, .47), (.478, .485), (.470, .498), (.445, .53), (.36, .625), (.25, .69), (.16, .715), (.155, .775), (.12, .80), (0, .806)]
    k = lathe(prof, 48, flat=.95)
    t.add(k, "aluminium_brushed", bend=.25, hit=True)
    t.add(tone(lathe([(.012, .80), (.012, .83), (0, .834)], 10), "steel"), K, (0,))
    t.add(tone(box((.36, -.05, .10), (.43, .05, .24), .01), "grey"), K, (0, 1, 2))
    t.add(tone(box((.43, -.012, .15), (.448, .012, .19), .004), "yellow"), K, (0, 1))
    t.add(tone(tube(s.smooth_path([(.40, 0, .10), (.42, .01, .04), (.55, .04, .012), (.72, .02, .012)], 5), .009, 8), "wire"), K, (0, 1))
    return t.finish()


def vent_pipe(b, h=.62, cap=0, r=.055):
    """Soil vent through a lead or felt collar, plastic going yellow, with a cowl, a bend or nothing."""
    t = Thing(b, errors=(.0004, .002, .006, .02), distances=(0, 5, 16, 50), dirt=grime(1.0, .12))
    t.add(lathe([(.20, 0), (.19, .006), (.12, .012), (r + .03, .035), (r + .012, .12), (r + .012, .135), (r, .138)], 28, flat=.9), "bitumen_mineral", (0, 1, 2))
    t.add(tone(lathe([(r + .013, .108), (r + .0165, .110), (r + .0165, .120), (r + .013, .122)], 28), "steel"), K, (0, 1))
    t.add(tone(box((r + .012, -.008, .106), (r + .03, .008, .124), .003), "steel"), K, (0,))
    pipe = lathe([(r, .0), (r, h), (r - .004, h + .001), (r - .004, h - .12)], 24)
    t.add(pipe, "plastic_white", hit=True)
    t.add(tone(lathe([(0, h - .115), (r - .004, h - .115)][::-1], 16), "black"), K, (0, 1))
    if cap == 1:  # mushroom cowl on three fins
        t.add(lathe([(r + .004, h - .05), (r + .006, h - .05), (r + .006, h + .002)], 24), "plastic_white", (0, 1))
        for a in (0.3, 2.4, 4.5):
            t.add(bar((r * np.cos(a), r * np.sin(a), h - .02), (r * 1.3 * np.cos(a), r * 1.3 * np.sin(a), h + .05), .004, .02), "plastic_white", (0, 1))
        t.add(lathe([(0, h + .035), (r * 1.7, h + .030), (r * 1.78, h + .036), (r * 1.70, h + .05), (r * .9, h + .085), (0, h + .10)], 28, flat=.95), "plastic_white")
    elif cap == 2:  # socket joint and a turned-down bend
        t.add(lathe([(r + .001, h - .09), (r + .007, h - .085), (r + .007, h - .02), (r + .001, h - .015)], 24), "plastic_white", (0, 1))
        a = np.linspace(0, np.pi, 9)
        t.add(tube(np.stack([.11 - .11 * np.cos(a), 0 * a, h - .01 + .11 * np.sin(a)], 1), r + .002, 20), "plastic_white")
    return t.finish()


def pipe_curb(b, pipes=2):
    """What a chilled-water pair goes down into: boxed upstand with a sloped lid, collars at each pipe, lagging and flow labels.

    Pipes arrive from -Y at x = -0.17 and 0.17, 0.35 m above the roof, radius 0.07 with lagging."""
    t = Thing(b, errors=(.0004, .002, .008, .03), distances=(0, 7, 24, 70), dirt=grime(1.0))
    w = .22 + .17 * pipes
    t.add(box((-w, -.30, 0), (w, .34, .56), .012), "galvanised", hit=True)
    lid = np.array([[-w - .04, -.36, .555], [w + .04, -.36, .555], [w + .04, .40, .635], [-w - .04, .40, .635]])
    k = bar(lid[:2].mean(0), lid[2:].mean(0), 2 * w + .08, .02, .004)
    t.add(k, "galvanised", hit=True)
    for x0, y0, x1, y1 in ((-w - .012, -.312, w + .012, -.302), (-w - .012, .342, w + .012, .352), (-w - .012, -.31, -w - .002, .35), (w + .002, -.31, w + .012, .35)):
        t.add(box((x0, y0, 0), (x1, y1, .20), .002), "bitumen_mineral", (0, 1, 2))
    t.add(tone(box((-w - .013, -.314, .195), (w + .013, .354, .204), .002), "steel"), K, (0, 1))
    for i in range(pipes):
        x = (-.17, .17)[i] if pipes == 2 else 0
        at = (x, -.30, .35)
        t.add(lathe([(.125, 0), (.125, .010), (.095, .012), (.088, .05), (.072, .052)], 28, flat=.5).moved(at, FRONT), "galvanised", (0, 1, 2))
        t.add(tone(lathe([(.0705, .05), (.0705, .30), (.0665, .305), (0, .305)], 24, flat=.8).moved(at, FRONT), "zinc"), K)
        for y in (.09, .20):
            t.add(tone(lathe([(.0705, y - .006), (.074, y - .004), (.074, y + .004), (.0705, y + .006)], 24).moved(at, FRONT), "steel"), K, (0, 1))
    return t.finish()


# --- tanks and collectors --------------------------------------------------------------------------------------------------------
def tank_round(b, kind=0):
    """Water tank on two block walls: grey fibre cement with a loose lid, or ribbed polyethylene. Ball valve, overflow, feed."""
    t = Thing(b, errors=(.0006, .003, .010, .035), distances=(0, 9, 30, 90), dirt=grime(1.1, .5))
    for x in (-.42, .42):
        t.add(box((x - .10, -.60, 0), (x + .10, .60, .40), .008), "brick_common", hit=True)
    t.add(box((-.62, -.62, .40), (.62, .62, .44), .006), "concrete_raw", (0, 1, 2))
    if kind == 0:
        prof = [(0, .44), (.56, .44), (.585, .455), (.60, .50), (.648, 1.44), (.652, 1.452), (.676, 1.455), (.680, 1.50), (.672, 1.505)]
        lid = [(.672, 1.505), (.705, 1.500), (.708, 1.535), (.66, 1.552), (.30, 1.608), (.12, 1.618), (.115, 1.645), (0, 1.648)]
        mat = "concrete_raw"
    else:
        prof = [(0, .44), (.57, .44), (.60, .47)]
        for i in range(6):
            z = .52 + i * .155
            prof += [(.60, z), (.625, z + .03), (.625, z + .075), (.60, z + .105)]
        prof += [(.60, 1.46), (.57, 1.52)]
        lid = [(.57, 1.52), (.40, 1.60), (.24, 1.635), (.24, 1.665), (.262, 1.668), (.262, 1.70), (.22, 1.715), (0, 1.722)]
        mat = "polymer_black"
    for q in (prof, lid):
        k = lathe(q, 64, flat=.9)
        t.add(k, mat, rate=.6, bend=.3, hit=True)
    if kind == 0:
        t.add(tone(tube([(.30, -.72, 1.40), (.30, -.60, 1.56), (-.25, -.70, 1.52)], .004, 5), "wire"), K, (0,))  # cord that keeps the lid on
    feed = s.smooth_path([(.60, .12, 1.33), (.74, .12, 1.33), (.78, .12, 1.29), (.78, .12, .12), (.80, .12, .06), (1.10, .12, .05)], 4)
    t.add(tube(feed, .013, 10), "galvanised", (0, 1, 2))
    t.add(tone(lathe([(0, 0), (.022, 0), (.022, .05), (.014, .055), (.014, .08), (0, .08)], 12, axis="x").moved((.70, .12, 1.33)), "brass"), K, (0, 1))
    t.add(tone(bar((.735, .12, 1.36), (.735, .20, 1.375), .018, .004, .001), "blue"), K, (0, 1))
    over = s.smooth_path([(-.60, -.05, 1.38), (-.72, -.05, 1.38), (-.76, -.05, 1.34), (-.76, -.05, .02)], 4)
    t.add(tube(over, .020, 10), "plastic_white", (0, 1, 2))
    out = s.smooth_path([(0, -.55, .52), (0, -.72, .52), (0, -.76, .48), (0, -.76, .10), (.05, -.80, .05), (.6, -.95, .04)], 4)
    t.add(tone(tube(out, .021, 10), "foam"), K, (0, 1, 2))
    return t.finish()


def solar_heater(b, plates=2):
    """Thermosiphon: black absorbers under glass, a white cylinder lying above, aluminium frame on concrete feet. Faces -Y."""
    t = Thing(b, errors=(.0005, .003, .010, .03), distances=(0, 8, 26, 80), dirt=grime(.9))
    R = np.array([[1, 0, 0], [0, .72, -.69], [0, .69, .72]])
    xs = (-.53, .53) if plates == 2 else (0,)
    for x in xs:
        at = np.array([x, 0, .92])
        t.add(box((-.50, -1.0, -.045), (.50, 1.0, .020), .006).moved(at, R), "aluminium_brushed", (1, 2, 3))
        for lo, hi in (((-.50, -1.0, -.045), (-.468, 1.0, .046)), ((.468, -1.0, -.045), (.50, 1.0, .046)), ((-.468, -1.0, -.045), (.468, -.968, .046)), ((-.468, .968, -.045), (.468, 1.0, .046))):
            t.add(box(lo, hi, .004).moved(at, R), "aluminium_brushed", (0, 1, 2))
        t.add(box((-.468, -.968, -.045), (.468, .968, -.035)).moved(at, R), "galvanised", (0,))
        t.add(picture_quad("absorber", .936, 1.936, .004).moved(at, R), K, (0, 1), ao=.8, dirt=.2)
        t.add(Skin(np.array([[-.47, -.97, .038], [.47, -.97, .038], [.47, .97, .038], [-.47, .97, .038]]), np.tile([0, 0, 1.0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]), np.array([[0, 0], [.94, 0], [.94, 1.94], [0, 1.94]])).moved(at, R), "glass_clear", (0, 1), ao=1.0, dirt=.6)
        t.add(picture_quad("absorber_far", .936, 1.936, .047).moved(at, R), K, (2, 3), ao=1.0, dirt=.3)
        t.hit(box((-.50, -1.0, -.045), (.50, 1.0, .046)).moved(at, R), "solar_glass", 0)
    L = .95 if plates == 2 else .62
    tank = lathe([(0, -L - .035), (.12, -L - .028), (.22, -L), (.262, -L + .035), (.268, -L + .06), (.268, L - .06), (.262, L - .035), (.22, L), (.12, L + .028), (0, L + .035)], 44, axis="x", flat=.95).moved((0, .86, 1.86))
    t.add(tank, "enamel_white", bend=.3, hit=True)
    for x in (-L * .55, L * .55):
        t.add(tone(lathe([(.269, x - .016), (.2725, x - .016), (.2725, x + .016), (.269, x + .016)], 36, axis="x").moved((0, .86, 1.86)), "steel"), K, (0, 1))
    for x in np.array([-.75, .75]) * (1 if plates == 2 else .5):
        for p, q, a, c in (((x, .86, .06), (x, .86, 1.60), .04, .04), ((x, -.72, .10), (x, .88, .10), .04, .04), ((x, -.72, .10), (x, .80, 1.54), .04, .03), ((x, .10, .10), (x, .10, .86), .03, .03)):
            t.add(bar(p, q, a, c, .003), "aluminium_brushed", (0, 1, 2), hit=False)
        for y in (-.72, .86):
            t.add(box((x - .15, y - .15, 0), (x + .15, y + .15, .10), .012), "concrete_raw", (0, 1, 2), hit=True)
    e = xs[-1] + .50
    hot = s.smooth_path([(e - .02, .70, 1.45), (e + .06, .74, 1.50), (e + .10, .84, 1.62), (min(L + .06, e + .1), .86, 1.80), (L, .86, 1.86)], 5)
    cold = s.smooth_path([(-L * .9, .86, 1.60), (-L * .9, .80, 1.45), (-e - .06, .4, 1.0), (-e - .06, -.60, .30), (-e + .02, -.69, .24)], 5)
    for p, r in ((hot, .021), (cold, .021)):
        t.add(tone(tube(p, r, 10), "foam"), K, (0, 1, 2))
    drop = s.smooth_path([(-L * .7, .86, 1.60), (-L * .7, .90, 1.40), (-L * .7, .92, .10), (-L * .9, .95, .03), (-1.5, .95, .03)], 4)
    t.add(tone(tube(drop, .018, 8), "foam"), K, (0, 1, 2))
    t.add(tone(lathe([(0, 0), (.016, 0), (.016, .04), (.024, .045), (.024, .06), (0, .065)], 10).moved((.2, .86, 2.12)), "brass"), K, (0, 1))
    return t.finish()


@item(K, "absorber", 128, 256)
def absorber(a: Art):
    """Selective black plate with the shadow of its risers, a little condensation on the glass above."""
    a.mm = 7
    a.lay(np.ones((a.h, a.w)), (.010, .011, .018), .35, .4)
    riser = np.exp(-((a.x % 16 - 8) / 1.6) ** 2)
    a.height = riser * 5
    a.lay(riser * .5, (.020, .021, .030))
    a.lay(np.clip(1.3 - np.minimum(a.y, a.h - a.y) / 6, 0, 1) * .8, (.10, .055, .03), .5, .7)


@item(K, "absorber_far", 128, 256)
def absorber_far(a: Art):
    """The same plate through glass: dark, glossy, streaked with dust."""
    a.lay(np.ones((a.h, a.w)), (.016, .017, .024), .07, 0)
    a.lay(np.exp(-((a.x % 16 - 8) / 1.8) ** 2) * .4, (.026, .027, .036))
    a.lay(np.clip(.25 + .3 * a.noise(26, 4), 0, 1) * np.linspace(.15, .6, a.h)[:, None], (.075, .07, .06), .4)


# --- aerials, dishes, meters -------------------------------------------------------------------------------------------------------
def yagi(b, bent=False):
    """Television aerial on a mast in a bucket of concrete: boom, folded dipole, reflector, balun box, guys, taped cable."""
    t = Thing(b, errors=(.0004, .002, .006, .012), distances=(0, 8, 24, 70), dirt=grime(1.0, .1))
    rng = np.random.default_rng(4 + bent)
    t.add(tube([(0, 0, .02), (.01, .006, 1.7), (.02, .01, 3.42)], .019, 10), "galvanised", (0, 1, 2), rate=.5)
    t.add(tube([(0, 0, .02), (.02, .01, 3.42)], .019, 4), "galvanised", (3,), rate=0)
    t.hit(tube([(0, 0, 0), (.02, .01, 3.4)], .02, 6), "galvanised", 0)
    t.b.rod((0, 0, .3), (.02, .01, 3.4), .019, 14)
    t.add(tone(lathe([(0, 0), (.15, 0), (.17, .22), (.18, .225), (.18, .235), (.165, .236)], 24), "grey"), K, (0, 1, 2), hit=True)
    t.add(lathe([(.166, .21), (.05, .222), (0, .225)], 16), "concrete_raw", (0, 1))
    for z, n, L, big in ((3.24, 11, 1.35, 1.0), (2.72, 6, .85, 1.55)):
        tilt = .10 if bent and big == 1 else 0
        P = lambda x, y, up=0.0: np.array([x + .02, y, z + up + x * tilt])
        t.add(bar(P(-L / 2, 0), P(L / 2, 0), .016, .016, .002), "aluminium_brushed", (0, 1, 2))
        for i in range(n):
            x = -L / 2 + L * (i / (n - 1)) ** 1.15
            w = (.155 + .11 * (n - i) / n) * big
            droop = rng.normal(0, .012, 2) + (np.array([-.09, 0]) if bent and i == 4 else 0)
            t.add(tube([P(x, -w, .012 + droop[0]), P(x, 0, .012), P(x, w, .012 + droop[1])], .0042, 5), "aluminium_brushed", (0, 1, 2) if i % 2 == 0 else (0, 1), rate=.4)
        x = -L / 2 + .16 * big  # folded dipole and its box
        a = np.linspace(-np.pi / 2, np.pi / 2, 6)
        w = .17 * big
        loop = np.vstack([[P(x + .018 * np.sin(q), w + .018 * np.cos(q), .022) for q in a], [P(x - .018 * np.sin(q), -w - .018 * np.cos(q), .022) for q in a]])
        t.add(tube(np.vstack([loop, loop[:1]]), .0045, 5, caps=False), "aluminium_brushed", (0, 1), rate=.4)
        t.add(tone(box(P(x - .025, -.022, -.004), P(x + .025, .022, .045), .005), "black"), K, (0, 1))
        for sg in (-1, 1):  # corner reflector behind
            for q in range(3):
                t.add(tube([P(-L / 2 - .02, -.26 * big, sg * (.05 + q * .055)), P(-L / 2 - .02, .26 * big, sg * (.05 + q * .055))], .0035, 5), "aluminium_brushed", (0, 1), rate=.4)
        t.add(tone(box(P(-.03, -.03, -.03), P(.03, .03, .012), .004), "zinc"), K, (0, 1))
    t.add(tone(lathe([(.020, 0), (.032, .006), (.032, .012), (.020, .02)], 12).moved((.013, .008, 2.3)), "zinc"), K, (0,))
    for a in (.4, 2.5, 4.6):
        e = (1.3 * np.cos(a), 1.3 * np.sin(a), .02)
        t.add(tone(tube([(.013, .008, 2.3), e], .0016, 3, caps=False), "zinc"), K, (0, 1), rate=0)
        t.add(tone(lathe([(.03, 0), (.028, .008), (.006, .012), (.006, .04), (0, .042)], 10).moved((*e[:2], 0)), "zinc"), K, (0,))
    cable = s.smooth_path([(-.45, 0, 3.24), (-.2, .012, 3.17), (.02, .03, 3.05), (.038, .02, 2.2), (.030, .016, 1.2), (.026, .02, .4), (.12, .12, .05), (.42, .5, .008)], 6)
    t.add(tone(tube(cable, .0034, 5), "wire"), K, (0, 1), rate=.5)
    for z in np.arange(.6, 3.0, .55):
        t.add(tone(lathe([(.0205, 0), (.025, .002), (.025, .018), (.0205, .02)], 10).moved((.006 + z * .004, .005, z)), "black"), K, (0,))
    return t.finish()


def dish(b, r=.40, old=False):
    """Offset dish on an L bracket: pressed reflector with a rolled edge, feed arm, converter, cable with a drip loop."""
    t = Thing(b, errors=(.0004, .002, .007, .02), distances=(0, 7, 22, 65), dirt=grime(1.0, .1))
    a, q = np.meshgrid(np.linspace(0, 2 * np.pi, 41), np.linspace(0, 1, 9), indexing="xy")
    X, Y = q * r * np.cos(a), q * r * 1.08 * np.sin(a)
    Z = .30 * (X ** 2 + Y ** 2) / r
    P = np.stack([X, Y, Z], -1)
    k = grid(P)
    k = k if k.N[:, 2].mean() > 0 else k.flipped()
    tilt = s.rot("x", 24)
    at = np.array([0, -.30, .32])
    place = lambda m: m.moved(at, tilt @ FRONT)
    paint = "enamel_white" if not old else "plastic_white"
    t.add(place(k), paint, (0, 1), bend=.3)
    t.add(place(k.pushed(-.0015).flipped()), paint, (0, 1), bend=.3)
    c, q = np.meshgrid(np.linspace(0, 2 * np.pi, 13), np.linspace(0, 1, 3), indexing="xy")
    F = grid(np.stack([q * r * np.cos(c), q * r * 1.08 * np.sin(c), .30 * q ** 2 * r], -1))
    F = F if F.N[:, 2].mean() > 0 else F.flipped()
    t.add(place(F), paint, (2, 3), rate=0)
    t.add(place(F.pushed(-.02).flipped()), paint, (2, 3), rate=0)
    t.hit(place(k), paint, .012, two=True)
    rim = np.stack([r * np.cos(a[0]), r * 1.08 * np.sin(a[0]), np.full(41, .30 * r)], 1)
    t.add(place(tube(rim, .005, 6, caps=False)), paint, (0, 1, 2))
    rib = place(box((-.09, -.12, -.035), (.09, .12, -.004), .008))
    t.add(rib, "galvanised", (0, 1, 2))
    t.add(tube(s.smooth_path([(0, -.004, .10), (0, -.16, .10), (0, -.20, .14), (0, -.20, .30)], 4), .020, 12), "galvanised", (0, 1, 2))
    t.add(box((-.06, -.006, 0), (.06, 0, .20), .002), "galvanised", (0, 1, 2))
    for x, z in ((-.04, .02), (.04, .02), (-.04, .18), (.04, .18)):
        t.add(tone(lathe([(.008, 0), (.008, .006), (0, .008)], 6).moved((x, -.006, z), FRONT), "zinc"), K, (0,))
    arm0, arm1 = place(Skin(np.array([[0, -r * 1.0, .10]]), np.zeros((1, 3)), np.zeros((0, 3), int))).V[0], place(Skin(np.array([[0, -r * .98, .50]]), np.zeros((1, 3)), np.zeros((0, 3), int))).V[0]
    head = place(Skin(np.array([[0, -r * .55, .56]]), np.zeros((1, 3)), np.zeros((0, 3), int))).V[0]
    t.add(tube([arm0, arm1, head], .011, 8), "galvanised", (0, 1, 2))
    t.add(tone(mesh(s.join(s.cyl((0, 0, 0), (0, 40, 14), 30, 6), s.box((0, -40, -10), (62, 90, 50), 14), r=8), (-36, -90, -40), (36, 46, 50), 6, .8).moved(head), "cream" if old else "white"), K, (0, 1, 2))
    cable = s.smooth_path([head + (0, -.05, -.02), arm1 + (0, .01, -.05), (0, -.20, .02), (.02, -.05, -.05), (.03, -.006, .02)], 6)
    t.add(tone(tube(cable, .0034, 5), "wire"), K, (0, 1))
    return t.finish()


def meter_box(b, two=False):
    """Electricity meter cupboard: grey polyester door with a window over the counter, vents, triangular lock, conduit."""
    t = Thing(b, errors=(.0003, .0015, .006, .02), distances=(0, 5, 18, 50), dirt=grime(1.1, .3))
    w = .25 if not two else .34
    t.add(box((-w, -.165, 0), (w, 0, .62), .010), "plastic_white", hit=True)
    for x0, x1 in (((-w + .018, w - .018),) if not two else ((-w + .018, -.004), (.004, w - .018))):
        t.add(box((x0, -.176, .025), (x1, -.160, .595), .006), "plastic_white", (0, 1, 2))
        c = (x0 + x1) / 2
        t.add(tone(box((c - .075, -.1785, .36), (c + .075, -.172, .50), .004), "wire"), K, (0, 1))
        t.add(picture_quad("dial_meter", .13, .087, .001).moved((c, -.1788, .43), FRONT), K, (0, 1), ao=.8)
        t.add(tone(lathe([(.012, 0), (.012, .004), (.008, .006), (0, .006)], 14).moved((x1 - .03, -.176, .31), FRONT), "zinc"), K, (0, 1))
        for i in range(4):
            t.add(tone(box((c - .05, -.1768, .07 + i * .016), (c + .05, -.175, .076 + i * .016)), "black"), K, (0,), ao=.5)
        t.add(picture_quad("warning", .055, .050, .0008).moved((c, -.1762, .24), FRONT), K, (0, 1), ao=1.0)
    t.add(tube([(-w + .06, -.05, 0), (-w + .06, -.05, -.45)], .016, 10), "plastic_white", (0, 1, 2))
    return t.finish()


