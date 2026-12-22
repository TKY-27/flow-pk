"""What the Records Annex keeps: the film, its can, and the drawer it was taken from."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from ..kit import sdf as s
from ..kit.atlas import Stamp
from ..kit.lettering import write
from ..kit.mesh import Model, solid
from ..kit.paint import base, dust, grime, over, plain, polymer, scratches, smooth, steel, tone, worn


def tape(size=(74, 19), px=24, seed=4112):
    """Cloth tape, torn by hand at both ends, written on with a felt pen."""
    rng = np.random.default_rng(seed)
    w, h = int(size[0] * px), int(size[1] * px)
    y, x = (np.mgrid[:h, :w] + 0.5) / px
    tear = lambda k: 0.8 + ndimage.gaussian_filter1d(rng.normal(0, 1, h), 2) * 0.35 + ndimage.gaussian_filter1d(rng.normal(0, 1, h), 30) * 3.5
    left, right = tear(0), size[0] - tear(1)
    alpha = np.clip((x - left[:, None]) * px, 0, 1) * np.clip((right[:, None] - x) * px, 0, 1) * np.clip((y - 0.25) * px, 0, 1) * np.clip((size[1] - 0.25 - y) * px, 0, 1)
    thread = 0.5 + 0.5 * np.sin(x * np.pi / 0.30) * np.sin(y * np.pi / 0.30)
    stain = ndimage.gaussian_filter(rng.normal(0, 1, (h // 8 + 1, w // 8 + 1)), 9)
    stain = ndimage.zoom(stain / stain.std(), 8, order=1)[:h, :w]
    paper = np.array([0.66, 0.63, 0.54]) * (0.90 + 0.10 * thread[..., None]) * (1 - 0.055 * np.clip(stain, -1, 2.5))[..., None]
    edge = np.minimum(np.minimum(x - left[:, None], right[:, None] - x), np.minimum(y, size[1] - y))
    paper *= (1 - 0.35 * np.exp(-np.clip(edge, 0, None) / 0.8))[..., None]
    ink = np.zeros((h, w), np.float32)
    write(ink, "RECENSEAMENTO", 4.2, 10.4, 5.0, 0.72, px, rng, rise=0.004)
    write(ink, "4112", 4.6, 2.8, 5.4, 0.80, px, rng, gap=0.30)
    write(ink, "R. 1/1", 50, 3.0, 3.3, 0.42, px, rng)
    ink *= 0.93 + 0.07 * thread
    colour = paper * (1 - ink[..., None]) + np.array([0.020, 0.022, 0.040]) * ink[..., None]
    height = 0.16 * ndimage.gaussian_filter(alpha, 0.06 * px) + 0.012 * thread * alpha
    return dict(alpha=alpha.astype(np.float32), colour=colour.astype(np.float32), height=height.astype(np.float32), rough=(0.86 - 0.22 * ink).astype(np.float32), metal=0.0, size=size)


def aluminium_sheet(t):
    """Spun aluminium that has been in and out of drawers for years: turning marks, a dull skin, bright scuffs on the rims."""
    r = base(t, (0.56, 0.565, 0.565), 0.40, 1.0)
    rad = np.hypot(t.p[:, 0], t.p[:, 1])
    flat = np.abs(t.ln[:, 2]) > 0.8
    ring = np.sin(rad * 2 * np.pi / 0.42 + 1.2 * t.noise(20, 2, 4))
    q = t.sub(slice(None))
    q.p = np.column_stack([np.where(flat, rad, t.p[:, 2]) * 1.0, np.arctan2(t.p[:, 1], t.p[:, 0]) * 0.8, np.zeros_like(rad)])
    g = q.noise(0.35, 3, 5)
    r["height"] += 0.0016 * ring + 0.002 * g
    tone(r, 0.05 * g + 0.07 * t.noise(16, 4, 1))
    dull = smooth(-0.45, 0.55, t.noise(24, 5, 2))
    over(r, 0.55 * dull, (0.40, 0.405, 0.41), 0.56)
    over(r, worn(t, 0.6, 6) * 0.8, (0.66, 0.665, 0.66), 0.27)
    s1, s2 = scratches(t, 1.0, 1.4, axis=2), scratches(t, 0.5, 4.0, 91, axis=2)
    over(r, 0.55 * s1, (0.70, 0.70, 0.70), 0.24)
    over(r, 0.7 * s2, (0.33, 0.33, 0.34), 0.5, height=-0.01)
    a, c = grime(t, 0.8, (0.045, 0.040, 0.034))
    over(r, a, c, 0.8)
    return over(r, 0.35 * smooth(0.45, 0.7, t.noise(5, 5, 8)), (0.27, 0.27, 0.28), 0.62)


def film_side(t):
    """The edge of a wound roll: hundreds of turns, some standing proud."""
    r = base(t, (0.030, 0.027, 0.030), 0.34)
    rad = np.hypot(t.p[:, 0], t.p[:, 1])
    a = np.arctan2(t.p[:, 1], t.p[:, 0])
    turn = rad / 0.155 + a / (2 * np.pi)
    side = np.abs(t.ln[:, 2]) > 0.7
    k = np.floor(turn)
    h = np.sin(k * 12.9898) * 43758.5453
    h -= np.floor(h)
    slow = np.interp(rad, np.linspace(10, 50, 60), np.random.default_rng(3).normal(0, 1, 60))
    lit = 0.5 + 0.5 * np.cos(2 * np.pi * (turn - k))
    r["height"] += np.where(side, 0.018 * h + 0.012 * lit + 0.02 * slow, 0)
    tone(r, np.where(side, 0.5 * (h - 0.5) + 0.25 * slow, 0))
    r["color"] += np.where(side, 0.02 * (h > 0.86), 0)[:, None] * np.array([1.0, 0.9, 1.1])
    r["rough"] += np.where(side, 0.12, -0.18)
    return over(r, dust(t, 0.2), (0.3, 0.28, 0.26), 0.8)


def can():
    """Flat can for one 30 m roll of 16 mm film. 96 mm across, 24 mm high, lid over base. Origin: centre of the closed can."""
    m = Model("can")
    H, R, t = 24.0, 48.0, 0.55
    wall = lambda r0, z0, z1, floor, up: s.lathe([(0, floor), (r0 - 3.2, floor), (r0 - 2.2, floor - up * 0.5), (r0 - 1.2, floor - up * 0.62), (r0 - 0.35, floor - up * 0.2), (r0, floor + up * 0.9), (r0, z1),
                                                 (r0 + 0.38, z1 + 0.10), (r0 + 0.38, z1 - up * 0.55), (r0 - t, z1 - up * 0.62), (r0 - t, floor + up * 1.4), (r0 - 1.7, floor + up * 0.35), (0, floor + up * t)][::1 if up < 0 else -1], (0, 0, 0), (0, 0, 1), 0.10)
    bottom = wall(R - 0.75, 0, H / 2 - 3.0, -H / 2, 1)
    bottom = s.warp(bottom, (30, -36, -6), (15, 15, 7), (-0.9, 1.2, 0.2))
    lid = wall(R, 0, -H / 2 + 9.0, H / 2, -1)
    # A press ring on the lid, for stiffness, and the dents of a long working life.
    lid = s.join(lid, s.torus((0, 0, H / 2 - 0.42), "z", 40.5, 0.62), r=0.5)
    for c, rad, v in (((-41, 22, 11), (16, 16, 9), (.55, -.3, -.6)), ((18, 26, 12), (15, 12, 9), (0, 0, -.8)), ((46, -12, 2), (12, 17, 9), (-.7, .15, 0)), ((-12, -47, 8), (17, 11, 8), (.1, .55, -.15)), ((-24, -14, 12), (9, 13, 9), (0, 0, -.45))):
        lid = s.warp(lid, c, rad, v)
    box = (np.array([-49, -49, -13]), np.array([49, 49, 13]))
    m.add("body", solid(bottom, *box, "aluminium", h=0.42, error=0.07, name="base"))
    m.node("lid", pivot=(0, 0, 0), axis=[0, 1, 0], slide=[0, 1, 0], travel=0.03)
    m.add("lid", solid(lid, *box, "aluminium", h=0.42, error=0.07, name="lid"))
    spool = s.join(s.lathe([(7, -8.4), (16.5, -8.4), (16.5, 8.4), (7, 8.4)], (0, 0, 0), (0, 0, 1), 0.3))
    spool = s.cut(spool, s.around(s.box((8, 0, 0), (5, 3.4, 30), 0.3), "z", 3), r=0.3)
    roll = s.lathe([(16.6, -7.9), (42.5, -7.9), (42.5, 7.9), (16.6, 7.9)], (0, 0, 0), (0, 0, 1), 0.08)
    tongue = s.meet(s.lathe([(42.45, -7.9), (42.75, -7.9), (42.75, 7.9), (42.45, 7.9)], (0, 0, 0), (0, 0, 1), 0.02), s.box((42, 6, 0), (8, 40, 20), 0.2))
    m.node("film", pivot=(0, 0, 0), axis=[0, 1, 0], slide=[0, 1, 0], travel=0.05)
    m.add("film", solid(spool, (-17, -17, -9), (17, 17, 9), "spool", h=0.6, error=0.05, name="spool"),
          solid(s.join(roll, tongue), (-44, -44, -9), (44, 44, 9), "film", h=0.7, error=0.05, name="roll"))
    m.stamps.append(Stamp((0.8, -1.5, H / 2), (0, 0, 1), (0.05, 1, 0), depth=3, parts=["lid"], **tape()))
    m.paints = dict(aluminium=aluminium_sheet, spool=polymer((0.06, 0.06, 0.062)), film=film_side)
    m.atlases = dict(can=dict(res=2048, reach=0.012, edge_scale=0.5))
    m.errors = (0.00015, 0.0006, 0.002)
    m.extras = dict(points=dict(label=[0, H / 2000, 0]), size=[2 * R / 1000, H / 1000], mass=0.31)
    return m


def archive_paint(t):
    """Office green over steel, forty years of knuckles and trolleys."""
    from ..kit.paint import enamel
    r = enamel((.155, .185, .165), .36, wear=.42, dirt=.8, primer=(.20, .07, .035), peel=.012)(t)
    pull = np.exp(-((t.p[:, 0] / 95) ** 2)) * (t.ln[:, 1] > .5)
    over(r, pull * smooth(-.1, .6, t.noise(26, 4, 31)) * .5, (.235, .26, .235), .30)
    q = t.sub(slice(None)); q.p = t.p / np.array([1.0, 1.0, 22.0])
    return over(r, smooth(.5, .75, q.noise(3.4, 3, 33)) * smooth(.1, .6, t.noise(70, 3, 34)) * (np.abs(t.ln[:, 1]) > .5) * .7, (.32, .325, .32), .42, None, -.05)


def cabinet():
    """Steel cabinet for film, nine drawers on ball rails. The one at hand height stands open; one can is missing from its rows.

    The front looks along +Y. Origin on the floor under the front edge, in the middle."""
    m = Model("cabinet")
    from ..kit import mesh
    from ..kit.paint import enamel, label, screw_head
    mesh.coarse[0] = 1.6
    W, D, H, N, P0 = 470.0, 640.0, 1330.0, 9, 74.0
    pitch = (H - P0 - 26) / N
    case = s.cut(s.box((0, -D / 2, H / 2), (W, D, H), 3), s.box((0, -D / 2 + 6, (H + P0) / 2 - 10), (W - 26, D, H - P0 - 28), 2), s.box((0, 0, 28), (W - 60, 90, 70), 2), r=1.2)
    m.add("body", solid(case, (-W / 2 - 3, -D - 3, -3), (W / 2 + 3, 4, H + 3), "archive", h=6, error=.7, name="case"))
    hand = 6
    z0 = lambda i: P0 + pitch * i
    m.node("drawer", pivot=(0, 0, z0(hand) / 1000), slide=[0, 0, -1], travel=.56, axis=[1, 0, 0])
    for i in range(N):
        node = "drawer" if i == hand else "body"
        z = z0(i) + pitch / 2
        front = s.join(s.box((0, 9, z), (W - 32, 20, pitch - 5), 3.2), r=1)
        lipf = s.join(front, s.cut(s.box((0, 28, z + 6), (118, 26, 34), 6), s.box((0, 24, z - 3), (108, 28, 30), 4), r=1.5), s.box((0, 20.5, z + 40), (96, 4, 36), 1.4), r=1.5)
        lipf = s.cut(lipf, s.box((0, 23, z + 40.5), (84, 5, 26), .6), r=.4)
        m.add(node, solid(lipf, (-W / 2 + 10, -4, z - pitch / 2), (W / 2 - 10, 46, z + pitch / 2 + 6), "archive", h=2.6, error=.35, name=f"front_{i}", density=1.3))
    z = z0(hand)
    tray = s.cut(s.box((0, -290, z + 52), (W - 52, 580, 92), 2), s.box((0, -290, z + 58), (W - 56, 576, 96), 1.5))
    rails = s.mirror(s.join(s.box((W / 2 - 20, -290, z + 44), (9, 580, 34), 1.5), s.box((W / 2 - 14, -290, z + 44), (4, 580, 14), 1)))
    m.add("drawer", solid(tray, (-W / 2 + 20, -584, z), (W / 2 - 20, 4, z + 104), "tray", h=3.6, error=.5, name="tray"), solid(rails, (-W / 2 + 10, -584, z + 20), (W / 2 - 10, 4, z + 66), "rail", h=2.6, error=.4, name="rails", levels=2))
    # Cans on edge in four rows between wire dividers. The gap is where the film was.
    disc = s.join(s.cyl((0, -11.4, 0), (0, 11.4, 0), 47.4, 1.6), s.cyl((0, -2, 0), (0, 11.8, 0), 48.6, 1.2), s.torus((0, 11.4, 0), "y", 40.5, .7), r=.4)
    rng = np.random.default_rng(4112)
    k = 0
    for c in range(4):
        x = -153 + c * 102
        for j in range(18):
            y = -30 - j * 29.5
            if (c, j) == (2, 6):
                gap = (x, y)
                continue
            if rng.random() < .10:
                continue
            tilt = s.rot("x", 9 + rng.normal(0, 1.6)) @ s.rot("y", rng.uniform(0, 360))
            m.add("drawer", solid(disc, (-50, -13, -50), (50, 13.5, 50), "aluminium", h=1.8, error=.28, R=tilt, t=np.array([x + rng.normal(0, .8), y, z + 58]) / 1000, name="stored", density=.8, levels=2))
            k += 1
    m.extras = dict(lod=[2.5, 9, 28], points=dict(gap=[gap[0] / 1000, (z + 58) / 1000, -gap[1] / 1000], handle=[0, (z + pitch / 2 + 2) / 1000, -.036]), cans=k)
    for p in m.nodes["drawer"].parts:
        p.pose = (0, .54, 0)
    n, u = (0, 1, 0), (0, 0, 1)
    names = ["ÓBITOS", "NASCIMENTOS", "PLANTAS", "CADASTRO", "LICENÇAS", "OBRAS", "RECENSEAMENTO", "MAPAS", "DIVERSOS"]
    for i in range(N):
        zc = z0(i) + pitch / 2 + 40.5
        lines = [(names[i], "CourierPrime-Regular", None, 5.2, (0, 5)), (["1900-1938", "1939-1961", "A-L", "M-Z", "1962-1980", "1981-1999", "4001-4199", "R. 1-60", "S/ DATA"][i], "CourierPrime-Regular", None, 4.4, (0, -5))]
        m.stamps.append(Stamp((0, 21.6, zc), n, u, depth=3, parts=[f"front_{i}"], **label(lines, (82, 24), px=12, ink=(.05, .05, .07), paper=(.60, .56, .44))))
    m.stamps.append(Stamp((0, 1, H - 13), n, u, depth=5, parts=["case"], **label([("ARQUIVO CENTRAL   MICROFILME", "Inter", 700, 6, (0, 0))], (210, 14), px=9, ink=(.55, .55, .50))))
    m.paints = dict(archive=archive_paint, tray=enamel((.30, .31, .30), .42, wear=.4, dirt=.9), rail=steel((.44, .435, .42), .36, 1), aluminium=aluminium_sheet)
    m.atlases = dict(cabinet=dict(res=2048, reach=.09, edge_scale=2.0, rays=10))
    m.errors = (.0015, .006, .02)
    return m
