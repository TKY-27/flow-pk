"""The café in Largo da Cisterna: table, chair, cup, phone without service, card reader without line, and the driver's orange."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from textures.core import smooth
from textures.signs import font

from ..kit import mesh
from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.mesh import Model, pipe, solid
from ..kit.paint import anodised, base, dust, enamel, grime, label, over, plain, polymer, rubber, scratches, steel, tone, worn

UPZ = (0, 0, 1)


def screen(w, h, draw, px=14, back=(8, 9, 11), rough=.12):
    """A picture for a display. `draw(d, W, H)` paints on an image twice the size."""
    W, H = int(w * px * 2), int(h * px * 2)
    im = Image.new("RGB", (W, H), back)
    draw(ImageDraw.Draw(im), W, H)
    a = np.asarray(im.resize((W // 2, H // 2), Image.LANCZOS), np.float32) / 255
    return dict(alpha=np.ones(a.shape[:2], np.float32), colour=a ** 2, rough=rough, size=(w, h))


def smears(t, r, k=1.0):
    """Finger grease on glass: it only changes the shine."""
    g = smooth(.1, .8, t.noise(16, 4, 3)) * .5 + smooth(.2, .6, t.noise(5, 3, 4)) * .3
    r["rough"] += g * .22 * k
    r["color"] += (g * .006 * k)[:, None]
    return over(r, scratches(t, .5, 2.0, axis=2) * .4, (.10, .10, .10), .4)


def phone():
    """A plain slab with a cracked corner. It lies on its back; the screen looks up, its top towards +Y."""
    m = Model("phone")
    body = s.prism([(-36, -75.5, 9), (36, -75.5, 9), (36, 75.5, 9), (-36, 75.5, 9)], "z", 0, 8.4, 2.9)
    body = s.join(body, s.box((-21, 53, -.6), (23, 34, 3), 1.4), r=1)
    keys = s.join(s.box((36.2, 28, 4.2), (1.2, 11, 2.6), .5), s.box((36.2, 12, 4.2), (1.2, 21, 2.6), .5))
    body = s.cut(body, *[s.cyl((x, -77, 4.2), (x, -72, 4.2), .8, .1) for x in (-14, -11, -8, 8, 11, 14)], s.capsule((-2.6, -77, 4.2), (2.6, -77, 4.2), 1.5), r=.15)
    m.add("body", solid(s.join(body, keys), (-38, -78, -3), (38, 78, 10), "case", h=.6, error=.06, name="case"))
    m.add("body", solid(s.prism([(-33.6, -73, 6.6), (33.6, -73, 6.6), (33.6, 73, 6.6), (-33.6, 73, 6.6)], "z", 7.6, 8.62, .3), (-35, -74, 7), (35, 74, 9), "glass_face#screen", h=.8, error=.06, name="screen", density=1.3))

    def ui(d, W, H):
        k = W / 67.0
        w = (238, 238, 235)
        for i in range(H):
            q = i / H
            d.line((0, i, W, i), fill=(int(28 + 40 * q), int(44 + 34 * q), int(66 + 8 * q)))
        d.text((5 * k, 5.4 * k), "14:03", font=font("Inter", 3.2 * k, 600), fill=w, anchor="lm")
        d.text((62 * k, 5.4 * k), "Sem serviço", font=font("Inter", 3.0 * k, 600), fill=w, anchor="rm")
        d.text((W / 2, 27 * k), "14:03", font=font("Inter", 17 * k, 300), fill=w, anchor="mm")
        d.text((W / 2, 39 * k), "terça-feira, 11 de fevereiro", font=font("Inter", 3.3 * k, 500), fill=w, anchor="mm")
        y = 58 * k
        d.rounded_rectangle((5 * k, y, 62 * k, y + 27 * k), 4 * k, fill=(232, 233, 232))
        d.text((9 * k, y + 5.6 * k), "Rede móvel", font=font("Inter", 2.8 * k, 600), fill=(90, 92, 96), anchor="lm")
        d.text((9 * k, y + 12.4 * k), "SEM SERVIÇO", font=font("Inter", 5.2 * k, 700), fill=(18, 18, 20), anchor="lm")
        d.text((9 * k, y + 19.6 * k), "Manutenção programada até às 18:00.", font=font("Inter", 2.75 * k, 500), fill=(40, 41, 44), anchor="lm")
        d.text((9 * k, y + 23.6 * k), "Só chamadas de emergência.", font=font("Inter", 2.75 * k, 500), fill=(40, 41, 44), anchor="lm")
        d.rounded_rectangle((W / 2 - 9 * k, H - 4.6 * k, W / 2 + 9 * k, H - 3.6 * k), .5 * k, fill=w)
        # A crack from the corner that once met the pavement.
        r = np.random.default_rng(3)
        for a in (-2.5, -2.2, -1.9, -2.75):
            p, th = np.array([W - 1.0, H - 14 * k]), a
            for _ in range(int(r.integers(5, 11))):
                q = p + np.array([np.cos(th), np.sin(th)]) * r.uniform(2, 6) * k
                d.line((*p, *q), fill=(196, 200, 204), width=max(1, int(.10 * k)))
                p, th = q, th + r.normal(0, .3)
    m.stamps.append(Stamp((0, 0, 8.6), UPZ, (0, 1, 0), depth=1.2, parts=["screen"], **screen(67, 146, ui, 13)))
    m.paints = dict(case=polymer((.045, .055, .075), .006, .42, .6, .5), glass_face=lambda t: smears(t, plain((.006, .006, .007), .08, 0, 0)(t)))
    m.atlases = dict(phone=dict(res=2048, reach=.01, edge_scale=.4))
    m.errors = (.0002, .0008, .003)
    m.extras = dict(lod=[.7, 2.5, 8], mass=.19)
    return m


def terminal():
    """Card reader: keys, slot for the card at the foot, paper slot at the head with a torn end hanging out."""
    m = Model("terminal")
    b = s.prism([(-38, -92, 14), (38, -92, 14), (40, 0, 60), (43, 62, 18), (41, 92, 15), (-41, 92, 15), (-43, 62, 18), (-40, 0, 60)], "z", 0, 36, 6)
    b = s.meet(b, s.plane((0, -92, 24), (0, -.13, .99)), r=5)
    b = s.join(b, s.meet(s.cyl((-38, 66, 26), (38, 66, 26), 27, 6), s.half("z", 2, 1), r=2), r=9)
    b = s.cut(b, s.box((0, 9, 38.5), (62, 50, 9), 2.4), s.box((0, -93, 12.5), (56, 26, 2.6), .6), s.move(s.box((0, 0, 0), (60, 2.4, 20), .6), (0, 74, 52), s.rot("x", -20)), r=.7)
    b = s.groove(b, s.box((0, 0, 9), (200, 300, .8), .2), .8, .2)
    m.add("body", solid(b, (-46, -96, -1), (46, 97, 56), "shell", h=.9, error=.1, name="case"))
    keys = []
    for i in range(5):
        for j in range(3):
            y = -26 - i * 12.4
            keys.append(s.box((-19.5 + 19.5 * j, y, 27.6 + (y + 92) * .131), (16.4, 9.4, 5.6), 2.2))
    m.add("body", solid(s.join(*keys), (-30, -82, 22), (30, -18, 42), "keys", h=.7, error=.07, name="keys"))
    m.add("body", solid(s.box((0, 9, 34.4), (61, 49, 1.4), .3), (-32, -17, 33), (32, 35, 36), "lcd#screen", h=.8, error=.06, name="screen", density=1.3))
    leds = s.join(*[s.capsule((x - 2.5, 38.5, 41.0), (x + 2.5, 38.5, 41.0), 1.0) for x in (-15, -5, 5, 15)])
    m.add("body", solid(leds, (-20, 36, 39), (20, 41, 43), "led#ready", h=.4, error=.04, name="leds"))

    def ui(d, W, H):
        k = W / 61.0
        d.text((W / 2, 12 * k), "SEM LIGAÇÃO", font=font("Inter", 6.4 * k, 700), fill=(16, 26, 20), anchor="mm")
        d.text((W / 2, 20 * k), "NO CONNECTION", font=font("Inter", 3.4 * k, 500), fill=(16, 26, 20), anchor="mm")
        d.line((5 * k, 26 * k, 56 * k, 26 * k), fill=(16, 26, 20), width=int(.35 * k))
        d.text((6 * k, 32 * k), "TOTAL", font=font("Inter", 3.4 * k, 600), fill=(16, 26, 20), anchor="lm")
        d.text((55 * k, 32 * k), "1,40", font=font("Inter", 5.0 * k, 700), fill=(16, 26, 20), anchor="rm")
        d.text((W / 2, 42 * k), "Tente mais tarde", font=font("Inter", 3.3 * k, 500), fill=(16, 26, 20), anchor="mm")
    m.stamps.append(Stamp((0, 9, 35), UPZ, (0, 1, 0), depth=1.5, parts=["screen"], **screen(60, 48, ui, 16, (146, 166, 140), .2)))
    face = np.array([0, -.13, .99])
    names = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#", "X", "<", "O"]
    ink = {"X": (.55, .02, .015), "<": (.62, .40, .02), "O": (.02, .30, .06)}
    for i, n in enumerate(names):
        x, y = -19.5 + 19.5 * (i % 3), -26 - (i // 3) * 12.4
        m.stamps.append(Stamp((x, y, 30.6 + (y + 92) * .131), face, (0, 1, 0), depth=2.5, parts=["keys"], **label([(n, "Inter", 700, 4.6, (0, 0))], (11, 8), px=22, ink=ink.get(n, (.03, .03, .032)))))
    m.stamps.append(Stamp((0, 62, 52), UPZ, (0, 1, 0), depth=9, parts=["case"], **label([("PAGA-JÁ", "Inter", 800, 5.4, (0, 0))], (40, 9), px=20, ink=(.62, .62, .60))))
    m.stamps.append(Stamp((0, -84, 24), face, (0, 1, 0), depth=4, parts=["case"], **label([("INTRODUZA O CARTÃO  INSERT CARD", "Inter", 600, 2.0, (0, 0))], (54, 4), px=24, ink=(.55, .55, .53))))
    a = np.linspace(0, 1, 9)
    slip = np.column_stack([np.zeros(9), 74 + 4 * a + 10 * a ** 2, 50 + 34 * a - 9 * a ** 2]) / 1000
    m.add("body", mesh.ribbon(slip, .057, .0002, (1.0, 0, 0), "paper", name="paper"))
    m.paints = dict(shell=polymer((.055, .060, .070), .015, .48, .8, .5), keys=rubber((.34, .345, .34), .6, .1), lcd=lambda t: smears(t, plain((.22, .28, .20), .15, 0, 0)(t), .6), led=plain((.02, .16, .03), .2), paper=plain((.70, .69, .66), .75))
    m.atlases = dict(terminal=dict(res=2048, reach=.015, edge_scale=.6))
    m.errors = (.0003, .0012, .004)
    m.extras = dict(lod=[.8, 3, 9], mass=.38)
    return m


def cafe():
    """Table and chair as cafés put on pavements, cup, saucer, spoon, sugar, a glass and the bill. Table at the origin."""
    m = Model("cafe")
    mesh.coarse[0] = 1.3
    top = s.cyl((0, 0, 706), (0, 0, 728), 302, 4)
    m.add("body", solid(top, (-306, -306, 702), (306, 306, 734), "marble", h=5, error=.5, name="top", density=1.2))
    foot = s.join(s.cyl((0, 0, 24), (0, 0, 706), 24, 2), s.lathe([(0, 660), (80, 706), (0, 706)], (0, 0, 0), UPZ, 3), *[s.join(s.tube([(28 * np.cos(q), 28 * np.sin(q), 62), (150 * np.cos(q), 150 * np.sin(q), 40), (262 * np.cos(q), 262 * np.sin(q), 12)], 14, 6), s.cyl((262 * np.cos(q), 262 * np.sin(q), 0), (262 * np.cos(q), 262 * np.sin(q), 14), 20, 3), r=6) for q in np.radians([45, 135, 225, 315])], s.lathe([(0, 30), (54, 36), (40, 90), (24, 130), (0, 130)], (0, 0, 0), UPZ, 4), r=9)
    m.add("body", solid(foot, (-300, -300, -4), (300, 300, 710), "iron", h=6, error=.8, name="foot", density=.7))
    # Chair of bent tube with slats of ash. It has been pushed back.
    C = np.array([.10, .60, 0]); R = s.rot("z", 196)
    m.node("chair", pivot=C)
    side_ = lambda x: s.tube([(x, 196, 8), (x, 190, 250), (x, 180, 442), (x, -20, 446), (x, -172, 440), (x, -205, 640), (x, -238, 826)], 11.5, 7)
    rear = lambda x: s.tube([(x, -240, 8), (x, -196, 250), (x, -166, 440)], 11.5, 5)
    f = s.join(*[g(x) for x in (188, -188) for g in (side_, rear)], s.capsule((188, 178, 436), (-188, 178, 436), 9), s.capsule((188, -168, 434), (-188, -168, 434), 9), s.tube([(188, -238, 826), (150, -246, 850), (0, -252, 858), (-150, -246, 850), (-188, -238, 826)], 11.5, 6), r=5)
    m.add("chair", solid(f, (-206, -268, -6), (206, 214, 874), "iron", h=6, error=.8, R=R, t=C, name="chair_frame", density=.7))
    slats = s.join(*[s.box((0, 160 - i * 54, 456), (398, 45, 13), 4) for i in range(7)], *[s.move(s.box((0, 0, 0), (384, 12, 46), 4), (0, -204 - i * 17, 640 + i * 78), s.rot("x", 12)) for i in range(3)])
    m.add("chair", solid(slats, (-204, -262, 440), (204, 190, 830), "ash", h=5, error=.6, R=R, t=C, name="slats", density=.9))
    Z = 728.0
    # Saucer, cup with a finger of coffee, spoon, a sugar stick torn open.
    P = lambda node, f, c, r, h0, h1, mat, h=.9, e=.09, **kw: m.add(node, solid(f, (c[0] - r, c[1] - r, h0), (c[0] + r, c[1] + r, h1), mat, h=h, error=e, density=2.0, **kw))
    c = np.array([66.0, -92, Z])
    m.node("saucer", pivot=c / 1000); m.node("cup", "saucer", pivot=(c + [0, 0, 5]) / 1000); m.node("spoon", "saucer", pivot=(c + [30, -30, 9]) / 1000)
    P("saucer", s.lathe([(0, 2.4), (22, 2.4), (24, 4), (44, 9), (57, 13), (58, 15), (56, 15.6), (42, 11.4), (25, 6.6), (21, 5.0), (0, 5.0)], tuple(c), UPZ, .5), c, 60, Z, Z + 18, "china", name="saucer")
    cup = s.lathe([(0, 5.4), (15, 5.4), (17, 7), (26, 15), (31, 32), (32.4, 53), (31, 54), (29.4, 53.4), (28, 33), (23, 18), (13, 11), (0, 10)], tuple(c), UPZ, .5)
    ear = s.move(s.join(s.tube([(28, 0, 46), (41, 0, 48), (49, 0, 38), (45, 0, 25), (31, 0, 19)], 3.4, 8)), c, s.rot("z", 150))
    P("cup", s.join(cup, ear, r=2.5), c, 54, Z + 4, Z + 57, "china", .8, .08, name="cup")
    P("cup", s.cyl(c + [0, 0, 11], c + [0, 0, 24], 24.8, .8), c, 28, Z + 9, Z + 26, "coffee", name="coffee")
    spoon = s.join(s.meet(s.shell(s.ellipsoid((0, 0, 4), (11, 16.5, 7)), 1.2), s.half("z", 3.4), r=.3), s.tube([(0, 14, 2.6), (0, 30, 6), (0, 62, 4.6), (0, 92, 6.2)], 1.7, 6), s.ellipsoid((0, 90, 6), (4.6, 12, 1.7)), r=1.6)
    m.add("spoon", solid(s.move(spoon, c + [34, -34, 8], s.rot("z", -128) @ s.rot("x", 4)), (c[0] - 20, c[1] - 120, Z + 3), (c[0] + 130, c[1] + 30, Z + 30), "silver", h=.7, error=.07, density=2.0, name="spoon"))
    g = np.array([-60.0, -40, Z])
    P("body", s.cut(s.cone(g, g + [0, 0, 96], 26, 33, 1.5), s.cone(g + [0, 0, 8], g + [0, 0, 120], 23.4, 33.2, 1)), g, 36, Z - 1, Z + 99, "glass_water", name="water")
    paper = np.array([[-128, 88, Z + 1.0], [-108, 60, Z + 1.0], [-92, 34, Z + 3.5], [-84, 14, Z + 10]]) / 1000
    m.add("body", mesh.ribbon(paper, .057, .0002, (.8, .6, 0), "bill", bend=4, name="bill", density=2.0))
    b = (paper[0] + paper[2]) / 2 * 1000
    m.stamps.append(Stamp(b + [0, 0, 1], UPZ, (.57, -.82, 0), depth=14, facing=.4, parts=["bill"], **label([("CAFÉ DA CISTERNA", "Inter", 700, 3.0, (0, 24)), ("Largo da Cisterna, 4", "Inter", 500, 2.0, (0, 19)), ("1 café        0,80", "CourierPrime-Regular", None, 2.6, (0, 10)), ("1 água        0,60", "CourierPrime-Regular", None, 2.6, (0, 4)), ("TOTAL         1,40", "CourierPrime-Regular", None, 3.0, (0, -5)), ("Obrigado", "Inter", 500, 2.2, (0, -16))], (50, 60), px=16, ink=(.10, .10, .12))))

    def marble(t):
        r = base(t, (.64, .63, .60), .24)
        v = np.abs(t.noise(150, 5, 1) + .25 * t.noise(24, 4, 2))
        over(r, smooth(.10, .0, v) * .6, (.30, .30, .31), .26)
        tone(r, .05 * t.noise(60, 4, 3))
        rad = np.hypot(t.p[:, 0], t.p[:, 1])
        over(r, rad > 296.6, (.50, .50, .49), .3, 1.0)
        for x, y in ((66, -92), (-120, 120), (150, 60)):
            d = np.abs(np.hypot(t.p[:, 0] - x, t.p[:, 1] - y) - 30 + .8 * t.noise(9, 3, 5))
            over(r, (t.n[:, 2] > .8) * smooth(1.6, .3, d) * .35 * smooth(-.4, .4, t.noise(20, 2, 6)), (.24, .14, .06), .4)
        over(r, scratches(t, .6, 5.0, axis=2) * .3, (.45, .44, .42), .4)
        return over(r, dust(t, .08), (.4, .37, .32), .6)

    def ash(t):
        q = t.sub(slice(None)); q.p = t.p / np.array([22.0, 1.0, 1.0])
        g = q.noise(3.0, 4, 1)
        r = base(t, (.40, .27, .145), .46, 0, .03 * g)
        tone(r, .22 * g + .08 * t.noise(60, 3, 2))
        over(r, worn(t, .5, 7), (.44, .36, .25), .6)
        over(r, np.clip(t.n[:, 2], 0, 1) * smooth(-.3, .6, t.noise(50, 4, 4)) * .4, (.46, .39, .29), .62)
        a, c_ = grime(t, .6)
        return over(r, a, c_, .8)

    def china(t):
        r = plain((.70, .69, .66), .09, 0, .25)(t)
        rim = t.w[:, 2] > Z + 52.4
        over(r, rim * smooth(.1, .5, t.noise(11, 3, 5)), (.22, .11, .04), .3)
        d = np.hypot(t.w[:, 0] - c[0], t.w[:, 1] - c[1])
        return over(r, (np.abs(d - 53.4) < 1.0) & (t.w[:, 2] < Z + 20), (.02, .05, .16), .1)
    m.paints = dict(marble=marble, iron=enamel((.030, .036, .034), .42, wear=.42, dirt=.7), ash=ash, china=china, coffee=plain((.030, .013, .006), .06, 0, 0), silver=steel((.62, .61, .58), .2, None, .2), bill=plain((.68, .67, .63), .8))
    m.atlases = dict(cafe=dict(res=2048, reach=.10, edge_scale=2.0, rays=8))
    m.errors = (.0012, .004, .014)
    m.extras = dict(lod=[2.2, 8, 24], points=dict(tabletop=[0, Z / 1000, 0]))
    return m


def orange():
    """An orange somebody has begun to peel: a cap of rind gone from the top, two segments out, a strip of peel beside it."""
    m = Model("orange")
    mesh.coarse[0] = 1.0
    ball = s.warp(s.ellipsoid((0, 0, 0), (38.5, 38.5, 36.5)), (0, 0, 37), (9, 9, 12), (0, 0, -2.2))
    # The edge of the rind wanders where a thumb went.
    def torn(p):
        a = np.arctan2(p[:, 1], p[:, 0])
        return p[:, 2] - (4 + 7 * np.sin(a * 2 + .6) + 4 * np.sin(a * 5 + 1.0) + 1.5 * np.sin(a * 11))
    rind = s.meet(s.cut(ball, s.ellipsoid((0, 0, 0), (34.6, 34.6, 32.8))), torn, r=.8)
    m.add("body", solid(rind, (-41, -41, -39), (41, 41, 22), "rind", h=.9, error=.10, name="rind"))
    n = 10
    seg = []
    for i in range(n):
        if i in (2, 3):
            continue
        a = 2 * np.pi * i / n
        d, u = np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0])
        w = np.pi / n - .012
        k1, k2 = np.cos(w) * u - np.sin(w) * d, -np.cos(w) * u - np.sin(w) * d
        seg.append(s.meet(s.ellipsoid((0, 0, 0), (33.8, 33.8, 31.6)), s.plane((0, 0, 0), k1), s.plane((0, 0, 0), k2), s.plane(d * 2.4, -d), r=2.6))
    m.add("body", solid(s.join(*seg), (-36, -36, -34), (36, 36, 34), "flesh", h=.8, error=.11, name="flesh"))
    # The peel: part of a thin shell, unrolled a little, lying skin down.
    def peel(p):
        q = p.copy()
        r_ = np.hypot(q[:, 0], q[:, 1]); a = np.arctan2(q[:, 1], q[:, 0])
        w = 11 + 3 * np.sin(a * 3 + 1) + 1.4 * np.sin(a * 9)
        cup = 1.8 + (np.abs(r_ - 30) / 12) ** 2 * 5 + 5 * np.clip(a / np.pi, -1, 1) ** 2
        return (np.maximum(np.maximum(np.abs(q[:, 2] - cup) - 1.7, np.abs(r_ - 30) - w), .6 * (np.abs(a) - 2.5) * 30) * .6).astype(np.float32)
    at = np.array([.082, .015, -.036])
    m.node("peel", pivot=at)
    m.add("peel", solid(peel, (-47, -47, -3), (47, 47, 18), "rind", h=.8, error=.12, t=at, name="peel"))

    def rind_paint(t):
        d = np.linalg.norm(t.p, axis=1)
        if t.part == "peel":
            out = t.ln[:, 2] < -.05
        else:
            out = (t.ln * t.p).sum(1) / np.maximum(d, 1e-6) > .45
        r = base(t, (.76, .245, .006), .40)
        pit = np.abs(t.noise(1.15, 1, 2))
        r["height"] -= .16 * smooth(.35, .75, pit) * out
        tone(r, .06 * t.noise(24, 3, 3) - .10 * smooth(.35, .8, pit))
        over(r, smooth(.4, .8, t.noise(9, 4, 5)) * .25, (.55, .30, .05), .5)
        over(r, np.hypot(t.p[:, 0], t.p[:, 1] ) + np.abs(t.p[:, 2] + 36.5) < 7 if t.part != "peel" else np.zeros(len(d), bool), (.16, .17, .05), .7)
        k = (~out).astype(np.float32)
        over(r, k, (.72, .62, .40), .85)
        r["height"] += k * .25 * t.noise(2.2, 3, 7)
        return over(r, k * smooth(.1, .6, t.noise(6, 3, 8)) * .5, (.78, .48, .14), .7)

    def flesh_paint(t):
        r = base(t, (.74, .225, .010), .30)
        a = np.arctan2(t.p[:, 1], t.p[:, 0])
        v = np.abs(t.noise(5, 3, 1))
        over(r, smooth(.10, .02, v) * .6, (.76, .60, .34), .6, height=.10)
        over(r, smooth(.0, .8, t.noise(8, 4, 2)) * .55, (.74, .56, .30), .6)
        r["height"] += .10 * t.noise(1.8, 2, 3)
        return over(r, np.clip(1 - t.ao, 0, 1) * .6, (.62, .40, .16), .7)
    m.paints = dict(rind=rind_paint, flesh=flesh_paint)
    m.atlases = dict(orange=dict(res=1024, reach=.012, edge_scale=1.0))
    m.errors = (.0004, .0015, .005)
    m.extras = dict(lod=[.8, 3, 9], mass=.17)
    return m
