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
    for c, rad, v in (((-41, 22, 11), (9, 9, 6), (1.0, -0.6, -1.0)), ((18, 26, 12), (13, 10, 9), (0.0, 0.0, -0.8)), ((46, -12, 2), (6, 11, 9), (-1.3, 0.3, 0.0)), ((-12, -47, 8), (10, 6, 7), (0.2, 0.9, -0.2))):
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
