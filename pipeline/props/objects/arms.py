"""What the Directorate carries: marksman's rifle, baton, cuffs, setfoam launcher and its canisters. Millimetres, +Y forward."""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, sheet, solid
from ..kit.paint import anodised, base, brass, dust, enamel, fabric, grime, label, over, phosphate, plain, polymer, rubber, scratches, steel, tone, worn

PALE = (.40, .385, .345)
UPZ = (0, 0, 1)


def chassis_paint(t):
    """Pale field paint brushed over anodised aluminium by its owner, gone at every edge."""
    r = enamel(PALE, .72, under=(.045, .046, .05), under_metal=0.0, primer=(.10, .10, .10), wear=.52, dirt=.8)(t)
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 12.0, 1.0])
    r["height"] += .025 * q.noise(1.2, 3, 5)
    tone(r, .06 * q.noise(1.6, 3, 6) + .06 * t.noise(40, 3, 7))
    over(r, smooth(.3, .8, t.noise(26, 4, 8)) * .35, (.27, .25, .215), .75)
    return over(r, worn(t, .40, 3.0, 37), (.50, .50, .49), .4, 1.0)


def rifle():
    """Bolt rifle in an aluminium chassis, 1.13 m. Origin: middle of the pistol grip. The bore lies 78 mm above it."""
    m = Model("rifle")
    mesh.coarse[0] = 2.0
    B = 78.0
    P = lambda f, lo, hi, mat, h=1.1, e=.1, **kw: solid(f, lo, hi, mat, h=h, error=e, **kw)
    barrel = s.join(s.cone((0, 70, B), (0, 300, B), 14.5, 11.6, 1), s.cone((0, 295, B), (0, 660, B), 11.6, 10.2, 1), r=8)
    barrel = s.cut(barrel, s.around(s.capsule((13.6, 330, 0), (12.6, 590, 0), 4.2), "y", 6, (0, 0, B)), r=.6)
    can_ = s.join(s.cyl((0, 640, B), (0, 838, B), 21.5, 2.5), s.cyl((0, 632, B), (0, 650, B), 17, 1.5), r=2)
    can_ = s.groove(s.cut(can_, s.cyl((0, 800, B), (0, 850, B), 5.2, .5), s.around(s.box((21.5, 648, 0), (5, 16, 4), 1), "y", 8, (0, 0, B)), r=.5), s.repeat(s.box((0, 0, B), (60, .9, 60), .1), "y", 30, 23, 27), .6, .2)
    m.add("body", P(barrel, (-18, 60, B - 18), (18, 668, B + 18), "steel_dark", name="barrel"), P(can_, (-24, 628, B - 24), (24, 842, B + 24), "can", name="suppressor"))
    # Receiver with the port on the right.
    rec = s.prism([(B - 17, -14, 3), (B - 17, 14, 3), (B + 4, 17.5, 4), (B + 19, 10, 5), (B + 19, -10, 5), (B + 4, -17.5, 4)], "y", -118, 96, 1.4)
    rec = s.cut(rec, s.cyl((0, -130, B), (0, 60, B), 9.6, .4), s.box((14, 12, B + 6), (22, 78, 17), 5), s.box((14, -72, B + 1), (22, 44, 11), 3), r=.8)
    m.add("body", P(rec, (-20, -122, B - 20), (20, 100, B + 22), "steel_dark", name="receiver"))
    m.node("bolt", pivot=(0, -.09, B / 1000), axis=[0, 0, 1], range=[0, 1.05], slide=[0, 0, 1], travel=.085)
    bolt = s.join(s.cyl((0, -136, B), (0, 52, B), 9.0, .8), s.cyl((0, -158, B), (0, -134, B), 12.5, 2.5), s.tube([(6, -84, B - 1), (30, -86, B - 6), (46, -92, B - 22), (54, -96, B - 34)], 5.2, 8), s.sphere((56, -97, B - 38), 11.5), r=2.5)
    m.add("bolt", P(bolt, (-14, -162, B - 52), (70, 56, B + 14), "bright", name="bolt"))
    # Chassis: forend with slots, magazine well, guard, grip, folding stock.
    fore = s.prism([(B - 44, -13, 4), (B - 44, 13, 4), (B - 20, 24, 5), (B + 4, 24, 4), (B + 12, 17, 3), (B + 12, -17, 3), (B + 4, -24, 4), (B - 20, -24, 5)], "y", 92, 470, 2)
    fore = s.cut(fore, s.box((0, 300, B + 14), (31, 500, 52), 10), s.mirror(s.repeat(s.box((22, 0, B - 9), (14, 34, 9), 4.2), "y", 50, 3, 8)), s.repeat(s.box((0, 0, B - 44), (9, 34, 14), 4.2), "y", 50, 3, 8), r=1)
    fore = s.meet(fore, s.mirror(s.plane((14, 462, B - 22), (.5, .8, -.4))), r=1.5)
    mid = s.join(s.side([(-120, B - 16, 2), (100, B - 16, 2), (104, B - 44, 5), (92, B - 58, 5), (56, B - 62, 4), (50, B - 92, 4), (4, B - 86, 4), (0, B - 52, 6), (-60, B - 48, 10), (-118, B - 36, 6)], -17, 17, 3), r=2)
    guard = s.cut(s.side([(4, B - 48), (-4, B - 88, 8), (-22, B - 95, 7), (-54, B - 93, 9), (-60, B - 48)], -6, 6, 2), s.side([(0, B - 40), (-9, B - 86, 6), (-24, B - 91, 6), (-50, B - 89, 7), (-54, B - 40)], -20, 20, .4), r=1)
    mid = s.cut(s.join(mid, guard, r=3), s.side([(-9, B - 20), (-9, B - 60, 3), (-52, B - 58, 3), (-52, B - 20)], -5, 5, .5), s.side([(8, B - 5), (8, B - 110), (48, B - 110), (48, B - 5)], -12.5, 12.5, 1), r=.8)
    grip = s.prism([(-52, 36, 4), (-20, 32, 8), (-24, 4, 16), (-36, -44, 8), (-40, -56, 5), (-82, -46, 6), (-74, -12, 24), (-62, 12, 10), (-74, 34, 8)][::1], "x", -15, 15, 9)
    grip = s.move(grip, (0, 40, 0))
    m.add("body", P(fore, (-28, 88, B - 48), (28, 474, B + 16), "chassis", h=1.6, name="forend"), P(mid, (-21, -124, B - 98), (21, 108, B - 12), "chassis", h=1.4, name="chassis"), P(grip, (-18, -50, -60), (18, 24, 42), "polymer", name="grip"))
    m.node("trigger", pivot=(0, -.030, (B - 52) / 1000), axis=[1, 0, 0], range=[0, .16])
    m.add("trigger", P(s.side([(-28, B - 48, 1.5), (-36, B - 48, 1.5), (-33, B - 64, 8), (-28, B - 80, 1.8), (-25, B - 79, 1.8), (-28.5, B - 64, 8)], -3.6, 3.6, 1.2), (-5, -38, B - 83), (5, -22, B - 45), "bright", h=.6, e=.06, name="trigger"))
    m.node("stock", pivot=(-.017, -.124, (B - 26) / 1000), axis=[0, 1, 0], range=[0, 3.0])
    stk = s.join(s.box((0, -132, B - 26), (30, 22, 40), 5), s.box((0, -232, B - 14), (24, 210, 26), 6), s.box((0, -270, B - 70), (22, 132, 18), 6), s.box((0, -326, B - 42), (26, 26, 118), 6), s.box((0, -212, B - 44), (20, 22, 60), 6), r=7)
    cheek = s.join(s.box((0, -236, B + 21), (36, 122, 20), 8), *[s.cyl((0, y, B - 4), (0, y, B + 18), 5, .8) for y in (-206, -266)], r=2)
    pad = s.groove(s.box((0, -346, B - 42), (34, 20, 128), 8), s.repeat(s.box((0, 0, 0), (60, 60, 2.4), .6), "z", 9, -1, 10), 1.6, .5)
    m.add("stock", P(stk, (-18, -342, B - 104), (18, -118, B + 4), "chassis", h=1.8, name="stock"), P(cheek, (-20, -300, B - 8), (20, -172, B + 34), "polymer", h=1.3, name="cheek"), P(pad, (-19, -360, B - 110), (19, -332, B + 26), "rubber", h=1.3, name="butt"))
    m.node("magazine", pivot=(0, .028, (B - 90) / 1000), slide=[0, -1, 0], travel=.11)
    mag = s.groove(s.join(s.side([(9, B - 30), (47, B - 30), (51, B - 146), (14, B - 150)], -11.6, 11.6, 2), s.side([(10, B - 141), (54, B - 137), (55, B - 151), (11, B - 155)], -13.4, 13.4, 2.4), r=1), s.repeat(s.move(s.box((0, 30, 0), (60, 26, 1.6), .5), (0, 0, 0)), "z", 9, -6, -2), .9, .3)
    m.add("magazine", P(mag, (-15, 6, B - 158), (15, 58, B - 26), "polymer", name="magazine"))
    # Rail, rings, scope.
    rail = s.cut(s.box((0, 30, B + 22), (21, 250, 9), 1.5), s.repeat(s.box((0, 0, B + 26.5), (40, 5, 6), .5), "y", 10, -9, 15), r=.4)
    S = B + 62.0
    ring = lambda y: s.join(s.cut(s.cyl((0, y - 11, S), (0, y + 11, S), 22.5, 1.5), s.cyl((0, y - 20, S), (0, y + 20, S), 16.9, .2)), s.box((0, y, B + 33), (26, 22, 22), 3), *[s.cyl((sg * 22, y + dy, S - 7), (sg * 22, y + dy, S + 7), 4.2, .7) for sg in (1, -1) for dy in (6, -6)], r=2)
    m.add("body", P(rail, (-12, -98, B + 16), (12, 158, B + 28), "anodised", name="rail"), *[P(ring(y), (-28, y - 13, B + 20), (28, y + 13, S + 26), "anodised", h=.9, e=.09, name="ring") for y in (-44, 74)])
    tube = s.lathe([(0, -168), (21, -168), (22, -166), (22, -118), (17, -100), (16.8, 116), (28.5, 176), (29.5, 178), (29.5, 256), (27.5, 258), (27, 250), (26, 246), (0, 246)], (0, 0, S), (0, 1, 0), .8)
    tube = s.cut(tube, s.cyl((0, -180, S), (0, -156, S), 17.6, .4), r=.5)
    tur = [s.join(s.cyl((0, 14, S + 8), (0, 14, S + 27), 13, 1), s.cut(s.cyl((0, 14, S + 25), (0, 14, S + 43), 16, 1.4), s.around(s.cyl((16.6, 14, S + 20), (16.6, 14, S + 50), 1.1, .2), "z", 30, (0, 14, 0)), r=.3), r=1.5), s.join(s.cyl((8, 14, S), (25, 14, S), 13, 1), s.cut(s.cyl((23, 14, S), (38, 14, S), 15, 1.4), s.around(s.cyl((20, 14 + 15.6, S), (45, 14 + 15.6, S), 1.1, .2), "x", 28, (0, 14, S)), r=.3), r=1.5), s.cyl((-8, 14, S), (-30, 14, S), 14, 1.6)]
    band = s.cut(s.cyl((0, -112, S), (0, -92, S), 20.5, 1), s.around(s.cyl((21, -114, 0), (21, -90, 0), 1.2, .2), "y", 34, (0, 0, S)), r=.3)
    m.add("body", P(s.join(tube, band, *tur, r=1), (-34, -172, S - 34), (42, 262, S + 48), "scope", h=1.2, e=.1, name="scope"))
    ang = np.linspace(0, 2 * np.pi, 33)[:-1]
    from shapely.geometry import Polygon
    disc = lambda y, r, bulge, sg: sheet(lambda p: (np.column_stack([p[:, 0], y + sg * bulge * (1 - (p ** 2).sum(1) / r ** 2), S / 1000 + p[:, 1]]), mesh.unit(np.column_stack([p[:, 0] * 2 * bulge / r ** 2, np.full(len(p), sg), p[:, 1] * 2 * bulge / r ** 2]))), Polygon(np.column_stack([np.cos(ang), np.sin(ang)]) * r), .008, "glass_lens")
    m.add("body", disc(.2475, .0262, .003, 1.0), disc(-.1565, .0174, .002, -1.0), P(s.cyl((0, 236, S), (0, 246.4, S), 26.2, .2), (-28, 234, S - 28), (28, 248, S + 28), "black", h=1.2, name="scope_depth"))
    # Bipod: two legs that fold forward, spring sleeves, rubber feet.
    Y = 430.0
    mount = s.join(s.box((0, Y, B - 50), (34, 40, 14), 3), s.cyl((-24, Y, B - 58), (24, Y, B - 58), 9, 1.5), r=3)
    m.add("body", P(mount, (-28, Y - 24, B - 70), (28, Y + 24, B - 40), "anodised", name="bipod_mount"))
    for sg, n in ((1, "r"), (-1, "l")):
        a = np.array([sg * 20, Y, B - 58]); d = np.array([sg * .42, .10, -.90]); d /= np.linalg.norm(d)
        m.node(f"bipod_{n}", pivot=a / 1000, axis=[1, 0, 0], range=[0, 1.45])
        leg = s.join(s.cyl(a, a + d * 128, 8.2, 1), s.cyl(a + d * 120, a + d * 210, 5.6, .8), s.cyl(a + d * 112, a + d * 130, 10.4, 1.2), s.sphere(a, 11), r=1.5)
        foot = s.join(s.sphere(a + d * 214, 9), s.cyl(a + d * 200, a + d * 212, 8, 1.5), r=2)
        lo, hi = np.minimum(a, a + d * 226) - 13, np.maximum(a, a + d * 226) + 13
        m.add(f"bipod_{n}", P(leg, lo, hi, "anodised", name="bipod_leg"), P(foot, a + d * 212 - 13, a + d * 212 + 13, "rubber", name="bipod_foot"))
    # Laser box on the left of the forend, cable to a switch under the thumb.
    L = np.array([-33.0, 360, B - 4])
    box = s.join(s.box(L, (17, 78, 30), 3.5), s.cyl(L + [0, 36, 5], L + [0, 45, 5], 7.4, 1), s.cyl(L + [0, 36, -8], L + [0, 42, -8], 4, .8), s.box(L + [5, 0, -20], (14, 40, 12), 2), s.cyl(L + [-7, -14, 3], L + [-11, -14, 3], 4.5, .7), r=1.5)
    box = s.cut(box, s.cyl(L + [0, 41, 5], L + [0, 50, 5], 5, .3), r=.4)
    m.add("body", P(box, L - [14, 42, 28], L + [14, 48, 18], "anodised", h=.8, e=.08, name="laser_box"), P(s.sphere(L + [0, 38.5, 5], 4.4), L + [-6, 33, -1], L + [6, 45, 11], "red#laser", h=.5, e=.05, name="laser_lens"),
          pipe(np.array([L + [0, -38, 0], L + [2, -70, -8], [-27, 230, B - 26], [-23, 150, B - 30], [-19, 90, B - 30], [-19, 40, B - 30]]) / 1000, .0021, "rubber", sides=6, bend=6, name="cable", levels=2), P(s.box((-19, 30, B - 30), (4, 34, 13), 1.4), (-23, 10, B - 40), (-15, 50, B - 20), "rubber", h=.8, e=.08, name="switch"))
    # Sling, hanging.
    sl = np.array([(-26, 455, B - 24), (-40, 400, B - 70), (-46, 260, B - 175), (-44, 90, B - 225), (-36, -90, B - 195), (-26, -230, B - 110), (-16, -300, B - 62)]) / 1000
    m.node("sling", pivot=sl[0])
    m.add("sling", mesh.ribbon(sl, .025, .0018, (.35, 0, 1.0), "webbing", bend=7, name="sling"))
    U = UPZ
    m.stamps += [Stamp((-17, 40, B - 28), (-1, 0, 0), U, depth=6, parts=["chassis"], **label([("DIREÇÃO DO INTERIOR", "BarlowCondensed-SemiBold", None, 5, (0, 4)), ("ATIRADOR  07", "BarlowCondensed-SemiBold", None, 5, (0, -4))], (60, 16), px=16, ink=(.05, .05, .05)), wear=.4),
                 Stamp((0, 14, S + 43), U, (0, 1, 0), depth=3, parts=["scope"], **label([("0", "Inter", 700, 3.4, (0, 10)), ("SOBE", "Inter", 600, 2, (0, 2))], (24, 26), px=16, ink=(.7, .7, .67)))]
    m.paints = dict(steel_dark=phosphate((.075, .077, .08), .42), can=phosphate((.060, .061, .064), .35, .62), bright=steel((.46, .455, .445), .3), chassis=chassis_paint, polymer=polymer((.036, .037, .036), .02, .6, .8, .5), rubber=rubber(), anodised=anodised(wear=.55), scope=anodised((.026, .027, .029), .46, .42), black=plain((.003, .003, .004), .6),
                    red=plain((.30, .01, .008), .08), webbing=fabric((.20, .19, .165), 1.2, (1, 2), .85, .12, .3))
    m.atlases = dict(rifle=dict(res=2048, reach=.04, edge_scale=.8, rays=8))
    m.errors = (.0006, .0024, .009)
    r = lambda x, y, z: [x / 1000, z / 1000, -y / 1000]
    m.extras = dict(lod=[1.6, 6, 20], mass=6.2, points=dict(muzzle=r(0, 838, B), scope_eye=r(0, -250, S), scope_front=r(0, 252, S), laser=r(-33, 402, B + 1), palm=r(0, -12, -8), trigger_finger=r(4, -28, B - 66), support=r(0, 330, B - 44), butt=r(0, -356, B - 42), foot_r=r(112, 453, B - 262), foot_l=r(-112, 453, B - 262), bolt_knob=r(56, -97, B - 38)))
    return m


