"""The Directorate's service pistol, model 09: steel slide, nylon frame, outside hammer. Fictional, drawn from how such things are built.

Millimetres in the shapes. +Y towards the muzzle, Z up, +X right. The origin is the middle of the grip, in the closed hand.
"""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit import mesh
from ..kit.mesh import Model, solid
from ..kit.paint import base, brass, dust, grime, label, over, phosphate, plain, polymer, scratches, steel, text_mask, tone, worn

BORE = 46.0       # height of the bore line
RAKE = 16.0       # the grip leans back by this many degrees
SLIDE = (-54.0, 124.0)
STROKE = 0.046


def engraved(shape, text, mm, at, face="BarlowCondensed-SemiBold", side=1, depth=.22, spacing=None):
    """Lettering rolled into a flank. `at` is (y, z) of its centre, side +1 right or -1 left."""
    mask, px = text_mask(text, face, mm)
    f = s.image(mask, px)
    # Read from the right, a line runs towards the muzzle; read from the left, towards the hammer.
    u = (lambda p: p[:, 1] - at[0]) if side > 0 else (lambda p: at[0] - p[:, 1])
    tool = lambda p: np.maximum(f(u(p), p[:, 2] - at[1]), 2 - side * p[:, 0])
    return s.groove(shape, tool, depth, .05)


def serrations(y0, n, z0, z1, pitch=3.3, lean=12):
    """Slanted cuts for the fingers, both flanks."""
    one = s.move(s.box((0, 0, 0), (60, 1.75, 60), .3), (0, 0, 0), s.rot("x", lean))
    k = s.repeat(one, "y", pitch, 0, n - 1)
    return s.meet(s.move(k, (0, y0, (z0 + z1) / 2)), s.box((0, y0 + pitch * (n - 1) / 2, (z0 + z1) / 2), (60, pitch * n + 40, z1 - z0), 1.2))


def slide():
    y0, y1 = SLIDE
    # Section seen from behind: flat flanks, broad bevels, a narrow top.
    body = s.prism([(30.5, -12.8), (30.5, 12.8), (48.5, 12.8, 1.6), (55.6, 7.6, 1.8), (57.0, 0), (55.6, -7.6, 1.8), (48.5, -12.8, 1.6)], "y", y0, y1, .45)
    # The nose narrows for the holster; a relief cut runs back along each flank.
    nose = s.mirror(s.plane((12.8, y1 - 9, 40), (.95, .42, 0)))
    body = s.meet(body, nose, s.plane((0, y1 - 5, 57), (0, .5, .8)), r=.6)
    relief = s.mirror(s.side([(68, 26), (y1 + 9, 26), (y1 + 9, 37.6), (74, 37.6)], 11.3, 30, .3, 2.0))
    body = s.cut(body, relief, r=.35)
    body = s.groove(body, serrations(y0 + 8, 9, 31.5, 50.5), .75, .22)
    body = s.groove(body, serrations(y1 - 34, 6, 39.5, 50.5), .65, .22)
    # Ejection port, breech, barrel way, spring way.
    port = s.box((9, 43.5, 58), (22, 38, 27.5), 1.4)
    port = s.join(port, s.box((2, 43.5, 62), (14, 38, 26), 1.2))
    body = s.cut(body, port, r=.35)
    way = s.join(s.cyl((0, 23.5, BORE), (0, y1 + 4, BORE), 7.35, .1), s.box((0, 43.5, BORE - 3), (17.2, 39.5, 22), .5), s.cyl((0, 40, 35.2), (0, y1 + 4, 35.2), 5.4, .1), s.box((0, 34, 27), (18.4, 200, 12), .4))
    body = s.cut(body, way, r=.2)
    # Extractor, firing pin block, rear plate with the pin.
    body = s.groove(body, s.cut(s.box((13, 12.5, 46.2), (12, 28, 6.4), .8), s.box((13, 12.5, 46.2), (13, 26.8, 5.2), .5)), .7, .08)
    body = s.cut(body, s.cyl((0, y0 - 2, BORE), (0, y0 + 1.2, BORE), 4.6, .2), r=.2)
    body = s.join(body, s.cyl((0, y0 - .2, BORE), (0, y0 + 3, BORE), 1.6, .3))
    # Hammer slot and dovetails.
    body = s.cut(body, s.box((0, y0, 33), (9.2, 9, 26), .6), r=.3)
    for y in (y0 + 12, y1 - 7.5):
        body = s.cut(body, s.box((0, y, 57.6), (40, 7.6, 3.2), .15), r=.15)
    body = engraved(body, "DIREÇÃO DO INTERIOR", 3.1, (55, 47.2), side=-1)
    body = engraved(body, "M/09   9 mm   ALVAR", 2.5, (55, 42.2), side=-1)
    return engraved(body, "DI 20417", 3.0, (78, 44.6), side=1)


