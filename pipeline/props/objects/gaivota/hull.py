"""Outside of the helicopter: skin, doors, glass, cowling, tail, skids and what is bolted to them."""
from __future__ import annotations

import numpy as np
import shapely

from ...kit import sdf as s
from ...kit.mesh import Model, inset, loft, patch, pipe, plate, rounded, sheet, solid, turned, unit
from . import shape as k
from .shape import GAP, WALL, panel, polys, skin

MIR = np.diag([-1.0, 1, 1])


def both(m: Model, node, *parts):
    """Adds parts built for the right side and their mirror images."""
    for p in parts:
        m.add(node, p, p.moved(MIR))


def seal(poly, r=0.0065, off=0.0, mat="seal", step=0.11, **kw):
    """Rubber section that runs round an opening in the skin."""
    ring = shapely.segmentize(shapely.geometry.polygon.orient(poly.simplify(.0012)).exterior, step)
    x, _ = skin(np.asarray(ring.coords), off)
    x = np.vstack([x, x[1:2]])
    return pipe(x, r, mat, sides=5, caps=False, levels=2, **kw)


def liner(poly, mat, off=WALL, h=0.11, **kw):
    """The same skin seen from inside."""
    return patch(k.inner(off), poly, h, mat, lip=0.002, depth=0.004, metric=k.metric, flip=True, atlas="gaivota_in", **kw)


def skin_and_doors(m: Model):
    body = k.HALF.difference(k.FULL_CUTS)
    # Joints of the skin follow the frames of the structure.
    cuts = [2.30, 1.10, -0.55, -1.32]
    for a, b in zip([k.NOSE + 1, *cuts], [*cuts, k.POD_END - 1]):
        bay = shapely.box(float(k.u_of(a)) if a < k.NOSE else -1, -1, float(k.u_of(b)) if b > k.POD_END else 99, 9)
        for p in polys(body.intersection(bay)):
            if p.area > 0.002:
                both(m, "body", panel(inset(p, 0.0007), "paint", lip=0.0012, depth=WALL, name="skin"))
    for w, tint in ((k.QUARTER, "glass_tinted"), (k.SCREEN, "glass"), (k.CHIN, "glass_tinted")):
        pane = inset(w, GAP * 0.8)
        # A painted border hides the bond line, as on every glued windscreen.
        rim = pane.difference(inset(w, 0.026))
        both(m, "body", panel(rim, "frit", lip=0, depth=0.004, off=-0.002, name="frit", h=0.07),
             sheet(lambda p: skin(p, -0.0025), inset(w, 0.025), 0.06, tint, metric=k.metric), seal(w, 0.0055, -0.003))
    post = k.strip(2.555, 1.40, g0=k.G - 0.032, g1=k.G)
    both(m, "body", panel(post, "frit", lip=0.001, depth=0.02, off=0.0015, name="post", h=0.07))

    for sg, side in ((1, "r"), (-1, "l")):
        M = np.eye(3) if sg > 0 else MIR
        # Crew door, hinged at its front edge.
        hinge = skin([[float(k.u_of(2.07)), float(k.g_of(2.07, 1.0))]])[0][0] * [sg, 1, 1]
        m.node(f"door_crew_{side}", pivot=hinge, axis=[0, 1, 0], range=[0, -1.25 * sg])
        m.node(f"door_slide_{side}", pivot=(0, 0, 0), slide=[0, 0, 1], travel=k.DOOR_TRAVEL, out=[0.075 * sg, 0, 0])
        for node, door, win in ((f"door_crew_{side}", k.CREW, k.CREW_WINDOW), (f"door_slide_{side}", k.SLIDE, k.SLIDE_WINDOW)):
            leaf = inset(door, GAP).difference(win)
            glass = inset(win, 0.004)
            parts = [panel(leaf, "paint", lip=0.0028, depth=WALL - 0.004, name="door"), seal(win, 0.0075, 0.0005), seal(inset(door, 0.010), 0.008, -WALL + 0.004),
                     sheet(lambda p: skin(p, -0.004), glass, 0.06, "glass_tinted", metric=k.metric),
                     liner(inset(door, 0.022).difference(win.buffer(0.018)), "trim", WALL - 0.002, name="door_trim"),
                     # The return of the window opening, seen from inside.
                     liner(win.buffer(0.022).difference(win), "seal_in", WALL + 0.004, h=0.07, name="door_bead")]
            for p in parts:
                m.add(node, p.moved(M) if sg < 0 else p)
        handle(m, side, M)


