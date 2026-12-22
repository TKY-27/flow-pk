"""Large roof machines and the small outlets between them. Base at z = 0."""
from __future__ import annotations

import numpy as np

from props.kit import sdf as s

from .core import Thing, bar, box, grid, lathe, mesh, tube, unit
from .roof import BACK, FRONT, LEFT, RIGHT, grime, picture_quad, put_fan, tone
from .sheets import Art, item, srgb
from .street import bolt, curve

K = "sheet_kit"
TOP = np.eye(3)


@item(K, "louvre_dark", 160, 160)
def louvre_dark(a: Art):
    """Rain louvre seen from in front: pale blades, black between them, a bird mesh behind."""
    a.mm = 9
    t = a.y % 11.43 / 11.43
    a.lay(np.ones((a.h, a.w)), (.42, .43, .43), .42, .6)
    a.rgb *= (1.05 - .55 * t)[..., None]
    a.lay(np.clip((t - .62) * 9, 0, 1), (.012, .012, .013), .8, 0)
    a.height = 9 * (1 - t) * (t < .62)
    a.rgb *= (1 - .3 * np.clip(a.noise(30, 3), 0, 1))[..., None]


@item(K, "machine_tag", 160, 64)
def machine_tag(a: Art):
    a.lay(np.ones((a.h, a.w)), (.56, .56, .53), .35, 0)
    a.lay(a.text("UTA 03", 52, 22, 34), srgb("#1e3d52"))
    a.lay(a.text("AR NOVO  →", 52, 48, 18), srgb("#1e3d52"))
    a.lay(a.text("filtro F7", 126, 22, 13, "Caveat"), (.05, .08, .2))
    a.lay(a.text("trocado 11/25", 124, 42, 15, "Caveat"), (.05, .08, .2))


