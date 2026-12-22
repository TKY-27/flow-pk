"""The Directorate's Kestrel: a spotting drone with a shock tether. 0.86 m from motor to motor.

A swept body between four carbon arms, battery on its back, camera ball under the nose, cable drum under the belly.
Millimetres. +Y is forward. Origin in the plane of the arms, at the middle: the point the simulation moves.
"""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, solid
from ..kit.paint import anodised, base, dust, enamel, fabric, grime, label, leather, over, plain, polymer, rubber, screw_head, scratches, steel, tone, worn
from .gaivota.rotor import blade

ARMS = dict(fr=(292, 262), fl=(-292, 262), rr=(312, -262), rl=(-312, -262))
MOTOR_Z = 34.0
PROP_R = .195
GREY = (.235, .245, .25)


def carbon(t):
    """Twill of flat tows under clear resin, sanded where the clamps bite."""
    a = np.arctan2(t.ln[:, 2], t.ln[:, 0]) * 9.0
    u, v = np.floor((t.p[:, 1] * .7 + t.p[:, 0] * .7) / 2.4), np.floor(a / 1.2)
    w = np.mod(u + v, 4) < 2
    r = base(t, (.020, .020, .021), .30, 0, .02 * w)
    over(r, w * .8, (.038, .038, .040), .36)
    over(r, worn(t, .35, 6), (.09, .09, .09), .6)
    return over(r, dust(t, .3), (.30, .28, .24), .8)


def hull_paint(t):
    r = enamel(GREY, .42, under=(.03, .03, .032), under_metal=0.0, primer=(.12, .12, .12), wear=.34, dirt=.6)(t)
    under = smooth(-.2, -.7, t.ln[:, 2])
    over(r, under * .9, (.52, .53, .53), .45)  # pale below, against the sky
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 7.0, 1.0])
    over(r, smooth(.2, .8, q.noise(7, 4, 5)) * np.clip(t.ln[:, 1], 0, 1) * .6, (.10, .09, .075), .6)
    return over(r, dust(t, .3), (.33, .30, .26), .8)