def handle(m, side, M):
    """Flush lever in a dished recess, one on each door, and the steps and grips a crew uses."""
    def lever(p0, node):
        x, n = skin([p0])
        x, n = x[0], n[0]
        t = unit(np.cross([0, 0, 1.0], n))
        R = np.column_stack([t, np.cross(n, t), n])
        dish = s.cut(s.box((0, 0, 0.4), (150, 62, 3), 1.2), s.ellipsoid((0, 0, 7), (62, 22, 16)), r=0.8)
        arm = s.join(s.tube([(-38, 0, 3.5), (-20, 0, 7.5), (34, 0, 8)], 5.2, 8), s.cyl((-40, 0, -6), (-40, 0, 5), 9, 1), r=3)
        q = solid(s.join(dish, arm), (-78, -34, -7), (78, 34, 16), "handle", h=1.2, error=0.18, name="handle", R=R, t=x)
        m.add(node, q.moved(M) if side == "l" else q)
    lever([float(k.u_of(1.27)), float(k.g_of(1.27, 1.03))], f"door_crew_{side}")
    lever([float(k.u_of(0.90)), float(k.g_of(0.90, 1.03))], f"door_slide_{side}")
    # Rail above and below the opening that carries the sliding door aft.
    for z, y0, y1, r in ((1.905, 1.02, -1.86, 0.013), (0.985, -0.50, -1.80, 0.011)):
        y = np.linspace(y0, y1, 30)
        rail, n = skin(np.column_stack([k.u_of(y), k.g_of(y, np.full(30, z))]), 0.010)
        side_dir = n
        p = pipe(rail, r, "rail", sides=8, levels=3, name="rail")
        m.add("body", p.moved(M) if side == "l" else p)


def ellipse_rings(tab, n=40, under=np.pi):
    """Rings from rows (y, z centre, half width, half height up, half height down, exponent). `under` < pi leaves them open below."""
    f = np.linspace(0, 2 * np.pi, n, endpoint=False) if under == np.pi else np.linspace(-under, np.pi + under, n)
    c, q = np.cos(f), np.sin(f)
    out = []
    for y, z, w, hu, hd, e in tab:
        x = w * np.sign(c) * np.abs(c) ** (2 / e)
        h = np.where(q > 0, hu, hd) * np.sign(q) * np.abs(q) ** (2 / e)
        out.append(np.column_stack([x, np.full(n, y), z + h]))
    return np.array(out)


def smooth_rows(rows, n):
    from scipy.interpolate import PchipInterpolator
    r = np.asarray(rows, float)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(r[:, :5], axis=0), axis=1))])
    return PchipInterpolator(t, r)(np.linspace(0, t[-1], n))


