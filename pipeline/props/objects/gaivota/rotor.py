"""Main and tail rotor. At speed the runtime hides the blade nodes and draws the swept disc instead, with the same outline."""
from __future__ import annotations

import numpy as np

from textures.core import smooth

from ...kit import sdf as s
from ...kit.mesh import Model, loft, pipe, solid, turned
from ...kit.paint import base, dust, enamel, over, rubber, steel, tone, worn
from . import shape as k
from .hull import aerofoil
from .livery import NAVY, ORANGE

ROOT = 0.115   # share of the radius where the blade begins
PITCH = 9.0    # degrees at 0.7 radius on the ground
TIP_BAND = 0.34


def chord(r, R, c):
    """Must match chordAt() in src/render/wgsl/clear.wgsl."""
    q = r / R
    ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
    return c * (ss(ROOT, ROOT + .09, q) * .62 + .38) * (1 - .45 * ss(.955, 1.0, q))


def blade(R, c, name, thick=(.17, .115), twist=10.0, pitch=PITCH, n=21):
    """Along +X, leading edge towards +Y (the rotor turns anticlockwise seen from above)."""
    r = np.concatenate([np.linspace(ROOT * R * .86, .28 * R, n // 3, endpoint=False), np.linspace(.28 * R, .95 * R, n // 3, endpoint=False), R * (1 - .05 * np.cos(np.linspace(0, np.pi / 2, n // 3)))])
    rings = []
    for x in r:
        cc = chord(x, R, c)
        q = x / R
        t = np.interp(q, [ROOT * .9, .22, .9, 1], [.34, thick[0], thick[1], .07])
        a = aerofoil(cc, t, 11) - [cc * .25, 0]
        th = np.radians(pitch + twist * (.7 - q))
        sag = 0
        y, z = -a[:, 0], a[:, 1]
        rings.append(np.column_stack([np.full(len(a), x), y * np.cos(th) - z * np.sin(th), y * np.sin(th) + z * np.cos(th) + sag]))
    return loft(np.array(rings), name, name=name, caps=True)


def build(m: Model):
    tilt = s.rot("x", -np.degrees(k.MAST_TILT))
    axis = tilt @ [0, 0, 1.0]
    m.node("rotor", pivot=k.HUB, axis=[axis[0], axis[2], -axis[1]], blades=k.BLADES, radius=k.ROTOR_R, chord=k.CHORD, root=ROOT, tip_band=TIP_BAND, cone=np.radians(3.0), droop=np.radians(-1.6), speed=40.1)
    H = k.HUB
    # Hub: a forged star, four composite arms in elastomer cuffs, pitch horns and their links.
    star = s.join(s.cyl((0, 0, -46), (0, 0, 40), 118, 8), s.around(s.prism([(60, -58), (250, -44), (330, -40), (330, 40), (250, 44), (60, 58)], "z", -30, 26, 6), "z", 4), r=26)
    star = s.cut(star, s.around(s.join(s.cyl((182, 0, -60), (182, 0, 60), 17, 1), s.box((128, 0, 32), (44, 30, 30), 4)), "z", 4), r=2.5)
    star = s.join(star, s.around(s.cyl((96, 0, 30), (96, 0, 52), 9, 1.2), "z", 12, phase=.26), r=1)
    cuff = s.join(s.capsule((330, 0, 0), (560, 0, 0), 47), s.box((300, 0, -2), (96, 118, 74), 10), r=16)
    cuff = s.join(cuff, *[s.cyl((x, y, -52), (x, y, 50), 13, 2) for x in (276, 322) for y in (34, -34)], r=2)
    horn = s.join(s.capsule((390, 20, -6), (375, 148, -14), 19), s.sphere((375, 148, -14), 24), r=8)
    lead = s.join(s.cyl((388, -30, 0), (388, -78, 0), 30, 5), s.cyl((388, -76, 0), (388, -92, 0), 18, 3), r=2)
    arm = s.join(cuff, horn, lead, r=6)
    cap = s.lathe([(0, -10), (104, -10), (112, 2), (104, 26), (74, 50), (36, 62), (0, 64)], (0, 0, 52), (0, 0, 1), 1)
    mast = s.join(s.cyl((0, 0, -470), (0, 0, 0), 47, 2), s.lathe([(0, -262), (150, -262), (158, -250), (158, -222), (146, -212), (62, -206), (56, -180), (0, -180)], (0, 0, 0), (0, 0, 1), 2), r=6)
    mast = s.join(mast, s.around(s.join(s.cyl((158, 0, -236), (196, 0, -236), 14, 3), s.sphere((200, 0, -236), 20), r=4), "z", 4, phase=1.40), r=4)
    P = lambda f, lo, hi, mat, **kw: solid(f, lo, hi, mat, R=kw.pop("R", tilt), t=kw.pop("t", H), **kw)
    m.add("rotor", P(star, (-340, -340, -62), (340, 340, 56), "forged", h=3.2, error=.5, name="star"), P(cap, (-120, -120, 36), (120, 120, 122), "cap", h=3, error=.4, name="cap"),
          P(mast, (-235, -235, -475), (235, 235, 5), "forged", h=3.2, error=.45, name="mast"))
    for i in range(4):
        R = tilt @ s.rot("z", 90 * i)
        m.add("rotor", P(arm, (240, -100, -75), (615, 180, 70), "cuff", h=3, error=.45, name="cuff", R=R))
        a, b = np.array([.375, .148, -.030]), np.array([.196 * np.cos(1.40 - np.pi / 2 * 0), .196 * np.sin(1.40), -.236])
        q = [R @ p + H for p in (a, a * [1, 1, 1] + [-.02, .0, -.045], b + [.02, .0, .045], b)]
        m.add("rotor", pipe(q, [.010, .014, .014, .010], "link", sides=10, name="link"))
        n = m.node(f"blade_{i}", "rotor", R @ [.30, 0, 0] + H, axis=(lambda v: [v[0], v[2], -v[1]])(R @ [0, -1.0, 0]), range=[-.05, .09])
        m.add(n.name, blade(k.ROTOR_R, k.CHORD, "blade").moved(R, H))
    # Fixed star and the three actuators below it.
    fixed = s.lathe([(62, -306), (142, -306), (150, -296), (150, -276), (142, -268), (62, -268)], (0, 0, 0), (0, 0, 1), 2)
    fixed = s.join(fixed, s.around(s.join(s.cyl((140, 0, -288), (186, 0, -288), 13, 3), s.sphere((186, 0, -288), 17), r=4), "z", 3, phase=.5), r=4)
    m.add("body", P(fixed, (-210, -210, -312), (210, 210, -262), "forged", h=3, error=.45, name="swashplate"))
    for i in range(3):
        a = .5 + i * 2 * np.pi / 3
        top = tilt @ [.186 * np.cos(a), .186 * np.sin(a), -.288] + H
        m.add("body", pipe([top, top + [.01 * np.cos(a), .01 * np.sin(a), -.09], top + [.0, .0, -.32]], [.009, .013, .016], "link", sides=10, name="actuator"))

    # Tail rotor: a teetering pair on the left, axis across.
    T = k.TAIL_HUB
    m.node("tail_rotor", pivot=T, axis=[1, 0, 0], blades=k.TAIL_BLADES, radius=k.TAIL_R, chord=k.TAIL_CHORD, root=ROOT, tip_band=.11, cone=0.0, speed=232.0)
    B = np.array([[0, 0, -1.0], [0, 1, 0], [1, 0, 0]])  # blade frame: span along Z, axis along -X
    B = np.array([[0, 0, 1.0], [0, 1.0, 0], [-1.0, 0, 0]]) @ np.eye(3)
    yoke = s.join(s.cyl((0, 0, -44), (0, 0, 44), 40, 4), s.box((0, 0, 0), (300, 62, 40), 9), s.capsule((-60, 58, 18), (60, -58, 18), 12), r=10)
    yoke = s.join(yoke, s.cyl((0, 0, 30), (0, 0, 78), 22, 3), s.box((0, 0, 72), (170, 34, 12), 4), r=5)
    m.add("tail_rotor", solid(yoke, (-160, -80, -50), (160, 80, 84), "forged", h=2.6, error=.35, name="yoke", R=B, t=T))
    for i in range(2):
        R = B @ s.rot("z", 180 * i)
        m.add("tail_rotor", blade(k.TAIL_R, k.TAIL_CHORD, "tail_blade", (.15, .10), 6, 8, 18).moved(R, T), pipe([R @ [.075, .0, .072] + T, R @ [.135, .055, .010] + T], .006, "link", sides=8))
    m.paints |= dict(blade=blade_paint, tail_blade=tail_paint, forged=enamel((.27, .275, .28), .42, wear=.42, dirt=.9), cuff=enamel((.050, .051, .054), .48, wear=.45, dirt=.9), link=steel((.50, .50, .50), .32), cap=enamel(ORANGE, .28, wear=.3))


def _along(t):
    return t.p[:, 0] / 1000, t.p[:, 1]


def blade_paint(t):
    """Dark matt skin, a steel strip on the leading edge worn bright outboard, bands at the tip, insects and dust between."""
    r_, y = _along(t)
    r = base(t, (.036, .037, .039), .56, 0, .006 * t.noise(2.0, 2, 1))
    tone(r, .10 * t.noise(90, 4, 2))
    R = k.ROTOR_R
    d = R - r_
    over(r, (d < TIP_BAND) & (d > TIP_BAND * .35), ORANGE * .95, .42)
    over(r, d <= TIP_BAND * .35, (.62, .615, .60), .40)
    lead = (y > np.interp(r_, [.6, 1.1, 5.1], [18, 40, 46])) & (r_ > .95)
    over(r, lead, (.40, .395, .385), np.interp(r_, [1, 5], [.45, .26]), 1.0)
    over(r, lead * smooth(.1, .7, t.noise(16, 4, 5)) * .5, (.24, .23, .22), .5)
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 14.0, 1.0])
    over(r, .30 * smooth(.1, .8, q.noise(9, 4, 7)) * np.clip(t.n[:, 2], 0, 1), (.13, .12, .11), .7)
    seam = np.abs(np.mod(r_, 1.15) - .4) < .0012
    over(r, seam, (.01, .01, .01), .8, height=-.2)
    over(r, worn(t, .3, 9), (.12, .12, .12), .5)
    return over(r, dust(t, .25), (.30, .28, .24), .85)


def tail_paint(t):
    r_, y = _along(t)
    d = k.TAIL_R - r_
    r = base(t, (.036, .037, .039), .5)
    band = np.floor(d / .11).astype(int)
    over(r, (band == 0) | (band == 2), ORANGE * .95, .4)
    over(r, band == 1, (.62, .615, .60), .4)
    over(r, (y > 27) & (r_ > .2), (.42, .415, .405), .3, 1.0)
    over(r, worn(t, .3, 9), (.12, .12, .12), .5)
    return over(r, dust(t, .2), (.30, .28, .24), .85)
