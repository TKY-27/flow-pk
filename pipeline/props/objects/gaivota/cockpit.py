"""Instrument panel, console, flight controls. Faces are drawn, needles are nodes that turn."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from textures.core import smooth
from textures.signs import font

from ...kit import sdf as s
from ...kit.atlas import Stamp
from ...kit.mesh import Model, pipe, sheet, solid
from ...kit.paint import base, dust, enamel, grime, label, leather, over, plain, polymer, steel, tone, worn
from . import shape as k

IN = dict(atlas="gaivota_in")
TILT = 14.0
O = np.array([0.0, 2.035, 1.165])                       # middle of the panel's face
N = np.array([0, -np.cos(np.radians(TILT)), np.sin(np.radians(TILT))])
X, UP = np.array([1.0, 0, 0]), None
UP = np.cross(N, X) * -1 if np.cross(N, X)[2] < 0 else np.cross(N, X)
FR = np.column_stack([X, UP, N])                        # panel frame: right, up, towards the crew
WHITE, GREEN, AMBER, RED = (.72, .72, .69), (.03, .42, .07), (.72, .36, .02), (.60, .02, .012)


def at(x, y, z=0.0):
    """Panel millimetres to model metres."""
    return O + FR @ (np.array([x, y, z]) / 1000)


def dial(d, scale, ticks, minor, labels, title, unit="", arcs=(), size=.115, sub=None, px=14):
    """Face of a round instrument. `scale` is [(value, degrees clockwise from the top)], `arcs` (from, to, colour)."""
    n = int(d * px)
    ss = 3
    im = Image.new("RGB", (n * ss, n * ss), (24, 24, 25))
    g = ImageDraw.Draw(im)
    c, R = n * ss / 2, n * ss / 2
    v, a = zip(*scale)
    ang = lambda x: np.radians(np.interp(x, v, a))
    P = lambda x, r: (c + R * r * np.sin(ang(x)), c - R * r * np.cos(ang(x)))
    srgb = lambda col: tuple(int(255 * np.sqrt(q)) for q in col)
    for lo, hi, col in arcs:
        pts = [P(x, .90) for x in np.linspace(lo, hi, 60)]
        g.line(pts, fill=srgb(col), width=int(R * .055))
    for x in minor:
        g.line([P(x, .94), P(x, .86)], fill=srgb(WHITE), width=max(1, int(R * .014)))
    for x in ticks:
        g.line([P(x, .94), P(x, .79)], fill=srgb(WHITE), width=int(R * .030))
    f = font("Inter", R * size * 2, 600)
    for x, txt in labels:
        g.text(P(x, .62), txt, font=f, fill=srgb(WHITE), anchor="mm")
    y = -.24
    for txt, sz in ((title, .078), (unit, .066)):
        if txt:
            g.text((c, c + R * -y), txt, font=font("Inter", R * sz * 2, 600), fill=srgb(WHITE), anchor="mm")
        y -= .17
    if sub:
        sub(g, c, R, srgb)
    a_ = np.asarray(im.resize((n, n), Image.LANCZOS), np.float32) / 255
    yy, xx = np.mgrid[:n, :n] / (n - 1) * 2 - 1
    alpha = np.clip((1 - np.hypot(xx, yy)) * n / 4, 0, 1)
    return dict(alpha=alpha.astype(np.float32), colour=a_ ** 2, rough=.62, size=(d, d))


def rng(a, b, st):
    return np.arange(a, b + st / 2, st)


def lin(v0, a0, v1, a1):
    return [[v0, a0], [v1, a1]]


class Gauge:
    def __init__(self, m: Model, name, x, y, d, face, needles, bezel="black"):
        """Case ring, face, glass and needles. needles: (node, length share, scale, kind)."""
        r = d / 2
        self.r = r
        ring = s.cut(s.lathe([(0, 0), (r + 5.5, 0), (r + 5.5, 4), (r + 3, 8.5), (r + .5, 9), (0, 9)], (0, 0, 0), (0, 0, 1), .5), s.lathe([(0, .8), (r - .6, .8), (r + 1.2, 20), (0, 20)], (0, 0, 0), (0, 0, 1), .3))
        if d > 60:
            sq = s.prism([(-r - 5, -r - 5), (r + 5, -r - 5), (r + 5, r + 5), (-r - 5, r + 5)], "z", 0, 3.2, .8, corner=13)
            hole = s.lathe([(0, .8), (r + .5, .8), (r + .5, 9), (0, 9)], (0, 0, 0), (0, 0, 1), 0)
            screws = s.join(*[s.cyl((a * (r - 1), b * (r - 1), 3), (a * (r - 1), b * (r - 1), 5), 3.4, .5) for a in (1, -1) for b in (1, -1)])
            slots = s.join(*[s.move(s.join(s.box((0, 0, 5), (4.6, .9, 2.4), .1), s.box((0, 0, 5), (.9, 4.6, 2.4), .1)), (a * (r - 1), b * (r - 1), 0), s.rot("z", 17 + 31 * (a + 2 * b))) for a in (1, -1) for b in (1, -1)])
            ring = s.join(s.cut(sq, hole), ring, s.cut(screws, slots))
        b = r + 6
        m.add("body", solid(ring, (-b, -b, -.6), (b, b, 9.6), "bezel", h=.9, error=.14, R=FR, t=at(x, y), name="bezel", density=2.2, **IN))
        m.stamps.append(Stamp(at(x, y, .8) * 1000, N, UP, depth=1.6, parts=["bezel"], **face))
        ang = np.linspace(0, 2 * np.pi, 25)
        q = [(np.cos(t) * r * .995, np.sin(t) * r * .995) for t in ang[:-1]]
        from shapely.geometry import Polygon
        m.add("body", sheet(lambda p: (np.array([at(x, y, 7.6)]) + (p @ np.array([X, UP])), np.tile(N, (len(p), 1))), Polygon(np.array(q) / 1000), .03, "glass_coated"))
        for i, (node, share, scale, kind) in enumerate(needles):
            L = r * share
            z = 2.2 + 1.5 * i
            if kind == "thin":
                f = s.join(s.side([(0, 0), (0, 0), (0, 0)], 0, 1) if False else s.prism([(-1.5, -L * .22), (1.5, -L * .22), (1.0, L * .80), (0, L), (-1.0, L * .80)], "z", -.35, .35, .12), s.cyl((0, 0, -1.4), (0, 0, 1.2), 4.4, .4))
            elif kind == "broad":
                f = s.join(s.prism([(-1.4, -L * .2), (1.4, -L * .2), (1.4, L * .35), (3.6, L * .62), (0, L), (-3.6, L * .62), (-1.4, L * .35)], "z", -.35, .35, .12), s.cyl((0, 0, -1.4), (0, 0, 1.2), 4.0, .4))
            else:
                f = s.cyl((0, 0, -.5), (0, 0, .5), L, .15)
            m.node(node, pivot=at(x, y, z), axis=[-N[0], -N[2], N[1]], scale=[[a, float(np.radians(b))] for a, b in scale])
            m.add(node, solid(f, (-L - 1, -L - 1, -2), (L + 1, L + 1, 1.8), "card" if kind == "card" else "needle", h=.45, error=.05, R=FR, t=at(x, y, z), name=node, density=2.2, levels=2, **IN))


def horizon_card(d, px=14):
    n = int(d * px); ss = 3
    im = Image.new("RGB", (n * ss, n * ss))
    g = ImageDraw.Draw(im)
    c = n * ss / 2
    g.rectangle((0, 0, n * ss, c), fill=(52, 104, 160)); g.rectangle((0, c, n * ss, n * ss), fill=(92, 58, 34))
    w = (222, 222, 216)
    g.line((0, c, n * ss, c), fill=w, width=int(c * .02))
    for i in range(1, 5):
        L = c * (.30 if i % 2 == 0 else .16)
        for sg in (1, -1):
            y = c - sg * i * c * .125
            g.line((c - L, y, c + L, y), fill=w, width=int(c * .016))
            if i % 2 == 0:
                for e in (-1, 1):
                    g.text((c + e * (L + c * .1), y), str(i * 5), font=font("Inter", c * .11, 600), fill=w, anchor="mm")
    a = np.asarray(im.resize((n, n), Image.LANCZOS), np.float32) / 255
    yy, xx = np.mgrid[:n, :n] / (n - 1) * 2 - 1
    return dict(alpha=(np.hypot(xx, yy) < 1).astype(np.float32), colour=a ** 2, rough=.55, size=(d, d))


def compass_card(d, px=14):
    n = int(d * px); ss = 3
    im = Image.new("RGB", (n * ss, n * ss), (24, 24, 25))
    g = ImageDraw.Draw(im)
    c = n * ss / 2
    w = (222, 222, 216)
    for a in range(0, 360, 5):
        t = np.radians(a); r0 = .80 if a % 10 == 0 else .87
        g.line([(c + c * r * np.sin(t), c - c * r * np.cos(t)) for r in (r0, .95)], fill=w, width=int(c * .014))
        if a % 30 == 0:
            txt = {0: "N", 90: "E", 180: "S", 270: "O"}.get(a, str(a // 10))
            tile = Image.new("L", (int(c * .3),) * 2, 0)
            ImageDraw.Draw(tile).text((c * .15, c * .15), txt, font=font("Inter", c * .19, 700), fill=255, anchor="mm")
            tile = tile.rotate(-a, Image.BICUBIC)
            im.paste(w, (int(c + c * .66 * np.sin(t) - c * .15), int(c - c * .66 * np.cos(t) - c * .15)), tile)
    g.line((c, c - c * .5, c, c + c * .5), fill=(214, 150, 20), width=int(c * .025))
    a = np.asarray(im.resize((n, n), Image.LANCZOS), np.float32) / 255
    yy, xx = np.mgrid[:n, :n] / (n - 1) * 2 - 1
    return dict(alpha=(np.hypot(xx, yy) < 1).astype(np.float32), colour=a ** 2, rough=.55, size=(d, d))


def map_screen(w, h, px=11):
    """Moving map as the crew left it: coast, the mole, the pad, a course line. Drawn, not lit; the runtime lights it."""
    W, H = int(w * px), int(h * px)
    im = Image.new("RGB", (W * 2, H * 2), (16, 44, 66))
    g = ImageDraw.Draw(im)
    r = np.random.default_rng(12)
    x = np.linspace(0, W * 2, 90)
    c = H * 2 * .60 + np.cumsum(r.normal(0, 1, 90)) * 5 + 40 * np.sin(x / 190)
    g.polygon([(0, 0), *zip(x, c), (W * 2, 0)], fill=(92, 96, 80))
    for i in range(26):
        y = r.uniform(0, H); g.line((r.uniform(0, W * 2), y, r.uniform(0, W * 2), y + r.normal(0, 60)), fill=(118, 122, 104), width=3)
    g.line((W * 1.1, H * 1.1, W * 1.22, H * 1.62), fill=(150, 152, 140), width=10)
    P = [(W * 1.75, H * 1.82), (W * 1.5, H * 1.45), (W * 1.22, H * 1.60)]
    g.line(P, fill=(230, 60, 200), width=5)
    g.ellipse((P[2][0] - 14, P[2][1] - 14, P[2][0] + 14, P[2][1] + 14), outline=(240, 240, 240), width=4)
    g.text((P[2][0] - 20, P[2][1] + 10), "MOLHE SUL", font=font("Inter", 30, 700), fill=(240, 240, 240), anchor="ra")
    g.text((P[1][0] + 18, P[1][1] - 24), "S. BRANDÃO", font=font("Inter", 26, 600), fill=(225, 225, 220), anchor="la")
    a = (W * 1.02, H * 1.18)
    g.polygon([(a[0], a[1] - 26), (a[0] + 17, a[1] + 20), (a[0], a[1] + 8), (a[0] - 17, a[1] + 20)], fill=(250, 250, 250))
    g.rectangle((0, 0, W * 2, 46), fill=(10, 10, 12)); g.rectangle((0, H * 2 - 46, W * 2, H * 2), fill=(10, 10, 12))
    f = font("Inter", 30, 600)
    for q, t in ((.02, "DST 0,9 NM"), (.36, "TRK 184"), (.62, "GS 62"), (.82, "14:22")):
        g.text((W * 2 * q, 23), t, font=f, fill=(90, 235, 120), anchor="lm")
    for q, t in ((.02, "MAPA"), (.24, "PLANO"), (.47, "CARTA"), (.70, "ESCALA 2")):
        g.text((W * 2 * q, H * 2 - 23), t, font=f, fill=(230, 230, 225), anchor="lm")
    a = np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255
    return dict(alpha=np.ones((H, W), np.float32), colour=a ** 2, rough=.18, size=(w, h))


def segments(txt, w, h, col, px=16):
    im = Image.new("L", (int(w * px), int(h * px)), 0)
    ImageDraw.Draw(im).text((im.width / 2, im.height / 2), txt, font=font("BarlowCondensed-SemiBold", h * px * .98), fill=255, anchor="mm")
    a = np.asarray(im, np.float32) / 255
    return dict(alpha=np.ones_like(a), colour=np.array([.006, .006, .006]) + a[..., None] * np.array(col), rough=.2, size=(w, h))


def panel(m: Model):
    # One sheet with rounded shoulders under a padded glare shield.
    out = [(-505, -150), (-150, -168), (150, -168), (505, -150), (512, 40), (470, 128), (360, 172), (-360, 172), (-470, 128), (-512, 40)]
    face = s.prism(out, "z", -22, 0, 1.5, corner=26)
    m.add("body", solid(face, (-516, -172, -26), (516, 176, 4), "panel", h=5, error=.7, R=FR, t=O, name="panel", density=1.8, **IN))
    hood = s.cut(s.prism([(x * 1.045, y * 1.06 + 8) for x, y in out], "z", -190, 92, 14, corner=40), s.prism([(x * 1.0, y * 1.0) for x, y in out], "z", -40, 200, 8, corner=30), s.box((0, -110, 60), (1300, 214, 460), 10), r=9)
    m.add("body", solid(hood, (-545, -190, -196), (545, 200, 98), "glare", h=6, error=.9, R=FR, t=O, name="glare_shield", **IN))
    A = lambda v0, a0, v1, a1: lin(v0, a0, v1, a1)
    asi = [[0, 0], [20, 14], [40, 58], [160, 330]]
    alt = A(0, 0, 10, 360)
    vsi = [[-20, -260 + 0], [-10, -190 + 0], [0, -90], [10, 10], [20, 80]]
    bug = lambda g, c, R, f: (g.rectangle((c + R * .16, c - R * .12, c + R * .60, c + R * .10), fill=(8, 8, 8), outline=(120, 120, 118), width=3), g.text((c + R * .38, c - R * .01), "1015", font=font("BarlowCondensed-SemiBold", R * .22), fill=f(WHITE), anchor="mm"))
    D, X0 = 79, 322
    px = 96
    # The flying pilot sits on the right: six main instruments in two rows.
    Gauge(m, "asi", X0 - px, 74, D, dial(D, asi, rng(20, 160, 20), rng(20, 160, 10), [(v, str(v)) for v in range(20, 161, 20)], "NÓS", "KT", [(40, 140, GREEN), (149, 152, RED)]), [("needle_airspeed", .80, asi, "thin")])
    Gauge(m, "att", X0, 74, D, horizon_card(D), [("horizon", .985, A(-90, -90, 90, 90), "card")])
    Gauge(m, "alt", X0 + px, 74, D, dial(D, alt, rng(0, 9, 1), rng(0, 9.8, .2), [(v, str(v)) for v in range(10)], "ALT", "FT x100", sub=bug, size=.14), [("needle_altitude_1000", .52, A(0, 0, 10, 360), "broad"), ("needle_altitude_100", .84, A(0, 0, 10, 360), "thin")])
    Gauge(m, "trq", X0 - px, -26, D, dial(D, A(0, -135, 120, 135), rng(0, 120, 20), rng(0, 120, 5), [(v, str(v)) for v in range(0, 121, 20)], "TORQUE", "%", [(0, 86, GREEN), (86, 100, AMBER), (100, 103, RED)]), [("needle_torque_1", .80, A(0, -135, 120, 135), "thin"), ("needle_torque_2", .66, A(0, -135, 120, 135), "broad")])
    Gauge(m, "hsi", X0, -26, D, compass_card(D), [("compass", .985, A(0, 0, 360, -360), "card")])
    Gauge(m, "vsi", X0 + px, -26, D, dial(D, vsi, (-20, -10, 0, 10, 20), rng(-20, 20, 2), [(-20, "20"), (-10, "10"), (0, "0"), (10, "10"), (20, "20")], "VERT", "FT/MIN x100"), [("needle_climb", .80, vsi, "thin")])
    for node, y in (("horizon", 74), ("compass", -26)):
        z = 2.2
        m.stamps.append(Stamp(at(X0, y, z + .5) * 1000, N, UP, depth=1.2, parts=[node], **(horizon_card if node == "horizon" else compass_card)(D * .985)))
        mk = s.join(s.box((-21, 0, 0), (22, 2.2, 1), .3), s.box((21, 0, 0), (22, 2.2, 1), .3), s.sphere((0, 0, 0), 1.8)) if node == "horizon" else s.join(s.prism([(-3, 39), (3, 39), (0, 32)], "z", -.5, .5, .2), s.box((0, 0, 0), (2.2, 26, 1), .3), s.box((0, 3, 0), (20, 2.2, 1), .3), s.box((0, -10, 0), (9, 2, 1), .3))
        m.add("body", solid(mk, (-36, -14, -2), (36, 40, 2), "needle_amber", h=.5, error=.06, R=FR, t=at(X0, y, 5.2), name="aircraft_mark", levels=1, **IN))
    # Engines in the middle.
    d, q = 54, 66
    rows = [("NR", "%", A(0, -135, 120, 135), 20, 5, [(97, 104, GREEN), (104, 107, AMBER), (107, 110, RED)], ("needle_rotor", "needle_n2")), ("TOT", "°C x100", A(0, -135, 10, 135), 2, .5, [(3, 7.6, GREEN), (7.6, 8.4, AMBER), (8.6, 8.8, RED)], ("needle_tot_1", "needle_tot_2")),
            ("N1", "%", A(0, -135, 110, 135), 20, 5, [(60, 97, GREEN), (97, 101, AMBER), (104, 106, RED)], ("needle_n1_1", "needle_n1_2")), ("COMBUST.", "kg x100", A(0, -120, 5, 120), 1, .25, [(0, .6, RED)], ("needle_fuel",)),
            ("ÓLEO", "bar", A(0, -120, 10, 120), 2, .5, [(2, 7, GREEN), (0, 1, RED)], ("needle_oil_1", "needle_oil_2")), ("TEMP", "°C", A(-20, -120, 140, 120), 40, 10, [(0, 105, GREEN), (105, 115, AMBER), (118, 122, RED)], ("needle_xmsn",))]
    for i, (t, u, sc, st, mn, arcs, ns) in enumerate(rows):
        x, y = 116 - (i % 3) * q, 84 - (i // 3) * q
        v0, v1 = sc[0][0], sc[-1][0]
        Gauge(m, t, x, y, d, dial(d, sc, rng(v0, v1, st), rng(v0, v1, mn), [(v, f"{v:g}") for v in rng(v0, v1, st)], t, u, arcs, size=.135), [(nn, .80 - .14 * j, sc, "thin" if j == 0 else "broad") for j, nn in enumerate(ns)])
    # Left side: the map, and a clock with a sweep that stopped at some point.
    bez = s.cut(s.prism([(-118, -92), (118, -92), (118, 92), (-118, 92)], "z", 0, 17, 1.6, corner=9), s.prism([(-96, -68), (96, -68), (96, 70), (-96, 70)], "z", 13.6, 40, .6, corner=3), r=.8)
    keys = s.join(*[s.box((x, sg * 80.5, 17.5), (17, 9, 4), 1.4) for x in (-78, -39, 0, 39, 78) for sg in (1, -1)], *[s.cyl((sg * 107, -62, 15), (sg * 107, -62, 27), 8, 1.2) for sg in (1, -1)])
    m.add("body", solid(s.join(bez, keys, r=.3), (-120, -94, -1), (120, 94, 29), "bezel", h=1.3, error=.2, R=FR, t=at(-285, 34), name="map_frame", density=1.8, **IN),
          solid(s.box((0, 1, 13.2), (190, 136, 1.6), .2), (-97, -69, 12), (97, 71, 14.4), "screen#map", h=1.2, error=.12, R=FR, t=at(-285, 34), name="map", density=1.8, **IN))
    m.stamps.append(Stamp(at(-285, 35, 14) * 1000, N, UP, depth=3, parts=["map"], **map_screen(190, 136)))
    clk = [[0, 0], [12, 360]]
    Gauge(m, "clk", -445, 62, d, dial(d, clk, rng(1, 12, 1), rng(0, 11.8, .2), [(3, "3"), (6, "6"), (9, "9"), (12, "12")], "", "", size=.15), [("needle_hour", .52, clk, "broad"), ("needle_minute", .82, [[0, 0], [60, 360]], "thin")])
    # Warning lights: two rows of legends, lit by name.
    leg = [("ROTOR", RED), ("FOGO 1", RED), ("FOGO 2", RED), ("BAT TEMP", RED), ("ÓLEO XMSN", RED), ("COMB BAIXO", AMBER), ("GERADOR", AMBER), ("PORTA", AMBER), ("HIDRÁUL", AMBER), ("PITOT", AMBER)]
    for i, (t, c) in enumerate(leg):
        x, y = -152 + (i % 5) * 46 + 96 - 45, -58 - (i // 5) * 19
        m.add("body", solid(s.box((0, 0, 2), (43, 16.4, 5), .9), (-22.5, -9, -1), (22.5, 9, 5), f"legend#{'warn_' + t.lower().split()[0] + ('_' + t.split()[1].lower() if t.startswith(('FOGO', 'ÓLEO')) else '')}", h=.9, error=.12, R=FR, t=at(x, y), name=f"legend{i}", density=2.0, levels=2, **IN))
        m.stamps.append(Stamp(at(x, y, 4.5) * 1000, N, UP, depth=2, parts=[f"legend{i}"], **label([(t, "Inter", 700, 3.3, (0, 0))], (42, 15), px=16, ink=tuple(.55 * np.array(c) + .02), paper=(.030, .026, .022))))
    # Switches with guards along the lower edge, screws, engraved legends.
    sw = lambda up: s.join(s.cyl((0, 0, 0), (0, 0, 4), 7.6, .8), s.cone((0, 0, 3), (0, 9 * up, 21), 2.3, 3.6, .8), s.around(s.cyl((7, 0, 0), (7.02, 0, 3.2), 1, .1), "z", 6))
    names = ["BAT", "GER 1", "GER 2", "AVIÓN.", "LUZ ROT", "POSIÇÃO", "FAROL", "PITOT"]
    for i, t in enumerate(names):
        x = 190 + i * 38
        m.add("body", solid(sw(1 if i in (0, 1, 2, 3, 5) else -1), (-10, -14, -1), (10, 14, 27), "chrome", h=.9, error=.12, R=FR, t=at(x, -112), name="switch", density=1.8, levels=2, **IN))
        m.stamps.append(Stamp(at(x, -94) * 1000, N, UP, depth=3, parts=["panel"], **label([(t, "Inter", 600, 3.2, (0, 0))], (36, 7), px=16, ink=WHITE)))
        m.stamps.append(Stamp(at(x, -131) * 1000, N, UP, depth=3, parts=["panel"], **label([("DESL", "Inter", 500, 2.4, (0, 0))], (20, 6), px=16, ink=WHITE)))
    from ...kit.paint import screw_head
    for i, (x, y) in enumerate([(-490, 30), (490, 30), (-470, -136), (470, -136), (-160, -150), (160, -150), (-340, 155), (340, 155), (0, 158), (-190, 158), (190, 158)]):
        m.stamps.append(Stamp(at(x, y) * 1000, N, UP, depth=3, parts=["panel"], **screw_head(9, 14, "cross", i)))
    p = lambda x, y, lines, size, **kw: m.stamps.append(Stamp(at(x, y) * 1000, N, UP, depth=3, parts=["panel"], **label(lines, size, px=14, **kw)))
    p(-430, -36, [("AL-SGV", "Inter", 800, 7, (0, 5)), ("GAIVOTA", "Inter", 600, 4.4, (0, -6))], (64, 26), ink=WHITE, corner=2, border=.9)
    p(-285, -98, [("VNE 150 KT  ATÉ 3000 FT.  REDUZIR 3 KT POR 1000 FT", "Inter", 500, 3.0, (0, 7)), ("PROIBIDO VOO ACROBÁTICO.  PORTA ABERTA: MÁX. 100 KT", "Inter", 500, 3.0, (0, 0)), ("DOOR OPEN: MAX 100 KT", "Inter", 500, 3.0, (0, -7))], (150, 25), ink=(.03, .03, .03), paper=(.62, .61, .57), corner=1.5)


def console(m: Model):
    """Radio pedestal between the seats, running back from the panel."""
    a = np.radians(24)
    C = np.array([0, 1.70, k.FLOOR + .275])
    n = np.array([0, -np.sin(a), np.cos(a)])
    R = np.column_stack([[1.0, 0, 0], [0, np.cos(a), np.sin(a)], n])
    body = s.meet(s.side([(-330, -300), (300, -300), (300, 140), (262, 112), (-300, -140)], -88, 88, 5, 10), s.half("z", 160))
    P = lambda x, y, z=0.0: C + R @ (np.array([x, y, z]) / 1000)
    m.add("body", solid(s.move(s.box((0, 0, -90), (176, 610, 180), 7), (0, 0, 0)), (-92, -310, -184), (92, 310, 4), "panel", h=5, error=.7, R=R, t=C, name="console", density=1.6, **IN),
          solid(s.box((0, 0, 0), (170, 560, 260), 8), (-90, -285, -134), (90, 285, 134), "lining", h=6, error=.9, t=(0, 1.72, k.FLOOR + .10), name="pedestal", **IN))
    from ...kit.paint import screw_head
    boxes = [(205, 62, "COM 1", "121,500", "118,950"), (138, 62, "COM 2", "155,075", "156,800"), (71, 62, "NAV", "113,70", "109,30"), (4, 62, "XPDR", "7700", "ALT"), (-63, 62, "ÁUDIO", None, None), (-142, 84, "GPS", "N41 08,2", "W008 40,1"), (-235, 90, "DISJUNTORES", None, None)]
    for i, (y, h, t, u, v) in enumerate(boxes):
        f = s.box((0, 0, 1.5), (147, h - 3, 7), 1.0)
        kn = []
        if u:
            f = s.cut(f, s.box((-14, 8, 6), (92, 18, 5), .6), r=.4)
            kn = [s.join(s.cyl((x, -14, 4), (x, -14, 15), 10.5, 1), s.cyl((x, -14, 14), (x, -14, 23), 6.6, .8), s.around(s.cyl((x + 10.2, -14, 5), (x + 10.2, -14, 14), 1, .3), "z", 14, (x, -14, 0))) for x in (-54, 54)]
            kn += [s.box((x, -16, 6), (13, 8, 5), 1) for x in (-26, -9, 8, 25)]
            m.stamps.append(Stamp(P(-37, y + 8, 3.6) * 1000, n, R[:, 1], depth=3, parts=[f"radio{i}"], **segments(u, 44, 13, (.80, .25, .02))))
            m.stamps.append(Stamp(P(10, y + 8, 3.6) * 1000, n, R[:, 1], depth=3, parts=[f"radio{i}"], **segments(v, 44, 13, (.80, .25, .02))))
        elif t == "ÁUDIO":
            kn = [s.join(s.cyl((x, yy, 4), (x, yy, 9), 5, .8), s.cone((x, yy, 8), (x, yy + 5, 19), 1.8, 2.8, .6)) for x in np.linspace(-58, 58, 8) for yy in (12, -14)]
        else:
            kn = [s.join(s.cyl((x, yy, 4), (x, yy, 7), 5.4, .6), s.cyl((x, yy, 6), (x, yy, 13), 3.6, .7)) for x in np.linspace(-60, 60, 9) for yy in (26, 4, -20)]
        m.add("body", solid(s.join(f, *kn), (-76, -h / 2, -2.4), (76, h / 2, 24), "bezel", h=1.2, error=.2, R=R, t=P(0, y), name=f"radio{i}", density=1.9, **IN))
        m.stamps.append(Stamp(P(-58 if u else 0, y + h / 2 - 7.5, 5) * 1000, n, R[:, 1], depth=4, parts=[f"radio{i}"], **label([(t, "Inter", 600, 3.0, (0, 0))], (30, 6), px=16, ink=WHITE)))
        for sx in (68, -68):
            for sy in (h / 2 - 7, 7 - h / 2):
                m.stamps.append(Stamp(P(sx, y + sy, 5) * 1000, n, R[:, 1], depth=3, parts=[f"radio{i}"], **screw_head(5, 18, "cross", i + int(sy))))


def controls(m: Model):
    """Cyclic, collective and pedals for the right seat, linked pedals on the left."""
    b = np.array([.365, 1.625, k.FLOOR + .02])
    m.node("cyclic", pivot=b, axis=[1, 0, 0], axis2=[0, 0, 1], range=[-.2, .2])
    top = b + [.0, -.055, .60]
    m.add("cyclic", pipe([b, b + [0, .075, .16], b + [0, .070, .34], b + [0, .005, .47], top - [0, .012, .06]], [.016, .0145, .0135, .013], "stick", sides=14, bend=7, name="cyclic", **IN))
    g = s.join(s.capsule((0, 10, -62), (0, -4, 24), 19), s.ellipsoid((0, -5, 36), (27, 31, 24)), r=14)
    g = s.join(g, s.capsule((0, 22, 14), (0, 25, -34), 7), r=7)
    g = s.groove(g, s.join(*[s.torus((0, 6 - z * .1, z), "z", 24, 6) for z in (-48, -32, -16, 0)]), 1.6, 1.2)
    btn = s.join(s.cyl((0, -14, 52), (0, -17, 63), 7, 1.2), s.cyl((15, -16, 44), (18, -21, 52), 4.5, .8), s.cyl((-15, -16, 44), (-18, -21, 52), 4.5, .8), s.box((0, 34, 27), (12, 9, 22), 3))
    Rg = s.rot("x", 0)
    m.add("cyclic", solid(g, (-30, -40, -84), (30, 40, 62), "stick_grip", h=1.5, error=.2, R=Rg, t=top, name="cyclic_grip", density=1.8, **IN), solid(btn, (-26, -30, 34), (26, 42, 66), "button", h=1.1, error=.15, R=Rg, t=top, name="cyclic_buttons", density=1.8, **IN))
    boot = s.lathe([(0, 0), (74, 0), (66, 14), (60, 12), (52, 30), (46, 27), (36, 48), (31, 44), (22, 66), (0, 66)], (0, 0, 0), (0, 0, 1), 1.5)
    m.add("body", solid(boot, (-80, -80, -2), (80, 80, 72), "vinyl", h=2.4, error=.35, t=b - [0, 0, .018], name="stick_boot", **IN))
    # Collective: hinged behind the seat, a twist grip and a switch box at its end.
    c = np.array([.085, .985, k.FLOOR + .205])
    e = c + [0, .475, .185]
    m.node("collective", pivot=c, axis=[1, 0, 0], range=[0, .33])
    d = (e - c) / np.linalg.norm(e - c)
    m.add("collective", pipe([c, c + d * .30, e], .0135, "stick", sides=14, bend=3, name="collective", **IN))
    Rc = np.column_stack([[1.0, 0, 0], np.cross(d, [1.0, 0, 0]), d])
    grip = s.around(s.join(s.cyl((0, 0, -150), (0, 0, -20), 20, 3), r=0), "z", 1)
    grip = s.cut(grip, s.around(s.cyl((21.5, 0, -145), (21.5, 0, -26), 2.0, .5), "z", 18), r=.8)
    box = s.join(s.box((0, 4, 14), (52, 46, 66), 9), s.cyl((0, 0, -24), (0, 0, 0), 23, 2), *[s.join(s.cyl((x, 26, z), (x, 31, z), 6, .8), s.cone((x, 30, z), (x + 2, 42, z), 2, 3, .6)) for x, z in ((-13, 30), (13, 30), (0, 4))], r=2)
    m.add("collective", solid(grip, (-23, -23, -153), (23, 23, -17), "stick_grip", h=1.3, error=.2, R=Rc, t=e, name="collective_grip", density=1.8, **IN), solid(box, (-28, -26, -27), (28, 46, 50), "bezel", h=1.3, error=.2, R=Rc, t=e, name="collective_box", density=1.8, **IN))
    # Pedals: ribbed plates on hanging arms. Left and right of each pair move against each other.
    for x0, tag in ((.365, "r"), (-.365, "l")):
        for sg, n in ((1, "right"), (-1, "left")):
            p = np.array([x0 + sg * .115, 2.12, k.FLOOR + .30])
            m.node(f"pedal_{n}_{tag}", pivot=p, axis=[1, 0, 0], range=[-.18, .18])
            arm = pipe([p, p + [0, .03, -.09], p + [0, -.045, -.175]], .010, "stick", sides=10, bend=4, **IN)
            plate_ = s.join(s.cut(s.box((0, 0, 0), (84, 128, 9), 3), s.repeat(s.box((0, 0, 5.5), (70, 6, 6), 1.2), "y", 13, -3, 3), r=.8), s.box((0, -60, 9), (84, 9, 22), 3), r=3)
            m.add(f"pedal_{n}_{tag}", arm, solid(plate_, (-46, -70, -7), (46, 70, 24), "pedal", h=1.8, error=.25, R=s.rot("x", 62), t=p + [0, -.05, -.185], name="pedal", density=1.3, **IN))
        bar = pipe([(x0 - .19, 2.12, k.FLOOR + .30), (x0 + .19, 2.12, k.FLOOR + .30)], .011, "stick", sides=10, **IN)
        m.add("body", bar)


def overhead(m: Model):
    """Panel over the crew: rotor brake, engine levers, breakers; and the standby compass on the post."""
    O2 = np.array([0, 1.18, 1.905])
    a = np.radians(12)
    n = np.array([0, -np.sin(a), -np.cos(a)])
    R = np.column_stack([[1.0, 0, 0], np.cross(n, [1.0, 0, 0]), n])
    f = s.box((0, 0, 0), (300, 330, 30), 9)
    lev = [s.join(s.box((x, y, 16), (26, 84, 6), 2), s.capsule((x, y + 14, 16), (x, y + 24, 50), 5), s.sphere((x, y + 25, 54), 12), r=3) for x, y in ((-58, -70), (58, -70))]
    brk = [s.join(s.cyl((x, y, 14), (x, y, 17), 5.2, .5), s.cyl((x, y, 16), (x, y, 22), 3.6, .7)) for x in np.linspace(-120, 120, 10) for y in (120, 92, 64, 36)]
    tog = [s.join(s.cyl((x, 2, 14), (x, 2, 18), 6, .7), s.cone((x, 2, 17), (x, 9, 31), 2.0, 3.2, .7)) for x in np.linspace(-115, 115, 7)]
    P = lambda x, y, z: O2 + R @ (np.array([x, y, z]) / 1000)
    m.add("body", solid(f, (-154, -169, -17), (154, 169, 17), "panel", h=4, error=.5, R=R, t=O2, name="overhead", density=1.4, **IN), solid(s.join(*lev), (-76, -116, 8), (76, -30, 70), "lever_red", h=1.6, error=.25, R=R, t=O2, name="levers", density=1.4, **IN),
          solid(s.join(*brk, *tog), (-130, -14, 12), (130, 130, 34), "bezel", h=1.3, error=.2, R=R, t=O2, name="breakers", density=1.4, levels=2, **IN))
    up = R[:, 1] * (1 if R[1, 1] > 0 else -1)
    for x, t, e in ((-58, "MOTOR 1", "ENG 1"), (58, "MOTOR 2", "ENG 2")):
        m.stamps.append(Stamp(P(x, -128, 15) * 1000, n, up, depth=4, parts=["overhead"], **label([(t, "Inter", 700, 5, (0, 4)), (e, "Inter", 500, 3.4, (0, -4))], (56, 18), ink=WHITE)))
    # Compass bowl at the top of the centre post.
    c = np.array([0, 1.515, 1.735])
    bowl = s.join(s.cut(s.box((0, 0, 0), (66, 56, 58), 13), s.box((0, -30, 0), (46, 16, 24), 4), r=1.2), s.cyl((0, 10, 20), (0, 26, 62), 8, 1), r=3)
    m.add("body", solid(bowl, (-36, -32, -32), (36, 40, 66), "bezel", h=1.5, error=.2, t=c, name="compass_bowl", density=1.8, **IN))
    txt = Image.new("RGB", (46 * 20, 24 * 20), (20, 20, 21))
    g = ImageDraw.Draw(txt)
    for i in range(-4, 5):
        x = 460 + i * 100
        g.line((x, 330, x, 440), fill=(222, 222, 215), width=7); g.line((x + 50, 380, x + 50, 440), fill=(222, 222, 215), width=5)
        if i % 2 == 0:
            g.text((x, 190), {0: "18", 2: "21", -2: "15", 4: "24", -4: "12"}[i], font=font("Inter", 150, 700), fill=(222, 222, 215), anchor="mm")
    g.line((460, 0, 460, 480), fill=(220, 90, 20), width=8)
    m.stamps.append(Stamp((c + [0, -.022, 0]) * 1000, (0, -1, 0), (0, 0, 1), (46, 24), np.ones((480, 920), np.float32), (np.asarray(txt, np.float32) / 255) ** 2, rough=.4, depth=5, parts=["compass_bowl"]))
    # Folded sun visor and a mirror for the hook.
    for x in (.36,):
        v = s.box((0, 0, 0), (260, 118, 5), 2.2)
        m.add("body", solid(v, (-134, -62, -4), (134, 62, 4), "visor", h=2.4, error=.3, R=s.rot("x", -14), t=(x, 1.345, 1.835), name="visor", **IN), pipe([(x - .11, 1.40, 1.835), (x + .11, 1.40, 1.835)], .005, "chrome", sides=8, **IN))


def grey_panel(t):
    """Wrinkle finish, near black, chipped round the screws, grey with dust on every ledge."""
    g = np.abs(t.noise(1.1, 2, 1))
    r = base(t, (.034, .035, .037), .74, 0, .05 * g)
    tone(r, .3 * g + .10 * t.noise(60, 3, 2))
    over(r, worn(t, .35, 6), (.30, .30, .30), .5, 1.0)
    a, c = grime(t, .5, (.09, .08, .07))
    return over(over(r, a, c, .9), dust(t, .35), (.30, .28, .24), .92)


def legend_plate(t):
    return over(base(t, (.030, .027, .024), .22), dust(t, .15), (.3, .28, .24), .8)


def build(m: Model):
    panel(m); console(m); controls(m); overhead(m)
    m.paints |= dict(panel=grey_panel, glare=leather((.020, .020, .021), .78, .05, 1.8), bezel=enamel((.026, .027, .028), .46, wear=.36, dirt=.6), needle=plain((.74, .73, .69), .5, 0, .05), needle_amber=plain((.78, .36, .02), .5, 0, .05), card=plain((.02, .02, .02), .6, 0, 0),
                     screen=plain((.012, .013, .015), .12, 0, .05), legend=legend_plate, stick=enamel((.030, .031, .033), .42, wear=.45), stick_grip=polymer((.024, .024, .025), .03, .50, .9, .45), button=enamel((.30, .02, .015), .4, wear=.2, under=(.05, .05, .05), under_metal=0.0),
                     pedal=steel((.44, .435, .42), .40, 0), lever_red=enamel((.45, .02, .012), .36, wear=.35), visor=plain((.020, .045, .035), .12))
