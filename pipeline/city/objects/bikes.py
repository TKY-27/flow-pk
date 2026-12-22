"""Two-wheelers on their stands, front towards +X, wheels in the XZ plane, and the small lorry with a dropside bed."""
from __future__ import annotations

import functools
from dataclasses import replace

import numpy as np

from props.kit import sdf as s

from . import vehicles_art  # noqa: F401
from .cars import Model, car
from .coach import Body, tyre, wheels
from .core import Skin, Thing, bar, box, join, lathe, mesh, tube
from .sheets import on, project, swatch

SV = "sheet_vehicle"


def grime(amount=1.0):
    """Two-wheelers collect dirt low down and in the corners, dust on top."""
    return lambda P, N, ao: np.clip((.10 + .5 * np.exp(-P[:, 2] / .22) + .16 * np.clip(N[:, 2], 0, 1) + .5 * (1 - ao)) * amount, 0, 1)


def smooth(points, n=6):
    """Curve through the points, for bent tube and cables."""
    return s.smooth_path(np.asarray(points, float), n)


def round_wheel(R, w, rim, sides=36, grooves=2):
    """Motorcycle tyre with a round crown, in metres, centred on its axle."""
    a = np.linspace(-1.25, 1.25, 9)
    prof = [(rim, -w * .30), (rim + .01, -w * .42)] + [(R - w * .5 + w * .5 * np.cos(q), w * .5 * np.sin(q)) for q in a] + [(rim + .01, w * .42), (rim, w * .30)]
    return lathe(prof, sides, axis="y", flat=1.0)


def rider_mirror(t: Thing, foot, head, sg):
    f, h = np.asarray(foot, float), np.asarray(head, float)
    t.add(tube(smooth([f, (f + h) / 2 + (.02, 0, .02), h]), .0045, 6), "polymer_black", (0, 1))
    t.add(mesh(s.ellipsoid((0, 0, 0), (22, 58, 40)), (-24, -60, -42), (24, 60, 42), 6, .8).moved(h + (.012, 0, .02)), "polymer_black", (0, 1))
    g = lathe([(0, 0), (.050, 0)], 16, axis="x").moved(h + (-.004, 0, .02), np.diag([-1.0, 1, .68]))
    t.add(swatch(Skin(g.V, np.tile([-1.0, 0, 0], (len(g.V), 1)), g.F), "mirror"), SV, (0, 1), ao=1.0, dirt=.3)


def grips(t: Thing, bar_pts, sg):
    """Rubber grip at the end of the bar with its brake lever and cable."""
    a, b = (np.asarray(q, float) for q in bar_pts)
    d = (b - a) / np.linalg.norm(b - a)
    t.add(tube([b - d * .115, b], .0165, 10), "polymer_black", (0, 1, 2))
    t.add(tube(smooth([b - d * .13, b - d * .11 + (.045, 0, -.004), b + (.052, 0, -.012)]), .0048, 6), "aluminium_brushed", (0, 1))