def sights():
    y0, y1 = SLIDE
    rear = s.prism([(y0 + 6.6, 56.2), (y0 + 17.6, 56.2), (y0 + 17.0, 59), (y0 + 9.4, 63.0), (y0 + 6.6, 63.0)], "x", -11, 11, .35)
    rear = s.cut(rear, s.box((0, y0 + 10, 62.2), (3.7, 40, 6.6), .15), r=.12)
    rear = s.groove(rear, s.repeat(s.box((0, 0, 0), (40, 40, .32), .05), "z", .8, 72, 79), .12, .05)
    front = s.prism([(y1 - 13.6, 56.2), (y1 - 2.6, 56.2), (y1 - 4.2, 59.5), (y1 - 6.6, 62.8), (y1 - 9.4, 62.8)], "x", -1.75, 1.75, .3)
    dots = s.join(*[s.cyl((x, y0 + 6.2, 60.1), (x, y0 + 7.4, 60.1), 1.15, .15) for x in (4.6, -4.6)])
    return s.join(rear, front), dots, s.cyl((0, y1 - 11.6, 60.6), (0, y1 - 9.0, 60.6), 1.05, .15)


def barrel():
    b = s.join(s.cyl((0, 24, BORE), (0, 127.2, BORE), 6.75, .8), s.box((0, 43.4, BORE + 1.6), (15.6, 38.6, 18.4), .7), s.box((0, 47, 36), (9, 26, 14), 1), r=.6)
    b = s.meet(b, s.cyl((0, 0, BORE), (0, 200, BORE), 10.6, .1), r=.6)
    b = s.cut(b, s.cyl((0, 62, BORE), (0, 140, BORE), 4.55, .1), s.cone((0, 125.6, BORE), (0, 129, BORE), 4.4, 6.0, .05), s.cyl((0, 20, BORE), (0, 63, BORE), 4.95, .1), s.prism([(24, BORE - 5), (30, BORE - 5), (22, 28)], "x", -4.6, 4.6, .2), r=.15)
    return b


def grip_outline():
    # Side view, from the tang clockwise: back strap with a palm swell, flared butt, front strap, up to the guard.
    return [(-64, 30.5, 2), (-66.5, 27.5, 2.5), (-57, 21, 7), (-46.5, 9, 12), (-47.5, -12, 26), (-56, -44, 26), (-61, -62, 8), (-60.5, -66.5, 2.5), (-16.5, -72.5, 3), (-13.5, -66, 5), (-5, -34, 40), (5.5, 2, 9), (9.5, 10, 4), (16, 30.5, 1)]


