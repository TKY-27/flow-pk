"""Two radios: the runner's own, old and municipal, and the one the Directorate wears on the chest."""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, solid
from ..kit.paint import anodised, base, dust, enamel, fabric, grime, label, leather, over, plain, polymer, rubber, screw_head, scratches, steel, tone, worn

INK = (.55, .55, .52)


def shell_paint(color, seed_wear=.5):
    """Black moulding gone grey at every corner from twenty years of pockets and desks."""
    inner = polymer(color, .020, .58, .62, .55)

    def f(t):
        r = inner(t)
        w = worn(t, seed_wear + .22, 3.4, 23)
        over(r, w * .75, np.array(color) * 2.6 + .018, .46)
        over(r, worn(t, seed_wear * .95, 1.6, 29) * .85, (.17, .168, .16), .52, height=-.03)
        q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 1.0, 9.0])
        over(r, smooth(.3, .75, q.noise(1.4, 3, 33)) * smooth(0, .6, t.noise(18, 3, 34)) * .45, (.12, .118, .112), .5)
        thumb = np.exp(-((np.hypot(t.p[:, 1] - 4, t.p[:, 2] - 18)) / 17) ** 2) * (t.ln[:, 0] < -.4)
        r["rough"] -= .16 * thumb
        return r
    return f