# --- scooters ------------------------------------------------------------------------------------------------------------------
def scooter(b, old=False, plate_no=0, age=.9, box_on=False):
    """Step-through scooter. `old` is the round pressed-steel kind, otherwise the plastic-clad runabout."""
    t = Thing(b, errors=(.0005, .0025, .009, .03), distances=(0, 6, 18, 50), dirt=grime(age))
    xf, xr, R = 620, -600, 207 if old else 218
    paint = "car_paint"
    if old:
        apron = s.meet(s.prism([(-205, 285), (-225, 560), (-170, 850), (-90, 905), (90, 905), (170, 850), (225, 560), (205, 285)], "x", 180, 560, 8, 30),
                       s.shell(s.ellipsoid((180, 0, 560), (292, 420, 700)), 24), lambda p: 300 - p[:, 0], r=8)
        tail = s.join(s.ellipsoid((-520, 0, 520), (330, 150, 190)), s.ellipsoid((-560, 150, 440), (270, 95, 175)), s.ellipsoid((-560, -150, 440), (270, 95, 175)), r=30)
        tail = s.join(tail, s.box((-290, 0, 480), (210, 190, 420), 40), r=24)
        apron = s.join(apron, s.capsule((395, 0, 850), (560, 0, 430), 40), r=26)
        tail = s.cut(tail, s.box((-600, 0, 230), (430, 110, 460), 60), r=6)
        fender = s.meet(s.ellipsoid((xf, 0, 235), (258, 88, 232)), lambda p: 170 - p[:, 2], r=10)
    else:
        apron = s.meet(s.prism([(-190, 290), (-215, 520), (-175, 760), (-120, 880), (120, 880), (175, 760), (215, 520), (190, 290)], "x", 200, 640, 10, 40),
                       s.shell(s.ellipsoid((120, 0, 600), (372, 330, 560)), 34), lambda p: 280 - p[:, 0], r=12)
        beak = s.meet(s.ellipsoid((455, 0, 600), (140, 120, 230)), lambda p: 400 - p[:, 2], r=14)
        apron = s.join(apron, beak, r=30)
        outline = s.poly_distance(s.round_poly([(-880, 615), (-855, 700), (-480, 716), (-150, 692), (-70, 560), (-96, 325), (-250, 300), (-420, 455), (-640, 495)], 46))
        half = lambda x, z: 158 - 62 * np.clip((-x - 420) / 460, 0, 1) ** 1.5 - 34 * np.clip((z - 600) / 120, 0, 1) ** 2 - 26 * np.clip((x + 250) / 180, 0, 1) ** 2
        tail = lambda p: s._round_max(outline(p[:, 0], p[:, 2]), np.abs(p[:, 1]) - half(p[:, 0], p[:, 2]).astype(np.float32), np.float32(46))
        fender = s.meet(s.ellipsoid((xf + 6, 0, 262), (262, 78, 205)), lambda p: 300 - p[:, 2] + .18 * (p[:, 0] - xf), r=10)
    fender = s.cut(fender, s.cyl((xf, -62, R), (xf, 62, R), R + 24, 6), r=4)
    floor = s.box((90 if not old else 70, 0, 292), (500 if not old else 620, 330 if not old else 300, 46), 20)
    lo, hi = (-1000, -300, 100), (960, 300, 960)
    for q, e in ((apron, .6), (tail, .6), (fender, .6), (floor, .8)):
        k = mesh(q, lo, hi, 9, e, bend=.3)
        t.add(k, paint, bend=.3)
        t.hit(k, "paint_colour", .012)
    # Ribbed mat, seat, cowl under the seat.
    for i in range(5):
        t.add(box((-.10, -.115 + i * .052, .314), (.27, -.092 + i * .052, .320), .002), "polymer_black", (0,))
    seat = s.prism([(690, -860), (775, -850), (790, -560), (742, -430), (746, -170), (700, -110), (690, -200)], "y", -132, 132, 34, 40)
    k = mesh(seat, (-960, -140, 660), (-60, 140, 830), 9, .8)
    t.add(swatch(k, "vinyl"), SV)
    t.hit(k, "polymer_black", .015)
    # Steering: headset, bars, lamp.
    head = s.join(s.ellipsoid((335, 0, 965), (92, 120, 72)), s.capsule((320, -190, 985), (320, 190, 985), 27), r=28)
    if old:
        head = s.join(head, s.cyl((392, 0, 962), (452, 0, 962), 74, 14), r=16)
    k = mesh(head, (180, -230, 860), (480, 230, 1060), 7, .6, bend=.3)
    t.add(k, paint, (0, 1, 2, 3), bend=.3)
    t.hit(k, "paint_colour")
    t.add(tube([(.36, 0, .90), (.555, 0, .43)], .03, 12), "polymer_black", (0, 1))
    zl, rl, xl = (.962, .066, .455) if old else (.700, .060, .602)
    lens = lathe([(rl, 0), (rl * .6, .009), (0, .012)], 20, axis="x").moved((xl, 0, zl))
    t.add(lens, "glass_clear", (0, 1), ao=1.0)
    t.add(on(lens.moved((-.006, 0, 0)), "headlamp", np.stack([.45 + lens.V[:, 1] / .30, .5 + (lens.V[:, 2] - zl) / .15], 1)), SV, (0, 1, 2), ao=.9)
    t.add(swatch(lathe([(rl * 1.10, -.02), (rl * 1.10, .003), (rl * .98, .005)], 20, axis="x").moved((xl, 0, zl)), "chrome"), SV, (0, 1), ao=.9)
    dial = lathe([(.045, 0), (0, 0)], 16).moved((.292, 0, 1.030), s.rot("y", -38))
    t.add(on(dial, "speedo", .5 + np.stack([-(dial.V[:, 1]), (dial.V[:, 0] - .292) * 1.25], 1) / .092), SV, (0, 1), ao=.9)
    for sg in (1, -1):
        bars = ((.318, sg * .19, .985), (.262, sg * .335, 1.0))
        t.add(tube(bars, .011, 8), "aluminium_brushed", (0, 1, 2))
        grips(t, bars, sg)
        rider_mirror(t, (.322, sg * .20, 1.005), (.325, sg * .285, 1.195), sg)
        ind = mesh(s.ellipsoid((0, 0, 0), (34, 26, 20)), (-36, -28, -22), (36, 28, 22), 6, .8)
        for x, z, y in ((.47, .815, .150), (-.86, .655, .100)):
            t.add(swatch(ind.moved((x, sg * y, z)), "amber"), SV, (0, 1), ao=1.0)
    # Wheels, engine and swing arm, silencer, shock absorber, stand.
    for x in (xf, xr):
        at = (x / 1000, 0, R / 1000)
        t.add(round_wheel(R / 1000, .095, .135).moved(at), "polymer_black", hit=True, hit_error=.02)
        t.add(swatch(lathe([(0, -.03), (.045, -.03), (.05, -.012), (.120, -.008), (.128, -.028), (.138, -.032)], 24, axis="y").moved(at), "silver"), SV, (0, 1, 2), dirt=1.2)
        t.add(swatch(lathe([(0, -.03), (.045, -.03), (.05, -.012), (.120, -.008), (.128, -.028), (.138, -.032)], 24, axis="y").moved(at, np.diag([1.0, -1, 1])), "silver"), SV, (0, 1, 2), dirt=1.2)
    for sg in (1, -1):
        t.add(tube([(.555, sg * .055, .43), (xf / 1000 + .01, sg * .055, R / 1000)], .016, 8), "polymer_black", (0, 1))
    case = s.join(s.box((-470, 80, 265), (420, 70, 130), 28), s.cyl((xr, 40, 218), (xr, 112, 218), 78, 14), s.cyl((-300, 40, 262), (-300, 118, 262), 82, 14), s.box((-260, 0, 330), (150, 170, 130), 24), r=16)
    t.add(swatch(mesh(case, (-700, -100, 120), (-150, 130, 420), 9, 1.0), "silver"), SV, (0, 1, 2), dirt=1.4)
    for i in range(6):
        t.add(swatch(box((-.33 + i * .022, .112, .215), (-.324 + i * .022, .121, .31)), "black"), SV, (0,), ao=.5)
    can = s.join(s.capsule((-820, -128, 330), (-430, -128, 270), 46), s.capsule((-430, -118, 262), (-250, -60, 220), 16), r=14)
    t.add(swatch(mesh(can, (-900, -190, 180), (-220, -30, 390), 8, 1.0), "exhaust"), SV, (0, 1, 2), dirt=1.1)
    t.add(swatch(box((-.80, -.180, .315), (-.50, -.172, .365), .003), "black"), SV, (0, 1))
    t.add(swatch(tube(smooth([(-.62, .12, .24), (-.66, .13, .42), (-.68, .12, .55)], 3), .020, 10), "black"), SV, (0, 1))
    t.add(tube([(-.34, .10, .20), (-.31, .24, .012)], .009, 6), "galvanised", (0, 1))
    # Tail lamp and plate on its bracket.
    lamp = mesh(s.box((0, 0, 0), (40, 150, 62), 16), (-22, -78, -33), (22, 78, 33), 7, .8).moved((-.888, 0, .635))
    t.add(project(lamp, "tail_scooter", (0, .078, .602), (0, -1, 0), (0, 0, 1), (.156, .066)), SV, (0, 1, 2), ao=1.0, dirt=.6)
    t.add(swatch(box((-.965, -.09, .36), (-.86, .09, .372), .003, R=None), "black"), SV, (0, 1))
    P = np.array([[-.968, .10, .34], [-.968, -.10, .34], [-.945, -.10, .50], [-.945, .10, .50]])
    pl = Skin(P, np.tile([-.99, 0, .14], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]))
    t.add(swatch(pl.pushed(-.002).flipped(), "zinc"), SV, (0, 1))
    t.add(on(pl, f"plate_bike_{plate_no}", np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]])), SV, (0, 1, 2), ao=1.0, dirt=.7)
    if box_on:  # a courier's crate strapped to the rack
        t.add(box((-.98, -.20, .82), (-.62, .20, 1.14), .02), "polymer_black", (0, 1, 2, 3), hit=True)
        t.add(box((-.99, -.21, 1.10), (-.61, .21, 1.15), .012), "polymer_black", (0, 1, 2))
        t.add(bar((-.95, 0, .80), (-.62, 0, .80), .22, .02, .004), "galvanised", (0, 1))
    return t.finish()