def baton():
    """Friction-lock baton, 530 mm open, 210 mm closed. +Y towards the tip, origin in the middle of the grip."""
    m = Model("baton")
    mesh.coarse[0] = 1.5
    g = s.join(s.cyl((0, -72, 0), (0, 94, 0), 13.6, 2.5), s.cyl((0, -84, 0), (0, -70, 0), 14.6, 2), s.cone((0, 92, 0), (0, 104, 0), 13, 11, 1.5), r=1)
    rings = s.join(s.repeat(s.torus((0, 0, 0), "y", 14.2, 1.1), "y", 5.2, -13, 17))
    g = s.join(g, rings, r=.8)
    m.add("body", solid(g, (-18, -88, -18), (18, 107, 18), "rubber", h=.8, error=.1, name="grip"), solid(s.groove(s.cyl((0, -92, 0), (0, -82, 0), 13.2, 1.5), s.around(s.box((13, -87, 0), (4, 12, 1.4), .2), "y", 18), .5, .15), (-15, -94, -15), (15, -80, 15), "steel", h=.6, error=.07, name="cap"))
    m.node("tube_2", pivot=(0, 0, 0), slide=[0, 0, 1], travel=.158)
    m.node("tube_3", "tube_2", pivot=(0, 0, 0), slide=[0, 0, 1], travel=.158)
    m.add("body", solid(s.cone((0, 100, 0), (0, 124, 0), 10.6, 9.9, .8), (-12, 98, -12), (12, 126, 12), "steel", h=.7, error=.07, name="collar"))
    m.add("tube_2", solid(s.join(s.cyl((0, 104, 0), (0, 292, 0), 8.4, .6), s.cone((0, 284, 0), (0, 296, 0), 8.9, 8.3, .6), r=.5), (-10, 102, -10), (10, 298, 10), "steel", h=.7, error=.07, name="tube"))
    m.add("tube_3", solid(s.join(s.cyl((0, 270, 0), (0, 436, 0), 6.6, .6), s.lathe([(0, 430), (6.6, 430), (9.6, 434), (9.8, 443), (7.6, 448), (0, 449)], (0, 0, 0), (0, 1, 0), .6), r=.8), (-11, 268, -11), (11, 451, 11), "steel", h=.7, error=.07, name="tip"))
    m.paints = dict(rubber=rubber((.022, .022, .023), .72), steel=phosphate((.09, .092, .096), .58, .42))
    m.atlases = dict(baton=dict(res=1024, reach=.02, edge_scale=.6))
    m.errors = (.0004, .0015, .005)
    m.extras = dict(lod=[1, 4, 14], mass=.6, points=dict(palm=[0, 0, 0], tip=[0, 0, -.449]))
    return m