def radio():
    """The runner's radio. Key on the left flank under the thumb, lamp on top, clip behind. Front looks along +Y.

    Origin: middle of the case. 118 mm high without the aerial.
    """
    m = Model("radio")
    mesh.coarse[0] = 1.5
    case = s.prism([(-29, -17.5, 6), (29, -17.5, 6), (30, -6, 4), (30, 11, 4), (26, 17, 5), (-26, 17, 5), (-30, 11, 4), (-30, -6, 4)], "z", -59, 53, 2.6)
    case = s.join(case, s.box((0, -.6, 53), (56, 31, 12), 3.5), r=2)
    # Battery is a second box with a joint and side latches; the front carries a sunk face.
    case = s.groove(case, s.box((0, 0, -14.5), (90, 90, .9), .15), 1.0, .25)
    case = s.groove(case, s.meet(s.box((0, -14.6, -36), (90, 7, 42), 1)), .5, .2)
    case = s.cut(case, s.box((0, 19.2, 21), (47, 6, 54), 3.2), r=.7)
    # Speaker: slots behind a bridge, drawn as they are milled.
    slots = s.meet(s.repeat(s.box((0, 0, 0), (60, 60, 1.9), .8), "z", 3.6, -2, 9), s.box((0, 14, 13.5), (38, 5.5, 39), .5))
    case = s.cut(case, slots, r=.35)
    case = s.cut(case, s.mirror(s.box((31, 2, -36), (3, 14, 26), 1)), r=.6)
    case = s.join(case, s.mirror(s.repeat(s.box((29.6, 2, 0), (2.4, 11, 1.5), .5), "z", 3.4, -13, -8)), r=.4)
    # Recess and frame of the key, hole of the microphone, strap eye.
    case = s.cut(case, s.box((-31, 1, 21), (5.4, 19, 47), 3.4), r=.8)
    case = s.cut(case, s.cyl((14, 10, 43), (14, 30, 43), .9, .1), s.cyl((24, 0, 57), (36, 0, 49), 2.0, .4), r=.25)
    m.add("body", solid(case, (-33, -20, -61), (33, 20, 61), "shell", h=.55, error=.06, name="case"))
    # Key: rubber skin with a raised bar and a worn middle.
    key = s.box((-29.6, 1, 21), (4.6, 17.2, 45), 2.0)
    key = s.join(key, s.box((-31.8, 1, 24), (2.6, 9.6, 27), 1.2), r=1.3)
    key = s.groove(key, s.move(s.repeat(s.box((-33, 1, 0), (4, 12, .9), .3), "z", 2.6, -4, 4), (0, 0, 24)), .45, .2)
    m.node("key", pivot=(-.0295, .001, .021), slide=[1, 0, 0], travel=.002)
    m.add("key", solid(key, (-35, -9, -3), (-26, 11, 45), "key", h=.4, error=.045, name="key"))
    # Volume and channel knobs, lamp, aerial.
    knob = lambda x, h, r: s.join(s.cut(s.cone((x, -1, 58), (x, -1, 58 + h), r, r - .7, .8), s.around(s.cyl((x + r + .35, -1, 57), (x + r + .35, -1, 60 + h), .9, .2), "z", 16, (x, -1, 0)), r=.25), r=0)
    m.node("knob_volume", pivot=(.003, -.001, .058), axis=[0, 1, 0], range=[-2.4, 2.4])
    m.add("knob_volume", solid(s.cut(knob(3, 11.5, 6.6), s.box((3, 5.4, 70), (1.1, 6, 3), .2), r=.15), (-5, -9, 57), (11, 7, 71), "knob", h=.4, error=.05, name="knob"))
    m.node("knob_channel", pivot=(.0195, -.001, .058), axis=[0, 1, 0], range=[-2.4, 2.4])
    m.add("knob_channel", solid(s.cut(knob(19.5, 8.5, 5.4), s.box((19.5, 4, 66.5), (1.1, 6, 2), .2), r=.15), (13, -8, 57), (26, 6, 68), "knob", h=.4, error=.05, name="knob"))
    lens = s.join(s.meet(s.sphere((-9, 6.5, 57.2), 3.1), s.half("z", 57.5, 1)), s.cyl((-9, 6.5, 55), (-9, 6.5, 58), 2.9, .3), r=.3)
    m.add("body", solid(lens, (-13, 3, 54), (-5, 10, 61), "lens#light", h=.24, error=.03, name="light"),
          solid(s.cut(s.cyl((-9, 6.5, 57), (-9, 6.5, 59.8), 4.3, .5), s.cyl((-9, 6.5, 50), (-9, 6.5, 70), 3.1, .1), r=.2), (-14, 2, 56), (-4, 11, 60.5), "metal", h=.3, error=.04, name="light_ring"))
    ant = s.join(s.cyl((-20, -1, 56), (-20, -1, 63), 6.6, .8), s.around(s.cyl((-13.5, -1, 57), (-13.5, -1, 62.6), .5, .1), "z", 18, (-20, -1, 0)), r=.15)
    whip = s.join(s.cone((-20, -1, 62), (-20, -1, 82), 5.4, 4.1, .8), s.cone((-20, -1, 80), (-20.6, -1.4, 131), 4.1, 3.3, 1.6), r=2)
    whip = s.groove(whip, s.repeat(s.box((-20, -1, 0), (20, 20, .8), .1), "z", 2.2, 30, 36), .4, .15)
    m.add("body", solid(ant, (-28, -9, 55), (-12, 7, 64), "metal", h=.4, error=.05, name="aerial_nut"), solid(whip, (-28, -9, 60), (-12, 7, 133), "rubber", h=.5, error=.06, name="aerial"))
    # Sprung steel clip on the back, bent by use.
    clip = s.side([(-17, 44), (-24.6, 41.5, 2), (-26.4, 30, 20), (-23.2, -8, 8), (-25.2, -15, 1.0), (-24.0, -15.6, .6), (-21.9, -8, 6), (-25.0, 30, 20), (-23.4, 40, 1.4), (-17, 42.4)], -9.5, 9.5, .35)
    clip = s.cut(clip, s.box((0, -25, 16), (9, 12, 24), 4), r=.2)
    boss = s.join(s.box((0, -17.8, 39), (24, 3, 16), 1), s.cyl((6, -18, 39), (6, -20.4, 39), 2.8, .4), s.cyl((-6, -18, 39), (-6, -20.4, 39), 2.8, .4), r=.4)
    m.add("body", solid(clip, (-10, -29, -17), (10, -15, 46), "metal", h=.4, error=.05, name="clip"), solid(boss, (-13, -22, 30), (13, -15, 48), "metal", h=.4, error=.05, name="clip_boss"))
    # Wrist cord, frayed, tied by somebody.
    p = [(.030, 0, .052), (.036, .003, .046), (.039, .009, .020), (.036, .014, -.012), (.033, .010, -.040), (.036, .004, -.046), (.040, .003, -.030), (.041, .002, .012), (.0365, -.002, .042), (.030, 0, .054)]
    m.node("cord", pivot=(.030, 0, .053))
    m.add("cord", pipe(p, .0011, "cord", sides=7, bend=6, name="cord"))
    # Print: municipal property tag, channel scale, a strip of tape with a name on it.
    F, U = (0, 1, 0), (0, 0, 1)
    m.stamps += [
        Stamp((0, 13, 43.5), F, U, depth=8, parts=["case"], **label([("ALCOM  P-4", "Inter", 700, 2.6, (0, 0))], (30, 5), px=30, ink=INK), wear=.5),
        Stamp((0, 17, -37), F, U, depth=4, parts=["case"], **label([("CÂMARA MUNICIPAL DE ALVAR", "Inter", 700, 1.9, (0, 7.2)), ("INSPEÇÃO DE OBRAS", "Inter", 600, 2.1, (0, 3.0)), ("N.º 0388", "CourierPrime-Regular", None, 3.6, (0, -3.0)), ("PROPERTY OF THE CITY", "Inter", 500, 1.3, (0, -8.0))], (40, 21), px=30, ink=(.03, .03, .03), paper=(.42, .41, .38), corner=1.2, border=.8), wear=.55),
        Stamp((3, -1, 58.6), U, (0, -1, 0), depth=2.5, parts=["case"], **label([("VOL", "Inter", 600, 1.5, (0, -9.6))], (16, 24), px=30, ink=INK)),
        Stamp((-9, 13.2, 56), (0, .8, .6), (0, -.6, .8), depth=4, parts=["case"], **label([("TX", "Inter", 700, 1.7, (0, 0))], (6, 3), px=30, ink=INK)),
        Stamp((20, 8.0, 58.4), U, (0, -1, 0), depth=2.5, parts=["case"], **label([("1  2  3  4", "Inter", 600, 1.6, (0, 0))], (16, 3), px=30, ink=INK))]
    for i, (x, z) in enumerate(((-22.5, -55), (22.5, -55), (-22.5, 49), (22.5, 49))):
        m.stamps.append(Stamp((x, 17.2, z), F, U, depth=5, parts=["case"], **screw_head(3.6, 30, "cross", i)))
    for i, x in enumerate((6, -6)):
        m.stamps.append(Stamp((x, -20.4, 39), (0, -1, 0), U, depth=1.5, parts=["clip_boss"], **screw_head(4.4, 26, "slot", i)))

    def key_paint(t):
        r = rubber((.030, .030, .031), .74, .15)(t)
        mid = np.exp(-(((t.p[:, 2] - 25) / 11) ** 2 + ((t.p[:, 1] - 1) / 5) ** 2)) * (t.ln[:, 0] < -.5)
        over(r, mid * .8, (.060, .060, .061), .34)
        return over(r, worn(t, .45, 2.4) * .8, (.13, .128, .122), .55)

    m.paints = dict(shell=shell_paint((.028, .029, .030)), key=key_paint, knob=shell_paint((.024, .024, .025), .45), lens=plain((.35, .035, .015), .12, 0, .05), metal=steel((.46, .455, .44), .34, None, .4), rubber=rubber((.021, .021, .022), .7), cord=fabric((.045, .060, .10), .8, (0, 2), .85, .1, .3, .2))
    m.atlases = dict(radio=dict(res=2048, reach=.012, edge_scale=.5, rays=8))
    m.errors = (.0002, .0008, .003)
    m.extras = dict(lod=[.7, 2.2, 7], mass=.34, points=dict(key=[-.033, .024, -.001], lamp=[-.009, .060, -.0065], palm=[.012, -.010, .018], speaker=[0, .013, -.017], aerial_tip=[-.0206, .131, .0014]))
    return m


