"""The room inside: floor, linings, seats, belts and everything a crew leaves in it. The cockpit is in `cockpit.py`."""
from __future__ import annotations

import numpy as np
from shapely.geometry import Polygon

from textures.core import smooth

from ...kit import paint as pt
from ...kit import sdf as s
from ...kit.atlas import Stamp
from ...kit.mesh import Model, inset, patch, pipe, plate, polygon, ribbon, rounded, sheet, solid, turned, unit
from ...kit.paint import base, dust, enamel, fabric, grime, label, leather, over, plain, polymer, rubber, scratches, steel, tone, worn
from . import cockpit
from . import shape as k
from .hull import MIR, liner

IN = dict(atlas="gaivota_in")
BULK = -0.985    # face of the rear bulkhead
FRONT = 2.30


def wall_x(y, z, off=k.WALL):
    """Half width of the room at a height."""
    y, z = np.broadcast_arrays(np.asarray(y, float), np.asarray(z, float))
    p = np.column_stack([k.u_of(y.ravel()), k.g_of(y.ravel(), z.ravel())])
    return k.skin(p, -off)[0][:, 0].reshape(y.shape)


def part(shape, lo, hi, mat, h=3.0, error=.4, **kw):
    return solid(shape, lo, hi, mat, h=h, error=error, **IN, **kw)


def shell(m: Model):
    y = np.linspace(BULK, FRONT, 40)
    # Floor: honeycomb panels under a grey non-slip skin, seat rails let into it.
    x = wall_x(y, np.full(40, k.FLOOR)) + .004
    out = np.vstack([np.column_stack([x, y]), np.column_stack([-x, y])[::-1]])
    m.add("body", plate(polygon(out), .02, "floor", lip=.001, h=.14, t=(0, 0, k.FLOOR), name="floor", back=False, density=1.25, **IN))
    for x0 in (-.56, -.16, .16, .56):
        prof = s.box((0, 0, -3), (34, 1690, 8), 1.0)
        m.add("body", part(prof, (-18, -848, -8), (18, 848, 2), "track", h=3, error=.35, t=(x0, -.10, k.FLOOR + .0015), name="track", levels=2))
    # Sill of the sliding door: a worn step plate.
    for sg in (1, -1):
        ys = np.linspace(k.DOOR_Y[0] + .03, k.DOOR_Y[1] - .03, 16)
        o, i = wall_x(ys, np.full(16, k.FLOOR + .015), .004), wall_x(ys, np.full(16, k.FLOOR)) - .05
        q = polygon(np.vstack([np.column_stack([o, ys]), np.column_stack([i, ys])[::-1]]))
        p = plate(q, .012, "sill", lip=.004, h=.08, t=(0, 0, k.FLOOR + .010), name="sill", density=1.5, **IN)
        m.add("body", p if sg > 0 else p.moved(MIR))
    # Lining: side walls and roof follow the skin.
    room = k.strip(BULK, FRONT, z0=k.FLOOR - .03, g1=k.G)
    holes = k.shapely.unary_union([k.CREW.buffer(-.004), k.SLIDE.buffer(-.004), k.QUARTER.buffer(.012), k.SCREEN.buffer(.012), k.CHIN.buffer(.01)])
    head = k.strip(k.DOOR_Y[1] + .3, BULK, g0=float(k.g_of(0, 1.885)), g1=k.G)
    for sg in (1, -1):
        M = np.eye(3) if sg > 0 else MIR
        for region, mat, name in ((room.difference(holes).difference(head), "lining", "lining"), (head.intersection(room).difference(holes), "quilt", "headliner")):
            for q in k.polys(region):
                if q.area > .003:
                    p = liner(q, mat, k.WALL - (.006 if mat == "quilt" else 0), name=name)
                    m.add("body", p.moved(M) if sg < 0 else p)
        for w in (k.QUARTER, k.SCREEN, k.CHIN):
            p = patch(k.inner(k.WALL + .003), w.buffer(.018).difference(w), .07, "seal_in", lip=0, trim=.0015, depth=k.WALL - .001, metric=k.metric, flip=True, name="reveal", **IN)
            m.add("body", p.moved(M) if sg < 0 else p)
    # Rear bulkhead with its padding.
    z = np.linspace(k.FLOOR, 1.99, 24)
    zz = np.minimum(z, 1.985)
    w = np.maximum(wall_x(np.full(24, BULK), zz) - .002, .02)
    outline = np.vstack([np.column_stack([w, z]), np.column_stack([-w, z])[::-1]])
    R = np.array([[-1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]])  # local x, y to -X, Z; faces +Y
    m.add("body", plate(polygon(outline), .01, "quilt", lip=.002, h=.12, R=R, t=(0, BULK, 0), name="bulkhead", back=False, **IN))
    # Nose bulkhead closes the view past the pedals.
    y1 = FRONT
    z = np.linspace(k.FLOOR - .05, 1.10, 14)
    w = np.maximum(wall_x(np.full(14, y1), z), .02)
    m.add("body", plate(polygon(np.vstack([np.column_stack([-w, z]), np.column_stack([w, z])[::-1]])), .01, "lining", h=.12, R=np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]]), t=(0, y1, 0), name="nose_wall", back=False, **IN))
    # Door posts between crew and sliding doors, inside, with a grip on each.
    for sg, side in ((1, "r"), (-1, "l")):
        M = np.eye(3) if sg > 0 else MIR
        zs = np.linspace(k.FLOOR, 1.90, 16)
        c = np.column_stack([wall_x(np.full(16, 1.10), zs) - .012, np.full(16, 1.10), zs])
        post = pipe(c, .036, "lining", sides=10, caps=False, name="post", **IN)
        g = [(c[9][0] - .035, 1.10, 1.30), (c[9][0] - .085, 1.10, 1.335), (c[12][0] - .085, 1.10, 1.60), (c[13][0] - .030, 1.10, 1.64)]
        grip = pipe(g, .0145, "grip", sides=12, bend=6, name="grip", density=1.6, **IN)
        for p in (post, grip):
            m.add("body", p.moved(M) if sg < 0 else p)
        # Overhead rail along the door.
        ys = np.linspace(.86, -.36, 9)
        over_ = np.column_stack([wall_x(ys, np.full(9, 1.875)) - .055, ys, np.full(9, 1.865)])
        ends = np.vstack([over_[0] + [.02, .02, .055], over_, over_[-1] + [.02, -.02, .055]])
        q = pipe(ends, .013, "grip", sides=12, bend=3, name="grip_rail", density=1.6, **IN)
        m.add("body", q.moved(M) if sg < 0 else q)