# --- motorbike -------------------------------------------------------------------------------------------------------------------
def motorbike(b, plate_no=2, age=1.0):
    """Plain 125 with a round lamp: tubular frame, finned cylinder, cast wheels, chrome pipe."""
    t = Thing(b, errors=(.0005, .0025, .009, .03), distances=(0, 6, 18, 50), dirt=grime(age))
    xf, xr, R = .665, -.625, .295
    tank = s.meet(s.ellipsoid((70, 0, 800), (290, 150, 135)), s.box((60, 0, 830), (560, 262, 220), 60), lambda p: 742 - p[:, 2] - .1 * p[:, 0], r=26)
    tank = s.join(tank, s.cyl((110, 0, 925), (110, 0, 944), 34, 3), r=4)
    cover = s.join(*(s.box((-255, y, 640), (250, 26, 170), 13) for y in (-98, 98)))
    tailpiece = s.meet(s.ellipsoid((-600, 0, 740), (260, 105, 62)), lambda p: p[:, 0] + 420, r=10)
    for q in (tank, cover, tailpiece):
        k = mesh(q, (-900, -180, 520), (380, 180, 980), 8, .5, bend=.25)
        t.add(k, "car_paint", bend=.25)
        t.hit(k, "paint_colour")
    saddle = mesh(s.join(s.box((-360, 0, 790), (420, 250, 80), 36), s.box((-600, 0, 815), (260, 215, 74), 34), r=30), (-760, -135, 730), (-130, 135, 870), 9, .8)
    t.add(swatch(saddle, "vinyl"), SV)
    t.hit(saddle, "polymer_black", .015)
    rail = lambda *P, r=.016, lv=(0, 1, 2): t.add(tube(smooth(P, 4), r, 8), "polymer_black", lv)
    rail((.40, 0, .86), (.05, 0, .74), (-.45, 0, .72))
    rail((.38, 0, .80), (.27, 0, .45), (.10, 0, .24), (-.22, 0, .25))
    for sg in (1, -1):
        rail((-.22, sg * .07, .25), (-.28, sg * .09, .50), (-.45, sg * .09, .72), (-.80, sg * .08, .77), r=.012)
        rail((-.24, sg * .085, .34), (xr, sg * .085, R), r=.017)  # swing arm
        rail((xr + .02, sg * .10, R + .03), (-.50, sg * .10, .70), r=.021, lv=(0, 1))
        for z in np.linspace(.36, .62, 8):  # spring
            x = xr + .02 + (.105 * (z - R - .03) / (.70 - R - .03))
            t.add(swatch(lathe([(.030, -.005), (.034, 0), (.030, .005)], 10).moved((x, sg * .10, z)), "chrome"), SV, (0,), ao=.8)
        leg = [(.435, sg * .085, .84), (xf + .02, sg * .085, R)]
        t.add(swatch(tube([leg[0], (np.add(leg[0], leg[1])) / 2], .0165, 10), "chrome"), SV, (0, 1))
        t.add(swatch(tube([(np.add(leg[0], leg[1])) / 2, leg[1]], .024, 10), "silver"), SV, (0, 1, 2))
        bars = ((.36, sg * .09, .985), (.27, sg * .36, 1.03))
        t.add(tube(smooth([(.41, sg * .02, .93), bars[0], bars[1]], 4), .011, 8), "polymer_black", (0, 1, 2))
        grips(t, bars, sg)
        rider_mirror(t, (.33, sg * .20, 1.01), (.32, sg * .33, 1.21), sg)
        for x, z in ((.52, .80), (-.80, .70)):
            t.add(tube([(x, sg * .06, z), (x, sg * .15, z)], .006, 6), "polymer_black", (0,))
            t.add(swatch(mesh(s.ellipsoid((0, 0, 0), (30, 26, 26)), (-32, -28, -28), (32, 28, 28), 6, .8).moved((x, sg * .165, z)), "amber"), SV, (0, 1), ao=1.0)
        t.add(tube([(.02, sg * .06, .27), (.02, sg * .22, .29)], .013, 8), "polymer_black", (0, 1))
    # Engine: crankcase, cylinder with fins, carburettor, pipe.
    crank = s.join(s.box((-60, 0, 320), (360, 190, 170), 50), s.cyl((-30, -128, 320), (-30, 128, 320), 78, 12), s.cyl((-190, -105, 320), (-190, 118, 320), 56, 10), r=18)
    t.add(swatch(mesh(crank, (-280, -150, 200), (150, 150, 430), 9, 1.0), "silver"), SV, (0, 1, 2), dirt=1.5)
    lean = s.rot("y", 14)
    for i in range(9):
        t.add(swatch(box((-.075, -.082, 0), (.075, .082, .006), .002).moved((.060 + i * .0045, 0, .415 + i * .0185), lean), "steel"), SV, (0, 1), dirt=1.2, ao=.6)
    t.add(swatch(box((-.052, -.058, 0), (.052, .058, .17), .01).moved((.06, 0, .41), lean), "steel"), SV, (0, 1, 2), ao=.4)
    t.add(swatch(box((-.066, -.072, .165), (.066, .072, .215), .02).moved((.06, 0, .41), lean), "silver"), SV, (0, 1), dirt=1.2)
    t.add(swatch(lathe([(.026, -.05), (.03, 0), (.026, .06)], 12, axis="x").moved((-.06, 0, .52)), "zinc"), SV, (0,))
    pipe = smooth([(.13, -.03, .52), (.23, -.05, .44), (.20, -.09, .27), (.02, -.13, .22), (-.25, -.14, .24)], 5)
    t.add(swatch(tube(pipe, .020, 12), "chrome"), SV, (0, 1, 2), dirt=1.0)
    t.add(swatch(tube([(-.25, -.14, .24), (-.30, -.142, .245), (-.78, -.15, .33), (-.80, -.15, .334)], [.024, .042, .046, .03], 14), "chrome"), SV, dirt=1.0)
    # Lamp, clock, mudguards, wheels, tail.
    pod = s.meet(s.sphere((470, 0, 850), 92), lambda p: p[:, 0] - 512, r=5)
    t.add(mesh(pod, (370, -95, 750), (520, 95, 950), 6, .6), "polymer_black", (0, 1, 2))
    lens = lathe([(.084, 0), (.05, .012), (0, .016)], 22, axis="x").moved((.512, 0, .85))
    t.add(lens, "glass_clear", (0, 1), ao=1.0)
    t.add(on(lens.moved((-.008, 0, 0)), "headlamp", np.stack([.45 + lens.V[:, 1] / .40, .5 + (lens.V[:, 2] - .85) / .20], 1)), SV, (0, 1, 2), ao=.9)
    t.add(swatch(lathe([(.093, -.008), (.093, .004), (.082, .007)], 22, axis="x").moved((.512, 0, .85)), "chrome"), SV, (0, 1), ao=1.0)
    dial = lathe([(.042, 0), (0, 0)], 16).moved((.398, 0, .985), s.rot("y", -42))
    t.add(on(dial, "speedo", .5 + np.stack([-dial.V[:, 1], (dial.V[:, 0] - .398) * 1.3], 1) / .086), SV, (0, 1), ao=.9)
    t.add(lathe([(.030, -.05), (.046, -.02), (.047, .001)], 16).moved((.398, 0, .985), s.rot("y", -42)), "polymer_black", (0, 1))
    guard = lambda a0, a1, r, w: _guard(a0, a1, r, w)
    t.add(swatch(guard(35, 160, .325, .105).moved((xf, 0, R)), "chrome"), SV, (0, 1, 2))
    t.add(guard(20, 185, .335, .135).moved((xr, 0, R)), "polymer_black", (0, 1, 2))
    for x in (xf, xr):
        w = .085 if x > 0 else .105
        t.add(round_wheel(R, w, .222).moved((x, 0, R)), "polymer_black")
        t.add(swatch(_cast(.224), "steel").moved((x, 0, R)), SV, (0, 1, 2), dirt=1.2)
        t.hit(lathe([(0, -.045), (R, -.045), (R, .045), (0, .045)], 12, axis="y").moved((x, 0, R)), "polymer_black", 0)
    t.hit(tube([(.27, -.36, 1.03), (.40, 0, .97), (.27, .36, 1.03)], .015, 6), "steel_painted_dark", 0)
    for sg in (1, -1):
        t.add(swatch(lathe([(.075, 0), (.118, 0), (.118, .004), (.075, .004)], 24, axis="y").moved((xf, sg * .048, R)), "chrome"), SV, (0, 1), ao=.7)
    lamp = mesh(s.box((0, 0, 0), (46, 130, 66), 18), (-24, -66, -34), (24, 66, 34), 7, .8).moved((-.86, 0, .735))
    t.add(project(lamp, "tail_scooter", (0, .068, .70), (0, -1, 0), (0, 0, 1), (.136, .07)), SV, (0, 1, 2), ao=1.0, dirt=.6)
    P = np.array([[-.968, .10, .47], [-.968, -.10, .47], [-.925, -.10, .63], [-.925, .10, .63]])
    pl = Skin(P, np.tile([-.965, 0, .26], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]))
    t.add(swatch(pl.pushed(-.002).flipped(), "zinc"), SV, (0, 1))
    t.add(swatch(bar((-.92, 0, .60), (-.80, 0, .70), .06, .02, .004), "black"), SV, (0, 1))
    t.add(on(pl, f"plate_bike_{plate_no}", np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]])), SV, (0, 1, 2), ao=1.0, dirt=.7)
    t.add(tube([(-.10, .09, .25), (-.06, .27, .012)], .009, 6), "galvanised", (0, 1))
    t.add(swatch(box((-.60, .072, .285), (-.20, .080, .345), .004), "black"), SV, (0, 1))
    return t.finish()


