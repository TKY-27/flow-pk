"""Coachwork: one smooth body from a side view, a plan and sections, then cut into panels, glass and lamps like the real one.

City axes, front towards +X, millimetres in the specs and shapes, metres in the skins.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field, replace

import numpy as np
from scipy.interpolate import Akima1DInterpolator

from props.kit import sdf as s

from .core import Skin, Thing, area, box, cached, cut, join, lathe, mesh, reduce, shrink, smoothstep, tube, walls
from .sheets import on, swatch

F32 = np.float32


def curve(points):
    """Smooth line through (parameter, value) pairs, held flat beyond its ends."""
    p = np.array(sorted(points), float)
    if len(p) < 3:
        return lambda t: np.interp(t, p[:, 0], p[:, 1]).astype(F32)
    x = np.linspace(p[0, 0], p[-1, 0], 1024)
    y = Akima1DInterpolator(p[:, 0], p[:, 1], method="makima")(x)
    return lambda t: np.interp(t, x, y).astype(F32)


@dataclass
class Body:
    top: list        # (x, z) bonnet, waist under the cabin, boot
    width: list      # (x, half width)
    section: list    # (z, how far the side draws in)
    nose: list       # (z, x)
    tail: list       # (z, x)
    floor: list      # (x, z)
    axles: tuple     # x of front and rear
    wheel: tuple     # tyre radius, width, rim radius
    track: float     # y of the outer tyre face
    roof: list = field(default_factory=list)   # (x, z)
    screen: list = field(default_factory=list)  # (z, x)
    back: list = field(default_factory=list)   # (z, x)
    cabin: list = field(default_factory=list)  # (z, half width)
    bow: tuple = (110, 70)   # how far nose and tail curve back at the sides
    glass_bow: tuple = (110, 60)
    corner: tuple = (110, 70, 45, 40)  # radii: nose and tail in plan, shoulder, bonnet to nose
    pillar: float = 45
    crown: tuple = (22, 30)  # bonnet, roof
    arch: float = 46         # clearance around the tyre
    bumper: tuple = ((300, 545), 1330, -1420, 20)  # heights, from where in front and behind, how far out
    lip: float = 6
    dents: list = field(default_factory=list)


def _rmax(a, b, r):
    return s._round_max(a, b, F32(r))


def body(c: Body):
    top, width, section, nose, tail, floor = (curve(q) for q in (c.top, c.width, c.section, c.nose, c.tail, c.floor))
    bend = lambda y, k: k * (.45 * (y / 800) ** 2 + .55 * (np.abs(y) / 800) ** 5)

    def lower(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        d = _rmax(np.abs(y) - (width(x) - section(z)), z - top(x) + c.crown[0] * (y / 700) ** 2, c.corner[2])
        d = _rmax(d, x - nose(z) + bend(y, c.bow[0]), c.corner[3])
        d = _rmax(d, tail(z) + bend(y, c.bow[1]) - x, c.corner[1])
        return _rmax(d, floor(x) - z, 30)
    f = lower
    if c.roof:
        roof, screen, back, cabin = (curve(q) for q in (c.roof, c.screen, c.back, c.cabin))

        def house(p):
            x, y, z = p[:, 0], p[:, 1], p[:, 2]
            q = (y / 620) ** 2
            a = _rmax(np.abs(y) - cabin(z) + 26 * smoothstep(-500, -1900, x) + 14 * smoothstep(200, 900, x), z - roof(x) + c.crown[1] * q, c.pillar * 1.4)
            a = _rmax(a, (x - screen(z) + c.glass_bow[0] * q) * .8, c.pillar)
            return np.maximum(_rmax(a, (back(z) + c.glass_bow[1] * q - x) * .8, c.pillar), 640 - z)
        f = s.join(lower, house, r=14)
    (z0, z1), front, rear, out = c.bumper
    if out:
        f = s.raise_(f, lambda p: np.maximum(np.abs(p[:, 2] - (z0 + z1) / 2) - (z1 - z0) / 2, np.minimum(front - p[:, 0], p[:, 0] - rear)), out, 9)
    R = c.wheel[0]
    wells = [lambda p, x=x: np.hypot(p[:, 0] - x, p[:, 2] - R + 8) - (R + c.arch) for x in c.axles]
    if c.lip:
        f = s.raise_(f, lambda p: np.maximum(np.minimum(*(np.abs(w(p) - 11) - 11 for w in wells)), 400 - np.abs(p[:, 1])), c.lip, 4)
    for at, radius, push in c.dents:
        f = s.warp(f, at, radius, push)
    deep = c.track - c.wheel[1] - 60
    return s.cut(f, *(lambda p, w=w: np.maximum(w(p), deep - np.abs(p[:, 1])) for w in wells), r=3)


def raw(c: Body, lo, hi, h=13.0, inset=0.0):
    """Mesh of the body, or of its inside at `inset` mm, from the cache when nothing changed."""
    def make():
        f = body(c)
        return mesh(f if not inset else lambda p: f(p) + inset, lo, hi, h)
    return cached((repr(c), lo, hi, h, inset, inspect.getsource(body), inspect.getsource(curve)), make)


# --- running gear -----------------------------------------------------------------------------------------------------------
def tyre(R, w, rim, load=9.0, sides=40, grooves=3) -> Skin:
    """Tyre turned about Y with its outer face at y = 0 towards -Y, standing on z = 0: flat and bulging where it carries."""
    b = w * .5
    crown = [(R - 7, .02), (R - 1.5, .1), (R, .18)]
    tread = []
    for i in range(grooves):
        g = .18 + .64 * (i + .5) / grooves
        tread += [(R, g - .025), (R - 7, g - .018), (R - 7, g + .018), (R, g + .025)]
    prof = [(rim - 4, .16), (rim + 6, .06), (rim + (R - rim) * .35, -.025), (R - 32, -.02), *crown, *tread, (R, .82), (R - 1.5, .9), (R - 7, .98), (R - 32, 1.02), (rim + 6, .94), (rim - 4, .84)]
    k = lathe([(r / 1000, y * w / 1000) for r, y in prof], sides, axis="y", flat=.9)
    V = k.V * (1, -1, 1) if False else k.V.copy()
    z = V[:, 2] * 1000
    low = -(R - load)
    press = np.clip(low - z, 0, None)
    side = smoothstep(-(R - load * 4.5), low, z) if False else smoothstep(-R * .62, -R, z)
    mid = np.abs(V[:, 1]) * 1000
    V[:, 1] += (np.where(mid > b, 1, -1) * side * 7 * (np.hypot(V[:, 0], V[:, 2]) * 1000 < R - 5)) / 1000 * np.sign(V[:, 1] + 1e-9)
    V[:, 2] = (z + press + R - load) / 1000
    return replace(k, V=V)


def steel_wheel(rim, w, holes=10):
    """Pressed steel wheel, axis Y, outer face at y = 0 looking to -Y."""
    q = lambda y: -y  # depth from the outer face
    prof = [(0, q(-46)), (rim * .30, q(-46)), (rim * .40, q(-20)), (rim * .56, q(-10)), (rim * .72, q(-18)), (rim * .84, q(-48)), (rim * .90, q(-48)), (rim * .915, q(-8)), (rim - 3, q(-3)), (rim, q(-3)), (rim, q(-9)), (rim * .95, q(-14)),
            (rim * .93, q(-w * .55)), (rim * .90, q(-w * .55)), (rim * .88, q(-54)), (rim * .70, q(-26)), (rim * .56, q(-18)), (rim * .43, q(-28)), (rim * .33, q(-54)), (0, q(-54))]
    disc = s.lathe(prof, (0, 0, 0), (0, 1, 0), 1.5)
    disc = s.cut(disc, s.around(s.cyl((0, -20, rim * .78), (0, 90, rim * .78), rim * .085, 1), "y", holes), r=2)
    hub = s.join(s.lathe([(0, 22), (rim * .16, 22), (rim * .18, 46), (0, 46)], (0, 0, 0), (0, 1, 0), 2), s.around(s.cyl((0, 26, rim * .23), (0, 48, rim * .23), 8, 1.5), "y", 4))
    return mesh(s.join(disc, hub, r=1), (-rim, 0, -rim), (rim, w * .6, rim), 6, 1.6, bend=1.2)


def hubcap(rim, style=0):
    """Clipped plastic cover, silver, the cheap sort."""
    n = (7, 5, 12)[style % 3]
    dome = s.lathe([(0, 2), (rim * .22, 2), (rim * .30, 8), (rim * .82, 10), (rim * .96, 22), (rim * .985, 34), (rim * .95, 34), (rim * .90, 28), (rim * .80, 17), (rim * .28, 15), (rim * .2, 9), (0, 9)], (0, 0, 0), (0, 1, 0), 1.5)
    if style % 3 == 2:
        slot = s.around(s.cyl((0, -10, rim * .74), (0, 60, rim * .74), rim * .065, 1), "y", n)
    else:
        a = .30 if style % 3 == 0 else .42
        slot = s.around(s.prism([(rim * .40, -rim * a * .28), (rim * .40, rim * a * .28), (rim * .80, rim * a * .72), (rim * .80, -rim * a * .72)], "y", -10, 60, 1, 9) if False else
                        (lambda p: np.maximum(np.maximum(rim * .42 - p[:, 2], p[:, 2] - rim * .80), np.abs(p[:, 0]) - p[:, 2] * a * .62) * .85), "y", n)
    return mesh(s.join(s.cut(dome, slot, r=2.5), s.lathe([(0, -3), (rim * .13, -2), (rim * .15, 6), (0, 6)], (0, 0, 0), (0, 1, 0), 2)), (-rim, -4, -rim), (rim, 40, rim), 5, 1.2, bend=1.0)


def wheels(t: Thing, c: Body, style=0, cover="cap", steer=0.0, levels=(0, 1, 2, 3), rear_twin=False):
    R, w, rim = c.wheel
    rubber = tyre(R, w, rim)
    plain = lathe([(q[0] / 1000, q[1] / 1000) for q in ((rim, 14), (rim + 10, 4), (R - 20, 0), (R, 16), (R, w - 16), (R - 20, w), (rim, w - 10))], 14, axis="y")
    plain.V[:, 2] = np.maximum(plain.V[:, 2], -(R - 9) / 1000)
    plain = plain.moved((0, 0, (R - 9) / 1000))
    steel = steel_wheel(rim, w)
    cap = hubcap(rim, style) if cover == "cap" else None
    face = lathe([(0, .012), (rim * .5e-3, .012), (rim * .92e-3, .02), (rim * 1e-3, .004), (rim * 1.02e-3, .004)], 14, axis="y")
    drum = lathe([(0, .05), (rim * .8e-3, .05), (rim * .8e-3, .12)], 16, axis="y")
    for i, x in enumerate(c.axles):
        for sg in (-1, 1):
            a = np.radians(steer if i == 0 else 0)
            turn = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
            spin = np.random.default_rng(int(abs(x)) + sg + 7).uniform(0, 6)
            roll = np.array([[np.cos(spin), 0, np.sin(spin)], [0, 1, 0], [-np.sin(spin), 0, np.cos(spin)]])
            flip = np.diag([1.0, -sg, 1])

            def put(k, mat, lv, up=(R - 9) / 1000, own=False, **kw):
                m = k if own else k.moved(R=roll)
                m = m.moved((0, 0, 0 if own else up)).moved(R=flip).moved((x / 1000, sg * c.track / 1000, 0), turn)
                t.add(m, mat, lv, **kw)
            put(rubber, "polymer_black", (0,), own=True, dirt=1.25, rate=.5)
            put(plain, "polymer_black", tuple(q for q in levels if q > 0), own=True, dirt=1.2)
            if cap is not None:
                put(swatch(cap, "silver"), "sheet_vehicle", (0,), dirt=1.1)
                put(swatch(drum, "black"), "sheet_vehicle", (0,), ao=.2)
            else:
                put(swatch(steel, "steel" if cover == "steel" else "cream"), "sheet_vehicle", (0,), dirt=1.2)
            put(swatch(face, "silver" if cap is not None else "steel" if cover == "steel" else "cream"), "sheet_vehicle", tuple(q for q in levels if q > 0), dirt=1.3)


# --- furniture ---------------------------------------------------------------------------------------------------------------
def seat(w=500, tall=True):
    """Front seat facing +X, hip point near the origin: cushion, bolstered back, headrest."""
    lean = s.rot("y", -17)
    cushion = s.join(s.box((60, 0, -60), (500, w - 90, 120), 45), s.box((40, w / 2 - 45, -45), (470, 80, 130), 36), s.box((40, -w / 2 + 45, -45), (470, 80, 130), 36), r=22)
    back = s.join(s.box((-30, 0, 280), (110, w - 120, 580), 45), s.box((-10, w / 2 - 55, 250), (130, 80, 480), 38), s.box((-10, -w / 2 + 55, 250), (130, 80, 480), 38), r=24)
    parts = [cushion, s.move(back, (-190, 0, 0), lean)]
    if tall:
        parts.append(s.move(s.join(s.box((-20, 0, 660), (90, 260, 170), 40), s.cyl((-20, 60, 540), (-20, 60, 620), 7, 1), s.cyl((-20, -60, 540), (-20, -60, 620), 7, 1)), (-190, 0, 0), lean))
    return mesh(s.join(*parts, r=6), (-480, -w / 2 - 10, -140), (330, w / 2 + 10, 780 if tall else 600), 16, 2.2)


def bench(w, depth=470, high=560, heads=True):
    lean = s.rot("y", -22)
    parts = [s.box((40, 0, -70), (depth, w, 150), 50), s.move(s.box((-20, 0, high / 2), (110, w, high), 45), (-200, 0, -40), lean)]
    if heads:
        parts += [s.move(s.box((-20, y, high + 30), (80, 250, 110), 35), (-200, 0, -40), lean) for y in (-w * .28, w * .28)]
    return mesh(s.join(*parts, r=10), (-520, -w / 2 - 5, -150), (300, w / 2 + 5, high + 90), 18, 2.5)


def dashboard(w):
    """Moulded top roll, binnacle in front of the driver (left, +Y), centre stack, glove box line. Origin under the screen."""
    roll = s.join(s.box((-120, 0, -70), (300, w, 130), 48), s.box((-150, 0, -230), (210, w - 60, 260), 40), r=30)
    hood = s.box((-235, w * .24, 20), (170, 330, 110), 40)
    stack = s.box((-215, 0, -270), (170, 270, 380), 26)
    d = s.join(roll, hood, stack, r=18)
    d = s.cut(d, s.box((-330, w * .24, 10), (90, 280, 84), 22), s.box((-300, 0, -150), (60, 220, 60), 6), s.box((-300, 0, -240), (50, 200, 50), 6), s.box((-245, -w * .26, -170), (30, 330, 6), 1.5), r=3)
    return mesh(d, (-340, -w / 2 - 5, -470), (40, w / 2 + 5, 90), 11, 1.6)


def steering(r=185):
    rim = s.torus((0, 0, 0), "x", r, 14)
    d = s.join(rim, s.box((8, 0, -8), (46, 150, 120), 18), *(s.capsule((4, 0, -10), (0, r * np.cos(a), r * np.sin(a)), 12) for a in (0.05, np.pi - .05, -np.pi / 2)), r=9)
    return mesh(d, (-16, -r - 15, -r - 15), (34, r + 15, r + 15), 7, 1.0).moved((0, 0, 0), s.rot("y", 24))


# --- cutting -----------------------------------------------------------------------------------------------------------------
def part(k: Skin, f, gap=.0021):
    """Cuts a panel out of the skin and opens the gap between both."""
    a, b = cut(k, f(k.V))
    return shrink(a, f, gap), shrink(b, lambda P: -f(P), gap)


def panel(t: Thing, k: Skin, mat, levels=(0, 1, 2, 3), depth=.014, **kw):
    """A sheet of metal with its edges turned in, for the close level."""
    bend = .25 if mat in ("car_paint", "enamel_white") else .5
    t.add(k, mat, levels, bend=bend, **kw)
    if 0 in levels and depth:
        t.add(walls(reduce(k, t.errors[0], bend=bend), depth, out=.0028), mat if mat != "sheet_vehicle" else "polymer_black", (0,), rate=0, ao=.35, dirt=.8)


def pane(t: Thing, k: Skin, f, seal=.016, sink=.004, inside=True, far="glass"):
    """Glass in a rubber seal. `k` is the skin inside the outline `f`."""
    glass, rubber = cut(k, f(k.V) + seal)
    t.add(rubber, "polymer_black", (0, 1, 2), dirt=.8)
    t.add(walls(reduce(rubber, t.errors[0]), .008), "polymer_black", (0,), rate=0, ao=.6)
    g = glass.pushed(-sink)
    t.add(g, "glass_clear", (0, 1), rate=1.2, ao=1.0, dirt=.8)
    t.add(swatch(glass, far), "sheet_vehicle", (2, 3), ao=1.0, dirt=.5)
    return glass


def plate(t: Thing, at, name, tilt=0.0, back=False, w=.52, h=.11):
    """Number plate on a black carrier, screwed on, facing +X (or -X behind)."""
    R = s.rot("y", tilt)
    k = box((-.004, -w / 2, -h / 2), (.004, w / 2, h / 2), .002, skip="")
    face = Skin(np.array([[.0046, -w / 2 + .002, -h / 2 + .002], [.0046, w / 2 - .002, -h / 2 + .002], [.0046, w / 2 - .002, h / 2 - .002], [.0046, -w / 2 + .002, h / 2 - .002]]), np.tile([1.0, 0, 0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]))
    face = on(face, name, np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]]))
    turn = np.diag([-1.0, -1, 1]) if back else np.eye(3)
    for q, m, lv in ((swatch(k, "black"), "sheet_vehicle", (0, 1)), (face, "sheet_vehicle", (0, 1, 2))):
        t.add(q.moved(R=R).moved(at, turn), m, lv, dirt=.7, ao=.9)


def lamp_pan(t: Thing, lens: Skin, depth=.06, bowls=(), back="chrome", away=-1.0):
    """What is behind a clear lens: a bright pan, round reflectors and their bulbs. `away` points into the body along X."""
    t.add(swatch(walls(reduce(lens, .001), depth, along=(away, 0, 0)), back).flipped(), "sheet_vehicle", (0, 1), rate=.5, ao=.75)
    floor = lens.moved((away * depth, 0, 0))
    t.add(swatch(floor, back), "sheet_vehicle", (0, 1), ao=.6)
    for (x, y, z), r in bowls:
        a = np.linspace(0, 1, 9)
        dish = lathe([(r * q, -.8 * r * (1 - q * q)) for q in a], 24, axis="x")
        dish = Skin(dish.V, -dish.N, dish.F[:, ::-1])
        k = dish.moved((x, y, z), np.diag([-away, 1.0, 1]))
        t.add(swatch(k if away < 0 else k, "chrome"), "sheet_vehicle", (0, 1), ao=.9)
        t.add(swatch(lathe([(r, -.004), (r * 1.06, .003), (r * 1.12, -.004)], 24, axis="x").moved((x, y, z), np.diag([-away, 1.0, 1])), "black"), "sheet_vehicle", (0,), ao=.8)
        t.add(swatch(lathe([(0, r * .1), (r * .12, r * .06), (r * .14, -r * .6)], 10, axis="x").moved((x, y, z), np.diag([-away, 1.0, 1])), "bulb"), "sheet_vehicle", (0,), ao=1.0)


def mirror(t: Thing, at, sg, paint="car_paint", size=(70, 190, 125)):
    d = s.meet(s.ellipsoid((0, 0, 0), (size[0], size[1] * .56, size[2] * .60)), s.box((10, 0, 0), (size[0] * 1.6, size[1], size[2]), 28), r=16)
    d = s.cut(d, s.box((-size[0] * .75, 0, 0), (size[0] * .9, size[1] - 22, size[2] - 22), 14), r=2)
    k = mesh(d, (-size[0], -size[1] / 2, -size[2] / 2), (size[0], size[1] / 2, size[2] / 2), 7, .8)
    x, y, z = at
    t.add(k.moved((x, y + sg * .10, z)), paint, (0, 1, 2))
    t.add(box((x - .02, min(y, y + sg * .05), z - .045), (x + .05, max(y, y + sg * .05), z - .005), .012), "polymer_black", (0, 1))
    g = box((x - .0305, y + sg * .10 - size[1] / 2000 + .013, z - size[2] / 2000 + .013), (x - .029, y + sg * .10 + size[1] / 2000 - .013, z + size[2] / 2000 - .013))
    t.add(swatch(g, "mirror"), "sheet_vehicle", (0, 1), ao=1.0, dirt=.3)


def handle(t: Thing, at, sg, mat="polymer_black"):
    """Pull handle over a finger cup."""
    x, y, z = at
    bar_ = s.join(s.box((0, 0, 0), (165, 13, 26), 6), s.box((-70, -10, 0), (22, 22, 22), 5), s.box((70, -10, 0), (22, 22, 22), 5), r=5)
    t.add(mesh(bar_, (-86, -24, -16), (86, 9, 16), 4, .5).moved((x, y + sg * .018, z), np.diag([1.0, sg, 1])), mat, (0, 1))
    cup = lathe([(0, 0), (.06, .001), (.066, .003)], 18, axis="y").moved((x, y, z), np.diag([1.0, -sg if False else sg, .55]))
    t.add(swatch(Skin(cup.V, np.tile([0, sg, 0.0], (len(cup.V), 1)), cup.F), "black"), "sheet_vehicle", (0,), ao=.35)


def wiper(t: Thing, a, b, up=(0, 0, 1), off=.012):
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = np.asarray(up, float)
    m = a + (b - a) * .62
    t.add(tube([a, a + (m - a) * .3 + n * .02, m + n * .022], .005, 6), "polymer_black", (0, 1))
    d = (b - a) * .5
    e = np.cross(n, d / np.linalg.norm(d))
    base = m + e * 0
    t.add(tube([base - d * .55, base + n * .006, base + d * .75], .0045, 5), "polymer_black", (0,))