def cowling(m: Model):
    """Engines and gearbox under one fairing. It stands on the roof with a joint a finger's breadth wide."""
    rows = [(1.02, 1.985, .10, .02, .06, 2.0), (0.95, 1.985, .27, .10, .06, 2.2), (0.75, 1.98, .40, .245, .1, 2.4), (0.45, 1.97, .485, .415, .1, 2.6), (0.12, 1.96, .53, .545, .1, 2.7),
            (-0.25, 1.96, .555, .575, .1, 2.8), (-0.75, 1.96, .565, .555, .1, 2.8), (-1.25, 1.96, .54, .495, .1, 2.7), (-1.75, 1.955, .465, .405, .1, 2.6), (-2.2, 1.95, .35, .285, .1, 2.4), (-2.6, 1.95, .22, .165, .1, 2.2), (-2.85, 1.955, .12, .085, .06, 2.0)]
    m.add("body", loft(ellipse_rings(smooth_rows(rows, 46), 44, .45), "paint", name="cowl", closed=False))
    # Skirt: a dark seam where the cowling meets the roof.
    # Mast fairing and swashplate boot.
    fair = turned([(.30, 2.44), (.245, 2.53), (.20, 2.60), (.172, 2.685), (.168, 2.70), (.13, 2.70), (.13, 2.60)], "paint", (0, 0.0, 0), sides=32, name="mast_fairing")
    m.add("body", fair, turned([(.135, 2.66), (.128, 2.72), (.139, 2.745), (.122, 2.77), (.133, 2.795), (.115, 2.82), (.125, 2.845), (.075, 2.86)], "boot", sides=28, name="boot"))
    for sg in (1, -1):
        M = np.eye(3) if sg > 0 else MIR
        # Exhaust: a flattened pipe that turns out and up, blued by heat.
        path = np.array([(.27, -1.40, 2.30), (.30, -1.62, 2.315), (.355, -1.80, 2.335), (.445, -1.94, 2.355)])
        p = s.smooth_path(path, 7)
        t = unit(np.gradient(p, axis=0))
        up = np.array([0, 0, 1.0])
        a = unit(np.cross(t, up)); b = np.cross(a, t)
        f = np.linspace(0, 2 * np.pi, 28, endpoint=False)
        for w, h, mat, rows_ in ((.105, .082, "exhaust", p), (.099, .076, "soot", p[8:])):
            j = slice(None) if mat == "exhaust" else slice(8, None)
            rg = rows_[:, None] + a[j][:, None] * (np.cos(f) * w)[None, :, None] + b[j][:, None] * (np.sin(f) * h)[None, :, None]
            q = loft(rg, mat, name=mat)
            if mat == "soot":
                q.N, q.F = -q.N, q.F[:, ::-1]
            m.add("body", q.moved(M) if sg < 0 else q)
        collar = pipe(np.vstack([p[7] + a[7] * np.cos(x) * .118 + b[7] * np.sin(x) * .095 for x in np.linspace(0, 2 * np.pi, 30)]), .008, "steel_dark", sides=6, caps=False)
        m.add("body", collar.moved(M) if sg < 0 else collar)
        # Intake: a sunk mesh behind a frame, on the flank ahead of the engine.
        y0, z0 = 0.33, 2.235
        n = unit([0.93, 0.16, 0.33]); tt = unit(np.cross([0, 0, 1.0], n)); R = np.column_stack([tt, np.cross(n, tt), n])
        frame = s.cut(s.box((0, 0, 0), (440, 210, 26), 6), s.prism([(-196, -80, 26), (196, -80, 26), (196, 80, 26), (-196, 80, 26)], "z", -7, 40, 1.0), r=1.5)
        g = solid(frame, (-222, -107, -14), (222, 107, 14), "paint", h=3.2, error=0.5, name="intake", R=R, t=(.468, y0, z0))
        w = plate(rounded(.40, .168, .026), .004, "mesh", R=R, t=np.array([.468, y0, z0]) + n * -.0005, name="intake_mesh")
        m.add("body", *(x.moved(M) if sg < 0 else x for x in (g, w)))


def aerofoil(c, t, n=17):
    """Closed symmetric section, chord c along +x from the nose, thickness ratio t. (2n - 2, 2)."""
    x = (1 - np.cos(np.linspace(0, np.pi, n))) / 2
    y = 5 * t * (0.2969 * np.sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)
    return np.vstack([np.column_stack([x, y]), np.column_stack([x, -y])[-2:0:-1]]) * c