def frame():
    g = s.prism([(y, z, r) for y, z, r in grip_outline()], "x", -14.6, 14.6, 8.5)
    core = s.prism([(y, z, r) for y, z, r in grip_outline()], "x", -13.2, 13.2, 3.0)
    grip = s.join(s.meet(g, s.half("z", 12)), s.meet(core, s.half("z", 9, 1)), r=6)
    dust_cover = s.side([(-50, 14), (118, 17), (119, 30.5), (-60, 30.5)], -12.6, 12.6, 1.2, 2.5)
    # Trigger guard: squared in front, undercut where the middle finger sits.
    outer = s.side([(4, 17), (66, 17), (66.5, 6, 5), (62, -9.5, 7), (52, -14.2, 7), (16, -13.4, 9), (5, -2, 9)], -5.8, 5.8, 1.7)
    inner = s.side([(9.4, 40), (60.6, 40), (60.6, 6, 4), (57.4, -6.6, 6), (49, -10.0, 7), (17.5, -9.3, 8), (10.6, 0, 9), (12.6, 14.5, 3)], -30, 30, .2)
    window = s.meet(inner, s.half("z", 15.8))
    f = s.join(grip, dust_cover, outer, r=2.4)
    f = s.cut(f, window, r=1.0)
    # Checkered pads on the guard's face and the straps, stipple panels on the flanks come from the paint.
    f = s.groove(f, s.meet(s.repeat(s.box((0, 0, 0), (60, 60, .7), .1), "z", 1.5, -42, 1), s.side([(-21, -62), (-6, -62), (14, 0), (1, 0)], -7.5, 7.5, .3)), .45, .12)
    f = s.groove(f, s.meet(s.repeat(s.box((0, 0, 0), (60, 60, .7), .1), "z", 1.5, -40, 6), s.side([(-70, -58), (-56, -58), (-43, -8), (-43, 5), (-60, 5)], -7.5, 7.5, .3)), .45, .12)
    # Seam of the exchangeable back strap.
    f = s.groove(f, s.side([(-43.2, 17), (-37.4, 6), (-38.8, -14), (-47.4, -46), (-52.6, -68), (-52.0, -68), (-46.8, -46), (-38.2, -14), (-36.8, 6), (-42.6, 17)], -40, 40, .1), .35, .08)
    # Rail: three cross slots under the dust cover.
    f = s.cut(f, s.mirror(s.box((13, 93, 21.4), (5.4, 60, 3.2), .3)), r=.25)
    for y in (76, 88, 100):
        f = s.cut(f, s.box((0, y, 15.5), (40, 5.2, 5.0), .4), r=.3)
    # Thumb shelf, magazine catch well, slots for the levers, well for the magazine.
    f = s.cut(f, s.mirror(s.ellipsoid((19.5, 4, 4), (6.8, 13, 9.5))), r=1.2)
    f = s.cut(f, s.mirror(s.box((14.5, 1, 26.5), (3.6, 47, 6.6), .8)), r=.4)
    a = np.radians(RAKE)
    well = s.move(s.box((0, 0, -30), (22.6, 34.4, 110), 1.6), (0, -21.5, -5), s.rot("x", -RAKE))
    f = s.cut(f, well, r=.9)
    # Channel for the slide and hammer.
    f = s.cut(f, s.box((0, 26, 34.0), (19.0, 196, 15.5), .4), s.box((0, -52, 32), (8.6, 22, 22), .6), s.box((0, 26, 17.6), (13, 26, 22), .8), s.cyl((0, 40, 35.2), (0, 140, 35.2), 5.6, .1), r=.35)
    f = s.cut(f, s.cyl((-30, -57.5, -58), (30, -57.5, -58), 2.3, .3), r=.4)                     # lanyard hole
    f = s.groove(f, s.box((0, 47, 25.4), (60, 11.4, 5.4), .8), .5, .15)
    return f


def pins():
    p = [s.cyl((-14.2, y, z), (14.2, y, z), r, .35) for y, z, r in ((29.5, 21.5, 2.0), (-46, 21.8, 2.4), (8, 24.6, 1.7))]
    return s.join(*p)


def trigger():
    t = s.side([(26, 25, 2), (33.5, 25, 2), (34.0, 15, 6), (30.2, 5, 9), (32.6, -5.6, 5), (31.0, -7.6, 1.2), (28.6, -6.4, 1), (25.6, 2, 10), (26.2, 14, 6)], -4.0, 4.0, 1.5)
    face = s.groove(t, s.join(*[s.box((x, 34, 4), (.8, 30, 14), .2) for x in (-2, 0, 2)]), .25, .1)
    return face


def hammer():
    h = s.side([(-49.8, 18), (-42.4, 18), (-42.4, 27), (-47.0, 39.5, 3), (-52, 43.5, 1.5), (-58.8, 46.4, 2.2), (-62.0, 44.6, 2.0), (-60.6, 40.6, 2.0), (-55.0, 36.6, 5), (-51.0, 29, 5)], -3.9, 3.9, 1.0)
    ribs = s.repeat(s.move(s.box((0, 0, 0), (20, .7, 14), .1), (0, 0, 0), s.rot("x", 22)), "y", 1.5, -41, -38)
    h = s.groove(h, s.meet(ribs, s.half("z", 41.5, 1)), .4, .1)
    return s.cut(h, s.cyl((-9, -53.4, 38.6), (9, -53.4, 38.6), 1.9, .2), r=.4)