def cuffs():
    """Two bracelets on a chain. Single bows turn on their rivets. They lie in the XY plane; the origin is the middle of the chain."""
    m = Model("cuffs")
    mesh.coarse[0] = 1.4
    for sg, n in ((1, "r"), (-1, "l")):
        c = np.array([sg * 72.0, 6, 0])
        ang = lambda a, r: c + r * np.array([sg * np.cos(np.radians(a)), np.sin(np.radians(a)), 0])
        # Double strand: cheek plates left and right of the swinging bow.
        arc = [ang(a, 31) for a in np.linspace(82, 200, 16)]
        strand = s.join(*[s.tube([p + [0, 0, z] for p in arc], 3.0) for z in (4.6, -4.6)], r=.3)
        lock = s.prism([(ang(192, 40)[0], ang(192, 40)[1], 6), (ang(214, 52)[0], ang(214, 52)[1], 9), (ang(262, 47)[0], ang(262, 47)[1], 9), (ang(292, 40)[0], ang(292, 40)[1], 7), (ang(292, 27)[0], ang(292, 27)[1], 4), (ang(262, 26)[0], ang(262, 26)[1], 8), (ang(228, 26)[0], ang(228, 26)[1], 8), (ang(200, 27)[0], ang(200, 27)[1], 5)][::sg], "z", -7.2, 7.2, 1.2)
        slot = s.meet(s.join(*[s.sphere(ang(a, 32), 5.6) for a in np.linspace(260, 310, 14)]), s.box(c, (300, 300, 4.6), .3))
        key = s.join(s.cyl(ang(228, 38) + [0, 0, 5], ang(228, 38) + [0, 0, 12], 2.0, .2), s.box(ang(228, 38) + [2.6, 0, 8], (4, 1.6, 7), .2))
        body = s.cut(s.join(strand, lock, s.cyl(ang(84, 31) + [0, 0, -8], ang(84, 31) + [0, 0, 8], 5.4, 1.2), r=1.6), slot, key, r=.4)
        eye = ang(204, 50)
        body = s.join(body, s.move(s.torus((0, 0, 0), "z", 5.4, 1.9), eye), r=1.2)
        lo, hi = np.minimum(c - 58, c + 58), np.maximum(c - 58, c + 58)
        lo[2], hi[2] = -10, 10
        m.add("body", solid(body, lo, hi, "nickel", h=.7, error=.07, name="cheek"))
        piv = ang(84, 31)
        m.node(f"bow_{n}", pivot=piv / 1000, axis=[0, sg, 0], range=[0, 2.4])
        bow = s.meet(s.tube([ang(a, 31 + (.8 if a < 0 else 0)) for a in np.linspace(84, -92, 30)], 3.6), s.box(c, (300, 300, 4.0), .6), r=.6)
        teeth = s.join(*[s.prism([(ang(a, 33.4)[0], ang(a, 33.4)[1]), (ang(a - 4.2, 36.0)[0], ang(a - 4.2, 36.0)[1]), (ang(a - 5.4, 33.4)[0], ang(a - 5.4, 33.4)[1])][::sg], "z", -1.9, 1.9, .15) for a in np.linspace(-18, -86, 13)])
        m.add(f"bow_{n}", solid(s.join(bow, teeth), lo, hi, "nickel", h=.55, error=.06, name="bow"))
        m.stamps.append(Stamp(ang(222, 38) + [0, 3.4, 7.2], UPZ, (0, 1, 0), depth=1.6, parts=["cheek"], **label([("F.A.A.", "Inter", 700, 1.8, (0, 1.5)), ("DI 1183", "Inter", 600, 1.5, (0, -1.5))], (16, 8), px=30, ink=(.05, .05, .05), height=-.05)))
    link = lambda c, R: s.move(s.join(s.tube([(6.4 * np.cos(a) + (3 if np.cos(a) > 0 else -3), 4.6 * np.sin(a), 0) for a in np.linspace(0, 2 * np.pi, 33)], 1.7)), c, R)
    chain = s.join(link((11.5, -12.0, 0), s.rot("z", 18)), link((0, -13, 0), s.rot("x", 90)), link((-11.5, -12.0, 0), s.rot("z", -18)))
    m.add("body", solid(chain, (-26, -24, -9), (26, -2, 9), "nickel", h=.5, error=.05, name="chain"))
    m.paints = dict(nickel=steel((.62, .60, .56), .20, None, .45))
    m.atlases = dict(cuffs=dict(res=1024, reach=.012, edge_scale=.5))
    m.errors = (.0003, .001, .004)
    m.extras = dict(lod=[.7, 2.5, 8], mass=.3)
    return m