def tail(m: Model):
    boom = k.strip(k.POD_END, k.BOOM_END + 0.02)
    both(m, "body", panel(boom, "paint", h=(0.30, 0.075), lip=0, depth=0.006, name="boom"))
    # Drive shaft cover along the top of the boom.
    rows = [(-2.45, 2.02, .075, .075, .06, 2.4), (-2.9, 2.01, .082, .088, .06, 2.6), (-4.2, 2.005, .078, .082, .06, 2.6), (-5.6, 2.0, .070, .076, .06, 2.6), (-5.95, 2.0, .05, .05, .05, 2.2)]
    m.add("body", loft(ellipse_rings(smooth_rows(rows, 20), 24), "paint", name="spine", caps=True))

    def blade(st, mat="paint", name="fin", tip=True):
        """Skin through sections (origin of the nose, chord vector, thickness vector, chord, ratio)."""
        rings = []
        for o, cx, th, c, t in st:
            a = aerofoil(c, t)
            rings.append(np.asarray(o) + a[:, :1] * np.asarray(cx, float) + a[:, 1:] * np.asarray(th, float))
        rings = np.array(rings)
        if tip:  # close with a round cap of three shrinking rings
            d = rings[-1].mean(0) - rings[-2].mean(0)
            d = d / np.linalg.norm(d)
            h = st[-1][3] * st[-1][4] * 0.55
            mid = np.array([o + np.clip((p - o) @ np.asarray(st[-1][1], float), 0, st[-1][3]) * np.asarray(st[-1][1], float) for p, o in ((q, np.asarray(st[-1][0], float)) for q in rings[-1])])
            for f in (0.35, 0.7, 0.92):
                rings = np.vstack([rings, (mid + (rings[len(st) - 1] - mid) * np.sqrt(1 - f * f) + d * h * f)[None]])
        return loft(rings, mat, name=name, caps=True)

    back, right = (0, -1.0, 0), (1.0, 0, 0)
    fin = [((0, -5.45, 1.80), .98, .155), ((0, -5.66, 2.05), .90, .16), ((0, -5.93, 2.45), .82, .165), ((0, -6.11, 2.75), .72, .155), ((0, -6.30, 3.08), .57, .13)]
    m.add("body", blade([(o, back, right, c, t) for o, c, t in fin]))
    low = [((0, -5.62, 1.95), .92, .12), ((0, -5.82, 1.62), .74, .12), ((0, -6.05, 1.30), .50, .12)]
    m.add("body", blade([(o, back, right, c, t) for o, c, t in low]))
    skid = pipe([(0, -5.98, 1.36), (0, -6.18, 1.19), (0, -6.44, 1.13), (0, -6.56, 1.15)], .013, "steel_dark", sides=10, bend=6)
    m.add("body", skid)
    for sg in (1, -1):
        M = np.eye(3) if sg > 0 else MIR
        st = [((.10, -4.98, 1.86), back, (0, 0, 1.0), .40, .13), ((.55, -5.00, 1.87), back, (0, 0, 1.0), .385, .125), ((1.06, -5.03, 1.88), back, (0, 0, 1.0), .36, .12)]
        end = [((1.085, -4.99, 1.62), back, right, .33, .09), ((1.075, -4.95, 1.86), back, right, .52, .085), ((1.085, -5.10, 2.17), back, right, .32, .09)]
        for p in (blade(st, name="stabiliser", tip=False), blade(end, name="endplate")):
            m.add("body", p.moved(M) if sg < 0 else p)
        # Dome over the lower tip of the endplate: closes the open root of the section.
    # Tail gearbox on the left of the fin.
    x, y, z = k.TAIL_HUB * 1000
    box = s.join(s.lathe([(0, -20), (78, -20), (86, 20), (70, 90), (44, 150), (0, 158)], (20, y, z), (-1, 0, 0), 6), s.cyl((60, y, z), (-60, y, z), 62, 8), r=14)
    box = s.join(box, s.around(s.cyl((-60, y + 52, z), (-72, y + 52, z), 5, .6), "x", 8, (0, y, z)), r=0.6)
    m.add("body", solid(box, (-150, y - 95, z - 95), (70, y + 95, z + 95), "gearbox", h=2.4, error=0.35, name="gearbox"))