def seat(back=720, wide=440, lean=11):
    """One crash seat facing +Y, in mm, origin on the floor under the middle of the cushion. Returns (part spec) list."""
    H = 330.0
    pan = s.join(s.box((0, 0, H - 6), (wide, 430, 34), 12), s.box((0, -205, H + 40), (wide, 26, 120), 10), r=16)
    cushion = s.box((0, 14, H + 46), (wide - 34, 412, 84), 36)
    cushion = s.join(cushion, *[s.capsule((x, -170, H + 72), (x, 190, H + 78), 30) for x in (wide / 2 - 52, -wide / 2 + 52)], r=34)
    cushion = s.warp(cushion, (0, -20, H + 95), (120, 130, 60), (0, 0, -16))
    seams = s.join(*[s.box((x, 0, H + 95), (3.0, 600, 90), .8) for x in (105, -105)], s.box((0, 122, H + 95), (214, 3.0, 90), .8))
    cushion = s.groove(cushion, seams, 5.0, 3.0)
    R = s.rot("x", lean)
    pad = s.join(s.box((0, 0, back / 2), (wide - 40, 66, back), 30), *[s.capsule((x, 22, 60), (x, 26, back - 120), 28) for x in (wide / 2 - 52, -wide / 2 + 52)], r=30)
    pad = s.groove(pad, s.join(*[s.box((x, 30, back / 2), (3.0, 60, back + 100), .8) for x in (100, -100)], *[s.box((0, 30, z), (203, 60, 3.0), .8) for z in (back * .30, back * .56, back * .80)]), 5.0, 3.0)
    head = s.box((0, 4, back + 78), (250, 74, 138), 32)
    stay = s.join(*[s.cyl((x, 0, back - 20), (x, 0, back + 40), 7, 1) for x in (62, -62)])
    frame = s.join(s.box((0, -48, back / 2 - 10), (wide - 26, 24, back - 30), 9), r=4)
    frame = s.cut(frame, s.repeat(s.box((0, 0, 0), (wide - 170, 60, 88), 16), "z", 150, 1, 4), r=3)
    up = lambda f: s.move(f, (0, -196, H + 26), R)
    # Back of the shell: a cloth pocket with charts in it, a net below, a grab strap on top.
    pocket = s.join(s.box((0, -78, back * .34), (wide - 120, 34, 250), 14), s.box((0, -84, back * .34 + 118), (wide - 104, 40, 20), 7), r=5)
    pocket = s.warp(pocket, (60, -96, back * .34 - 40), (90, 60, 80), (0, -14, 0))
    papers = s.join(s.move(s.box((0, 0, 0), (212, 9, 250), 1.5), (-34, -74, back * .34 + 86), s.rot("y", 4)), s.move(s.box((0, 0, 0), (150, 6, 212), 1), (62, -66, back * .34 + 112), s.rot("y", -7)))
    strap = s.tube([(-88, -58, back - 58), (-60, -92, back - 50), (60, -92, back - 50), (88, -58, back - 58)], 9, 6)
    leg = s.join(*[s.tube([(x, y0, 6), (x, y1, H - 14)], 13) for x in (wide / 2 - 46, -wide / 2 + 46) for y0, y1 in ((150, 120), (-150, 100))], *[s.box((x, 0, 9), (30, 390, 16), 4) for x in (wide / 2 - 46, -wide / 2 + 46)], r=6)
    leg = s.join(leg, *[s.join(s.cyl((x, y, 0), (x, y, 26), 15, 2), s.box((x, y + 24, 20), (12, 40, 8), 3), r=3) for x in (wide / 2 - 46, -wide / 2 + 46) for y in (150, -150)], r=2)
    w = wide / 2 + 14
    return [(pan, (-w, -240, H - 40), (w, 240, H + 120), "seat_shell", 5, .8, "pan"), (cushion, (-w, -220, H - 10), (w, 246, H + 140), "upholstery", 4, .7, "cushion"),
            (up(pad), (-w, -430, H - 40), (w, -60, H + back + 60), "upholstery", 4, .7, "backrest"), (s.join(up(head), up(stay)), (-160, -460, H + back - 80), (160, -240, H + back + 190), "upholstery", 4, .7, "headrest"),
            (up(frame), (-w, -420, H - 20), (w, -150, H + back + 40), "seat_shell", 5, .9, "seat_back"), (up(pocket), (-w, -440, H + 60), (w, -200, H + back - 80), "pocket", 4, .7, "pocket"), (up(papers), (-190, -420, H + 60), (190, -200, H + back), "chart", 3, .4, "charts"), (up(strap), (-120, -470, H + back - 160), (120, -240, H + back + 20), "vinyl", 3, .4, "grab"), (leg, (-w, -240, -4), (w, 240, H + 6), "seat_leg", 3.4, .5, "legs")]