def canister_shape():
    """One round of setfoam, base at the origin, along +Y: can, crimp, soft nose that splits on impact."""
    body = s.join(s.cyl((0, 0, 0), (0, 84, 0), 28.0, 2.2), s.cyl((0, 0, 0), (0, 5, 0), 30.5, 1.2), s.cyl((0, 80, 0), (0, 90, 0), 28.8, 1.8), r=.8)
    body = s.groove(body, s.join(s.torus((0, 13, 0), "y", 28.4, 1.6), s.torus((0, 72, 0), "y", 28.4, 1.2)), 1.2, .5)
    body = s.cut(body, s.cyl((0, -3, 0), (0, 1.8, 0), 9, .4), r=.4)
    nose = s.meet(s.join(s.cyl((0, 86, 0), (0, 98, 0), 27.2, 1), s.meet(s.ellipsoid((0, 98, 0), (27.2, 31, 27.2)), s.half("y", 96, 1)), r=2), s.half("y", 86, 1), r=.8)
    nose = s.groove(nose, s.around(s.box((14, 116, 0), (40, 60, 1.2), .2), "y", 6), 1.4, .4)
    return body, nose


def can_paint(t):
    r = enamel((.56, .565, .55), .34, wear=.45, dirt=.5)(t)
    y = t.p[:, 1]
    over(r, (y > 60) & (y < 70), (.60, .30, .01), .36)
    return over(r, (y < 5.5) | (y > 80), (.52, .515, .50), .34, 1.0)