def skids(m: Model):
    """Cross tubes bow under load; each skid with its half of the tubes turns about the belly fitting."""
    for sg, side in ((1, "r"), (-1, "l")):
        M = np.eye(3) if sg > 0 else MIR
        pivot = np.array([.36 * sg, 0, .53])
        n = f"skid_{side}"
        m.node(n, pivot=pivot, axis=[0, 0, -1.0 * sg], range=[-0.055, 0.03])
        parts = []
        y0, y1 = k.SKID_Y
        toe = [(k.SKID_X, y0 - .06, .075), (k.SKID_X, y0, k.SKID_R), (k.SKID_X, 0, k.SKID_R), (k.SKID_X, y1 - .25, k.SKID_R), (k.SKID_X, y1, .055), (k.SKID_X, y1 + .22, .125), (k.SKID_X, y1 + .37, .255), (k.SKID_X, y1 + .43, .385)]
        parts.append(pipe(toe, k.SKID_R, "skid", sides=16, bend=5, name="skid"))
        for y in k.CROSS_Y:
            lean = -.05 if y > 0 else .05
            path = [(.02, y, .505), (.30, y, .502), (.52, y, .470), (.74, y + lean * .3, .355), (.92, y + lean * .8, .175), (k.SKID_X, y + lean, .070)]
            parts.append(pipe(path, [.034, .034, .033, .031, .029, .028], "skid", sides=14, bend=6, name="cross"))
            # Saddle that clamps the cross tube to the skid, with its bolts.
            yy = (y + lean) * 1000
            sad = s.join(s.meet(s.offset(s.cyl((1020, yy - 75, 42), (1020, yy + 75, 42), 42, 2), 7), s.box((1020, yy, 60), (130, 150, 110), 3), r=2), s.cone((985, yy, 105), (1021, yy, 60), 38, 52, 4), r=9)
            sad = s.join(sad, *[s.cyl((1020 + a * 40, yy + b * 56, 40), (1020 + a * 40, yy + b * 56, 76), 6.5, .8) for a in (1, -1) for b in (1, -1)], r=1)
            parts.append(solid(sad, (955, yy - 82, -8), (1085, yy + 82, 150), "clamp", h=2.4, error=0.3, name="saddle"))
        # Wear shoes and the step a boot looks for.
        for a, b in ((-1.36, -.62), (-.42, .42), (.62, 1.34)):
            sh = s.meet(s.offset(s.cyl((1020, a * 1000, 42), (1020, b * 1000, 42), 42, 3), 4.5), s.half("z", 17), r=1)
            parts.append(solid(sh, (965, a * 1000 - 6, -6), (1075, b * 1000 + 6, 20), "shoe", h=3.0, error=0.3, name="shoe"))
        board = s.join(s.box((1000, 60, 232), (165, 930, 9), 2.5), s.box((1000, 60, 222), (150, 900, 16), 3), r=2)
        parts.append(solid(board, (910, -412, 210), (1090, 532, 240), "tread", h=4, error=0.4, name="step"))
        for y in (-.30, .42):
            parts.append(pipe([(k.SKID_X, y, .05), (k.SKID_X - .005, y, .14), (1.0, y, .222)], .014, "skid", sides=8, bend=3))
        for p in parts:
            m.add(n, p.moved(M) if sg < 0 else p)
    # Belly fittings.
    for y in k.CROSS_Y:
        for x in (.30, -.30):
            f = s.join(s.box((x * 1000, y * 1000, 508), (130, 120, 34), 6), s.cyl((x * 1000 - 50, y * 1000, 503), (x * 1000 + 50, y * 1000, 503), 48, 4), r=8)
            m.add("body", solid(f, (x * 1000 - 70, y * 1000 - 65, 450), (x * 1000 + 70, y * 1000 + 65, 556), "clamp", h=3, error=0.4, name="fitting"))