def _guard(a0, a1, r, w):
    """Mudguard over a wheel at the origin, both faces, between two angles from the front."""
    a, q = np.radians(np.linspace(a0, a1, 15)), np.linspace(-1, 1, 7)
    A, Q = np.meshgrid(a, q, indexing="ij")
    rr = r - .035 * np.abs(Q) ** 2.4
    P = np.stack([rr * np.cos(A), Q * w / 2, rr * np.sin(A)], -1)
    from .core import grid
    k = grid(P)
    if (k.N * P.reshape(-1, 3) * (1, 0, 1)).sum() < 0:
        k = k.flipped()
    return join(k, Skin(k.V - k.N * .0015, -k.N, k.F[:, ::-1], k.uv))


@functools.cache
def _cast(rim):
    r = rim * 1000
    ring = s.lathe([(r - 22, -34), (r, -34), (r, -26), (r - 10, -12), (r - 10, 12), (r, 26), (r, 34), (r - 22, 34), (r - 26, 12), (r - 26, -12)], (0, 0, 0), (0, 1, 0), 2)
    spoke = s.join(*(s.move(s.box((0, 0, r * .55), (26, 22, r * .84), 9), (0, 0, 0), s.rot("y", 60 * i)) for i in range(6)))
    return mesh(s.join(ring, spoke, s.cyl((0, -40, 0), (0, 40, 0), 46, 8), r=14), (-r - 4, -44, -r - 4), (r + 4, 44, r + 4), 7, .9)


