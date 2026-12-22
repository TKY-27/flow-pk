"""Parked cars of an Atlantic town: small, old, looked after or not. Front towards +X, wheels on z = 0.

Shapes follow the kind of car, never one maker: proportions come from photographs in reference/media/props-city.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from props.kit import sdf as s

from . import vehicles_art  # noqa: F401  registers the pictures
from .coach import (Body, bench, curve, dashboard, handle, lamp_pan, mirror, pane, panel, part, plate, raw, seat, steering, wheels, wiper)
from .core import Skin, Thing, area, bar, box, cut, grid, join, lathe, mesh, reduce, smoothstep, tube, walls
from .sheets import on, project, swatch

SIDE = lambda P: np.abs(P[:, 1]) > .30
AHEAD, BEHIND = (lambda x: lambda P: P[:, 0] > x), (lambda x: lambda P: P[:, 0] < x)


def road_dirt(c: Body, amount=1.0):
    """Spray behind the wheels and along the sills, a film on the tail, dust on what lies flat, old dirt in corners."""
    xs, R = [a / 1000 for a in c.axles], c.wheel[0] / 1000
    tail = min(q[0] for q in c.top) / 1000

    def f(P, N, ao):
        x, z = P[:, 0], P[:, 2]
        d = .10 + .46 * np.exp(-np.clip(z - .20, 0, None) / .13)
        for a in xs:  # thrown up and back
            r = np.hypot(x - a, z - R)
            d += .30 * np.exp(-np.clip(r - R - .05, 0, None) / .10) * (z < R * 2.3)
            d += .22 * np.exp(-((x - a + R + .22) / .22) ** 2) * np.exp(-np.clip(z - .25, 0, None) / .22)
        d += .26 * smoothstep(tail + .35, tail, x) * np.exp(-np.clip(z - .3, 0, None) / .45)
        d += .20 * np.clip(N[:, 2], 0, 1) ** 2
        return np.clip((d + .45 * (1 - ao)) * amount, 0, 1)
    return f


# --- inside ------------------------------------------------------------------------------------------------------------------
def clothed(k, cloth):
    """Stripes run up the back and forward over the cushion."""
    up = np.abs(k.N[:, 2]) > .6
    along = np.where(up, k.V[:, 0] * .8, k.V[:, 2])
    return on(k, cloth, np.stack([.5 + k.V[:, 1] / (np.ptp(k.V[:, 1]) + .02), .1 + .8 * (along - k.V[:, 2].min() + .3) / 1.4], 1))


def fit_out(t: Thing, dash_at, driver, passenger, rear, w, cloth="seat_grey", trim="trim", mirror_at=None):
    """Seats, dashboard, steering wheel, inner mirror. Positions in metres. `ao` is low: a cabin sees little sky."""
    one = clothed(seat(), cloth)
    for at in (driver, passenger):
        if at is not None:
            t.add(one.moved(at), "sheet_vehicle", (0, 1), dirt=.25, rate=2, ao=.25)
    if rear is not None:
        t.add(clothed(bench(rear[3] * 1000), cloth).moved(rear[:3]), "sheet_vehicle", (0, 1), dirt=.25, rate=2, ao=.2)
    t.add(swatch(dashboard(w * 1000), trim).moved(dash_at), "sheet_vehicle", (0, 1), dirt=.5, rate=1.5, ao=.4)
    x, y, z = dash_at
    v = np.array([[0, -.135, -.036], [0, .135, -.036], [0, .135, .036], [0, -.135, .036]])
    dial = Skin(v @ s.rot("y", 12).T + (x - .288, y + w * .24, z + .012), np.tile([-1.0, 0, .1], (4, 1)), np.array([[0, 2, 1], [0, 3, 2]]))
    t.add(on(dial, "dials", np.array([[1, 0], [0, 0], [0, 1], [1, 1.0]])), "sheet_vehicle", (0,), ao=.5, dirt=.2)
    a = (driver[0] + .43, driver[1], driver[2] + .33)
    t.add(steering().moved(a), "polymer_black", (0, 1), dirt=.3, ao=.3)
    t.add(tube([a, np.add(a, (.32, 0, -.13))], .028, 8), "polymer_black", (0,), dirt=.3, ao=.2)
    if mirror_at is not None:
        t.add(mesh(s.box((0, 0, 0), (26, 220, 62), 12), (-20, -115, -35), (20, 115, 35), 7, .8).moved(mirror_at), "polymer_black", (0, 1), dirt=.2, ao=.4)
        t.add(swatch(box(np.add(mirror_at, (-.0145, -.10, -.024)), np.add(mirror_at, (-.0135, .10, .024))), "mirror"), "sheet_vehicle", (0,), ao=1, dirt=.2)


def lining(t: Thing, c: Body, lo, hi, cuts, waist, trim="trim"):
    """Inside of the shell: headlining above the waist, moulded trim below. Seen only through the glass."""
    k = raw(c, lo, hi, 26.0, 30)
    for f in cuts:
        k = cut(k, f(k.V) + .004)[1]
    up, low = cut(k, waist - k.V[:, 2])
    for q, colour in ((up, "lining"), (low, trim)):
        t.add(swatch(q.flipped(), colour), "sheet_vehicle", (0, 1), rate=6, dirt=.3, ao=.2)


# --- cars: outlines of each model, one way to put them together -----------------------------------------------------------------
@dataclass
class Model:
    """Where a car is cut, in millimetres. Side view "xz", front and rear view "yz" ("Yz" takes both sides at once), plan "xy"."""
    body: Body
    lo: tuple
    hi: tuple
    side_glass: list            # (outline, corner radius)
    front_glass: tuple
    doors: list
    lamp: list                  # one clear lamp, both sides
    bowls: tuple                # (y, z, radius) in metres
    lamp_box: tuple             # y0, z0, width, height in metres, for the far picture
    waist: float
    seats: dict
    dash: tuple
    dash_w: float
    mirrors: tuple
    handles: list
    plates: tuple               # front x, z; back x, z
    tails: list | None = None
    tail_box: tuple = ()
    tail_art: str = ""
    back_glass: list = field(default_factory=list)
    grille: list | None = None
    blink: list | None = None
    bonnet: list | None = None
    boot: list = field(default_factory=list)  # (outline, view, radius)
    flap: tuple | None = None   # centre x, z and which side
    strip: tuple | None = None  # x0, x1, z, height, out
    wipers: list = field(default_factory=list)
    bonnet_z: float = .69
    behind: float = -1.35       # tail glass and lids lie behind this x
    tail_from: float = -1.55
    lamp_from: float = 1.5
    under: tuple = (.205, .765)  # floor height, inner face of the arch lip
    bulkhead: tuple | None = None  # x, half width, top


def car(b, m: Model, paint="car_paint", age=.8, plate_no=0, cloth="seat_grey", style=0, cover="cap", bumper="polymer_black", chrome=False, blind=False, extra=None):
    """A parked car of one model. `blind` closes the rear side windows, `extra(t, side)` adds what one owner fitted."""
    c = m.body
    t = Thing(b, errors=(.0012, .004, .012, .034), distances=(0, 8, 24, 70), dirt=road_dirt(c, age), last=420)
    k = raw(c, m.lo, m.hi)
    # The arch liner starts 16 mm inside the edge of the panel, where the paint ends.
    arch = np.min([np.hypot(k.V[:, 0] - x / 1000, k.V[:, 2] - (c.wheel[0] - 8) / 1000) for x in c.axles], 0) - (c.wheel[0] + c.arch + 12) / 1000
    flank = (curve(c.width)(k.V[:, 0] * 1000) - curve(c.section)(k.V[:, 2] * 1000)) / 1000
    well, k = cut(k, np.maximum(arch, np.abs(k.V[:, 1]) - flank + .016))
    t.add(swatch(well, "black"), "sheet_vehicle", (0, 1, 2), rate=3, dirt=1.2, ao=.12)
    low, k = cut(k, np.maximum(k.V[:, 2] - m.under[0], .5 + k.N[:, 2] * .8))
    t.add(swatch(low, "black"), "sheet_vehicle", (0, 1), rate=4)
    t.hit(join(k, low), "paint_colour", .010)

    sides = [area(o, "xz", r, SIDE) for o, r in m.side_glass[: 1 if blind else None]]
    ends = [area(m.front_glass[0], "yz", m.front_glass[1], AHEAD(.1)), *(area(o, "yz", r, BEHIND(m.behind)) for o, r in m.back_glass)]
    lining(t, c, m.lo, m.hi, [*sides, *ends], m.waist - .02)

    # Bumpers wrap round the corners and carry most of the dirt.
    (z0, z1), front, rear, _ = c.bumper
    foot, z1 = (z0 - 6, z1 + 6) if chrome else (z0 - 240, z1 + 3)
    for x, far in ((front, front + 1500), (rear, rear - 1500)):
        a, k = part(k, area([(x, foot), (x, z1), (far, z1), (far, foot)], "xz", 5))
        panel(t, swatch(a, "chrome") if chrome else a, "sheet_vehicle" if chrome else bumper, dirt=.7 if chrome else 1.0)
    for g, seal in [(g, .016) for g in sides] + [(g, .024) for g in ends]:
        a, k = part(k, g, .0004)
        pane(t, a, g, seal=seal)
    k = lamps(t, m, k)
    if m.grille:
        k = grille(t, m, k, chrome)

    for o, r in m.doors:
        a, k = part(k, area(o, "xz", r, SIDE))
        panel(t, a, paint)
    if m.bonnet:
        a, k = part(k, area(m.bonnet, "xy", 30, lambda P: (P[:, 2] > m.bonnet_z) & (P[:, 0] > .7)))
        panel(t, a, paint)
    for o, view, r in m.boot:
        a, k = part(k, area(o, view, r, (lambda P: (P[:, 0] < m.behind) & (P[:, 2] > .8)) if view == "xy" else BEHIND(m.behind)))
        panel(t, a, paint)
    if m.flap:
        x, z, sg = m.flap
        a, k = part(k, area([(x - 66, z - 64), (x - 66, z + 64), (x + 66, z + 64), (x + 66, z - 64)], "xz", 24, lambda P: P[:, 1] * sg > .3), .0015)
        panel(t, a, paint)
    panel(t, k, paint)

    side = Side(t.pieces)
    for sg in (1, -1):
        mirror(t, (m.mirrors[0], sg * m.mirrors[1], m.mirrors[2]), sg, "polymer_black")
        for x, z in m.handles[: 1 if blind else None]:
            handle(t, (x, sg * side(x, z), z), sg)
        if m.strip:
            x0, x1, z, h, out = m.strip
            t.add(_strip([(x0, z), (x1, z)], h, out, lambda x: sg * side(x, z), sg), "polymer_black", (0, 1, 2))
    fx, fz, bx, bz = m.plates
    plate(t, (fx, 0, fz), f"plate_{plate_no}")
    if bz:
        plate(t, (bx, 0, bz), f"plate_{plate_no}", back=True)
    for q in m.wipers:
        wiper(t, *q)
    wheels(t, c, style, cover)
    q = m.seats
    fit_out(t, m.dash, q["driver"], q["passenger"], None if blind else q.get("rear"), m.dash_w, cloth, mirror_at=q.get("mirror"))
    if m.bulkhead:
        x, y, z = m.bulkhead
        t.add(swatch(box((x, -y, .30), (x + .03, y, z)), "trim"), "sheet_vehicle", (0, 1), ao=.2)
    if extra:
        extra(t, side)
    return t.finish()


def lamps(t: Thing, m: Model, k: Skin) -> Skin:
    a, k = part(k, area(m.lamp, "Yz", 14, AHEAD(m.lamp_from)), .002)
    t.add(a, "glass_clear", (0, 1), ao=1.0, dirt=.4)
    y0, z0, w, h = m.lamp_box
    for sg in (1, -1):
        half = a.take(a.V[a.F].mean(1)[:, 1] * sg > 0)
        nose = np.quantile(half.V[:, 0], .8)
        lamp_pan(t, half, .055, [((nose - .034, sg * y, z), r) for y, z, r in m.bowls])
        t.add(project(half, "headlamp", (0, sg * y0, z0), (0, sg, 0), (0, 0, 1), (w, h)), "sheet_vehicle", (2, 3), ao=1.0)
    if m.blink:
        a, k = part(k, area(m.blink, "Yz", 6, AHEAD(m.lamp_from - .05)), .0015)
        t.add(project(a, "indicator", (a.V[:, 0].min(), 0, a.V[:, 2].min()), (1.0, 0, 0), (0, 0, 1), (.40, np.ptp(a.V[:, 2]) + .01)), "sheet_vehicle", (0, 1, 2), ao=.9)
    if not m.tails:
        return k
    a, k = part(k, area(m.tails, "Yz", 12, BEHIND(m.tail_from)), .002)
    y0, z0, w, h = m.tail_box
    for sg in (1, -1):
        q = a.take(a.V[a.F].mean(1)[:, 1] * sg > 0)
        t.add(project(q.pushed(.004), m.tail_art, (0, sg * y0, z0), (0, sg, 0), (0, 0, 1), (w, h)), "sheet_vehicle", ao=.9, dirt=.8)
    t.add(walls(reduce(a.pushed(.004), .0006), .016), "polymer_black", (0,), rate=0, ao=.5)
    return k


def grille(t: Thing, m: Model, k: Skin, chrome) -> Skin:
    a, k = part(k, area(m.grille, "yz", 10, AHEAD(m.lamp_from)), .001)
    gy, gz = (np.array(m.grille)[:, i] / 1000 for i in (0, 1))
    metal = (lambda q: (swatch(q, "chrome"), "sheet_vehicle")) if chrome else (lambda q: (q, "polymer_black"))
    t.add(swatch(a.moved((-.045, 0, 0)), "black"), "sheet_vehicle", (0, 1), ao=.12)
    t.add(*metal(walls(reduce(a, .001), .05)), (0, 1), rate=0, ao=.4)
    t.add(project(a, "grille_mesh", (0, gy.min(), gz.min()), (0, 1, 0), (0, 0, 1), (np.ptp(gy), np.ptp(gz))), "sheet_vehicle", (2, 3), ao=.6)
    y = np.linspace(gy.min() + .008, gy.max() - .008, 13)
    face = cKDTree(a.V[:, 1:])
    for z in np.linspace(gz.min() + .022, gz.max() - .022, max(3, round(np.ptp(gz) / .024))):
        x = a.V[face.query(np.stack([y, np.full_like(y, z)], 1), k=4)[1], 0].mean(1) - .009
        t.add(*metal(_slat(x, y, z, .020, .0055)), (0, 1), rate=.6)
    return k


class Side:
    """Half width of the body at a point of the side view."""

    def __init__(self, pieces):
        big = [p.skin for p in pieces if 0 in p.levels and len(p.skin.V) > 200]
        V, N = np.concatenate([q.V for q in big]), np.concatenate([q.N for q in big])
        ok = (N[:, 1] * V[:, 1] > .25) & (np.abs(V[:, 1]) > .4)
        self.y, self.tree = np.abs(V[ok, 1]), cKDTree(V[ok][:, [0, 2]])

    def __call__(self, x, z):
        q = np.stack(np.broadcast_arrays(np.asarray(x, float), np.asarray(z, float)), -1)
        return self.y[self.tree.query(q, k=5)[1]].max(-1)


def _slat(x, y, z, depth, high):
    """Curved bar across the nose."""
    rows = [(0, -.5), (0, .5), (-1, .5), (-1, -.5), (0, -.5)]
    P = np.stack([np.stack([x + u * depth, y, np.full_like(y, z + v * high)], -1) for u, v in rows])
    look = lambda n: np.tile(np.array(n, float), (2, len(y), 1))
    return join(grid(P[:2], look((1, 0, 0))), grid(P[1:3], look((0, 0, 1))), grid(P[3:5], look((0, 0, -1))))


def _strip(line, h, out, y, sg):
    """Rubbing strip along a side: from x0 to x1 at a height, standing off the skin at y(x)."""
    (x0, z0), (x1, z1) = line
    x, z = np.linspace(x0, x1, 9), np.linspace(z0, z1, 9)
    base = y(x)
    rows = [(-h / 2, -.004), (-h / 2 + .004, out * .8), (-h * .2, out), (h * .2, out), (h / 2 - .004, out * .8), (h / 2, -.004)]
    P = np.stack([np.stack([x, base + sg * o, z + q], -1) for q, o in rows])
    N = np.stack([np.tile(np.array([0, sg * n, m]) / np.hypot(n, m), (9, 1)) for n, m in ((.3, -1), (1, -.8), (1, -.1), (1, .1), (1, .8), (.3, 1))])
    ends = []
    for i, d in ((0, -1), (-1, 1)):
        q, F = P[:, i], np.array([[0, j, j + 1] for j in range(1, 5)])
        g = np.cross(q[F[:, 1]] - q[F[:, 0]], q[F[:, 2]] - q[F[:, 0]])[:, 0] * d < 0
        ends.append(Skin(q, np.tile([d, 0, 0.0], (6, 1)), np.where(g[:, None], F[:, ::-1], F), np.zeros((6, 2))))
    return join(grid(P, N), *ends)


HATCHBACK = Model(
    Body(top=[(-1900, 905), (-1500, 912), (-600, 905), (300, 898), (760, 900), (1100, 842), (1500, 782), (1840, 742)],
         width=[(-1870, 742), (-1600, 776), (-1000, 792), (0, 797), (900, 790), (1400, 772), (1800, 735)],
         section=[(120, 74), (190, 40), (330, 14), (500, 2), (610, 0), (640, 5), (760, 13), (880, 28), (960, 50)],
         nose=[(120, 1770), (230, 1824), (330, 1846), (540, 1850), (600, 1838), (700, 1822), (800, 1790)],
         tail=[(120, -1720), (240, -1790), (330, -1806), (560, -1806), (640, -1792), (900, -1762), (960, -1756)],
         floor=[(-1900, 300), (-1500, 200), (-900, 172), (900, 172), (1450, 190), (1850, 250)],
         axles=(1180, -1220), wheel=(281, 158, 176), track=782,
         roof=[(-1700, 1330), (-1400, 1370), (-700, 1398), (-150, 1396), (250, 1362), (420, 1330)],
         screen=[(880, 985), (950, 905), (1120, 660), (1280, 425), (1400, 235), (1440, 180)],
         back=[(880, -1790), (960, -1762), (1120, -1690), (1300, -1590), (1400, -1520)],
         cabin=[(860, 772), (940, 752), (1100, 700), (1250, 648), (1350, 606), (1420, 570)], bow=(120, 70), glass_bow=(105, 48)),
    (-1960, -860, 100), (1960, 860, 1480),
    side_glass=[([(590, 948), (252, 1322), (-292, 1350), (-292, 948)], 22), ([(-368, 948), (-368, 1349), (-960, 1326), (-1105, 1215), (-1105, 948)], 30)],
    front_glass=([(-655, 925), (655, 925), (560, 1346), (-560, 1346)], 55), back_glass=[([(-590, 968), (590, 968), (505, 1318), (-505, 1318)], 45)],
    doors=[([(600, 212), (636, 760), (700, 925), (268, 1352), (-330, 1378), (-338, 212)], 26),
           ([(-300, 212), (-300, 1378), (-985, 1354), (-1150, 1220), (-1158, 930), (-985, 690), (-868, 470), (-850, 212)], 24)],
    lamp=[(395, 596), (395, 733), (690, 722), (704, 596)], bowls=((.535, .663, .058),), lamp_box=(.39, .59, .32, .15),
    tails=[(598, 640), (590, 905), (900, 905), (900, 640)], tail_box=(.588, .638, .19, .27), tail_art="tail_hatch",
    grille=[(-372, 610), (-372, 722), (372, 722), (372, 610)], blink=[(716, 596), (704, 722), (900, 720), (900, 596)],
    bonnet=[(795, -640), (1010, -672), (1500, -655), (1745, -600), (1800, 0), (1745, 600), (1500, 655), (1010, 672), (795, 640), (840, 0)],
    boot=[([(-566, 575), (-572, 900), (-545, 1345), (545, 1345), (572, 900), (566, 575)], "yz", 30)], flap=(-1328, 800, -1),
    waist=.95, seats=dict(driver=(-.10, .36, .50), passenger=(-.10, -.36, .50), rear=(-.92, 0, .50, 1.16), mirror=(.33, 0, 1.27)), dash=(.86, 0, .895), dash_w=1.34,
    mirrors=(.560, .770, .965), handles=[(-.205, .835), (-.985, .838)], plates=(1.876, .425, -1.829, .700), strip=(-.80, .80, .505, .042, .011),
    wipers=[((.888, .52, .918), (.80, .06, .985), (.62, 0, .78)), ((.888, -.02, .918), (.80, -.50, .985), (.62, 0, .78)), ((-1.752, 0, .985), (-1.70, .33, 1.10), (-.95, 0, .3))])

SALOON = Model(
    Body(top=[(-2170, 868), (-1900, 898), (-1500, 912), (-600, 905), (500, 898), (800, 892), (1200, 858), (1700, 812), (2120, 772)],
         width=[(-2140, 768), (-1800, 800), (-1000, 822), (0, 828), (900, 822), (1600, 806), (2080, 772)],
         section=[(120, 70), (190, 38), (330, 12), (520, 0), (660, 0), (672, 7), (780, 14), (880, 30), (960, 52)],
         nose=[(120, 1985), (240, 2050), (340, 2076), (540, 2080), (640, 2078), (760, 2062), (820, 2030)],
         tail=[(120, -2010), (240, -2086), (340, -2110), (560, -2112), (700, -2108), (880, -2086), (940, -2070)],
         floor=[(-2150, 320), (-1700, 205), (-900, 178), (900, 178), (1600, 196), (2080, 262)],
         axles=(1300, -1250), wheel=(292, 168, 178), track=806,
         roof=[(-1300, 1300), (-950, 1362), (-300, 1392), (100, 1388), (330, 1360), (520, 1318)],
         screen=[(880, 1035), (950, 952), (1120, 745), (1280, 545), (1390, 385), (1430, 320)], back=[(880, -1590), (960, -1510), (1120, -1350), (1290, -1175), (1400, -1050)],
         cabin=[(860, 800), (940, 780), (1100, 728), (1250, 672), (1350, 628), (1420, 590)], bow=(80, 60), glass_bow=(110, 90), corner=(110, 60, 38, 30),
         bumper=((405, 515), 1690, -1650, 46), lip=7, arch=44),
    (-2260, -900, 100), (2260, 900, 1480),
    side_glass=[([(640, 948), (375, 1300), (-215, 1336), (-215, 948)], 20), ([(-290, 948), (-290, 1336), (-930, 1306), (-1215, 1040), (-1240, 948)], 24)],
    front_glass=([(-690, 928), (690, 928), (585, 1332), (-585, 1332)], 50), back_glass=[([(-650, 968), (650, 968), (545, 1306), (-545, 1306)], 50)],
    doors=[([(655, 215), (690, 760), (745, 925), (395, 1332), (-250, 1366), (-258, 215)], 24),
           ([(-230, 215), (-230, 1366), (-960, 1336), (-1240, 1075), (-1215, 800), (-985, 640), (-890, 470), (-870, 215)], 24)],
    lamp=[(478, 588), (478, 752), (672, 752), (672, 588)], bowls=((.575, .670, .074),), lamp_box=(.47, .58, .21, .18),
    tails=[(410, 622), (410, 772), (900, 772), (900, 622)], tail_box=(.41, .620, .40, .155), tail_art="tail_saloon",
    grille=[(-440, 592), (-440, 748), (440, 748), (440, 592)], blink=[(690, 592), (690, 750), (920, 750), (920, 592)],
    bonnet=[(830, -668), (1060, -702), (1700, -690), (1975, -650), (2015, 0), (1975, 650), (1700, 690), (1060, 702), (830, 668), (885, 0)],
    boot=[([(-1620, -640), (-1700, -690), (-2300, -676), (-2300, 676), (-1700, 690), (-1620, 640)], "xy", 30)], flap=(-1560, 780, -1),
    waist=.95, seats=dict(driver=(-.02, .38, .50), passenger=(-.02, -.38, .50), rear=(-.90, 0, .50, 1.24), mirror=(.46, 0, 1.25)), dash=(.93, 0, .895), dash_w=1.40,
    mirrors=(.610, .800, .965), handles=[(-.120, .838), (-.900, .838)], plates=(2.132, .455, -2.118, .690), strip=(-.80, .86, .560, .030, .008),
    behind=-1.0, tail_from=-1.75, lamp_from=1.8, bonnet_z=.70, under=(.21, .79),
    wipers=[((.968, .56, .918), (.88, .06, .985), (.62, 0, .78)), ((.968, .02, .918), (.88, -.50, .985), (.62, 0, .78))])

VAN = Model(
    Body(top=[(-2500, 1010), (0, 1010), (1500, 1010), (1800, 985), (2150, 890), (2420, 800)],
         width=[(-2460, 905), (-2200, 940), (-1000, 958), (0, 962), (1200, 956), (1900, 930), (2350, 872)],
         section=[(150, 60), (260, 26), (420, 6), (600, 0), (760, 0), (775, 6), (900, 10), (1000, 18)],
         nose=[(150, 2250), (280, 2330), (420, 2368), (620, 2372), (680, 2352), (800, 2320), (880, 2270)],
         tail=[(150, -2340), (300, -2400), (460, -2410), (900, -2404), (1020, -2400)],
         floor=[(-2450, 330), (-2100, 260), (-900, 240), (1000, 240), (1900, 260), (2350, 310)],
         axles=(1500, -1420), wheel=(325, 190, 190), track=925,
         roof=[(-2460, 2090), (-2200, 2128), (-1000, 2148), (400, 2146), (900, 2108), (1150, 2046), (1300, 1990)],
         screen=[(900, 1985), (1010, 1900), (1300, 1680), (1600, 1445), (1900, 1200), (2050, 1080), (2120, 1020)],
         back=[(900, -2404), (1500, -2392), (2000, -2368), (2130, -2350)],
         cabin=[(900, 950), (1010, 940), (1300, 918), (1600, 890), (1900, 852), (2060, 820), (2150, 790)],
         bow=(150, 40), glass_bow=(150, 22), corner=(110, 42, 60, 55), pillar=52, crown=(26, 36), arch=52, bumper=((330, 640), 1780, -2230, 22), lip=8),
    (-2520, -1040, 150), (2480, 1040, 2220),
    side_glass=[([(1500, 1075), (1500, 1190), (1075, 1700), (760, 1735), (760, 1075)], 34)],
    front_glass=([(-800, 1030), (800, 1030), (705, 1930), (-705, 1930)], 80),
    back_glass=[([(70, 1180), (70, 1790), (650, 1790), (690, 1180)], 50), ([(-70, 1180), (-70, 1790), (-650, 1790), (-690, 1180)], 50)],
    doors=[([(1560, 262), (1605, 1010), (1545, 1230), (1090, 1782), (690, 1800), (690, 262)], 34), ([(620, 300), (620, 1900), (-620, 1900), (-620, 300)], 40)],
    lamp=[(450, 700), (450, 835), (790, 862), (800, 716)], bowls=((.560, .775, .056), (.70, .785, .050)), lamp_box=(.44, .69, .37, .18),
    tails=[(800, 640), (800, 1130), (1000, 1130), (1000, 640)], tail_box=(.80, .638, .15, .495), tail_art="tail_van",
    grille=[(-420, 712), (-420, 800), (420, 800), (420, 712)], blink=[(812, 720), (800, 858), (1000, 850), (1000, 720)],
    bonnet=[(1880, -700), (2020, -745), (2290, -690), (2330, 0), (2290, 690), (2020, 745), (1880, 700), (1945, 0)],
    boot=[([(4, 400), (4, 2040), (760, 2040), (800, 1500), (792, 400)], "yz", 34), ([(-4, 400), (-4, 2040), (-760, 2040), (-800, 1500), (-792, 400)], "yz", 34)],
    waist=1.08, seats=dict(driver=(.78, .50, .82), passenger=(.78, -.46, .82), mirror=None), dash=(1.70, 0, 1.00), dash_w=1.50,
    mirrors=(1.42, .945, 1.20), handles=[(.79, .985), (-.50, .985)], plates=(2.398, .52, -2.437, .52), strip=(-2.15, -1.86, .56, .05, .012),
    bonnet_z=.83, bulkhead=(.42, .84, 2.02), behind=-2.0, tail_from=-2.0, lamp_from=1.95, under=(.285, .905),
    wipers=[((1.868, .60, 1.035), (1.75, .06, 1.17), (.75, 0, .66)), ((1.868, -.05, 1.035), (1.75, -.60, 1.17), (.75, 0, .66))])


# --- what one owner fitted ----------------------------------------------------------------------------------------------------
def grid_on(side, sg, x0, x1, z0, z1, off, nx=9, nz=4):
    """A sheet lying on the flank, for lettering."""
    z, x = np.meshgrid(np.linspace(z0, z1, nz), np.linspace(x0, x1, nx), indexing="ij")
    P = np.stack([x, sg * (side(x, z) + off), z], -1)
    N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
    N *= np.sign(N[..., 1:2]) * sg
    return grid(P, N / np.linalg.norm(N, axis=-1, keepdims=True))


def lettered(k, name, sg):
    """The picture across the skin's side view, reading left to right from outside."""
    lo, hi = k.V.min(0), k.V.max(0)
    u = (k.V[:, 0] - lo[0]) / (hi[0] - lo[0])
    return on(k, name, np.stack([u if sg < 0 else 1 - u, (k.V[:, 2] - lo[2]) / (hi[2] - lo[2])], 1))