def fittings(m: Model):
    """Lights, aerials, cutters, handles, tow and fuel points."""
    def lens(name, at, axis, r=22, h=26, mat="lens"):
        a = np.asarray(at, float) * 1000
        d = unit(axis)
        dome = s.lathe([(0, -4), (r, -4), (r, h * .35), (r * .86, h * .72), (r * .5, h * .95), (0, h)], a, d, 1.5)
        b = 1.4 * r + h
        m.add("body", solid(dome, a - b, a + b, f"{mat}#{name}", h=1.4, error=0.2, name=name), solid(s.lathe([(0, -10), (r * 1.25, -10), (r * 1.25, -1), (r * 1.05, 1), (0, 1)], a, d, 1), a - b, a + b, "steel_dark", h=1.6, error=0.25, name="lamp_base"))
    lens("beacon", (0, -2.02, 2.335), (0, .1, 1), 34, 52, "lens_red")
    lens("nav_l", (-1.098, -5.13, 1.90), (-1, .12, 0), 15, 30, "lens_red")
    lens("nav_r", (1.098, -5.13, 1.90), (1, .12, 0), 15, 30, "lens_green")
    lens("strobe", (0, -6.90, 3.03), (0, -1, .15), 14, 24, "lens_clear")
    # Landing lamp in the belly, on a pivot.
    a = np.array([170.0, 1960, 575])
    d = unit([0, .86, -.5])
    can_ = s.cut(s.lathe([(0, -70), (62, -52), (84, 0), (84, 26), (0, 26)], a, d, 3), s.lathe([(0, 8), (76, 8), (76, 60), (0, 60)], a, d, .5), r=1)
    m.add("body", solid(can_, a - 130, a + 130, "steel_dark", h=2.6, error=.35, name="landing_lamp"),
          solid(s.lathe([(0, 10), (75, 10), (75, 16), (50, 20), (0, 22)], a, d, .8), a - 90, a + 90, "lens_clear#landing", h=2.2, error=.25, name="landing_glass"))
    # Wire cutters: a blade above the screen and one under the chin.
    top = s.side([(1395, 1950), (1235, 1975), (1290, 2130), (1425, 2215), (1440, 2205), (1345, 2090), (1350, 2030)], -4, 4, 1.0, 6)
    m.add("body", solid(top, (-8, 1225, 1935), (8, 1450, 2225), "steel_dark", h=2, error=.25, name="cutter"))
    low = s.side([(2020, 610), (1840, 590), (1900, 470), (2080, 360), (2095, 370), (1985, 480), (1975, 540)], -4, 4, 1.0, 6)
    m.add("body", solid(low, (-8, 1830, 350), (8, 2105, 620), "steel_dark", h=2, error=.25, name="cutter"))
    # Aerials.
    whip = lambda p, q, r: pipe([p, q], [r, r * .45], "aerial", sides=7, levels=2)
    m.add("body", whip((0, -3.35, 2.09), (0, -3.72, 2.62), .006), whip((.0, -2.9, 1.46), (0, -3.25, .98), .006))
    blade_ = s.side([(-3990, 1600), (-4170, 1595), (-4205, 1425), (-4120, 1422)], -5, 5, 3.5, 12)
    m.add("body", solid(blade_, (-7, -4215, 1415), (7, -3980, 1610), "aerial", h=2.2, error=.3, name="blade_aerial"))
    gps = s.ellipsoid((0, 1100, 2026), (58, 78, 30))
    m.add("body", solid(gps, (-60, 1020, 1996), (60, 1180, 2058), "lens_clear", h=2.4, error=.3, name="gps"))
    # Tie-down ring and tow points under the belly.
    for x in (.18, -.18):
        r = s.join(s.torus((x * 1000, 1500, 520), "x", 15, 3.6), s.box((x * 1000, 1500, 540), (22, 46, 14), 3), r=2)
        m.add("body", solid(r, (x * 1000 - 14, 1474, 498), (x * 1000 + 14, 1526, 550), "steel_dark", h=1.1, error=.15, name="ring"))
    # Pitot tubes on the nose.
    for x in (.17, -.17):
        m.add("body", pipe([(x, 2.44, .80), (x, 2.52, .735), (x, 2.60, .73), (x, 2.735, .73)], [.013, .011, .0095, .0085], "steel", sides=10, bend=4, name="pitot", levels=2))
    # Wipers rest at the foot of each screen.
    for sg, side in ((1, "r"), (-1, "l")):
        foot = skin([[float(k.u_of(2.56)), float(k.G - .14 * k.G / np.interp(k.u_of(2.56), k._u, k._LEN))]], .012)[0][0] * [sg, 1, 1]
        m.node(f"wiper_{side}", pivot=foot, axis=[0, .72, -.69], range=[0, 1.15 * sg])
        # Parked upright beside the centre post, out of the crew's way.
        y = np.linspace(2.49, 1.93, 12)
        L = np.interp(k.u_of(y), k._u, k._LEN)
        g = k.G - np.linspace(.115, .075, 12) * k.G / L
        arm = skin(np.column_stack([k.u_of(y), g]), .020)[0] * [sg, 1, 1]
        rub = skin(np.column_stack([k.u_of(y[2:]), g[2:]]), .006)[0] * [sg, 1, 1]
        m.add(f"wiper_{side}", pipe(np.vstack([foot, arm]), [.0065, .005, .0035], "aerial", sides=6, levels=2), pipe(rub, .0045, "seal", sides=5, levels=2))


def build(m: Model):
    skin_and_doors(m)
    cowling(m)
    tail(m)
    skids(m)
    fittings(m)