# --- bicycles ---------------------------------------------------------------------------------------------------------------------
def bicycle(b, basket=True, age=.8):
    """City bicycle with mudguards, rack, chain case and wire basket, or a stripped one."""
    t = Thing(b, errors=(.0004, .002, .008, .02), distances=(0, 5, 14, 40), dirt=grime(age))
    R, xf, xr = .340, .535, -.515
    bb, seat, head0, head1 = np.array([-.075, 0, .285]), np.array([-.225, 0, .75]), np.array([.355, 0, .80]), np.array([.390, 0, .66])
    paint = "car_paint"
    tubes = [(bb, seat + (-.01, 0, .03), .0145), (bb, head1, .016), (head0 + (.006, 0, .03), head1 + (.005, 0, -.03), .0185)]
    tubes.append((seat + (.012, 0, -.02), head0, .0135) if not basket else (bb + (-.03, 0, .10), head0 + (.008, 0, -.03), .016))
    for p, q, r in tubes:
        t.add(tube([p, q], r, 12), paint, (0, 1, 2, 3), rate=.6)
    for sg in (1, -1):
        for p, q, r in ((bb, (xr, sg * .062, R), .009), (seat, (xr, sg * .062, R), .0075)):
            m = np.asarray(p) + (0, sg * .02, 0)
            t.add(tube(smooth([m, (m + q) / 2 + (0, sg * .012, 0), q], 3), r, 8), paint, (0, 1, 2))
        fork = [head1 + (.008, sg * .022, -.035), (.445, sg * .052, .50), (xf, sg * .050, R)]
        t.add(tube(smooth(fork, 4), .011, 8), paint, (0, 1, 2))
        t.add(swatch(lathe([(0, 0), (.012, 0), (.012, .012), (0, .014)], 8, axis="y").moved((xf, sg * .056, R), np.diag([1.0, sg, 1])), "zinc"), SV, (0,))
        # Bars swept back, cork grips, levers.
        b0, b1 = np.array([.33, sg * .05, 1.02]), np.array([.17 if basket else .33, sg * .285, .99])
        t.add(swatch(tube(smooth([(.345, 0, 1.0), b0, (.29 if basket else .33, sg * .22, 1.03), b1], 4), .011, 10), "chrome"), SV, (0, 1, 2))
        grips(t, (b0 * .2 + b1 * .8, b1), sg)
        a = .8 if sg > 0 else .8 + np.pi
        q = bb + (.165 * np.cos(a), sg * .075, .165 * np.sin(a))
        t.add(swatch(tube([bb + (0, sg * .06, 0), q], .0085, 8), "zinc"), SV, (0, 1))
        t.add(box(q + (-.045, min(0, sg * .09), -.011), q + (.045, max(0, sg * .09), .011), .004), "polymer_black", (0, 1))
    t.add(tube([head0, (.345, 0, 1.0)], .012, 10), "aluminium_brushed", (0, 1, 2))
    t.add(tube([seat + (0, 0, .02), (-.262, 0, .90)], .0125, 10), "aluminium_brushed", (0, 1, 2))
    sad = s.join(s.ellipsoid((-300, 0, 925), (110, 92, 34)), s.capsule((-250, 0, 930), (-120, 0, 926), 24), r=34)
    t.add(swatch(mesh(sad, (-420, -100, 880), (-90, 100, 970), 7, .8), "saddle" if basket else "vinyl"), SV, (0, 1, 2, 3))
    ring = lathe([(.082, -.0015), (.095, -.0015), (.095, .0015), (.082, .0015)], 28, axis="y").moved(bb + (0, -.045, 0))
    t.add(swatch(ring, "zinc"), SV, (0, 1))
    t.add(swatch(tube([bb + (0, -.065, 0), bb + (0, .065, 0)], .02, 10), "zinc"), SV, (0, 1))
    for z in (.090, -.090):  # chain
        t.add(swatch(bar(bb + (0, -.045, z), (xr, -.045, R + z * .42), .004, .008), "rusty"), SV, (0, 1))
    for x in (xf, xr):
        k = lathe([(R - .012, .006), (R - .030, .0165), (R - .010, .019), (R, .006), (R, -.006), (R - .010, -.019), (R - .030, -.0165), (R - .012, -.006)], 40, axis="y", flat=1)
        t.add(k.moved((x, 0, R)), "polymer_black", (0, 1, 2, 3), rate=.5)
        t.add(swatch(lathe([(R - .032, .013), (R - .044, .010), (R - .047, 0), (R - .044, -.010), (R - .032, -.013)], 32, axis="y").moved((x, 0, R)), "zinc"), SV, (0, 1, 2))
        t.add(swatch(tube([(x, -.045, R), (x, .045, R)], .017, 10), "zinc"), SV, (0, 1))
        for i in range(32):
            a = i * 2 * np.pi / 32
            h = a + (.5 if i % 4 < 2 else -.5)
            sd = .024 if i % 2 else -.024
            t.add(swatch(tube([(x + .018 * np.cos(h), sd, R + .018 * np.sin(h)), (x + (R - .045) * np.cos(a), 0, R + (R - .045) * np.sin(a))], .0011, 3, caps=False), "zinc"), SV, (0,), rate=0, ao=.9)
        if basket:
            t.add(_guard(20 if x > 0 else 10, 150 if x > 0 else 170, R + .022, .052).moved((x, 0, R)), paint, (0, 1, 2))
        t.hit(k.moved((x, 0, R)), "polymer_black", .02)
    t.hit(join(*(tube([p, q], .016, 6) for p, q, _ in tubes)), "paint_colour", 0)
    e = .17 if basket else .33
    t.hit(tube([(e, -.285, .99), (.33, 0, 1.02), (e, .285, .99)], .014, 6), "steel_painted_dark", 0)
    if basket:
        for sg in (1, -1):
            t.add(swatch(tube([(-.70, sg * .055, .72), (xr, sg * .062, R)], .005, 6), "black"), SV, (0, 1))
            t.add(swatch(tube(smooth([(-.24, sg * .04, .72), (-.40, sg * .065, .725), (-.76, sg * .065, .725)], 3), .0055, 6), "black"), SV, (0, 1, 2))
        for x in np.linspace(-.72, -.40, 5):
            t.add(swatch(tube([(x, -.065, .725), (x, .065, .725)], .004, 5), "black"), SV, (0, 1))
        _basket(t, (.565, 0, .87))
    t.add(swatch(tube([(-.13, .05, .27), (-.17, .15, .012)], .007, 6), "zinc"), SV, (0, 1))
    return t.finish()