def buckle():
    """Rotary release: body, turning cap, three tongues."""
    b = s.join(s.cyl((0, 0, 0), (0, 0, 17), 30, 3), s.box((0, -34, 7), (34, 40, 7), 2), s.box((-32, 24, 7), (40, 30, 7), 2), s.box((32, 24, 7), (40, 30, 7), 2), r=3)
    c = s.cut(s.cyl((0, 0, 17), (0, 0, 28), 26, 3), *[s.box((x, 0, 30), (8, 60, 14), 2) for x in (17, -17)], r=1.2)
    return s.join(b, c, r=1)


def harness(m: Model, node, at, back=720):
    """Four straps lying where the last person dropped them."""
    n = m.node(node, pivot=at)
    o = np.array(at)
    H, lean = .330, np.radians(11)
    top = lambda x, h, d=.050: o + [x, -.196 - np.sin(lean) * h + np.cos(lean) * d, H + .026 + np.cos(lean) * h + np.sin(lean) * d]
    b = o + [.030, .055, H + .107]
    for x, bend in ((.085, .035), (-.085, -.015)):
        p = [top(x * .9, .735, -.02), top(x, .715, .052), top(x + bend * .5, .45, .047), top(x + bend, .22, .050), o + [x * .9 + bend, -.115, H + .118], b + [x * .28, -.030, .006]]
        m.add(node, ribbon(p, .046, .0022, (1.0, 0, 0), "webbing", bend=4, name="strap", density=1.5, **IN))
        m.add(node, part(ADJUSTER, (-34, -4, -24), (34, 10, 24), "chrome", h=1.2, error=.2, R=s.rot("x", 101), t=top(x + bend * .8, .30, .0535), name="adjuster"))
    for sg in (1, -1):
        p = [o + [.232 * sg, -.150, H + .020], o + [.215 * sg, -.105, H + .105], o + [.150 * sg, -.030, H + .122], b + [.055 * sg, .012 * sg, .004]]
        m.add(node, ribbon(p, .046, .0022, (0, 1.0, .25), "webbing", bend=5, name="strap", density=1.5, **IN))
    m.add(node, part(buckle(), (-56, -58, -3), (56, 42, 31), "chrome", h=1.1, error=.18, R=s.rot("z", 24) @ s.rot("x", 6), t=b, name="buckle", density=1.6))
    return n


ADJUSTER = s.cut(s.box((0, 2, 0), (62, 5, 42), 1.8), s.box((0, 2, 9), (50, 20, 7), 1.5), s.box((0, 2, -9), (50, 20, 7), 1.5), r=.8)


def headset(m: Model, node, at, R):
    """Two green cups, a spring band, a boom microphone and a coiled lead."""
    cup = lambda sg: s.join(s.meet(s.ellipsoid((sg * 78, 0, 0), (30, 36, 48)), s.half("x", 104) if sg > 0 else s.half("x", -104, 1), r=4), s.cyl((sg * 60, 0, 0), (sg * 74, 0, 0), 40, 6), r=2)
    pad = lambda sg: s.move(s.torus((0, 0, 0), "x", 30, 10), (sg * 53, 0, 0))
    a = np.linspace(0, np.pi, 25)
    band = [(84 * np.cos(t), 0, 18 + 112 * np.sin(t)) for t in a]
    P = lambda f, lo, hi, mat, **kw: part(f, lo, hi, mat, h=1.7, error=.25, R=R, t=at, density=1.7, **kw)
    m.node(node, pivot=at)
    for sg in (1, -1):
        m.add(node, P(cup(sg), (sg * 82 - 28, -44, -54), (sg * 82 + 28, 44, 54), "cup", name="earcup"), P(pad(sg), (sg * 53 - 14, -44, -44), (sg * 53 + 14, 44, 44), "vinyl", name="earpad"))
    yoke = s.join(*[s.tube([(sg * 90, 0, -4), (sg * 95, 0, 22), (sg * 84, 0, 42)], 4) for sg in (1, -1)])
    m.add(node, P(yoke, (-104, -8, -12), (104, 8, 50), "chrome", name="yoke"))
    w = lambda pts: [R @ (np.array(p) / 1000) + at for p in pts]
    m.add(node, ribbon(w(band), .024, .004, R @ [0, 1.0, 0], "chrome", name="band", density=1.7, **IN), ribbon(w([(1.02 * x, 0, 1.03 * z + 1) for x, _, z in band[6:19]]), .036, .013, R @ [0, 1.0, 0], "vinyl", name="band_pad", density=1.7, **IN))
    m.add(node, pipe(w([(-96, 10, -8), (-100, 46, -30), (-78, 88, -52), (-44, 104, -60)]), .0028, "chrome", sides=7, bend=6, name="boom", **IN),
          P(s.capsule((-46, 104, -60), (-26, 106, -61), 8.5), (-58, 92, -72), (-14, 118, -50), "vinyl", name="microphone"))