def taxi(t: Thing, side):
    """Lit sign on the roof and a number on each door."""
    k = mesh(s.box((0, 0, 0), (120, 330, 112), 30), (-65, -170, -60), (65, 170, 60), 9, .8)
    a = on(k, "taxi_sign", np.stack([.5 + np.where(k.N[:, 0] < 0, -1, 1) * k.V[:, 1] / .34, .5 + k.V[:, 2] / .12], 1))
    t.add(a.moved((.02, 0, 1.462)), "sheet_vehicle", (0, 1, 2), dirt=.5)
    t.add(box((-.05, -.13, 1.386), (.09, .13, 1.41), .006), "polymer_black", (0, 1))
    for sg in (1, -1):
        t.add(lettered(grid_on(side, sg, .02, .42, .66, .80, .002), "taxi_door", sg), "sheet_vehicle", (0, 1, 2), ao=1.0, dirt=.6)


def council(t: Thing, side):
    """Service car of the waterworks: closed rear, green band, roof rack with a ladder and pipes, amber beacon."""
    for sg in (1, -1):
        t.add(lettered(grid_on(side, sg, -1.05, .56, .575, .875, .0016, 17, 6), "council_side", sg), "sheet_vehicle", ao=1.0, dirt=.8)
    for x in (-1.25, -.55, .05):
        t.add(bar((x, -.60, 1.47), (x, .60, 1.47), .03, .03, .004), "galvanised", (0, 1, 2))
        for y in (-.585, .585):
            t.add(bar((x, y, 1.34), (x, y, 1.47), .03, .02, .003, up=(1, 0, 0)), "galvanised", (0, 1))
    for y in (.10, .46):
        t.add(bar((-1.75, y, 1.515), (.62, y, 1.515), .028, .062, .004), "aluminium_brushed")
    for x in np.arange(-1.6, .6, .28):
        t.add(tube([(x, .10, 1.515), (x, .46, 1.515)], .014, 8), "aluminium_brushed", (0, 1))
    for y in (-.18, -.30):
        t.add(tube([(-1.5, y, 1.54), (.3, y, 1.54)], .055, 12), "plastic_white", (0, 1, 2))
    beacon = lathe([(.062, 1.415), (.062, 1.44), (.052, 1.445), (.048, 1.52), (.03, 1.545), (0, 1.55)], 18, (.22, -.42, -.025))
    t.add(swatch(beacon, "amber"), "sheet_vehicle", (0, 1, 2), ao=1.0)


def bakery(t: Thing, side):
    """Lettering on the load box."""
    for sg in (1, -1):
        t.add(lettered(grid_on(side, sg, -2.05, -.72, 1.28, 1.66, .002, 13, 5), "van_side", sg), "sheet_vehicle", ao=1.0, dirt=.8)


hatch = functools.partial(car, m=HATCHBACK)
saloon = functools.partial(car, m=SALOON)
van = functools.partial(car, m=VAN)
