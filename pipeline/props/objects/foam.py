"""Setfoam: barrier foam that swells out of a canister, sets like pumice, cracks and crumbles.

One lump of radius 1 m, to be scaled by the runtime. `soft` is the swelling skin, `hard` the same skin once
set, `chunk_*` the same lump broken into pieces. `crumb_*` are the pieces that lie about afterwards, 4 to 12 cm across.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from textures.core import smooth, solid_noise

from ..kit import mesh
from ..kit import sdf as s
from ..kit.mesh import Model, solid
from ..kit.paint import base, dust, over, tone

LOBES, CHUNKS = 250, 15


def noise(p, scale, octaves=3, seed=0):
    q = (p + 4000).astype(np.float32)
    return solid_noise(q[:, 0:1], q[:, 1:2], q[:, 2:3], float(scale), octaves, seed)[:, 0]


def lump(rng):
    """Blisters that pushed each other aside: spheres packed on spheres, deep creases between them. Millimetres."""
    c, r = [], []
    for i in range(LOBES):
        d = rng.normal(0, 1, 3); d /= np.linalg.norm(d)
        d[2] = abs(d[2]) if rng.random() < .62 else d[2]
        # A few great swells that came first, then what squeezed out between them, then beads.
        size = rng.uniform(330, 520) if i < 13 else rng.uniform(150, 300) if i < 70 else rng.uniform(45, 135)
        reach = (1000 - size - rng.uniform(0, 130)) if i < 70 else 930 - size * rng.uniform(.2, 1.0)
        c.append(d * reach * [1, 1, .94]); r.append(size)
    c, r = np.array(c, np.float32), np.array(r, np.float32)
    tree = cKDTree(c)

    def f(p):
        d, i = tree.query(p, k=9)
        e = np.sort(d.astype(np.float32) - r[i], axis=1)
        a, b = e[:, 0], e[:, 1]
        h = np.clip(.5 + .5 * (b - a) / 40, 0, 1)      # the merest fillet in the crease
        skin = b + (a - b) * h - 40 * h * (1 - h) * .55
        core = np.linalg.norm(p * [1, 1, 1.06], axis=1) - 800
        g = np.minimum(skin, core)
        return (g + 5.0 * noise(p, 60, 3, 4) + 1.4 * noise(p, 14, 2, 5)).astype(np.float32) * .8
    return f


def set_foam(t):
    """Set skin: cream, chalky, freckled with burst bubbles, darker where it browned in the sun. Broken faces are all bubbles."""
    broken = t.part.startswith("chunk") & (t.edge < 5) & (np.linalg.norm(t.w, axis=1) < 905) if t.part.startswith("chunk") else np.zeros(len(t.p), bool)
    r = base(t, (.63, .575, .435), .74)
    tone(r, .05 * t.noise(180, 4, 2) + .03 * t.noise(16, 3, 3))
    over(r, smooth(-.2, .8, t.noise(330, 4, 5)) * .45, (.60, .47, .27), .7)       # yellowed by the sun
    over(r, np.clip(1 - t.ao, 0, 1) ** 1.5 * .30, (.50, .38, .20), .85)
    stretched = t.noise(38, 3, 8)
    r["height"] += .9 * stretched + .35 * t.noise(9, 3, 11)
    r["rough"] -= .14 * smooth(.0, .6, stretched)
    pin = smooth(.55, .78, t.noise(4.2, 1, 9)) * smooth(-.1, .5, t.noise(70, 3, 10))    # bubbles that reached the skin
    over(r, pin * .35, (.42, .33, .19), .95, height=-.9)
    c = t.noise(9, 3, 21)
    pores = smooth(-.05, -.45, c)
    k = broken.astype(np.float32)
    over(r, k, (.66, .60, .47), .95)
    r["height"] += k * 5.0 * c
    over(r, k * pores * .45, (.40, .32, .20), .97)
    return over(r, dust(t, .14), (.40, .37, .31), .95)


def soft_foam(t):
    """While it swells: wet, stretched, pale, with the shine of a skin that has not set."""
    r = base(t, (.70, .645, .52), .27)
    tone(r, .06 * t.noise(150, 3, 2))
    over(r, np.clip(1 - t.ao, 0, 1) * .5, (.52, .42, .26), .34)
    r["height"] += .5 * t.noise(24, 3, 4)
    return over(r, smooth(.35, .6, t.noise(11, 2, 6)) * .5, (.76, .72, .62), .18, height=.9)


def foam():
    m = Model("foam")
    rng = np.random.default_rng(31)
    f = lump(rng)
    B = (np.array([-1040.0] * 3), np.array([1040.0] * 3))
    mesh.coarse[0] = 1.0
    m.node("soft")
    m.add("soft", solid(f, *B, "soft", h=26, error=3.4, name="soft", bend=.5, density=.6))
    m.node("hard")
    m.add("hard", solid(f, *B, "set", h=26, error=3.4, name="hard", bend=.5, density=.8))
    # Cracks follow a cell pattern with rough walls. Neighbours share a wall, so the set lump looks whole.
    seeds = rng.normal(0, 1, (CHUNKS, 3)); seeds *= (rng.uniform(.35, .85, CHUNKS) * 1000 / np.linalg.norm(seeds, axis=1))[:, None]
    seeds[0] = 0
    ring = lambda p: p + np.stack([noise(p, 210, 3, 40 + a) for a in range(3)], 1) * 85 + np.stack([noise(p, 40, 2, 50 + a) for a in range(3)], 1) * 12

    def cell(i):
        others = np.delete(seeds, i, 0)

        def g(p):
            q = ring(p)
            a = ((q[:, None] - others) ** 2).sum(2)
            j = a.argmin(1)
            w = others[j] - seeds[i]
            mid = (others[j] + seeds[i]) / 2
            return (((q - mid) * w).sum(1) / np.linalg.norm(w, axis=1) * .62 + 1.2).astype(np.float32)
        return s.meet(f, g, r=5)
    for i in range(CHUNKS):
        lo, hi = np.maximum(seeds[i] - 760, -1040), np.minimum(seeds[i] + 760, 1040)
        p = solid(cell(i), lo, hi, "set", h=24, error=4.5, name=f"chunk_{i}", bend=.6, density=.8)
        c = p.V.mean(0)
        away = c / max(np.linalg.norm(c), 1e-6) if i else np.zeros(3)
        m.node(f"chunk_{i}", pivot=c, slide=[float(away[0]), float(away[2]), float(-away[1])], travel=.05)
        m.add(f"chunk_{i}", p)
    for i, size in enumerate((60, 42, 28, 18)):
        d = rng.normal(0, 1, (11, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
        k = rng.uniform(.62, 1.0, 11) * size
        at = np.array([0, 0, -1300.0 - 150 * i])
        shape = s.meet(s.sphere(at, size * 1.15), *[s.plane(at + n * q, n) for n, q in zip(d, k)], r=size * .10)
        rough = lambda p, g=shape, z=size: g(p) + z * .10 * noise(p, z * .7, 3, 71) + z * .03 * noise(p, z * .16, 2, 72)
        m.node(f"crumb_{i}", pivot=at / 1000)
        m.add(f"crumb_{i}", solid(rough, at - size * 1.7, at + size * 1.7, "set", h=size / 13, error=size / 60, name=f"chunk_crumb{i}", density=2.4, bend=.6))
    m.paints = dict(set=set_foam, soft=soft_foam)
    m.atlases = dict(foam=dict(res=2048, reach=.22, edge_scale=9.0, rays=10, quality=(62, 74)))
    m.errors = (.008, .025, .07)
    m.extras = dict(lod=[5, 16, 45], chunks=CHUNKS, crumbs=4)
    return m