def canister():
    m = Model("canister")
    b, n = canister_shape()
    m.add("body", solid(b, (-32, -1, -32), (32, 92, 32), "can", h=1.2, error=.12, name="can"), solid(n, (-29, 85, -29), (29, 131, 29), "nose", h=1.2, error=.12, name="nose"))
    can_label(m, np.zeros(3), "can")
    m.paints = dict(can=can_paint, nose=polymer((.60, .34, .03), .02, .5, .9, .2))
    m.atlases = dict(canister=dict(res=1024, reach=.02, edge_scale=.8))
    m.errors = (.0005, .002, .007)
    m.extras = dict(lod=[1, 4, 14], mass=.38, points=dict(tip=[0, 0, -.129]))
    return m


def can_label(m, at, part, R=np.eye(3)):
    for sg in (1, -1):
        m.stamps.append(Stamp(at + R @ [sg * 28, 37, 0], R @ [sg, 0, 0], R @ [0, 1, 0], depth=16, facing=.25, parts=[part], **label([("ESPUMA DE PRESA", "BarlowCondensed-SemiBold", None, 5.2, (0, 13)), ("SETFOAM", "BarlowCondensed-SemiBold", None, 4.0, (0, 6)), ("Endurece em 3 s.", "Inter", 600, 2.2, (0, -1)), ("NÃO APONTAR A PESSOAS", "Inter", 700, 2.2, (0, -6)), ("DO NOT AIM AT PEOPLE", "Inter", 500, 1.9, (0, -10)), ("LOTE 4112-B", "Inter", 500, 1.9, (0, -15))], (40, 40), px=18, ink=(.03, .03, .035)), wear=.3))