def levers():
    """Left: slide stop, safety, magazine catch. Right: the safety's twin."""
    stop = s.side([(-3, 24.8, 1), (24, 23.6, 1.5), (24, 28.4, 1.5), (8, 29.6, 2), (4, 31.6, 1), (-3, 31.8, 1)], -16.2, -12.4, .55)
    stop = s.groove(stop, s.repeat(s.box((0, 0, 30), (60, .6, 8), .1), "y", 1.4, -1, 3), .3, .08)
    safe = lambda sg: s.join(s.side([(-49, 18, 3.4), (-42, 17.8, 3.4), (-34, 26.4, 1.6), (-24, 27.6, 1.8), (-24.4, 31.0, 1.4), (-37, 31.0, 2), (-46, 25.6, 4)], *sorted((sg * 13.0, sg * 15.8)), .7), s.cyl((sg * 12, -45.4, 21.8), (sg * 16.4, -45.4, 21.8), 4.0, .6), r=.5)
    grooves = s.repeat(s.box((0, 0, 29.4), (60, .6, 6), .1), "y", 1.4, -23, -18)
    catch = s.join(s.meet(s.cyl((-17.0, 2.6, 4.2), (-9, 2.6, 4.2), 5.0, .7), s.box((0, 2.6, 4.2), (60, 10, 8.4), 1)), r=.2)
    catch = s.groove(catch, s.repeat(s.box((-17, 0, 4), (4, .6, 12), .1), "y", 1.5, 0, 4), .35, .08)
    return stop, [s.groove(safe(sg), grooves, .3, .08) for sg in (-1, 1)], catch


CART = 29.7


def cartridge(whole=True):
    """9 mm case along +Y from its rim at the origin."""
    case = [(0, 0), (4.6, 0), (4.96, .35), (4.96, 1.15), (4.2, 1.5), (4.2, 2.3), (4.95, 3.3), (4.82, 19.1), (4.4, 19.15), (4.4, 4), (0, 4)]
    c = s.cut(s.lathe(case, (0, 0, 0), (0, 1, 0), .06), s.cut(s.cyl((0, -1, 0), (0, .25, 0), 2.45, .05), s.cyl((0, -1, 0), (0, 1, 0), 2.2, .05)), r=.05)
    tip = s.lathe([(0, 14), (4.45, 14), (4.45, 20), (4.1, 23.2), (3.1, 26.6), (1.7, 28.9), (0, CART)], (0, 0, 0), (0, 1, 0), .1)
    return c, tip if whole else None


def magazine():
    R = s.rot("x", -RAKE)
    body = s.cut(s.box((0, 0, -18.5), (21.6, 33.0, 97), 2.6), s.box((0, 1, 20), (18.6, 29.6, 60), 2), r=.3)
    body = s.join(body, s.mirror(s.capsule((10.2, -9, 0), (10.2, -9, -58), 1.3)), r=1)
    holes = s.join(*[s.cyl((-30, -8, -12 - i * 12), (30, -8, -12 - i * 12), 1.7, .1) for i in range(5)])
    body = s.cut(body, holes, s.box((-11, 13, 5), (6, 6, 8), .5), r=.25)
    foot = s.box((0, 3.2, -70.2), (28.0, 47.5, 7.4), 2.4)
    foot = s.cut(foot, s.cyl((0, -3, -78), (0, -3, -72.2), 2.6, .3), r=.4)
    lips = s.cut(s.box((0, 0, 28.5), (21.4, 32, 6), 2.4), s.box((0, 1, 28), (9.2, 60, 20), .5), s.cyl((-2.4, -60, 25.4), (-2.4, 60, 25.4), 5.2, .1), r=.25)
    place = dict(R=R, t=np.array([0, -21.5, -5]) / 1000)
    return s.join(body, lips), foot, place