def _basket(t, at):
    """Wire basket, 34 x 26 x 22 cm, tapered."""
    x0, _, z0 = at
    lo, hi = (.13, .105), (.17, .135)
    corner = lambda f, i: np.array([(lo[1] + (hi[1] - lo[1]) * f) * (1, 1, -1, -1)[i], (lo[0] + (hi[0] - lo[0]) * f) * (-1, 1, 1, -1)[i], -.11 + .22 * f]) + (x0, 0, z0)
    for f, r in ((0, .003), (.33, .0016), (.66, .0016), (1, .004)):
        P = [corner(f, i) for i in (0, 1, 2, 3, 0)]
        t.add(swatch(tube(P, r, 5, caps=False), "zinc"), SV, (0, 1) if f in (0, 1) else (0,), ao=.9)
    for i in range(4):
        for q in np.linspace(0, 1, 9)[:-1]:
            a, c = (corner(f, i) * (1 - q) + corner(f, (i + 1) % 4) * q for f in (0, 1))
            t.add(swatch(tube([a, c], .0015, 4, caps=False), "zinc"), SV, (0, 1), ao=.9)
    for q in np.linspace(.1, .9, 8):
        a, c = corner(0, 0) * (1 - q) + corner(0, 1) * q, corner(0, 3) * (1 - q) + corner(0, 2) * q
        t.add(swatch(tube([a, c], .0015, 4, caps=False), "zinc"), SV, (0, 1), ao=.9)