@item(K, "cell", 256, 160)
def cell(a: Art):
    """Photovoltaic module: 10 by 6 cut-corner cells, silver fingers and busbars under glass, dust at the lower edge."""
    a.mm = 6.8
    a.lay(np.ones((a.h, a.w)), (.42, .43, .44), .10, 0)
    cw, ch = a.w / 10, a.h / 6
    u, v = np.abs(a.x % cw - cw / 2), np.abs(a.y % ch - ch / 2)
    inside = np.clip(cw / 2 - .9 - u, 0, 1) * np.clip(ch / 2 - .9 - v, 0, 1) * np.clip(cw / 2 + ch / 2 - 5.5 - u - v, 0, 1)
    tint = np.random.default_rng(4).uniform(.8, 1.25, (6, 10))[np.minimum((a.y // ch).astype(int), 5), np.minimum((a.x // cw).astype(int), 9)]
    a.lay(inside, np.array([.011, .015, .036])[None, None] * tint[..., None], .07, 0)
    for f in (.25, .75):
        a.lay(np.clip(1 - np.abs(a.y % ch - ch * f) / .55, 0, 1) * inside * .7, (.36, .37, .38), .2, .5)
    a.lay(np.clip(1 - a.v / .10, 0, 1) * np.clip(.6 + .5 * a.noise(16, 3), 0, 1), (.27, .25, .21), .7)
    a.lay(np.clip(a.noise(5, 1) - 2.3, 0, 1), (.5, .5, .47), .8)


def panel_side(t, x0, x1, y, z0, z1, sg, handles=True):
    """Insulated panel with its frame, compression latches and hinges, on the side sg of a cabinet."""
    t.add(box((x0, min(y, y + sg * .024), z0), (x1, max(y, y + sg * .024), z1), .007), "enamel_white", (0, 1))
    if handles:
        for z in (z0 + .22, z1 - .22):
            t.add(tone(box((x1 - .11, min(y, y + sg * .062), z - .045), (x1 - .075, max(y, y + sg * .062), z + .045), .008), "black"), K, (0, 1))
            t.add(tone(box((x0 + .015, min(y, y + sg * .046), z - .04), (x0 + .055, max(y, y + sg * .046), z + .04), .006), "grey"), K, (0, 1))


def ahu(b):
    """Air handler of three sections: panelled doors, louvred intake with a hood, frames, roof with a drip edge, drain, isolator. 4.2 x 1.6 x 1.7 m."""
    t = Thing(b, errors=(.0006, .003, .010, .03), distances=(0, 9, 30, 90), dirt=grime(1.1, .3))
    for y in (-.72, .72):
        t.add(bar((-2.1, y, .12), (2.1, y, .12), .10, .16, .005), "galvanised", (0, 1, 2), hit=True)
    for x in np.linspace(-1.9, 1.9, 4):
        t.add(box((x - .10, -.80, 0), (x + .10, .80, .042), .006), "polymer_black", (0, 1))
    secs = ((-2.1, -.86), (-.84, .55), (.57, 2.1))
    for i, (x0, x1) in enumerate(secs):
        t.add(box((x0, -.79, .20), (x1, .79, 1.70), .012), "enamel_white", (0, 1, 2), hit=True)
        for x in (x0 + .02, x1 - .02):
            for y in (-.795, .795):
                t.add(box((x - .024, y - .016, .20), (x + .024, y + .016, 1.70), .004), "aluminium_brushed", (0, 1))
        for z in (.222, 1.678):
            for y in (-.795, .795):
                t.add(box((x0, y - .016, z - .022), (x1, y + .016, z + .022), .004), "aluminium_brushed", (0, 1, 2))
        for sg in (1, -1):
            mid = (x0 + x1) / 2
            if i == 1:
                panel_side(t, x0 + .06, mid - .01, sg * .79, .26, 1.64, sg)
                panel_side(t, mid + .01, x1 - .06, sg * .79, .26, 1.64, sg)
            else:
                panel_side(t, x0 + .06, x1 - .06, sg * .79, .26, 1.64, sg)
    t.add(box((-2.15, -.84, 1.70), (2.15, .84, 1.735), .005), "galvanised", hit=True)
    # Intake: angled blades in a deep frame, picture of the same further away.
    t.add(tone(box((-2.112, -.72, .28), (-2.10, .72, 1.62)), "black"), K, (0,), ao=.2)
    R = s.rot("y", 42)
    for k in range(14):
        t.add(box((-.05, -.71, -.0015), (.05, .71, .0015)).moved((-2.145, 0, .33 + k * .095), R), "aluminium_brushed", (0,), rate=0)
    for y in (-.73, .73):
        t.add(box((-2.20, y - .015, .26), (-2.10, y + .015, 1.64), .003), "aluminium_brushed", (0, 1))
    for z in (.27, 1.63):
        t.add(box((-2.20, -.745, z - .015), (-2.10, .745, z + .015), .003), "aluminium_brushed", (0, 1))
    t.add(picture_quad("louvre_dark", 1.44, 1.34, .002).moved((-2.15, 0, .95), LEFT), K, (1, 2, 3))
    t.add(picture_quad("machine_tag", .40, .16, .001).moved((1.0, -.8155, 1.42), FRONT), K, (0, 1, 2), ao=1.0)
    t.add(tone(box((1.55, -.93, .95), (1.75, -.815, 1.22), .012), "grey"), K, (0, 1, 2))
    t.add(tone(box((1.63, -.955, 1.05), (1.67, -.93, 1.12), .005), "yellow"), K, (0, 1))
    t.add(tone(tube(curve([(1.65, -.87, .95), (1.65, -.88, .5), (1.7, -.95, .06), (2.3, -1.0, .012)], 5), .011, 8), "wire"), K, (0, 1))
    trap = curve([(-.15, -.80, .16), (-.15, -.90, .16), (-.15, -.92, .06), (-.10, -.93, .035), (-.05, -.94, .06), (-.05, -.95, .10), (.02, -.97, .10), (.06, -1.0, .02), (.3, -1.3, .018)], 4)
    t.add(tube(trap, .016, 10), "plastic_white", (0, 1))
    for z in (.62, 1.18):  # coil headers through collars
        t.add(tone(lathe([(.062, 0), (.062, .02), (.045, .022), (.045, .16), (0, .16)], 20, flat=.5).moved((.95, .815, z), BACK), "foam"), K, (0, 1, 2))
    t.add(box((2.10, -.55, .45), (2.32, .55, 1.45), .01), "galvanised", hit=True)
    t.add(box((2.12, -.58, .42), (2.16, .58, 1.48), .004), "galvanised", (0, 1))
    return t.finish()


def chiller(b):
    """Air-cooled chiller, 4.8 x 2.2 x 2.3 m: coil banks in a V, six fans under guards, compressors, pipes to -X, control panel."""
    t = Thing(b, errors=(.0012, .004, .012, .03), distances=(0, 8, 28, 90), dirt=grime(1.1, .4))
    for y in (-1.0, 1.0):
        t.add(bar((-2.4, y, .10), (2.4, y, .10), .12, .18, .005), "galvanised", (0, 1, 2, 3), hit=True)
        t.add(bar((-2.4, y, .95), (2.4, y, .95), .06, .10, .004), "enamel_white", (0, 1, 2))
    for x in (-2.35, -.8, .8, 2.35):
        for y in (-1.0, 1.0):
            t.add(bar((x, y, .18), (x, y, 2.10), .08, .08, .005, up=(1, 0, 0)), "enamel_white", (0, 1, 2), hit=True)
    for x in (-1.6, 0, 1.6):
        for sg in (1, -1):
            top, foot = np.array([x, sg * .98, 2.08]), np.array([x, sg * .27, 1.00])
            up = unit(top - foot)
            side = np.array([-sg * 1.0, 0, 0])
            nrm = unit(np.cross(side, up))
            R = np.stack([side, up, nrm], 1)
            L = np.linalg.norm(top - foot)
            for q in (-1, 1):  # two pictures side by side keep the fins at scale
                t.add(picture_quad("coil", .72, L, .012).moved((top + foot) / 2 + side * q * .36, R), K, (0, 1, 2, 3), dirt=1.3)
            t.add(tone(box((-.73, -L / 2, -.05), (.73, L / 2, .008)).moved((top + foot) / 2, R), "wire"), K, (0, 1), ao=.3)
        t.add(box((x - .74, -.27, .97), (x + .74, .27, 1.0)), "galvanised", (0, 1))
    deck = s.cut(s.box((0, 0, 2140), (4800, 2100, 120), 10), *(s.cyl((x * 1000, y * 1000, 2000), (x * 1000, y * 1000, 2300), 432, 1) for x in (-1.6, 0, 1.6) for y in (-.5, .5)), r=3)
    k = mesh(deck, (-2405, -1055, 2075), (2405, 1055, 2205), 22, 1.0, bend=1.0)
    t.add(k, "enamel_white", (0, 1))
    t.add(box((-2.4, -1.05, 2.08), (2.4, 1.05, 2.20), .01), "enamel_white", (2, 3))
    t.hit(box((-2.4, -1.05, 2.08), (2.4, 1.05, 2.24)), "enamel_white", 0)
    for x in (-1.6, 0, 1.6):
        for y in (-.5, .5):
            t.add(lathe([(.440, 2.20), (.440, 2.30), (.456, 2.312), (.456, 2.320), (.424, 2.320), (.424, 2.20)], 36, flat=.4).moved((x, y, 0)), "galvanised", (0, 1, 2))
            put_fan(t, (x, y, 2.318), .41, 1, R=TOP, near=(0,), far=(1, 2, 3))
    for x in (-1.45, .55):  # screw compressors with their oil separators
        body = s.join(s.cyl((x * 1000, -180, 480), (x * 1000 + 850, -180, 480), 175, 40), s.cyl((x * 1000 + 200, -180, 480), (x * 1000 + 480, -180, 480), 215, 20), s.cyl((x * 1000 + 30, 260, 460), (x * 1000 + 950, 260, 460), 150, 60), s.box((x * 1000 + 620, -180, 660), (190, 170, 120), 16), r=14)
        t.add(mesh(body, (x * 1000 - 20, -420, 240), (x * 1000 + 1000, 430, 740), 16, 1.5), "paint_colour", (0, 1, 2))
    for y in (-.45, .45):
        p = curve([(-1.6, y, .42), (-2.55, y, .42), (-2.70, y, .38), (-2.76, y, .28), (-2.76, y, .02)], 6)
        t.add(tone(tube(p, .070, 16), "foam"), K, (0, 1, 2))
        for x in (-2.48,):
            t.add(tone(lathe([(.071, x), (.115, x), (.115, x + .035), (.071, x + .035)], 20, axis="x", flat=.4).moved((0, y, .42)), "steel"), K, (0, 1))
    t.add(box((1.92, -.96, .19), (2.42, .96, 2.06), .012), "enamel_white", (0, 1, 2, 3), hit=True)
    for y0, y1 in ((-.92, -.02), (.02, .92)):
        k = box((2.42, y0, .24), (2.44, y1, 2.0), .006)
        t.add(k, "enamel_white", (0, 1))
        t.add(tone(box((2.44, y1 - .10, 1.0), (2.47, y1 - .06, 1.16), .006), "black"), K, (0, 1))
    t.add(picture_quad("warning", .12, .11, .001).moved((2.4405, -.45, 1.7), RIGHT), K, (0, 1), ao=1.0)
    t.add(picture_quad("rating", .20, .133, .001).moved((2.4405, .45, 1.7), RIGHT), K, (0, 1), ao=1.0)
    return t.finish()


def pv_panel(b):
    """Module on a ballasted tray, tilted 12 degrees: frame, glass over cut-corner cells, junction box and leads behind."""
    t = Thing(b, errors=(.0004, .002, .006, .02), distances=(0, 7, 24, 80), dirt=grime(.8, .1))
    R = s.rot("x", 12)
    at = np.array([0, 0, .32])
    for lo, hi in (((-.86, -.56, -.018), (.86, -.528, .019)), ((-.86, .528, -.018), (.86, .56, .019)), ((-.86, -.528, -.018), (-.828, .528, .019)), ((.828, -.528, -.018), (.86, .528, .019))):
        t.add(box(lo, hi, .002).moved(at, R), "aluminium_brushed", (0, 1, 2))
    t.add(picture_quad("cell", 1.664, 1.064, .015).moved(at, R), K, ao=1.0, dirt=.3)
    t.add(tone(box((-.83, -.53, .008), (.83, .53, .012)).moved(at, R), "label"), K, (0, 1))
    t.hit(box((-.86, -.56, -.018), (.86, .56, .019)).moved(at, R), "solar_glass", 0)
    t.add(tone(box((-.06, .34, -.025), (.06, .46, .008), .006).moved(at, R), "black"), K, (0, 1))
    for sg in (1, -1):
        t.add(tone(tube(curve([(sg * .05, .40, .37), (sg * .25, .42, .28), (sg * .6, .5, .10), (sg * 1.0, .55, .03)], 5), .0035, 5), "wire"), K, (0,))
        t.add(bar((sg * .6, -.60, .015), (sg * .6, .62, .015), .06, .03, .003), "aluminium_brushed", (0, 1, 2))
        t.add(bar((sg * .6, .52, .03), (sg * .6, .52, .42), .04, .04, .003, up=(1, 0, 0)), "aluminium_brushed", (0, 1, 2))
        t.add(bar((sg * .6, -.52, .03), (sg * .6, -.52, .20), .04, .04, .003, up=(1, 0, 0)), "aluminium_brushed", (0, 1, 2))
        t.add(box((sg * .6 - .26, .16, .032), (sg * .6 + .26, .40, .092), .008), "concrete_raw", (0, 1, 2), hit=True)
    return t.finish()


def tank_steel(b):
    """Pressed stainless tank on an angle frame: ribs, lid with a clip, drain, feed, level tube."""
    t = Thing(b, errors=(.0006, .003, .010, .03), distances=(0, 9, 30, 90), dirt=grime(.9, .3))
    for x in (-.45, .45):
        for y in (-.45, .45):
            for lo, hi in (((x - .025, y - .025, 0), (x + .025, y - .020, .90)), ((x - .025, y - .025, 0), (x - .020, y + .025, .90))):
                t.add(box(lo, hi), "galvanised", (0, 1))
            t.add(box((x - .022, y - .022, 0), (x + .022, y + .022, .90)), "galvanised", (2, 3))
            t.hit(box((x - .025, y - .025, 0), (x + .025, y + .025, .90)), "galvanised", 0)
            t.add(box((x - .06, y - .06, 0), (x + .06, y + .06, .008), .001), "galvanised", (0, 1))
        t.add(bar((x, -.47, .88), (x, .47, .88), .05, .05, .003), "galvanised", (0, 1, 2))
        t.add(bar((x, -.45, .12), (x, .45, .82), .03, .005), "galvanised", (0, 1, 2))
    for y in (-.45, .45):
        t.add(bar((-.47, y, .88), (.47, y, .88), .05, .05, .003), "galvanised", (0, 1, 2))
        t.add(bar((-.45, y, .82), (.45, y, .12), .03, .005), "galvanised", (0, 1))
    prof = [(0, .910), (.40, .915), (.52, .925), (.553, .96), (.555, 1.06)]
    for i in range(5):
        z = 1.09 + i * .235
        prof += [(.555, z), (.561, z + .012), (.576, z + .030), (.576, z + .042), (.561, z + .060), (.555, z + .072)]
    prof += [(.555, 2.26), (.548, 2.30), (.50, 2.345), (.30, 2.41), (.21, 2.425)]
    k = lathe(prof, 60, flat=.95)
    t.add(k, "aluminium_brushed", bend=.25, rate=.7, hit=True)
    lid = lathe([(.21, 2.42), (.225, 2.425), (.228, 2.455), (.215, 2.465), (.06, 2.485), (.055, 2.51), (0, 2.512)], 36, flat=.8)
    t.add(lid, "aluminium_brushed", bend=.3, hit=True)
    pipe = curve([(.30, 0, .92), (.30, 0, .66), (.33, 0, .62), (.68, 0, .62), (.72, 0, .58), (.72, 0, .07), (.76, 0, .03), (1.0, 0, .03)], 4)
    t.add(tube(pipe, .017, 10), "galvanised", (0, 1, 2))
    t.add(tone(lathe([(0, 0), (.026, 0), (.026, .06), (0, .06)], 12, axis="x").moved((.45, 0, .62)), "brass"), K, (0, 1))
    t.add(tone(bar((.48, 0, .645), (.48, .09, .655), .016, .004, .001), "blue"), K, (0, 1))
    feed = curve([(-.54, .10, 2.12), (-.66, .10, 2.12), (-.70, .10, 2.06), (-.70, .10, .05)], 4)
    t.add(tube(feed, .013, 10), "plastic_white", (0, 1, 2))
    return t.finish()


# --- small outlets ----------------------------------------------------------------------------------------------------------------------
def chimney_pot(b, tall=.38):
    """Terracotta pot bedded in a fillet of mortar, sooted inside."""
    t = Thing(b, errors=(.0004, .002, .006, .02), distances=(0, 6, 18, 55), dirt=grime(1.4, .06))
    r = [(.128, .012), (.122, .035), (.106, .055), (.100, .09), (.096, tall - .09), (.100, tall - .075), (.118, tall - .06), (.122, tall - .045), (.122, tall - .012), (.114, tall), (.100, tall), (.094, tall - .02), (.090, tall - .16)]
    t.add(lathe(r, 32, flat=.85), "terracotta", rate=.7, hit=True)
    t.add(tone(lathe([(.095, tall - .15), (0, tall - .15)], 14), "black"), K, (0, 1, 2))
    a, q = np.meshgrid(np.linspace(0, 2 * np.pi, 21), np.linspace(0, 1, 3), indexing="xy")
    P = np.stack([(.125 + q * .07 * (1 + .2 * np.sin(a * 3))) * np.cos(a), (.125 + q * .07 * (1 + .2 * np.sin(a * 3))) * np.sin(a), .045 * (1 - q) ** 1.5 + .001], -1)
    k = grid(P, uv=P[..., :2])
    t.add(k if k.N[:, 2].mean() > 0 else k.flipped(), "concrete_raw", (0, 1, 2))
    return t.finish()


def cowl(b, r=.08, h=.55, hat=.155):
    """Flue with a storm collar and a conical hat on three straps."""
    t = Thing(b, errors=(.0004, .002, .006, .02), distances=(0, 6, 18, 55), dirt=grime(1.0, .1))
    t.add(lathe([(r * 2.1, 0), (r * 2.05, .006), (r * 1.25, .045), (r * 1.06, .065), (r * 1.06, .085), (r, .088)], 28, flat=.7), "galvanised", (0, 1, 2))
    t.add(lathe([(r, .02), (r, h), (r * .95, h), (r * .95, h - .2)], 26, flat=.4), "galvanised", hit=True)
    t.add(lathe([(r * 1.02, h * .52), (r * 1.05, h * .52 + .004), (r * 1.05, h * .52 + .012), (r * 1.02, h * .52 + .016)], 26), "galvanised", (0, 1))
    t.add(tone(lathe([(r * .95, h - .18), (0, h - .18)], 14), "black"), K, (0, 1))
    for i in range(3):
        a = i * 2.094 + .3
        c = np.array([np.cos(a), np.sin(a), 0])
        t.add(bar(c * r * 1.03 + (0, 0, h - .08), c * r * 1.25 + (0, 0, h + .055), .018, .002, up=c), "galvanised", (0, 1))
        bolt(t, c * r * 1.04 + (0, 0, h - .06), np.stack([np.cross((0, 0, 1.0), c), (0, 0, 1.0), c], 1), .004)
    t.add(lathe([(0, h + .046), (hat * .97, h + .040), (hat, h + .036), (hat * 1.01, h + .044), (hat * .5, h + .100), (.012, h + .152), (0, h + .156)], 30, flat=.6), "galvanised", hit=True)
    return t.finish()


def turbine_vent(b):
    """Wind-driven globe of curved vanes on a flashed neck."""
    t = Thing(b, errors=(.0004, .0025, .008, .02), distances=(0, 6, 18, 55), dirt=grime(1.0, .1))
    t.add(lathe([(.25, 0), (.245, .006), (.175, .05), (.160, .075), (.157, .28), (.162, .283), (.162, .305), (.15, .308)], 32, flat=.6), "galvanised", hit=True)
    v = np.linspace(0, 1, 8)
    rr, zz = .148 + .092 * np.sin(np.pi * v) ** .8, .315 + .30 * v
    for i in range(20):
        a0 = i * np.pi / 10
        w = np.linspace(0, 1, 3)
        P = np.stack([np.stack([(rr + .012 * np.sin(np.pi * q)) * np.cos(a0 + .38 * q + .35 * v), (rr + .012 * np.sin(np.pi * q)) * np.sin(a0 + .38 * q + .35 * v), zz], -1) for q in w], 1)
        k = grid(P)
        k = k if (k.N * P.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else k.flipped()
        t.add(k, "aluminium_brushed", (0, 1), rate=.6)
        t.add(k.pushed(-.0008).flipped(), "aluminium_brushed", (0,), rate=.6, ao=.4)
    t.add(tone(lathe([(.10, .31), (.17, .40), (.19, .46), (.17, .54), (.10, .61)], 16), "black"), K, (0, 1), ao=.3)
    t.add(lathe([(r_, z_) for r_, z_ in zip(rr, zz)], 14, flat=1), "aluminium_brushed", (2, 3))
    t.add(lathe([(.150, .610), (.152, .616), (.140, .626), (.05, .642), (.045, .652), (0, .654)], 26, flat=.8), "aluminium_brushed", (0, 1, 2))
    t.hit(lathe([(.15, .3), (.24, .46), (.15, .62), (0, .64)], 10), "aluminium_brushed", 0)
    return t.finish()


def lamp_bulkhead(b):
    """Oval bulkhead lamp: cast body, ribbed glass, wire guard, conduit from above. Back at y = 0, base at z = 0."""
    t = Thing(b, errors=(.0003, .0015, .005, .015), distances=(0, 4, 13, 40), dirt=lambda P, N, ao: .2 + .5 * (1 - ao), ground=False)
    c = np.array([0, 0, .09])
    E = np.diag([1.0, 1.0, 1.5])
    t.add(lathe([(.068, 0), (.068, .030), (.062, .036), (.055, .036)], 32, flat=.5).moved(c, E @ FRONT), "steel_painted_dark", (0, 1, 2))
    lens = lathe([(.057, .032), (.056, .050), (.046, .068), (.026, .078), (0, .080)], 28, flat=1).moved(c, E @ FRONT)
    t.add(tone(lens, "ceramic"), K, ao=.95, dirt=.6)
    for i in (-1, 0, 1):
        a = np.linspace(-1.5, 1.5, 9)
        t.add(tone(tube(np.stack([np.full(9, i * .028), -.036 - .050 * np.cos(a) * (1 - .10 * abs(i)), .09 + .088 * np.sin(a) * (1 - .12 * abs(i))], 1), .0022, 5), "wire"), K, (0, 1), rate=.4)
    a = np.linspace(-1.45, 1.45, 9)
    t.add(tone(tube(np.stack([.058 * np.sin(a), -.036 - .052 * np.cos(a), 0 * a + .09], 1), .0022, 5), "wire"), K, (0, 1), rate=.4)
    t.add(tube([(0, -.012, .18), (0, -.012, .34)], .009, 8), "plastic_white", (0, 1))
    t.add(lathe([(.012, .185), (.014, .187), (.014, .205), (.012, .207)], 12).moved((0, -.012, 0)), "plastic_white", (0,))
    return t.finish()


def switch_box(b):
    """Isolator on a strut post beside a machine: grey box, yellow handle, glands, cables into conduit."""
    t = Thing(b, errors=(.0003, .0015, .005, .015), distances=(0, 5, 16, 45), dirt=grime(1.0))
    strut = s.cut(s.box((0, 0, 500), (41, 41, 1000), 2), s.box((0, -8, 500), (36, 38, 1100), 1), *(s.box((0, 20, z), (14, 20, 28), 6) for z in range(60, 1000, 50)))
    t.add(mesh(strut, (-22, -22, -1), (22, 22, 1001), 5, .5), "galvanised", (0,))
    t.add(box((-.02, -.02, 0), (.02, .02, 1.0), .002), "galvanised", (1, 2, 3))
    t.hit(box((-.02, -.02, 0), (.02, .02, 1.0)), "galvanised", 0)
    t.add(box((-.07, -.07, 0), (.07, .07, .008), .002), "galvanised", (0, 1))
    t.add(tone(box((-.10, -.125, .60), (.10, -.022, .88), .012), "grey"), K, hit=True)
    t.add(tone(box((-.094, -.133, .606), (.094, -.120, .874), .008), "grey"), K, (0, 1))
    t.add(tone(lathe([(.038, 0), (.038, .010), (.032, .014), (0, .014)], 24).moved((0, -.133, .76), FRONT), "yellow"), K, (0, 1))
    t.add(tone(bar((-.026, -.152, .734), (.026, -.152, .786), .016, .020, .004, up=(0, 1, 0)), "yellow"), K, (0, 1))
    t.add(picture_quad("warning", .045, .041, .001).moved((0, -.1335, .655), FRONT), K, (0, 1), ao=1.0)
    for x, e in ((-.045, (-.05, -.075, .01)), (.045, (.55, -.12, .012))):
        t.add(tone(lathe([(.014, .572), (.016, .575), (.016, .598), (.012, .602)], 12).moved((x, -.075, 0)), "black"), K, (0, 1))
        t.add(tone(tube(curve([(x, -.075, .585), (x, -.078, .30), (x * 1.1, -.085, .06), e], 5), .008, 8), "wire"), K, (0, 1))
    return t.finish()


def roof_drain(b):
    """Outlet with a cast grate, dished in its patch of felt, leaves caught on the windward side."""
    t = Thing(b, errors=(.0003, .0015, .005, .012), distances=(0, 4, 12, 30), dirt=lambda P, N, ao: np.clip(.45 + .5 * (1 - ao), 0, 1))
    t.add(lathe([(.225, .003), (.20, .009), (.13, .010), (.11, .004)], 30, flat=1), "bitumen_mineral", (0, 1, 2, 3))
    t.add(tone(lathe([(.11, .003), (0, .003)], 18), "black"), K, (0, 1, 2), ao=.3)
    for i in range(12):
        a = i * np.pi / 6
        c = np.array([np.cos(a), np.sin(a)])
        t.add(tube([(*c * .108, .006), (*c * .104, .045), (*c * .080, .078), (*c * .022, .092)], .0052, 6), "rust", (0, 1), rate=.6)
    t.add(lathe([(.026, .084), (.026, .098), (0, .100)], 12), "rust", (0, 1))
    r = np.linspace(0, 2 * np.pi, 25)
    t.add(tube(np.stack([.108 * np.cos(r), .108 * np.sin(r), 0 * r + .009], 1), .007, 6, caps=False), "rust", (0, 1, 2), rate=.6)
    from .leaves import blade, pictured, seat, twin
    rng = np.random.default_rng(3)
    for i in range(9):
        a = rng.normal(2.2, .7)
        p = np.array([np.cos(a), np.sin(a), 0]) * rng.uniform(.10, .18) + (0, 0, rng.uniform(.012, .05))
        t.add(seat(twin(pictured(blade("plane_dry", rng.uniform(.03, .06), rng, coarse=True, curl=1.6), "plane_dry")), p, rng.normal(size=3) * (1, 1, .2), (0, 0, 1)), "sheet_leaf", (0, 1), rate=1)
    return t.finish()