def frame_paint(t):
    """Nylon with stippled flanks, greyed where the holster rubs, oily where the hand sits."""
    r = polymer((.030, .031, .033), .022, .58, .6, .42)(t)
    y, z = t.p[:, 1], t.p[:, 2]
    axis = -21 + np.tan(np.radians(RAKE)) * z
    panel = (np.abs(y - axis) < 14.5) & (z < 1) & (z > -60) & (np.abs(t.ln[:, 0]) > .55)
    edge = np.minimum(14.5 - np.abs(y - axis), np.minimum(1 - z, z + 60))
    m = smooth(0, .6, edge) * panel
    # Hexagonal grid of pyramids, each a little different where the mould is worn.
    u, v = y / 1.55, z / (1.55 * .866)
    row = np.floor(v)
    du, dv = u + .5 * np.mod(row, 2) - np.floor(u + .5 * np.mod(row, 2)) - .5, v - row - .5
    cone_ = np.clip(1 - np.hypot(du, dv * .866) / .48, 0, 1)
    r["height"] += m * (.42 * cone_ - .12)
    over(r, m * cone_ ** 2 * .7, (.062, .062, .064), .36)
    over(r, m * (1 - cone_) * .35, (.010, .010, .010), .8)
    hand = smooth(24, 4, np.hypot((y - axis) * .7, z + 18) * .55) * (np.abs(t.ln[:, 0]) > .4)
    r["rough"] -= .13 * hand
    hol = smooth(56, 100, y) * (np.abs(t.ln[:, 0]) > .7)
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 18.0, 1.0])
    return over(r, hol * smooth(.0, .6, q.noise(1.6, 3, 5)) * .5, (.085, .085, .086), .5)


def slide_paint(t):
    """Phosphate, thin on the bevels, bright on the port and the muzzle where leather has been at it for years."""
    r = phosphate((.085, .087, .090), .50, .50)(t)
    y, z = t.p[:, 1], t.p[:, 2]
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 22.0, 1.0])
    rub = (smooth(80, 122, y) * .9 + .25) * (np.abs(t.ln[:, 0]) > .5) * smooth(.12, .7, q.noise(1.3, 3, 71))
    over(r, rub * .55, (.27, .27, .268), .34)
    over(r, smooth(113, 124, y) * smooth(-.2, .5, t.noise(5, 4, 72)) * .6, (.36, .355, .35), .32)
    serr = ((y < -14) | ((y > 88) & (y < 112))) & (np.abs(t.ln[:, 0]) > .3)
    over(r, serr * np.clip(-t.edge, 0, 1) * .8, (.030, .027, .024), .8)
    return over(r, serr * np.clip(t.edge, 0, 1) * .5, (.40, .395, .385), .30)