# --- lorry ------------------------------------------------------------------------------------------------------------------------
CAB = Model(
    Body(top=[(1240, 1270), (2000, 1270), (2950, 1262)], width=[(1240, 985), (1800, 1000), (2500, 996), (2880, 962)],
         section=[(380, 40), (500, 14), (800, 0), (1100, 0), (1112, 7), (1300, 20)], nose=[(380, 2850), (520, 2896), (900, 2912), (1250, 2905), (1320, 2890)],
         tail=[(380, 1262), (1300, 1262)], floor=[(1200, 480), (2900, 470)], axles=(2150,), wheel=(388, 212, 222), track=970,
         roof=[(1240, 2225), (1900, 2262), (2400, 2240), (2620, 2180), (2760, 2100)], screen=[(1200, 2925), (1320, 2902), (1600, 2846), (1900, 2766), (2120, 2660), (2220, 2560)],
         back=[(1200, 1262), (2260, 1262)], cabin=[(1200, 985), (1300, 978), (1700, 948), (2050, 902), (2180, 868), (2280, 820)],
         bow=(70, 0), glass_bow=(80, 0), corner=(110, 24, 40, 40), pillar=54, crown=(10, 34), arch=54, bumper=((520, 740), 2620, -9000, 26), lip=10),
    (1200, -1060, 330), (3000, 1060, 2340),
    side_glass=[([(2660, 1330), (2560, 1860), (2440, 2040), (1640, 2060), (1640, 1330)], 44)], front_glass=([(-855, 1330), (855, 1330), (770, 2085), (-770, 2085)], 90),
    back_glass=[([(-500, 1500), (500, 1500), (480, 1980), (-480, 1980)], 60)],
    doors=[([(2660, 860), (2700, 1290), (2585, 1900), (2470, 2110), (1560, 2130), (1560, 860)], 40)],
    lamp=[(600, 800), (600, 940), (830, 940), (830, 800)], bowls=((.71, .87, .062),), lamp_box=(.59, .79, .25, .16), blink=[(850, 800), (850, 940), (1100, 940), (1100, 800)],
    grille=[(-560, 800), (-560, 950), (560, 950), (560, 800)], waist=1.33, seats=dict(driver=(1.86, .48, 1.13), passenger=(1.86, -.44, 1.13), mirror=None), dash=(2.70, 0, 1.30), dash_w=1.56,
    mirrors=(2.62, 1.0, 1.62), handles=[(1.70, 1.20)], plates=(2.945, .62, 0, 0), behind=1.5, lamp_from=2.6, under=(.50, .93),
    wipers=[((2.90, .60, 1.33), (2.80, .10, 1.52), (.97, 0, .25)), ((2.90, -.05, 1.33), (2.80, -.55, 1.52), (.97, 0, .25))])