def bodyradio():
    """Directorate body radio: camera eye, speaker, one large key, a coiled lead to the belt set. Worn on the left strap, front along +Y."""
    m = Model("bodyradio")
    mesh.coarse[0] = 1.6
    c = s.prism([(-24, -11, 5), (24, -11, 5), (27, 0, 6), (23, 12, 6), (-23, 12, 6), (-27, 0, 6)], "z", -39, 39, 4)
    c = s.groove(c, s.box((0, 0, 9), (90, 90, .7), .1), .7, .2)
    holes = s.meet(s.repeat(s.repeat(s.cyl((0, 6, 0), (0, 20, 0), .95, .15), "x", 3.4, -4, 4), "z", 3.4, -8, -2), s.cyl((0, 0, -17), (0, 30, -17), 14.5, .1))
    c = s.cut(c, holes, r=.2)
    c = s.cut(c, s.cyl((0, 10.5, 25), (0, 20, 25), 8.6, .4), s.cyl((-17, 9, 26), (-17, 20, 26), 1.7, .2), r=.5)
    m.add("body", solid(c, (-29, -13, -41), (29, 14, 41), "shell", h=.5, error=.06, name="case"))
    ring = s.cut(s.cyl((0, 8, 25), (0, 14.2, 25), 8.2, .7), s.cone((0, 11.4, 25), (0, 16, 25), 4.6, 7.0, .1), r=.3)
    m.add("body", solid(ring, (-10, 7, 15), (10, 16, 35), "ring", h=.35, error=.045, name="ring"), solid(s.sphere((0, 5.0, 25), 7.2), (-8, 4, 17), (8, 13, 33), "eye", h=.4, error=.05, name="lens"),
          solid(s.sphere((-17, 10.4, 26), 1.8), (-20, 8, 23), (-14, 13, 29), "lens#light", h=.25, error=.03, name="light"))
    key = s.groove(s.box((-27.4, .5, -6), (4.4, 13, 34), 1.9), s.repeat(s.box((-29, 0, 0), (3, 30, .8), .2), "z", 2.4, -6, 1), .4, .15)
    m.node("key", pivot=(-.027, .0005, -.006), slide=[1, 0, 0], travel=.0016)
    m.add("key", solid(key, (-31, -7, -25), (-24, 8, 13), "rubber", h=.4, error=.05, name="key"))
    clip = s.join(s.box((0, -14.5, 6), (20, 2.2, 52), .8), s.box((0, -12, 28), (20, 5, 7), 1), r=1)
    m.add("body", solid(clip, (-12, -17, -22), (12, -8, 34), "metal", h=.5, error=.06, name="clip"))
    gland = s.cone((8, -1, -38), (8, -1, -50), 4.4, 2.6, .6)
    m.add("body", solid(gland, (2, -7, -52), (14, 5, -36), "rubber", h=.4, error=.06, name="gland"))
    n = 26 * 12
    t = np.linspace(0, 1, n)
    line = np.column_stack([.008 + .02 * t, -.004 - .012 * t, -.050 - .20 * t - .03 * np.sin(np.pi * t)])
    f = 2 * np.pi * 26 * t
    e = np.clip(np.minimum(t, 1 - t) * 12, 0, 1)[:, None]
    m.node("lead", pivot=(.008, -.001, -.050))
    m.add("lead", pipe(line + .0055 * e * np.column_stack([np.cos(f), np.sin(f), np.zeros(n)]), .0016, "rubber", sides=5, name="lead", levels=2))
    m.stamps += [Stamp((0, 12, 2.6), (0, 1, 0), (0, 0, 1), depth=4, parts=["case"], **label([("DIREÇÃO DO INTERIOR", "Inter", 700, 1.9, (0, 0))], (36, 4), px=30, ink=INK)),
                 Stamp((14, 11.6, 32), (.2, 1, 0), (0, 0, 1), depth=5, parts=["case"], **label([("GRAVA SOM E IMAGEM", "Inter", 600, 1.15, (0, .9)), ("RECORDING", "Inter", 500, 1.0, (0, -1.0))], (17, 5), px=34, ink=INK))]
    m.paints = dict(shell=shell_paint((.026, .028, .032), .38), ring=anodised(), eye=plain((.004, .005, .009), .05), lens=plain((.10, .30, .12), .12), rubber=rubber(), metal=steel((.40, .395, .385), .36))
    m.atlases = dict(bodyradio=dict(res=1024, reach=.010, edge_scale=.5))
    m.errors = (.0003, .0012, .004)
    m.extras = dict(lod=[.8, 3, 10], points=dict(key=[-.0296, -.006, -.0005]))
    return m