def pistol():
    m = Model("pistol")
    mesh.coarse[0] = 1.9
    P = lambda f, lo, hi, mat, h=.42, e=.055, **kw: solid(f, lo, hi, mat, h=h, error=e, **kw)
    m.add("body", P(frame(), (-17, -69, -76), (17, 121, 33), "frame", e=.042, name="frame"), P(pins(), (-15, -50, 16), (15, 34, 30), "steel", e=.06, name="pins"))
    y0, y1 = SLIDE
    m.node("slide", pivot=(0, 0, 0), slide=[0, 0, 1], travel=STROKE)
    sg, dots, bead = sights()
    m.add("slide", P(slide(), (-14, y0 - 1, 29), (14, y1 + 1, 58.5), "slide", h=.36, e=.062, name="slide"), P(sg, (-12, y0 + 5, 55), (12, y1 - 1, 64), "sight", h=.3, e=.04, name="sights"),
          P(s.join(dots, bead), (-7, y0 + 5, 58), (7, y1 - 7, 63), "dot", h=.22, e=.04, name="dots"))
    m.node("barrel", pivot=(0, .046, BORE / 1000), axis=[1, 0, 0], range=[0, .035], slide=[0, 0, 1], travel=.0035)
    m.add("barrel", P(barrel(), (-9, 22, 27), (9, 129, 57), "barrel", name="barrel"))
    rod = s.join(s.cyl((0, 44, 35.2), (0, 122.6, 35.2), 3.0, .5), s.cyl((0, 119, 35.2), (0, 121.6, 35.2), 5.1, .5))
    spring = s.tube([(4.3 * np.cos(a), 46 + 72 * a / (2 * np.pi * 15), 35.2 + 4.3 * np.sin(a)) for a in np.linspace(0, 2 * np.pi * 15, 330)], .65)
    m.add("body", P(rod, (-6, 42, 29), (6, 124, 42), "steel", name="rod"), P(spring, (-6, 45, 29), (6, 119, 41), "steel", h=.5, e=.2, name="spring", levels=1, density=.6))
    m.node("trigger", pivot=(0, .0295, .0215), axis=[1, 0, 0], range=[0, .30])
    m.add("trigger", P(trigger(), (-5, 24, -9), (5, 36, 27), "trigger", h=.32, e=.04, name="trigger"))
    m.node("hammer", pivot=(0, -.046, .0218), axis=[1, 0, 0], range=[0, -.95])
    m.add("hammer", P(hammer(), (-5, -63, 17), (5, -41, 48), "small", h=.32, e=.04, name="hammer"))
    stop, safes, catch = levers()
    m.node("slide_stop", pivot=(-.0145, .022, .026), axis=[1, 0, 0], range=[0, .12])
    m.add("slide_stop", P(stop, (-17, -4, 22), (-12, 25, 33), "small", h=.3, e=.04, name="slide_stop"))
    m.node("safety", pivot=(0, -.0454, .0218), axis=[1, 0, 0], range=[0, -.38])
    for f, sd in zip(safes, (-1, 1)):
        m.add("safety", P(f, (min(sd * 11.5, sd * 17), -50, 16), (max(sd * 11.5, sd * 17), -23, 32), "small", h=.3, e=.04, name="safety"))
    m.node("magazine_catch", pivot=(-.013, .0026, .0042), slide=[1, 0, 0], travel=.002)
    m.add("magazine_catch", P(catch, (-18, -3, -2), (-8, 9, 11), "small", h=.3, e=.04, name="catch"))
    body, foot, place = magazine()
    a = np.radians(RAKE)
    m.node("magazine", pivot=(0, -.0215, -.005), slide=[0, -float(np.cos(a)), float(np.sin(a))], travel=.13)
    m.add("magazine", P(body, (-12, -18, -68), (12, 18, 32), "mag", e=.07, name="mag_body", **place), P(foot, (-15, -22, -75), (15, 29, -65), "frame", name="mag_foot", **place))
    c, tip = cartridge()
    mk = lambda node, at, R=None: m.add(node, P(c, (-6, -1, -6), (6, 20, 6), "brass", h=.26, e=.06, name="case", R=R, t=at), P(tip, (-6, 13, -6), (6, 30.5, 6), "copper", h=.26, e=.05, name="bullet", R=R, t=at))
    # Two rounds at the lips, one in the chamber. Each is a node of its own.
    up = s.rot("x", -RAKE) @ np.array([0, 0, 1.0])
    o = np.array([0, -.0215, -.005])
    m.node("round_top", "magazine", pivot=o + up * .0245 + [-.0024, -.0135, .003], extras="next round")
    mk("round_top", o + up * .0245 + [-.0024, -.0135, .003], s.rot("x", 4))
    m.node("round_second", "magazine", pivot=o + up * .0165 + [.0028, -.0140, .0025])
    mk("round_second", o + up * .0165 + [.0028, -.0140, .0025], s.rot("x", 2))
    m.node("round_chambered", pivot=(0, .0245, BORE / 1000))
    mk("round_chambered", np.array([0, 24.5, BORE]) / 1000)
    m.stamps.append(Stamp((0, 84, 16.6), (0, 0, -1), (0, 1, 0), depth=3, parts=["frame"], **label([("FAB. ARMAS DE ALVAR", "Inter", 600, 1.5, (0, 1.2)), ("DI 20417", "Inter", 700, 1.7, (0, -1.4))], (22, 6), px=30, ink=(.06, .06, .06))))
    m.paints = dict(frame=frame_paint, slide=slide_paint, sight=phosphate((.05, .05, .052), .25), dot=plain((.62, .64, .52), .45, 0, .2), barrel=steel((.42, .415, .40), .28, 1, .35), steel=steel((.40, .395, .385), .32), trigger=polymer((.028, .029, .031), .008, .46, .5, .6),
                    small=phosphate((.075, .076, .079), .62), mag=phosphate((.10, .10, .105), .5, .42), brass=brass(), copper=steel((.70, .36, .22), .26, None, .2))
    m.atlases = dict(pistol=dict(res=2048, reach=.014, edge_scale=.45, rays=8))
    m.errors = (.00016, .0006, .002)
    r = lambda y, z, x=0: [x / 1000, z / 1000, -y / 1000]
    m.extras = dict(lod=[.8, 2.5, 8], mass=.82, points=dict(
        muzzle=r(127.2, BORE), sight_rear=r(y0 + 7, 60.4), sight_front=r(y1 - 9, 60.6), port=r(44, 54, 9), eject_direction=[.86, .48, .17],
        grip=[0, 0, 0], palm=r(-44, -14), web=r(-50, 17), middle_finger=r(-1, -10), little_finger=r(-14, -52), trigger_finger=r(34, 6), finger_rest=r(52, 23, 13), thumb_right=r(8, 24, -14), thumb_left=r(30, 26, -14.5),
        support_palm=r(-20, -22, -15), support_index=r(24, -15), magazine_floor=r(-41, -75)), grip_axis=[0, float(np.cos(a)), float(np.sin(a))])
    return m