def launcher():
    """Setfoam launcher: one 60 mm barrel that tips open, a shoulder stock, three rounds in a rack on its left. Origin: middle of the grip."""
    m = Model("launcher")
    mesh.coarse[0] = 2.2
    B = 72.0
    P = lambda f, lo, hi, mat, h=1.6, e=.14, **kw: solid(f, lo, hi, mat, h=h, error=e, **kw)
    m.node("barrel", pivot=(0, .098, (B - 44) / 1000), axis=[1, 0, 0], range=[0, -.62])
    bar = s.join(s.cyl((0, 26, B), (0, 330, B), 35, 1.5), s.cyl((0, 26, B), (0, 52, B), 38, 2), s.cyl((0, 316, B), (0, 334, B), 38.5, 2.5), s.box((0, 98, B - 40), (26, 44, 24), 5), r=3)
    bar = s.cut(bar, s.cyl((0, 10, B), (0, 350, B), 31.2, .3), s.cyl((-20, 98, B - 44), (20, 98, B - 44), 5, .3), r=.8)
    hand = s.meet(s.join(s.cyl((0, 150, B - 4), (0, 290, B - 4), 40, 6)), s.half("z", B - 6), r=3)
    hand = s.groove(hand, s.repeat(s.box((0, 0, B - 30), (120, 4, 60), 1.2), "y", 13, 13, 21), 2.2, .8)
    leaf = s.join(s.box((0, 300, B + 40), (16, 18, 10), 2), s.cut(s.box((0, 300, B + 56), (20, 3, 26), 1), s.box((0, 300, B + 57), (12, 10, 17), 1), r=.4), r=1)
    m.add("barrel", P(bar, (-42, 22, B - 56), (42, 338, B + 42), "alloy", name="barrel"), P(hand, (-44, 146, B - 48), (44, 294, B - 4), "polymer", name="handguard"), P(leaf, (-12, 288, B + 33), (12, 312, B + 72), "steel_dark", h=.9, e=.1, name="sight"))
    fr = s.join(s.side([(-108, B + 30, 8), (24, B + 40, 5), (24, B - 34, 4), (112, B - 34, 4), (112, B - 56, 6), (14, B - 58, 6), (-40, B - 46, 10), (-108, B - 34, 8)], -24, 24, 4), s.cyl((0, 2, B), (0, 25, B), 38, 3), r=6)
    guard = s.cut(s.side([(26, B - 50), (22, B - 92, 8), (-8, B - 96, 8), (-22, B - 90, 6), (-22, B - 46)], -7, 7, 2), s.side([(20, B - 40), (17, B - 88, 7), (-8, B - 91, 7), (-16, B - 87, 5), (-16, B - 40)], -20, 20, .4), r=1)
    grip = s.prism([(-60, 40, 4), (-22, 36, 8), (-26, 4, 16), (-38, -46, 8), (-42, -58, 5), (-86, -48, 6), (-78, -12, 24), (-66, 14, 10), (-78, 36, 8)], "x", -16, 16, 10)
    fr = s.join(fr, guard, r=3)
    m.add("body", P(fr, (-42, -112, B - 100), (42, 116, B + 44), "alloy", name="frame"), P(s.move(grip, (0, 38, 0)), (-19, -52, -62), (19, 24, 46), "polymer", name="grip"),
          P(s.side([(6, B - 46, 1.5), (-2, B - 46, 1.5), (1, B - 64, 8), (5, B - 80, 2), (8.5, B - 78, 2), (5.6, B - 64, 8)], -4.5, 4.5, 1.4), (-6, -5, B - 84), (6, 12, B - 42), "steel_dark", h=.8, e=.09, name="trigger"))
    m.node("latch", pivot=(0, .004, (B + 40) / 1000), axis=[0, 1, 0], range=[0, .6])
    m.add("latch", P(s.join(s.box((0, 0, B + 42), (20, 46, 9), 3), s.box((0, -20, B + 47), (30, 10, 9), 3), r=2), (-17, -28, B + 35), (17, 26, B + 54), "steel_dark", h=.9, e=.1, name="latch"))
    stk = s.join(s.capsule((0, -100, B + 8), (0, -290, B + 4), 13), s.capsule((0, -100, B - 18), (0, -300, B - 62), 9), s.box((0, -306, B - 28), (30, 20, 118), 7), r=5)
    m.add("body", P(stk, (-20, -322, B - 92), (20, -90, B + 34), "steel_dark", h=2, name="stock"), P(s.groove(s.box((0, -322, B - 28), (40, 22, 132), 9), s.repeat(s.box((0, 0, 0), (60, 60, 3), .8), "z", 10, -3, 10), 2, .6), (-23, -336, B - 98), (23, -308, B + 42), "rubber", h=1.8, name="butt"))
    rack = s.join(s.box((-44, -34, B), (6, 84, 112), 2), *[s.cut(s.cyl((-76, -52, B + dz), (-76, -28, B + dz), 34, 1.5), s.cyl((-76, -70, B + dz), (-76, 0, B + dz), 30.9, .4), s.box((-112, -40, B + dz), (36, 60, 46), 2), r=.8) for dz in (-34, 34)], r=2)
    m.add("body", P(rack, (-114, -84, B - 80), (-38, 24, B + 80), "polymer", h=2, name="rack"))
    b, n = canister_shape()
    for i, dz in enumerate((-34, 34)):
        at = np.array([-76, -72, B + dz])
        m.node(f"round_{i}", pivot=at / 1000)
        m.add(f"round_{i}", solid(b, (-32, -1, -32), (32, 92, 32), "can", h=1.2, error=.12, t=at / 1000, name="can"), solid(n, (-29, 85, -29), (29, 131, 29), "nose", h=1.2, error=.12, t=at / 1000, name="nose"))
        can_label(m, at, "can", np.eye(3))
    m.stamps += [Stamp((24, -40, B - 4), (1, 0, 0), UPZ, depth=8, parts=["frame"], **label([("DIREÇÃO DO INTERIOR", "BarlowCondensed-SemiBold", None, 7, (0, 7)), ("LANÇADOR 60 mm", "BarlowCondensed-SemiBold", None, 6, (0, -4))], (100, 28), px=12, ink=(.62, .62, .60)), wear=.4),
                 Stamp((36, 230, B + 8), (1, 0, .2), UPZ, depth=14, parts=["barrel"], **label([("SÓ ESPUMA  FOAM ONLY", "Inter", 700, 6, (0, 0))], (110, 14), px=10, ink=(.02, .02, .02), paper=(.66, .40, .02), corner=2), wear=.25)]
    m.paints = dict(alloy=anodised((.055, .058, .062), .46, .5), polymer=polymer((.032, .033, .034), .03, .58, .9, .45), steel_dark=phosphate((.08, .082, .086), .5), rubber=rubber(), can=can_paint, nose=polymer((.60, .34, .03), .02, .5, .9, .2))
    m.atlases = dict(launcher=dict(res=2048, reach=.05, edge_scale=1.0, rays=8))
    m.errors = (.0007, .003, .010)
    r = lambda x, y, z: [x / 1000, z / 1000, -y / 1000]
    m.extras = dict(lod=[1.6, 6, 20], mass=3.4, points=dict(muzzle=r(0, 334, B), palm=r(0, -14, -8), trigger_finger=r(5, 6, B - 66), support=r(0, 220, B - 44), butt=r(0, -333, B - 28)))
    return m