def kestrel():
    m = Model("kestrel")
    mesh.coarse[0] = 2.0
    # Body: a wedge that thins towards the tail, shoulders where the arms enter.
    outline = [(0, 196, 26), (52, 150, 40), (84, 86, 30), (92, 20, 40), (74, -92, 40), (46, -176, 24), (-46, -176, 24), (-74, -92, 40), (-92, 20, 40), (-84, 86, 30), (-52, 150, 40)]
    b = s.prism(outline, "z", -34, 40, 15)
    b = s.meet(b, s.plane((0, 90, 44), (0, .30, .95)), s.plane((0, -70, 40), (0, -.16, .98)), s.plane((0, 120, -30), (0, .36, -.93)), r=12)
    b = s.join(b, *[s.capsule((np.sign(x) * 60, 74 * np.sign(y) - (10 if y < 0 else 0), 4), (x * .42, y * .42, 6), 19) for x, y in ARMS.values()], r=16)
    seam = s.join(s.box((0, 0, 7), (400, 420, 1.0), .2), s.box((0, 62, 40), (400, 1.0, 60), .2))
    b = s.groove(b, seam, 1.1, .3)
    b = s.groove(b, s.join(*[s.move(s.repeat(s.box((0, 0, 0), (3, 34, 60), 1), "x", 7, -2, 2), (sg * 52, 116, 30), s.rot("z", -sg * 18)) for sg in (1, -1)]), 5, .5)   # cooling slots
    m.add("body", solid(b, (-140, -190, -42), (140, 205, 50), "hull", h=1.9, error=.22, name="hull"))
    # Battery with its strap, latch and charge window; aerial pucks.
    bat = s.join(s.box((0, -38, 54), (74, 150, 42), 6), s.box((0, 43, 56), (46, 14, 24), 4), r=4)
    bat = s.groove(bat, s.join(s.box((0, -38, 60), (90, 170, 1), .2), s.box((0, 8, 78), (52, 1, 20), .2)), 1.0, .3)
    m.add("body", solid(bat, (-42, -118, 28), (42, 56, 80), "battery", h=1.4, error=.16, name="battery"))
    strap = [(-41, -60, 30), (-41.5, -60, 60), (-34, -60, 77.6), (34, -60, 77.6), (41.5, -60, 60), (41, -60, 30)]
    from ..kit.mesh import ribbon
    m.add("body", ribbon(np.array(strap) / 1000, .022, .0016, (0, 1.0, 0), "strap", bend=4, name="strap"))
    puck = s.join(s.cyl((0, -146, 38), (0, -146, 53), 21, 5), s.cyl((0, -146, 30), (0, -146, 42), 13, 2), r=3)
    m.add("body", solid(puck, (-23, -170, 28), (23, -122, 55), "white", h=1.0, error=.12, name="gps"))
    for sg in (1, -1):
        m.add("body", pipe(np.array([(sg * 40, -168, 14), (sg * 58, -212, 26), (sg * 66, -252, 62)]) / 1000, [.0028, .0024, .0018], "rubber", sides=6, bend=4, name="aerial", levels=2))
    # Arms, motors, propellers. Front pair turns one way, rear pair the other, crosswise.
    for k, (x, y) in ARMS.items():
        d = np.array([x, y, 0]) / np.hypot(x, y)
        a, e = np.array([x * .30, y * .30, 6]), np.array([x, y, 8])
        m.add("body", pipe(np.array([a, e]) / 1000, .0105, "carbon", sides=12, name="arm"))
        hinge = s.join(s.capsule(a * [1.25, 1.25, 1], a * [1.62, 1.62, 1], 15.5), s.cyl(a * [1.44, 1.44, 1] + [0, 0, -19], a * [1.44, 1.44, 1] + [0, 0, 20], 11, 1.5), r=4)
        m.add("body", solid(hinge, a * 1.44 - 46, a * 1.44 + 46, "metal", h=1.3, error=.16, name="hinge"))
        pod = s.join(s.cyl((x, y, -10), (x, y, 18), 20, 3), s.capsule((x - d[0] * 26, y - d[1] * 26, 8), (x, y, 8), 15), r=7)
        leg = s.join(s.cone((x, y, -8), (x + d[0] * 22, y + d[1] * 22, -92), 9, 4.5, 1), s.sphere((x + d[0] * 22, y + d[1] * 22, -93), 7), r=3)
        m.add("body", solid(pod, (x - 48, y - 48, -14), (x + 48, y + 48, 22), "polymer", h=1.2, error=.14, name="pod"), solid(leg, (x - 36, y - 36, -104), (x + 36, y + 36, -4), "polymer", h=1.2, error=.15, name="leg"),
              solid(s.meet(s.sphere((x + d[0] * 17, y + d[1] * 17, 3), 6.5), s.half("z", 9)), (x + d[0] * 17 - 8, y + d[1] * 17 - 8, -5), (x + d[0] * 17 + 8, y + d[1] * 17 + 8, 10), f"{'red' if 'f' == k[0] else 'white'}#{'nose' if k[0] == 'f' else 'tail'}_{k[1]}", h=.7, error=.08, name="lamp"))
        bell = s.join(s.cyl((x, y, 18.5), (x, y, 32), 17.5, 1.6), s.cyl((x, y, 30), (x, y, 44), 4, .6), r=2)
        bell = s.cut(bell, s.around(s.box((x + 11.5, y, 32), (7.5, 5.4, 9), 1.2), "z", 6, (x, y, 0)), s.around(s.box((x + 18, y, 25), (3, 1.2, 9), .2), "z", 14, (x, y, 0)), r=.4)
        cw = 1 if k in ("fr", "rl") else -1
        n = m.node(f"rotor_{k}", pivot=(x / 1000, y / 1000, MOTOR_Z / 1000), axis=[0, 1, 0], blades=2, radius=PROP_R, chord=.030, root=.115, tip_band=.018, cone=.02, speed=590.0 * cw)
        m.add(n.name, solid(bell, (x - 20, y - 20, 17), (x + 20, y + 20, 46), "metal", h=.8, error=.1, name="bell"))
        nut = s.join(s.cyl((x, y, 34), (x, y, 43), 9.5, 1.2), s.cone((x, y, 42), (x, y, 52), 6, 3.5, 1.2), r=1.5)
        m.node(f"prop_{k}", n.name, pivot=(x / 1000, y / 1000, MOTOR_Z / 1000))
        m.add(n.name, solid(nut, (x - 11, y - 11, 33), (x + 11, y + 11, 54), "polymer", h=.8, error=.1, name="hub"))
        for i in range(2):
            p = blade(PROP_R, .030, "blade", (.13, .09), 14, 11, 14)
            m.add(f"prop_{k}", p.moved(s.rot("z", 180 * i + 35) @ np.diag([1, cw, 1]), np.array([x, y, 39]) / 1000))
    # Camera ball: yaw yoke, then pitch.
    C = np.array([0, 138.0, -62])
    m.node("gimbal_yaw", pivot=C / 1000, axis=[0, 1, 0], range=[-2.6, 2.6])
    damp = s.join(s.box((0, 132, -30), (58, 58, 6), 2.5), *[s.sphere((x, 132 + y, -36), 5.5) for x in (22, -22) for y in (22, -22)], s.box((0, 132, -40), (52, 52, 4), 2), r=1.5)
    m.add("body", solid(damp, (-32, 100, -46), (32, 164, -24), "rubber", h=1.0, error=.13, name="damper"))
    yoke = s.join(s.cyl(C + [0, 0, 18], C + [0, 0, 24], 15, 1.5), s.box(C + [0, -4, 27], (54, 16, 9), 3), *[s.box(C + [sg * 31, -3, 10], (8, 17, 42), 3) for sg in (1, -1)], *[s.cyl(C + [sg * 27, 0, 0], C + [sg * 37, 0, 0], 12, 2) for sg in (1, -1)], r=3)
    m.add("gimbal_yaw", solid(yoke, C - [40, 22, 20], C + [40, 20, 36], "metal", h=.9, error=.11, name="yoke"))
    m.node("gimbal_pitch", "gimbal_yaw", pivot=C / 1000, axis=[1, 0, 0], range=[-1.7, .5])
    ball = s.join(s.sphere(C, 25.5), s.cyl(C + [0, 10, 0], C + [0, 29, 0], 17, 2), r=5)
    ball = s.cut(ball, s.cone(C + [7, 24, 4], C + [7, 34, 4], 7.6, 9.5, .3), s.cyl(C + [-9.5, 24, -5], C + [-9.5, 34, -5], 4.6, .4), s.cyl(C + [-8, 25, 7.5], C + [-8, 34, 7.5], 2.6, .3), r=.6)
    m.add("gimbal_pitch", solid(ball, C - 30, C + 32, "hull", h=.8, error=.1, name="ball"), solid(s.sphere(C + [7, 16, 4], 9.6), C + [-4, 5, -7], C + [18, 27, 15], "eye", h=.6, error=.07, name="lens"),
          solid(s.sphere(C + [-9.5, 20, -5], 5.2), C + [-16, 13, -11], C + [-3, 26, 1], "infrared", h=.5, error=.06, name="lens2"), solid(s.sphere(C + [-8, 24, 7.5], 2.3), C + [-12, 20, 4], C + [-4, 28, 11], "red#laser", h=.4, error=.05, name="ranger"))
    # Tether: a drum in a cage, a launcher tube, and the hook with its two contacts and folded barbs.
    D = np.array([0, -44.0, -58])
    cage = s.join(*[s.cut(s.cyl(D + [x, 0, 0], D + [x + 4, 0, 0], 33, 1), s.cyl(D + [x - 5, 0, 0], D + [x + 9, 0, 0], 9, 1), s.around(s.cyl(D + [x - 5, 21, 0], D + [x + 9, 21, 0], 6, .5), "x", 6, tuple(D))) for x in (-32, 28)], *[s.cyl(D + [-30, 28 * np.cos(a), 28 * np.sin(a)], D + [30, 28 * np.cos(a), 28 * np.sin(a)], 2.6, .3) for a in np.radians([-20, 60, 120, 200, 270])], s.box(D + [0, 0, 32], (72, 46, 7), 2), r=1.5)
    m.add("body", solid(cage, D - [36, 36, 36], D + [36, 36, 38], "metal", h=1.0, error=.13, name="cage"))
    m.node("drum", pivot=D / 1000, axis=[1, 0, 0])
    m.add("drum", solid(s.join(s.cyl(D + [-26, 0, 0], D + [26, 0, 0], 13, 1), *[s.cyl(D + [x, 0, 0], D + [x + 2, 0, 0], 25, .6) for x in (-27, 25)]), D - 30, D + 30, "metal", h=1.0, error=.13, name="drum"),
          solid(s.join(s.cyl(D + [-24.6, 0, 0], D + [24.6, 0, 0], 20.5, .5), s.repeat(s.move(s.torus((0, 0, 0), "x", 20.4, 1.1), D), "x", 2.2, -11, 11)), D - 27, D + 27, "cable", h=.8, error=.12, name="cable_on_drum"))
    T = np.array([0, 34.0, -62])
    tube = s.cut(s.join(s.cyl(T + [0, -42, 0], T + [0, 44, 0], 15.5, 1.5), s.box(T + [0, 0, 15], (22, 62, 12), 3), s.cyl(T + [0, 30, 0], T + [0, 38, 0], 18, 1.5), r=2), s.cyl(T + [0, -20, 0], T + [0, 60, 0], 12.6, .3), r=.6)
    m.add("body", solid(tube, T - [20, 45, 20], T + [20, 47, 23], "polymer", h=1.0, error=.12, name="launcher"))
    H = T + [0, 36, 0]
    m.node("hook", pivot=(H + [0, -20, 0]) / 1000)
    hook = s.join(s.cyl(H + [0, -20, 0], H + [0, 14, 0], 11, 1.5), s.cone(H + [0, 13, 0], H + [0, 27, 0], 9, 6, 1.5), r=2)
    hook = s.cut(hook, s.around(s.box(H + [11, 2, 0], (3.4, 30, 3.4), .4), "y", 3, tuple(H)), r=.3)
    barbs = s.around(s.join(s.tube([H + [9.2, 12, 0], H + [12.8, -4, 0], H + [15.8, -14, 0]], 1.3, 5), s.sphere(H + [15.8, -14, 0], 1.0), r=.4), "y", 3, tuple(H))
    pins = s.join(*[s.cone(H + [0, 26, z], H + [0, 40, z], 1.5, .5, .15) for z in (3.4, -3.4)])
    m.add("hook", solid(hook, H - [13, 22, 13], H + [13, 30, 13], "yellow", h=.7, error=.08, name="hook"), solid(s.join(barbs, pins), H - [20, 22, 20], H + [20, 42, 20], "metal", h=.5, error=.07, name="barbs"))
    # Lettering.
    U = (0, 0, 1)
    for sg in (1, -1):
        m.stamps.append(Stamp((sg * 88, -20, -12), (sg, -.12, 0), U, depth=30, parts=["hull"], **label([("DIREÇÃO DO INTERIOR", "Inter", 700, 6.5, (0, 0))], (110, 12), px=12, ink=(.60, .60, .58)), wear=.35))
        m.stamps.append(Stamp((sg * 38, -40, 52), (sg, 0, 0), U, depth=8, parts=["battery"], **label([("44,4 V  16 Ah", "Inter", 700, 5, (0, 5)), ("BATERIA DE LÍTIO  LITHIUM BATTERY", "Inter", 500, 3, (0, -4))], (100, 22), px=12, ink=(.55, .55, .52))))
    m.stamps.append(Stamp((0, 60, 40), U, (0, 1, 0), depth=20, parts=["hull"], **label([("PENEIREIRO", "BarlowCondensed-SemiBold", None, 13, (0, 8)), ("K-07", "BarlowCondensed-SemiBold", None, 20, (0, -16))], (90, 60), px=10, ink=(.60, .60, .58)), wear=.4))
    m.stamps.append(Stamp((0, 20, -47), (0, 0, 1), (0, 1, 0), depth=4, parts=["launcher"], **label([("PERIGO", "Inter", 800, 4, (0, 3)), ("ALTA TENSÃO", "Inter", 600, 2.6, (0, -3))], (20, 13), px=16, ink=(.02, .02, .02), paper=(.70, .45, .02), corner=1)))
    m.paints = dict(hull=hull_paint, battery=polymer((.030, .031, .034), .02, .5, .8, .5), strap=fabric((.03, .03, .032), .7, (0, 2), .85), white=enamel((.60, .60, .58), .4, under=(.2, .2, .2), under_metal=0, wear=.2), rubber=rubber(), carbon=carbon, metal=anodised((.045, .046, .05), .40, .55), polymer=polymer((.027, .028, .030)),
                    red=plain((.35, .012, .008), .1), blade=lambda t: over(over(polymer((.024, .024, .026), .008, .42, .8, .5)(t), t.p[:, 0] > PROP_R * 1000 - 18, (.72, .42, .02), .45), worn(t, .4, 4) * .6, (.10, .10, .10), .6), eye=plain((.004, .005, .009), .05), infrared=plain((.05, .012, .03), .06), cable=lambda t: tone(over(base(t, (.62, .34, .02), .5), worn(t, .5, 2) * .5, (.15, .10, .05), .7), .2 * t.noise(3, 3, 2)),
                    yellow=enamel((.70, .40, .015), .4, wear=.4))
    m.atlases = dict(kestrel=dict(res=2048, reach=.05, edge_scale=1.0, rays=8))
    m.errors = (.0008, .003, .010)
    m.extras = dict(lod=[3, 10, 32], mass=4.6, points=dict(tether=[0, -.062, -.050], camera=[.007, -.058, -.172], belly=[0, -.10, 0]))
    return m