def coil(a, b, turns=26, r=.0085, sag=.05, wire=.0022, mat="vinyl", **kw):
    """Spiral cord hanging between two points."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.linspace(0, 1, turns * 6)
    c = a + (b - a) * t[:, None] - np.array([0, 0, 1.0]) * (4 * sag * t * (1 - t))[:, None]
    d = unit(np.gradient(c, axis=0))
    u = unit(np.cross(d, [.3, .9, .1]))
    v = np.cross(d, u)
    f = 2 * np.pi * turns * t
    e = np.clip(np.minimum(t, 1 - t) * 14, 0, 1)
    return pipe(c + r * (u * (np.cos(f) * e)[:, None] + v * (np.sin(f) * e)[:, None]), wire, mat, sides=5, name="cord", levels=1, **IN, **kw)


def equipment(m: Model):
    """Rescue bag, extinguisher, first-aid box, rope, a cabinet between the rear seats."""
    # Orange pack strapped behind the left front seat.
    pack = s.join(s.box((0, 0, 210), (330, 190, 400), 48), s.box((0, 102, 150), (270, 70, 230), 28), s.box((172, 0, 170), (44, 130, 210), 18), r=14)
    pack = s.groove(pack, s.join(s.box((0, 140, 262), (300, 40, 4), 1), s.box((0, 0, 330), (400, 400, 4), 1), s.box((168, 0, 285), (80, 160, 4), 1)), 4, 2)
    for c, v in (((-90, 60, 380), (12, -10, -26)), ((120, -40, 400), (-14, 6, -18)), ((-165, 0, 220), (13, 0, 0)), ((40, 140, 190), (0, -12, 6))):
        pack = s.warp(pack, c, (80, 80, 70), v)
    at = np.array([-.42, .765, k.FLOOR])
    m.add("body", part(pack, (-200, -120, -4), (215, 160, 430), "pack", h=5, error=.9, R=s.rot("z", 4), t=at, name="pack"))
    for x in (-.09, .10):
        p = [at + [x, -.10, .02], at + [x, -.112, .22], at + [x, -.06, .425], at + [x, .06, .420], at + [x, .118, .30], at + [x, .150, .15], at + [x, .125, .01]]
        m.add("body", ribbon(p, .036, .002, (1.0, 0, 0), "webbing", bend=5, name="pack_strap", **IN))
    # Extinguisher on the left post.
    ax = np.array([-(wall_x([1.10], [.95])[0] - .10), 1.02, k.FLOOR + .13])
    bottle = s.join(s.cyl((0, 0, 0), (0, 0, 236), 42, 16), s.cyl((0, 0, 230), (0, 0, 262), 15, 2), s.box((0, 14, 276), (24, 92, 9), 3), s.box((0, 20, 292), (20, 88, 7), 3), s.cyl((-15, 0, 254), (-30, 0, 254), 11, 2), r=3)
    m.add("body", part(bottle, (-50, -50, -4), (50, 76, 302), "extinguisher", h=2.4, error=.35, t=ax, name="extinguisher"),
          part(s.join(s.cut(s.cyl((0, 0, 70), (0, 0, 92), 47, 1), s.cyl((0, 0, 60), (0, 0, 100), 43, 1)), s.cut(s.cyl((0, 0, 180), (0, 0, 202), 47, 1), s.cyl((0, 0, 170), (0, 0, 210), 43, 1)), s.box((-44, 0, 136), (6, 34, 190), 1.5), r=1), (-52, -50, 36), (50, 50, 234), "steel_dark", h=2.2, error=.35, t=ax, name="bracket"))
    m.stamps.append(Stamp(ax * 1000 + [30, 30, 130], (.7, .7, 0), (0, 0, 1), depth=24, parts=["extinguisher"], **label([("EXTINTOR", "Inter", 800, 7, (0, 22)), ("HALON 1211", "Inter", 600, 4, (0, 13)), ("1 PUXAR CAVILHA", "Inter", 600, 3, (0, 3)), ("2 APONTAR À BASE", "Inter", 600, 3, (0, -3)), ("3 PREMIR", "Inter", 600, 3, (0, -9)), ("FIRE EXTINGUISHER", "Inter", 500, 3, (0, -20))], (56, 60), paper=(.75, .74, .70), corner=2)))
    # Cabinet between the rear seats: drawers with latches, the first-aid cross on top.
    c = np.array([0, BULK + .205, k.FLOOR])
    body = s.groove(s.box((0, 0, 260), (250, 390, 512), 7), s.join(*[s.cut(s.box((0, 195, z), (226, 40, hh), 4), s.box((0, 195, z), (221, 60, hh - 5), 3)) for z, hh in ((96, 158), (258, 150), (412, 142))]), 2.5, 1)
    latch = s.join(*[s.join(s.box((0, 199, z), (58, 9, 24), 2.5), s.box((0, 206, z + 3), (34, 12, 9), 3), r=2) for z in (128, 290, 442)])
    m.add("body", part(body, (-130, -200, -2), (130, 200, 522), "cabinet", h=4, error=.6, t=c, name="cabinet"), part(latch, (-34, 190, 108), (34, 218, 460), "chrome", h=1.6, error=.25, t=c, name="latches"))
    n = (0, 1.0, 0)
    for z, a, b in ((62, "OXIGÉNIO", "OXYGEN"), (224, "VIA AÉREA", "AIRWAY"), (380, "PENSOS  TALAS", "DRESSINGS  SPLINTS")):
        m.stamps.append(Stamp(c * 1000 + [0, 197, z], n, (0, 0, 1), depth=8, parts=["cabinet"], **label([(a, "Inter", 700, 7.5, (0, 4)), (b, "Inter", 500, 4.2, (0, -7))], (150, 26), paper=(.72, .73, .70), ink=(.01, .10, .05), corner=2)))
    # Coiled rope on a hook at the bulkhead, right side.
    rng = np.random.default_rng(8)
    ro = np.array([.60, BULK + .055, 1.32])
    t_ = np.linspace(0, 2 * np.pi * 8, 260)
    wob = np.interp(t_, np.linspace(0, t_[-1], 40), rng.normal(0, .012, 40))
    loop = np.column_stack([ro[0] + (.058 + wob) * np.cos(t_), ro[1] + .010 * np.sin(t_ * .37) + np.interp(t_, np.linspace(0, t_[-1], 30), rng.normal(0, .012, 30)), ro[2] - .13 + (.165 + wob) * np.sin(t_)])
    m.add("body", pipe(loop, .0052, "rope", sides=5, name="rope", levels=2, **IN), pipe([ro + [0, -.05, .045], ro + [0, .015, .045], ro + [0, .035, .070]], .006, "chrome", sides=8, bend=3, **IN))
    # A water bottle rolled under the right rear seat, and a glove.
    wb = np.array([.33, -.20, k.FLOOR + .033])
    bot = s.lathe([(0, -88), (28, -88), (32, -82), (32, 40), (30, 58), (15, 78), (12, 92), (0, 92)], (0, 0, 0), (1, .25, 0), 1)
    m.add("body", part(bot, (-100, -44, -34), (100, 44, 34), "bottle", h=2, error=.35, t=wb, name="bottle"))


def quilt_floor_marks(m: Model):
    red = dict(ink=(.55, .02, .012))
    L = lambda at, n, up, lines, size, **kw: m.stamps.append(Stamp(np.array(at) * 1000, n, up, depth=kw.pop("depth", 30), parts=kw.pop("parts", None), **label(lines, size, **kw)))
    paper = (.70, .69, .66)
    for sg in (1, -1):
        x = float(wall_x([.30], [1.0])[0]) * sg
        L((x, .62, 1.02), (-sg, 0, 0), (0, 0, 1), [("PORTA", "Inter", 800, 9, (0, 14)), ("Puxe a alavanca. Deslize para trás.", "Inter", 500, 3.4, (0, 2)), ("DOOR  Pull lever. Slide aft.", "Inter", 500, 3.0, (0, -5)), ("NÃO ABRIR EM VOO SEM ARNÊS", "Inter", 700, 3.2, (0, -14))], (92, 44), paper=paper, corner=3, parts=["door_trim"])
        L((x, -.18, 1.02), (-sg, 0, 0), (0, 0, 1), [("SAÍDA", "Inter", 800, 12, (0, 7)), ("EXIT", "Inter", 600, 7, (0, -10))], (76, 40), paper=(.02, .30, .10), ink=(.75, .75, .72), corner=3, parts=["door_trim"])
    L((-.30, BULK, 1.70), (0, 1, 0), (0, 0, 1), [("APERTE O CINTO", "Inter", 700, 7, (0, 6)), ("FASTEN SEAT BELT", "Inter", 500, 5, (0, -7))], (112, 32), paper=paper, corner=3)
    L((.0, BULK, 1.52), (0, 1, 0), (0, 0, 1), [("CARGA MÁX. PISO", "Inter", 700, 5, (0, 9)), ("400 kg/m²", "Inter", 800, 8, (0, -2)), ("MAX FLOOR LOAD", "Inter", 500, 3.6, (0, -13))], (84, 40), paper=paper, corner=3)
    L((.0, .42, k.FLOOR), (0, 0, 1), (0, 1, 0), [("MACA  ESTE LADO À FRENTE", "Inter", 700, 11, (0, 8)), ("STRETCHER  THIS END FORWARD", "Inter", 500, 7, (0, -10))], (230, 44), ink=(.55, .30, .02), depth=6, parts=["floor"])


# --- surfaces ----------------------------------------------------------------------------------------------------------

def floor_paint(t):
    """Grey epoxy with grit, worn to the aluminium skin in the ways boots and stretcher wheels take."""
    x, y = t.w[:, 0], t.w[:, 1]
    g = np.abs(t.noise(2.4, 2, 1))
    r = base(t, (.115, .118, .122), .70, 0, .16 * g)
    tone(r, .20 * t.noise(70, 5, 2) + .1 * g)
    way = np.exp(-((y - 330) / 330) ** 2) * (.35 + .65 * smooth(120, 640, np.abs(x))) + .5 * np.exp(-((np.abs(x) - 300) / 60) ** 2) * (y < 900)
    w = smooth(.52, .80, way * .72 + .36 * t.noise(38, 5, 3) + .14 * t.noise(7, 3, 4))
    over(r, w * .85, (.205, .20, .19), .52)
    over(r, smooth(.80, .95, way * .72 + .42 * t.noise(30, 5, 3) + .16 * t.noise(5, 3, 4)), (.46, .455, .44), .36, 1.0, -.06)
    long = t.sub(slice(None)); long.p = t.p / np.array([1.0, 40.0, 1.0])
    sc = smooth(.55, .8, long.noise(3.2, 2, 6)) * smooth(0, .5, t.noise(120, 2, 7))
    over(r, sc * .75, (.38, .375, .36), .42, None, -.05)
    over(r, scratches(t, 1.2, 5.0, axis=2) * .6, (.34, .335, .32), .45)
    over(r, .75 * smooth(.42, .72, t.noise(54, 5, 9)), (.040, .034, .027), .62)     # old spills
    a, c = grime(t, .9)
    over(r, a, c, .9)
    return over(r, .30 * smooth(-.2, .8, t.noise(26, 5, 10)) * (.4 + .6 * way), (.27, .245, .205), .93)  # roof dust off boots


def moulding(color):
    """Moulded lining: an even fine grain; boots scuff it low down, hands grease it round the openings."""
    def f(t):
        g = t.noise(1.7, 2, 1)
        r = base(t, color, .58, 0, .035 * g)
        tone(r, .05 * g + .035 * t.noise(220, 3, 2))
        low = smooth(1000, 690, t.w[:, 2])
        q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 6.0, 1.0])
        over(r, low * smooth(.12, .55, q.noise(16, 4, 5)) * .8, (.055, .052, .048), .5)
        over(r, low * smooth(.55, .8, q.noise(6, 3, 6)) * .7, np.array(color) * 1.35, .5)
        over(r, .30 * smooth(.35, .8, t.noise(90, 4, 7)), np.array(color) * (.62, .58, .50), .5)
        over(r, scratches(t, .8, 5.0) * .35, np.array(color) * .55, .6)
        over(r, worn(t, .3, 9) * .6, np.array(color) * 1.25, .42)
        a, c = grime(t, .55, (.075, .065, .052))
        return over(over(r, a, c, .8), dust(t, .22), (.33, .30, .26), .85)
    return f


def charts(t):
    """Folded maps and a checklist, their edges showing."""
    left = t.p[:, 0] < 40
    r = base(t, (.60, .58, .50), .7)
    over(r, left, (.55, .60, .52), .6)
    n = t.noise(26, 4, 3)
    over(r, left & (np.abs(n) < .05), (.12, .25, .42), .6)
    over(r, left & (n > .32), (.50, .55, .34), .6)
    lines = (np.mod(t.p[:, 2], 7) < 1.6) & ~left & (t.noise(9, 1, 5) > -.4)
    over(r, lines, (.06, .06, .07), .7)
    return over(r, worn(t, .5, 4) * .5, (.66, .64, .58), .8)


def quilt(t):
    """Grey insulation blanket, stitched in diamonds, held by studs."""
    p = t.p
    flat = np.abs(t.n[:, 2]) > .6
    u, v = np.where(flat, p[:, 0], np.where(np.abs(t.n[:, 1]) > .7, p[:, 0], p[:, 1])), np.where(flat, p[:, 1], p[:, 2])
    a, b = (u + v) / 92, (u - v) / 92
    fa, fb = np.abs(a - np.round(a)), np.abs(b - np.round(b))
    pillow = np.sqrt(np.clip(np.minimum(fa, fb) * 2, 0, 1))
    r = fabric((.34, .345, .335), 1.2, (0, 1), .92, .05, .10, .16)(t)
    r["height"] += 5.0 * pillow + .5 * t.noise(30, 3, 4)
    tone(r, .22 * (pillow - .7))
    stitch = np.minimum(fa, fb) * 92 < .9
    over(r, stitch & (np.mod(np.where(fa < fb, b, a) * 92, 4) < 2.6), (.30, .30, .29), .8, height=.3)
    near = np.hypot(fa, fb) * 92
    even = (np.mod(np.round(a), 3) == 0) & (np.mod(np.round(b), 3) == 0)
    over(r, even & (near < 7), (.40, .40, .39), .4, 1.0, 1.0)
    return r


def upholstery(t):
    """Blue-grey wool cloth on the cushions with grey leather at the sides; sweat, coffee and oil of many crews."""
    side = np.abs(t.p[:, 0]) > 150
    head = np.zeros(len(t.p), bool) if t.part != "headrest" else np.ones(len(t.p), bool)
    a = fabric((.062, .098, .150), 1.5, (0, 1) if t.part == "cushion" else (0, 2), .93, .16, .35, .55)(t)
    b = leather((.052, .053, .056), .46, .06, 2.4)(t)
    k_ = (side | head)[:, None]
    r = {q: np.where(k_ if q == "color" else k_[:, 0], b[q], a[q]) for q in a}
    seat_ = np.exp(-(np.hypot(t.p[:, 0] / 130, (t.p[:, 1] - 10) / 130)) ** 2) * (t.n[:, 2] > .5)
    over(r, .35 * seat_ * (.7 + .5 * t.noise(25, 4, 41)), (.115, .125, .14), .62)
    ring = np.abs(np.hypot(t.p[:, 0] + 70, t.p[:, 1] - 95) - 44 + 5 * t.noise(18, 3, 42))
    over(r, .55 * smooth(5, 0, ring) * (t.part == "cushion") * (t.n[:, 2] > .4), (.040, .026, .014), .85)
    over(r, .35 * smooth(44, 38, np.hypot(t.p[:, 0] + 70, t.p[:, 1] - 95) + 5 * t.noise(18, 3, 42)) * (t.part == "cushion") * (t.n[:, 2] > .4), (.055, .045, .035), .88)
    return r


def webbing(color=(.085, .090, .095)):
    def f(t):
        """Woven strap: ribs across, two selvedges, frayed fluff along them."""
        r = base(t, color, .82)
        # The strap's own chart runs with it, but position is all a texel has; ribs follow the longest direction.
        d = t.p[:, 2] + t.p[:, 1]
        rib = np.sin(d * 2 * np.pi / 1.9)
        r["height"] += .10 * rib
        tone(r, .16 * rib + .12 * t.noise(14, 4, 2))
        over(r, .4 * smooth(.2, .8, t.noise(40, 4, 3)), np.asarray(color) * .5, .8)
        over(r, worn(t, .5, 5) * .6, np.asarray(color) * 1.8 + .02, .9)
        return over(r, dust(t, .2), (.3, .28, .24), .9)
    return f


def rope(t):
    a = np.arctan2(t.ln[:, 2], t.ln[:, 0])
    d = t.p.sum(1)
    w = np.sin(d * 1.1 + 3 * a) * np.sin(d * 1.1 - 3 * a)
    r = base(t, (.60, .56, .46), .88, 0, .3 * w)
    tone(r, .25 * w)
    return over(r, (np.sin(d * .55) > .82), (.05, .10, .35), .88)


def extinguisher(t):
    r = enamel((.42, .016, .012), .24, wear=.35, dirt=.6)(t)
    over(r, t.p[:, 2] > 236, (.035, .035, .036), .5)
    return over(r, (t.p[:, 2] > 254) & (np.abs(t.p[:, 0]) > 20), (.6, .58, .5), .3, 1.0)


def pack(t):
    r = fabric((.62, .135, .018), .9, (0, 2), .72, .10, .30, .45)(t)
    band = np.abs(t.p[:, 2] - 292) < 16
    over(r, band, (.52, .53, .52), .30)
    over(r, t.p[:, 2] < 46, (.030, .031, .033), .8)
    return r


def build(m: Model):
    shell(m)
    spec = seat()
    seats = dict(pilot=(.365, 1.250), left=(-.365, 1.250), runner=(-.405, BULK + .455), rear=(.405, BULK + .455))
    for name, (x, y) in seats.items():
        for f, lo, hi, mat, h, e, n in spec:
            if n in ("seat_back", "pocket", "charts", "grab") and name in ("runner", "rear"):
                continue
            m.add("body", part(f, lo, hi, mat, h=h, error=e, t=(x, y, k.FLOOR), name=n, density=1.35 if mat == "upholstery" else .9))
        harness(m, f"belt_{name}", (x, y, k.FLOOR))
    # One headset hangs on a hook over the runner's seat, one lies on the left front seat.
    hook = np.array([-.13, BULK + .10, 1.80])
    m.add("body", pipe([hook + [0, -.10, .035], hook + [0, .02, .035], hook + [0, .035, .055]], .005, "chrome", sides=8, bend=3, **IN))
    headset(m, "headset_runner", hook + [0, 0, -.095], s.rot("z", 8))
    m.add("body", coil(hook + [-.085, .01, -.15], (-.03, BULK + .012, 1.42), sag=.22))
    headset(m, "headset_left", np.array([-.395, 1.235, k.FLOOR + .475]), s.rot("z", 32) @ s.rot("x", -74))
    equipment(m)
    quilt_floor_marks(m)
    # Jack box under the hook, dome light over the aisle, gasper vents.
    jb = s.join(s.box((0, 0, 0), (74, 16, 52), 4), s.cyl((-18, 0, 4), (-18, 13, 4), 8, 1), s.cyl((14, 0, 4), (14, 13, 4), 8, 1), s.cyl((14, 0, -14), (14, 18, -14), 7, 1), r=1.5)
    m.add("body", part(jb, (-40, -10, -28), (40, 22, 28), "steel_dark", h=1.5, error=.25, t=(-.03, BULK + .006, 1.40), name="jackbox"))
    zc = 1.985
    dome = s.join(s.box((0, 0, 0), (120, 70, 16), 6), r=2)
    m.add("body", part(dome, (-64, -40, -10), (64, 40, 10), "trim", h=2, error=.3, t=(0, .20, zc), name="lamp_frame"), part(s.box((0, 0, -9), (92, 46, 10), 4), (-50, -28, -16), (50, 28, -2), "lens_white#dome", h=1.8, error=.25, t=(0, .20, zc), name="dome"))
    for x in (.34, -.34):
        for y in (.05, -.62):
            v = s.join(s.cut(s.cyl((0, 0, -14), (0, 0, 8), 34, 3), s.cyl((0, 0, -30), (0, 0, -4), 25, 1), r=1), s.meet(s.sphere((0, 0, -2), 24), s.half("z", -4), r=1), r=1)
            v = s.cut(v, s.repeat(s.box((0, 0, -26), (4, 38, 30), 1), "x", 9, -2, 2), r=.6)
            m.add("body", part(v, (-37, -37, -30), (37, 37, 10), "vinyl", h=1.8, error=.3, t=(x, y, 1.972), name="gasper"))
    cockpit.build(m)
    e = lambda n, p: m.node(n, pivot=p)
    e("seat_pilot", (.365, 1.21, k.FLOOR + .425)); e("seat_runner", (-.405, BULK + .415, k.FLOOR + .425)); e("eye_runner", (-.405, BULK + .47, k.FLOOR + 1.06)); e("eye_pilot", (.365, 1.29, k.FLOOR + 1.06))
    e("grip", (float(wall_x([1.10], [1.47])[0]) - .097, 1.10, 1.47)); e("grip_l", (-float(wall_x([1.10], [1.47])[0]) + .097, 1.10, 1.47)); e("crew", (.18, .30, k.FLOOR))
    m.paints |= dict(floor=floor_paint, sill=tread_plate, track=track, lining=moulding((.36, .355, .335)), trim=moulding((.44, .43, .40)), pocket=fabric((.10, .115, .13), 1.4, (0, 2), .86, .14, .3, .35), chart=charts, quilt=quilt, upholstery=upholstery, seat_shell=enamel((.27, .275, .27), .5, wear=.35, dirt=.5),
                     seat_leg=enamel((.20, .205, .21), .42, wear=.42, dirt=.8), webbing=webbing(), chrome=steel((.58, .575, .56), .24), cup=enamel((.10, .16, .125), .38, under=(.03, .03, .03), under_metal=0.0, wear=.3), vinyl=leather((.022, .022, .023), .52, .03, 1.4),
                     grip=rubber((.60, .33, .02), .62), extinguisher=extinguisher, pack=pack, cabinet=enamel((.50, .505, .49), .36, wear=.35, dirt=.6), rope=rope, bottle=plain((.30, .36, .40), .18), lens_white=plain((.66, .65, .60), .3, 0, .1))


def track(t):
    """Seat rail: a slot with a round opening every inch, bright where fittings slide."""
    x, y = t.w[:, 0], t.w[:, 1]
    x = x - np.array([-560, -160, 160, 560])[np.abs(x[:, None] - [-560, -160, 160, 560]).argmin(1)]
    e = np.minimum(np.abs(x) - 4.6, np.hypot(x, np.mod(y, 25.4) - 12.7) - 9.6)
    top = t.n[:, 2] > .7
    hole = smooth(.5, -.5, e) * top
    r = steel((.44, .435, .425), .38, 1)(t)
    over(r, hole, (.022, .020, .018), .9, 0.0)
    r["height"] -= 2.2 * smooth(.9, -.9, e) * top
    return over(r, smooth(2.5, .5, e) * (1 - hole) * .5 * top, (.10, .09, .08), .6)


def tread_plate(t):
    """Aluminium step plate: raised bars, their tops polished by boots, paint left in the hollows."""
    u, v = t.w[:, 1] / 26, t.w[:, 0] / 26
    a, b = u + v, u - v
    ia = np.mod(np.floor(a) + np.floor(b), 2)
    fa, fb = a - np.floor(a) - .5, b - np.floor(b) - .5
    p, q = np.where(ia > 0, fa, fb), np.where(ia > 0, fb, fa)
    bar = smooth(.0, .12, 1 - np.hypot(p / .42, q / .14))
    top = t.n[:, 2] > .7
    r = base(t, (.36, .355, .345), .42, 1.0, np.where(top, 1.1 * bar, 0))
    over(r, np.where(top, 1 - bar, 0) * smooth(-.5, .4, t.noise(60, 4, 1)), (.075, .070, .062), .8, 0.0)
    over(r, bar * top * .7, (.62, .615, .60), .26, 1.0)
    over(r, scratches(t, 1.0, 4.0, axis=2) * .5, (.6, .6, .59), .3)
    a_, c = grime(t, .8)
    return over(r, a_, c, .85)