def case():
    """A fired case on its own, for the port, the floor and the ground."""
    m = Model("case")
    c, _ = cartridge(False)
    m.add("body", solid(s.move(c, (0, -9.6, 0)), (-6, -11, -6), (6, 11, 6), "brass", h=.2, error=.025, name="case"))
    m.paints = dict(brass=lambda t: over(brass()(t), smooth(7.5, 9.6, t.p[:, 1]) * smooth(-.3, .5, t.noise(2, 4, 9)) * .8, (.10, .075, .055), .6))
    m.atlases = dict(case=dict(res=256, reach=.004, edge_scale=.3, pad=2))
    m.errors = (.00008, .0003, .001)
    m.extras = dict(lod=[.5, 1.5, 5], mass=.004)
    return m


def holster():
    """Moulded duty holster on a belt paddle. The gun sits at the anchor `gun`."""
    m = Model("holster")
    f = s.offset(s.join(s.box((0, 40, 43), (30, 178, 34), 5), s.side([(8, 20), (70, 20), (68, -14, 8), (14, -15, 9)], -9, 9, 4), r=8), 3.2)
    cut = s.join(s.box((0, 40, 43), (30.6, 188, 34.6), 5), s.side([(-6, 24), (70, 24), (68, -13.6, 8), (14, -14.6, 9)], -9.4, 9.4, 4), r=8)
    body = s.cut(f, cut, s.half("y", -14), s.move(s.box((0, 0, 0), (80, 60, 80), 6), (0, -36, 62), s.rot("x", 24)), r=1.2)
    body = s.join(body, *[s.join(s.cyl((x, y, z), (x * 1.16, y, z), 5, .8)) for x, y, z in ((-18.6, 20, 58), (-18.6, 92, 58), (-18.6, 64, 5))], r=1.2)
    paddle = s.join(s.box((30, 34, 58), (4.5, 74, 92), 1.8), s.box((40, 34, 104), (24, 74, 4.5), 1.8), s.box((49.5, 34, 80), (4.5, 60, 50), 1.8), s.box((24, 34, 52), (12, 44, 40), 3), r=3)
    hood = s.join(s.tube([(18, -12, 50), (18, -46, 63), (0, -58, 67), (-18, -46, 63), (-18, -12, 50)], 3.4, 8), r=2)
    m.add("body", solid(body, (-26, -40, -26), (26, 136, 72), "shell", h=.8, error=.12, name="shell"), solid(paddle, (12, -8, 6), (56, 76, 110), "shell", h=.9, error=.14, name="paddle"))
    m.node("hood", pivot=(0, -.012, .050), axis=[1, 0, 0], range=[0, 1.2])
    m.add("hood", solid(hood, (-24, -64, 44), (24, -8, 73), "shell", h=.6, error=.09, name="hood"))
    m.node("gun", pivot=(0, 0, 0))
    m.paints = dict(shell=polymer((.026, .027, .028), .03, .50, .9, .45))
    m.atlases = dict(holster=dict(res=1024, reach=.02, edge_scale=.8))
    m.errors = (.0004, .0015, .005)
    m.extras = dict(lod=[1.5, 5, 14])
    return m