def dropside(t: Thing, side):
    """Chassis, twin rear wheels, timber bed with hinged sides, headboard, and what is left on it at ten in the morning."""
    steel = lambda k, lv=(0, 1, 2), **kw: t.add(swatch(k, "steel"), SV, lv, **kw)
    for y in (-.38, .38):
        steel(box((-2.80, y - .035, .62), (2.5, y + .035, .80), .006), (0, 1, 2, 3))
    for x in (-2.2, -1.5, -.4, .3, 1.0):
        steel(box((x - .04, -.98, .80), (x + .04, .98, .90), .004), (0, 1))
    rear = replace(CAB.body, axles=(-1250,))
    wheels(t, rear, cover="steel")
    wheels(t, replace(rear, track=970 - 235), cover="steel", levels=(0, 1))
    t.add(tube([(-1.25, -.7, .38), (-1.25, .7, .38)], .06, 10), "polymer_black", (0, 1))
    t.add(mesh(s.sphere((-1250, 0, 380), 165), (-1420, -170, 210), (-1080, 170, 550), 16, 2), "polymer_black", (0, 1))
    steel(tube([(.35, -.62, .60), (1.0, -.62, .60)], .20, 18), (0, 1, 2), dirt=1.2)  # fuel tank
    for y in np.linspace(-.93, .93, 13):  # boards of the bed
        t.add(box((-2.90, y - .069, .90), (1.14, y + .069, .935), .003), "timber_deck", (0, 1))
    t.add(box((-2.90, -1.0, .895), (1.14, 1.0, .930)), "timber_deck", (2, 3))
    t.hit(box((-2.92, -1.03, .88), (1.16, 1.03, .935)), "timber_deck", 0)
    # Sides: three boards in steel frames, hinged below, latched at the posts.
    runs = [((-2.92, sg * 1.02), (1.14, sg * 1.02)) for sg in (1, -1)] + [((-2.94, -1.0), (-2.94, 1.0))]
    for (xa, ya), (xb, yb) in runs:
        for i in range(3):
            z = .955 + i * .125
            t.add(bar((xa, ya, z + .058), (xb, yb, z + .058), .024, .118, .003), "timber_deck", (0, 1, 2))
        t.hit(bar((xa, ya, 1.13), (xb, yb, 1.13), .04, .38), "timber_deck", 0)
        n = 5 if abs(xb - xa) > 1 else 3
        for q in np.linspace(.03, .97, n):
            x, y = xa + (xb - xa) * q, ya + (yb - ya) * q
            o = np.array([0, np.sign(ya) * .02, 0]) if abs(xb - xa) > 1 else np.array([-.02, 0, 0])
            steel(box(np.add((x - .022, y - .022, .90), o), np.add((x + .022, y + .022, 1.345), o), .003), (0, 1))
    steel(box((1.14, -1.02, .90), (1.18, 1.02, 1.0), .003))
    for z in np.linspace(1.06, 1.94, 5):
        steel(bar((1.16, -1.0, z), (1.16, 1.0, z), .03, .04, .004), (0, 1, 2))
    for y in (-1.0, -.35, .35, 1.0):
        steel(bar((1.16, y, .9), (1.16, y, 1.98), .04, .04, .004, up=(1, 0, 0)), (0, 1, 2))
    for sg in (1, -1):
        q = box((-1.75, sg * .96 - .14, .855), (-.75, sg * .96 + .14, .862), .002)
        t.add(q, "polymer_black", (0, 1))
        lamp = box((-2.96, sg * .72 - .17, .66), (-2.90, sg * .72 + .17, .77), .008)
        t.add(project(lamp, "tail_lorry", (0, sg * .55, .66), (0, sg, 0), (0, 0, 1), (.34, .11)), SV, (0, 1, 2), ao=1.0)
        t.add(box((-1.80, sg * .96 - .13, .30), (-1.79, sg * .96 + .13, .62)), "polymer_black", (0, 1))
        steel(tube([(2.60, sg * .96, 1.35), (2.70, sg * 1.10, 1.36), (2.70, sg * 1.12, 1.95), (2.60, sg * .92, 2.0)], .010, 8), (0, 1))
    from .coach import plate
    plate(t, (-2.955, 0, .70), "plate_7", back=True)
    # Load: sacks on a pallet, a mixer drum's worth of tools, a rope over the headboard.
    rng = np.random.default_rng(5)
    for i in range(3):
        for j in range(4):
            for z in range(3 if i else 2):
                k = mesh(s.box((0, 0, 0), (560, 360, 118), 48), (-285, -185, -62), (285, 185, 62), 16, 1.5)
                k.V[:, 2] += .010 * np.sin(k.V[:, 0] * 9 + i + z) * (k.V[:, 2] > 0)
                a = rng.normal(0, 3)
                t.add(k.moved((.72 - i * .60, -.62 + j * .40, 1.0 + z * .112), s.rot("z", a)), "render_warm", (0, 1), rate=2)
        t.add(box((.44 - i * .60, -.82, .94), (1.0 - i * .60, .78, .94 + .112 * (3 if i else 2)), .04), "render_warm", (2, 3))
    t.hit(box((-.78, -.82, .94), (1.0, .78, 1.27)), "render_warm", 0)
    t.add(tube(smooth([(-1.0, -.7, .955), (-1.6, -.5, .96), (-2.2, -.62, .955), (-2.6, -.2, .96), (-2.0, .1, .955)], 6), .018, 8), "polymer_black", (0, 1))


lorry = functools.partial(car, m=CAB, paint="car_paint", cover="cream", plate_no=7, cloth="seat_blue", age=1.3, extra=dropside)
