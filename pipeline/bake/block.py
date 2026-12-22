"""Renderer test block: one white rooftop, its neighbours, a lane, a street, a glass office and a city to the horizon.

usage: uv run --project pipeline python pipeline/bake/block.py [near]
writes public/assets/block/{world.json,block.glb,backdrop.glb}. Pipeline axes, z up, sun from the south-west.
"""
import json
import pathlib
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from meshkit import X, Y, Z, Mesh, coherent, rot_z, write_glb

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT, BUILD = ROOT / "public/assets/block", ROOT / "build/block"
(RENDER, WARM, PRECAST, RAW, SCREED, GRAVEL, MEMBRANE, BITUMEN, PAVER, ASPHALT, CALCADA, KERB, TILE, ENAMEL, GALV, WHITE_STEEL, DARK_STEEL, ALU, RUST,
 COPPER, OAK, DECK, PLY, TERRAZZO, BOARD, CEILING, CARPET, RUBBER, FACADE, CLEAR, FABRIC, PLASTIC, SOIL, BRICK, SOLAR, BALLAST, FOLIAGE, BARK, TERRACOTTA, COLOUR) = range(40)

m = Mesh(1755)
rng = np.random.default_rng(1755)
decals = []


def decal(names, p, n, up=Z, scale=1.0, opacity=1.0, size=None, chance=1.0):
    """Lays one of the named decals (letters pick the variant) with its top edge or centre at p, whichever suits its cause."""
    if rng.random() > chance:
        return
    kinds = json.loads((ROOT / "public/assets/textures/materials.json").read_text())["decals"] if not hasattr(decal, "kinds") else decal.kinds
    decal.kinds = kinds
    name = str(rng.choice([k for k in kinds if k.rsplit("_", 1)[0] == names]))
    k = kinds[name]
    s = np.array(size or [v * scale for v in k["size"]], float)
    p = np.asarray(p, float) - (np.asarray(up, float) * s[1] / 2 if k["anchor"] == "top" else 0) + (np.asarray(up, float) * s[1] / 2 if names == "splash_base" else 0)
    rt = lambda v: [round(float(v[0]), 4), round(float(v[2]), 4), round(float(-v[1]), 4)]
    decals.append(dict(name=name, pos=rt(p), normal=rt(np.asarray(n, float)), up=rt(np.asarray(up, float)), size=[round(float(x), 3) for x in s], opacity=round(float(opacity), 2), flip=bool(rng.random() < .5)))


def streaks(top_dirt, foot=0.0, height=3.0):
    """Wall weathering: dirt under the top edge and splash at the foot. The shader breaks it into runs."""
    def f(loc, p):
        h = loc[:, 1].max()
        g = .6 * top_dirt * np.exp(-(h - loc[:, 1]) / .8) + .8 * foot * np.exp(-loc[:, 1] / .35) + .14
        return 0, g, float(rng.random()), 1
    return f


def jambs(back, front, u, n, w, depth, h, wall):
    """The two side faces of an opening, looking into it. back and front are its lower-left corners behind and on the wall face."""
    m.plane(front, -n, Z, depth, h, wall, step=9, col=(.3, .2, .5, .8)) if np.cross(-n, Z) @ u > 0 else m.plane(back, n, Z, depth, h, wall, step=9, col=(.3, .2, .5, .8))
    m.plane(back + u * w, n, Z, depth, h, wall, step=9, col=(.3, .2, .5, .8)) if np.cross(n, Z) @ u < 0 else m.plane(front + u * w, -n, Z, depth, h, wall, step=9, col=(.3, .2, .5, .8))


def window(o, u, w, h, wall, kind="flat", depth=.16, storey=3.0, lit=None):
    """Reveal, frame, pane, sill and often a roller shutter. o is the lower-left corner on the wall face; u runs to the right seen from outside."""
    n = np.cross(u, Z)
    o = np.asarray(o, float)
    q = o - n * depth
    jambs(q, o, u, n, w, depth, h, wall)
    m.plane(o + Z * h + u * w, -u, -n, w, depth, wall, step=9, col=(.3, .1, .5, .8))
    f = .055
    a, b = q + n * .002, q + n * .06
    frame = DARK_STEEL if kind == "dark" else WHITE_STEEL
    for lo, hi in (((0, 0), (f, h)), ((w - f, 0), (w, h)), ((f, 0), (w - f, f)), ((f, h - f), (w - f, h)), *([((w / 2 - f * .6, f), (w / 2 + f * .6, h - f))] if w > 1.0 else [])):
        m.box(a + u * lo[0] + Z * lo[1], b + u * hi[0] + Z * hi[1], frame, .004, chart=False, col=(.1, .2, .5, .85))
    # Glass colour channels: storey height / 8 m, room width / 16 m, element id, AO. UV0.v starts at the floor line.
    m.plane(q + n * .03 + u * f + Z * f, u, Z, w - 2 * f, h - 2 * f, FACADE, step=9, col=(storey / 8, 3.6 / 16, None, .85), uv0=(rng.uniform(.4, 1.2), .95 if h < 2 else .05))
    m.box(o + n * .05 - Z * .045 - u * .05, o - n * depth + u * (w + .05), PRECAST, .006, col=(.4, .55, None, .95))
    if kind == "shutter" and rng.random() < .75:
        drop = h * rng.choice([.12, .2, .35, .55, .97], p=[.3, .2, .2, .15, .15])
        z0, k = o[2] + h - drop, max(2, int(drop / .055))
        c = q + n * .085
        for s in range(k):
            t0, t1 = np.array([*c[:2], z0 + drop * s / k]), drop / k
            ang = np.array([0, .35, .7, 1])
            for e in range(3):
                bulge = np.sin(ang * np.pi) * .009
                p = np.stack([t0 + u * uu + Z * t1 * ang[e + d] + n * bulge[e + d] for d in (0, 1) for uu in (f * .5, w - f * .5)])
                nn = np.tile(n + Z * (-.6, 0, .6)[e], (4, 1))
                m.add(p, nn, np.array([[0, 0], [w, 0], [0, .02], [w, .02]]) + s * .05, [(0, 1, 3), (0, 3, 2)], PLASTIC, col=(0, .15, .3, .9))


def facade(o, u, w, h, wall, floors, storey, bays, sill=.95, wh=1.45, ww=1.25, kind="shutter", ground=0.0, dirt=.5, balcony=()):
    o = np.asarray(o, float)
    pitch = w / bays
    holes, todo = [], []
    for fl in range(floors):
        for b in range(bays):
            tall = (fl, b) in balcony
            x, z = pitch * (b + .5) - ww / 2, ground + storey * fl + (.05 if tall else sill)
            hh = 2.25 if tall else wh
            if z + hh > h - .2:
                continue
            holes.append((x, z, x + ww, z + hh))
            todo.append((x, z, hh, tall))
    n = np.cross(u, Z)
    m.plane(o, u, Z, w, h, wall, holes, step=1.4, col=streaks(dirt, .4))
    for _ in range(int(w * h / 45)):
        q = o + u * rng.uniform(.8, w - .8) + Z * rng.uniform(1.5, h - 1.5)
        if all(not (a - .9 < (q - o) @ u < c + .9 and b - .9 < q[2] - o[2] < d + .9) for a, b, c, d in holes):
            decal(str(rng.choice(["patch_render", "crack_long", "crack_map", "buffed_paint"], p=[.4, .35, .15, .1])), q, n, scale=rng.uniform(.6, 1.2), opacity=rng.uniform(.5, .95))
    for i in range(int(w / 3)):
        decal("leak", o + u * rng.uniform(.6, w - .6) + Z * (h - .02), n, scale=rng.uniform(.6, 1.1), opacity=rng.uniform(.4, .9), chance=.7)
        if o[2] < 1:
            decal("splash_base", o + u * (1 + i * 3 + rng.uniform(0, 1)) + Z * .14, n, opacity=rng.uniform(.5, .9), chance=.8)
    for x, z, hh, tall in todo:
        window(o + u * x + Z * z, u, ww, hh, wall, kind, storey=storey)
        if not tall:
            decal("sill_runs", o + u * (x + ww / 2) + Z * (z - .05), n, size=(ww + .15, rng.uniform(.5, 1.15)), opacity=rng.uniform(.5, 1), chance=.8)
        else:
            decal("rust_weep", o + u * (x + rng.uniform(-.4, ww + .4)) + Z * (z - .22), n, scale=.8, chance=.35)
        if tall:
            c = o + u * (x - .6) + Z * (z - .2)
            bw, bd = ww + 1.2, 1.05
            m.box(c, c + u * bw + n * bd + Z * .16, PRECAST, .012, col=(.3, .5, None, .9))
            railing([c + n * .03 + Z * .16, c + n * (bd - .05) + Z * .16, c + u * bw + n * (bd - .05) + Z * .16, c + u * bw + n * .03 + Z * .16], 1.0, .11)
            if rng.random() < .7:
                laundry(c + u * .15 + n * (bd - .12) + Z * 1.05, u, bw - .3, rng.integers(2, 4), .55)


def railing(pts, h=1.05, gap=.12, mat=WHITE_STEEL):
    pts = [np.asarray(p, float) for p in pts]
    m.tube([p + Z * h for p in pts], .021, mat, 10)
    m.tube([p + Z * .09 for p in pts], .012, mat, 8)
    for a, b in zip(pts, pts[1:]):
        k = max(1, int(np.linalg.norm(b - a) / gap))
        for i in range(k + 1):
            p = a + (b - a) * i / k
            m.tube([p + Z * (0 if i % 9 == 0 else .09), p + Z * h], .016 if i % 9 == 0 else .006, mat, 8 if i % 9 == 0 else 5, caps=False)


def laundry(o, u, w, n, drop):
    m.tube([o, o + u * w / 2 - Z * .03, o + u * w], .0025, PLASTIC, 5)
    x = .05
    for _ in range(n):
        ww = rng.uniform(.35, .8) * w / n
        hh = drop * rng.uniform(.7, 1.5)
        U, V = np.meshgrid(np.linspace(0, 1, 16), np.linspace(0, 1, 14))
        side = np.cross(u, Z)
        ph, fr = rng.uniform(0, 6), rng.uniform(1.4, 2.6)
        wave = (.012 + .05 * V) * np.sin(U * 2 * np.pi * fr + ph + V * 1.3) + .05 * V ** 2 * np.sin(ph)
        g = o + u * (x + U[..., None] * ww * (1 - .06 * V[..., None])) - Z * (V[..., None] * hh + .03 * np.sin(np.pi * (x + U[..., None] * ww) / w)) + side * wave[..., None]
        m.sheet(g, FABRIC, col=(0, .05, rng.random(), 1))
        x += ww + rng.uniform(.03, .15)


def parapet(x0, y0, x1, y1, z, h=1.0, t=.24, wall=RENDER, cope=PRECAST, gaps=()):
    """Four inner faces and copings. The outer face belongs to the facade."""
    for o, u, w in (((x0 + t, y0 + t), X, x1 - x0 - 2 * t), ((x1 - t, y1 - t), -X, x1 - x0 - 2 * t), ((x1 - t, y0 + t), Y, y1 - y0 - 2 * t), ((x0 + t, y1 - t), -Y, y1 - y0 - 2 * t)):
        o = np.array([*o, z])
        inward = np.cross(Z, u)
        m.plane(o + u * w, -u, Z, w, h, wall, step=1.0, col=streaks(.75, .55))
        k = max(1, round(w / 1.2))
        ln = (w + 2 * t + .06) / k
        for i in range(k):  # coping stones with open joints, each a little out of line
            a = o - inward * (t + .03) - u * (t + .03) + u * (i * ln + .003) + Z * h
            m.box(a, a + u * (ln - .006) + inward * (t + .07) + Z * (.06 + rng.uniform(-.0015, .0015)), cope, .007, col=(.35, .55, None, 1))
        for i in range(1, k):  # water leaves the coping at its joints
            decal("leak", o - u * t + u * i * ln + Z * h, inward, size=(rng.uniform(.25, .6), rng.uniform(.35, .85) * h), opacity=rng.uniform(.4, .95), chance=.75)
        for _ in range(int(w / 2.5)):
            decal(str(rng.choice(["patch_render", "crack_long", "hand_grime", "splash_base"], p=[.3, .3, .15, .25])), o + u * rng.uniform(1, w - 1) + Z * rng.uniform(.42, .55), inward,
                  size=None if h > 1.5 else (rng.uniform(.4, .8), rng.uniform(.4, .75) * h), opacity=rng.uniform(.4, .9))
        m.box(o - u * 0 + inward * .0, o + u * w + inward * .035 + Z * .17, BITUMEN if wall != MEMBRANE else MEMBRANE, .012, col=(.2, .6, None, .8))


def ac_unit(c, yaw=0.0, size=(.95, .36, .78)):
    c = np.asarray(c, float)
    m.xf = (rot_z(yaw), c)
    w, d, h = size
    for x in (-w / 2 + .12, w / 2 - .12):
        m.box((x - .02, -d / 2 - .06, 0), (x + .02, d / 2 + .06, .1), GALV, .003, chart=False)
    m.box((-w / 2, -d / 2, .1), (w / 2, d / 2, .1 + h), PLASTIC, .018, skip="y", col=(.15, .35, None, 1))
    cx, cz, r = -.12, .1 + h / 2, .29
    ring = np.linspace(0, 2 * np.pi, 41)
    face = -d / 2
    # Front plate with a round fan opening, a dark cowl, four blades and a wire guard.
    sq = np.stack([np.cos(ring), np.sin(ring)], 1)
    k = np.minimum(np.where(np.abs(sq[:, 0]) > 1e-6, np.where(sq[:, 0] > 0, w / 2 - cx, w / 2 + cx) / np.maximum(np.abs(sq[:, 0]), 1e-6), 9), (h / 2) / np.maximum(np.abs(sq[:, 1]), 1e-6))
    outer, inner = sq * k[:, None], sq * r
    p = np.concatenate([np.stack([cx + q[:, 0], np.full(41, face), cz + q[:, 1]], 1) for q in (outer, inner)])
    tri = [t for i in range(40) for t in ((i, i + 1, 41 + i), (i + 1, 42 + i, 41 + i))]
    m.add(p, np.tile(-Y, (82, 1)), p[:, ::2], np.array(tri)[:, ::-1] if np.cross(p[1] - p[0], p[41] - p[0]) @ -Y < 0 else tri, PLASTIC, m.chart(w, h), p[:, ::2] - (-w / 2, .1), (.1, .3, .5, 1))
    a, b = np.stack([cx + inner[:, 0], np.full(41, face), cz + inner[:, 1]], 1), np.stack([cx + inner[:, 0], np.full(41, face + .16), cz + inner[:, 1]], 1)
    nn = np.stack([-sq[:, 0], np.zeros(41), -sq[:, 1]], 1)
    t2 = np.array([t for i in range(40) for t in ((i, 41 + i, i + 1), (i + 1, 41 + i, 42 + i))])
    pp = np.concatenate([a, b])
    m.add(pp, np.tile(nn, (2, 1)), pp[:, ::2], t2 if np.cross(pp[41] - pp[0], pp[1] - pp[0]) @ nn[0] > 0 else t2[:, ::-1], DARK_STEEL, col=(0, .3, .5, .5))
    m.add(np.concatenate([b[:-1]]), np.tile(-Y, (40, 1)), b[:-1, ::2], np.array([(0, i, i + 1) for i in range(1, 39)]), DARK_STEEL, col=(0, .5, .2, .35))
    for q in range(4):
        t = q * np.pi / 2 + rng.uniform(0, 1)
        d1, d2 = np.array([np.cos(t), 0, np.sin(t)]), np.array([-np.sin(t), 0, np.cos(t)])
        c0 = np.array([cx, face + .07, cz])
        pts = np.array([c0 + d1 * .05 - d2 * .03, c0 + d1 * (r - .02) - d2 * .1 - Y * .02, c0 + d1 * (r - .02) + d2 * .08 + Y * .03, c0 + d1 * .05 + d2 * .04])
        nb = np.cross(pts[1] - pts[0], pts[3] - pts[0])
        nb /= np.linalg.norm(nb)
        m.add(pts, np.tile(nb if nb[1] < 0 else -nb, (4, 1)), pts[:, ::2], [(0, 1, 2), (0, 2, 3)] if nb[1] < 0 else [(0, 2, 1), (0, 3, 2)], DARK_STEEL, col=(0, .2, .9, .6))
    for rr in (.08, .15, .22, r + .005):
        m.tube([(cx + np.cos(x) * rr, face - .012, cz + np.sin(x) * rr) for x in np.linspace(0, 2 * np.pi, 25)], .0022, DARK_STEEL, 5, caps=False)
    m.box((w / 2 - .02, -.08, .2), (w / 2 + .025, .08, .42), PLASTIC, .01, chart=False)
    m.xf = (np.eye(3), np.zeros(3))
    s, e = rot_z(yaw) @ X, c + rot_z(yaw) @ np.array([w / 2 + .02, 0, .3])
    for k in (0, .035):
        m.tube([e + Z * k, e + Z * k + s * .12, e + s * .16 + Z * (.03 - .28), e + s * .5 - Z * .27, e + s * 1.4 - Z * .27], .011 + k * .15, (BITUMEN, COPPER)[k > 0], 8)


def duct(path, w, h, mat=GALV):
    """Rectangular duct along axis-aligned points: flanged sections on sleeper blocks."""
    path = [np.asarray(p, float) for p in path]
    for a, b in zip(path, path[1:]):
        d = b - a
        ln = np.linalg.norm(d)
        d /= ln
        side = np.cross(Z, d) if abs(d[2]) < .5 else X
        up = np.cross(d, side)
        half = side * w / 2 + up * h / 2
        a, ln = a - d * w / 2, ln + w
        k = max(1, round(ln / 1.25))
        for i in range(k):
            s, e = a + d * ln * i / k, a + d * ln * (i + 1) / k
            m.box(s - half, e + half, mat, .004, col=(.1, .35, None, 1))
            if i:
                m.box(s - half * 1.0 - side * .03 - up * .03 - d * .012, s + half + side * .03 + up * .03 + d * .012, mat, .002, chart=False, col=(.3, .4, None, 1))
            if abs(d[2]) < .5 and i % 2 == 0:
                g = s + d * .3 - up * (h / 2)
                base = roof_at(g)
                m.box(np.array([*(g - side * (w / 2 + .05) - d * .05)[:2], base]), np.array([*(g + side * (w / 2 + .05) + d * .05)[:2], g[2]]), RUBBER if g[2] - base < .15 else GALV, .006, chart=False)


def roof_at(p):
    return Z_A if 400 <= p[0] <= 426 and 250 <= p[1] <= 276 else Z_B


def mast(c, h):
    c = np.asarray(c, float)
    m.box(c - (.25, .25, 0), c + (.25, .25, .12), RAW, .01)
    m.tube([c, c + Z * h], .024, GALV, 12)
    for i, z in enumerate((h - .1, h - .55)):
        for k in range(8):
            y = -.55 + k * .15
            l = .5 - k * .03
            m.tube([c + (y, -l / 2, z), c + (y, l / 2, z)], .005, ALU, 6)
        m.tube([c + (-.6, 0, z), c + (.6, 0, z)], .009, ALU, 6)
    for a in (30, 150, 270):
        e = c + rot_z(a) @ X * h * .45
        m.tube([c + Z * h * .7, np.array([e[0], e[1], c[2]])], .003, GALV, 5)
    m.tube([c + (.03, 0, h * .8), c + (.035, 0, .3), c + (.1, 0, .03), c + (1.5, .4, .02), c + (3.2, .3, .02)], .005, BITUMEN, 6)


def bulkhead(x0, y0, x1, y1, z, h, wall=RENDER):
    door = (1.2, .12, 2.15, 2.2)
    for o, u, w, holes in (((x0, y0, z), X, x1 - x0, ()), ((x1, y0, z), Y, y1 - y0, ()), ((x1, y1, z), -X, x1 - x0, ()), ((x0, y1, z), -Y, y1 - y0, (door,))):
        m.plane(o, u, Z, w, h, wall, holes, step=.9, col=streaks(.8, .6))
    o, u, n = np.array([x0, y1, z]), -Y, -X
    q = o + u * door[0] + Z * door[1]
    w, hh = door[2] - door[0], door[3] - door[1]
    jambs(q - n * .12, q, u, n, w, .12, hh, wall)
    m.plane(q + Z * hh + u * w, -u, -n, w, .12, wall, col=(.3, .2, .5, .7))
    m.box(q - n * .12, q - n * .07 + u * w + Z * hh, WHITE_STEEL, .004, col=(.2, .45, None, .9))
    m.box(q - n * .07 + u * .1 + Z * .25, q - n * .062 + u * (w - .1) + Z * .7, ALU, .002, chart=False)
    m.tube([q - n * .07 + u * (w - .1) + Z * 1.02, q - n * .02 + u * (w - .1) + Z * 1.02, q - n * .02 + u * (w - .22) + Z * 1.02], .009, ALU, 8)
    m.box(q + n * .0 - Z * .12 - u * .1, q + n * .5 + u * (w + .1), PRECAST, .01, col=(.4, .6, None, .9))
    m.box(q + n * .02 + u * (w / 2 - .11) + Z * (hh + .18), q + n * .12 + u * (w / 2 + .11) + Z * (hh + .3), PLASTIC, .015, chart=False)
    t = .1
    m.box((x0 - t, y0 - t, z + h), (x1 + t, y1 + t, z + h + .14), PRECAST, .012, top=MEMBRANE, col=(.4, .6, None, 1))
    for c, d, ln in (((x0, y0), X, x1 - x0), ((x1, y0), Y, y1 - y0), ((x1, y1), -X, x1 - x0), ((x0, y1), -Y, y1 - y0)):
        c, side = np.array([*c, z]), np.cross(d, Z)
        for _ in range(int(ln / 1.1)):
            decal("leak", c + d * rng.uniform(.4, ln - .4) + Z * h, side, scale=rng.uniform(.4, .8), opacity=rng.uniform(.4, .9))
        decal("patch_render", c + d * rng.uniform(.9, ln - .9) + Z * rng.uniform(.8, 1.9), side, scale=rng.uniform(.5, .9), opacity=.8, chance=.6)
        decal("splash_base", c + d * ln / 2 + Z * .02, side, size=(ln * .9, .42), opacity=.8)
    decal("hand_grime", q + u * (w + .25) + Z * 1.05, n, scale=.8)
    decal("rust_weep", np.array([x0 + 1.5, y0, z + 1.5]), -Y, scale=.8)
    decal("rust_weep", np.array([x0 + 2.4, y0, z + 1.5]), -Y, scale=.6)
    # Louvre on the sunny side.
    lo = np.array([x0 + 1.4, y0 - .02, z + 1.5])
    m.box(lo, lo + (1.1, .05, .7), ALU, .004)
    for i in range(9):
        m.box(lo + (.05, -.035, .05 + i * .07), lo + (1.05, .0, .062 + i * .07), ALU, .002, chart=False)
    for x in (x1 + .06,):  # ladder to the roof of the bulkhead
        for y in (y0 + .6, y0 + 1.0):
            m.tube([(x + .14, y, z + .05), (x + .14, y, z + h + .95), (x - .35, y, z + h + .95), (x - .35, y, z + h + .14)], .02, GALV, 10)
        for i in range(int((h + .1) / .28)):
            m.tube([(x + .14, y0 + .6, z + .3 + i * .28), (x + .14, y0 + 1.0, z + .3 + i * .28)], .011, GALV, 8, caps=False)


def skylight(c, w, d):
    c = np.asarray(c, float)
    m.box(c - (w / 2, d / 2, 0), c + (w / 2, d / 2, .3), PRECAST, .01, col=(.3, .5, None, .9), skip="z")
    m.box(c + (-w / 2 + .03, -d / 2 + .03, .3), c + (w / 2 - .03, d / 2 - .03, .36), ALU, .006)
    m.box(c + (-w / 2 + .09, -d / 2 + .09, .36), c + (w / 2 - .09, d / 2 - .09, .375), SOLAR, .004)


def solar_row(c, n, tilt=25):
    c = np.asarray(c, float)
    s, co = np.sin(np.radians(tilt)), np.cos(np.radians(tilt))
    v, nn = np.array([0, co, s]), np.array([0, -s, co])
    for i in range(n):
        o = c + X * i * 1.06 + Z * .22
        for q, mat, ins, off in ((1.7, ALU, 0, 0), (1.7, SOLAR, .012, .0015)):
            p = [o + X * a + v * b + nn * (.035 + off) for a, b in ((ins, ins), (1.04 - ins, ins), (1.04 - ins, q - ins), (ins, q - ins))]
            m.add(np.array(p), np.tile(nn, (4, 1)), np.array([(0, 0), (1.04, 0), (1.04, 1.7), (0, 1.7)]), [(0, 1, 2), (0, 2, 3)], mat, m.chart(1.04, 1.7) if mat == ALU else None,
                  np.array([(0, 0), (1.04, 0), (1.04, 1.7), (0, 1.7)]), (0, .2, None, 1))
        for a, b in (((0, 0), (1.04, 0)), ((1.04, 0), (1.04, 1.7)), ((1.04, 1.7), (0, 1.7)), ((0, 1.7), (0, 0))):
            m.tube([o + X * a[0] + v * a[1] + nn * .018, o + X * b[0] + v * b[1] + nn * .018], .018, ALU, 4)
        for a in (.15, .89):
            m.tube([c + X * (i * 1.06 + a), o + X * a], .015, GALV, 5)
            m.tube([c + X * (i * 1.06 + a) + Y * 1.7 * co, o + X * a + v * 1.7], .015, GALV, 5)
    for y in (0, 1.7 * co):
        m.box(c + (-.1, y - .1, 0), c + (n * 1.06 + .1, y + .1, .09), RAW, .008, chart=False)


Z_A, Z_B, Z_D = 18.0, 15.5, 21.6


def build_block():
    # --- Building A: the roof the reviews stand on -------------------------------------------------
    storey, H = 3.0, Z_A + 1.0
    b_s = {(f, b) for f in range(1, 6) for b in (1, 4, 6)}
    facade((400, 250, 0), X, 26, H, RENDER, 6, storey, 8, balcony=b_s)
    facade((400, 276, 0), -Y, 26, H, RENDER, 6, storey, 8, dirt=.7, balcony={(f, b) for f in range(1, 6) for b in (2, 5)})
    facade((426, 276, 0), -X, 26, H, RENDER, 6, storey, 8, dirt=.8, balcony={(f, b) for f in range(1, 6) for b in (0, 3, 7)})
    parapet(400, 250, 426, 276, Z_A)
    m.plane((400.24, 250.24, Z_A), X, Y, 25.52, 25.52, GRAVEL, [(17.76, 14.76, 23.76, 18.76)], step=1.6, col=(0, .3, None, 1))
    for i in range(26):  # paver walkway from the stair door to the edge
        for j in range(2):
            for x, y in (((400.9 + i * .502, 266.6 + j * .502),) if i < 32 else ()):
                m.box((x, y, Z_A + .0), (x + .497, y + .497, Z_A + .052 + rng.uniform(-.002, .002)), PAVER, .005, skip="z", col=(.2, .45, None, 1))
    bulkhead(418, 265, 424, 269, Z_A, 2.75)
    for i, (x, y, r) in enumerate(((409, 254.2, 0), (411.4, 254.1, 2), (413.8, 254.25, -1), (404.2, 272.4, 90), (404.3, 270.2, 88))):
        ac_unit((x, y, Z_A), r)
    m.box((408.2, 253.7, Z_A - .01), (414.6, 254.75, Z_A + .06), RAW, .01)
    duct([(421, 264.6, Z_A + .55), (421, 259, Z_A + .55), (412, 259, Z_A + .55)], .6, .42)
    duct([(412, 259, Z_A + .5), (412, 259, Z_A + 1.55)], .55, .55)
    m.box((411.55, 258.55, Z_A + 1.75), (412.45, 259.45, Z_A + 1.83), GALV, .006)
    for a in (-.36, .36):
        for b in (-.36, .36):
            m.tube([(412 + a, 259 + b, Z_A + 1.7), (412 + a, 259 + b, Z_A + 1.78)], .012, GALV, 6)
    mast((402.6, 252.2, Z_A), 4.6)
    skylight((405.5, 261.5, Z_A), 1.6, 1.2)
    skylight((408.6, 261.5, Z_A), 1.6, 1.2)
    for x, y, h in ((415.5, 271.5, .9), (416.1, 271.6, .7), (403.3, 257.6, 1.1), (423.5, 254, .8)):  # soil vents and flues
        m.tube([(x, y, Z_A), (x, y, Z_A + h)], .055, PLASTIC if h < 1 else GALV, 16)
        m.tube([(x, y, Z_A), (x, y, Z_A + .12)], .075, BITUMEN, 16)
        m.tube([(x, y, Z_A + h + .05), (x, y, Z_A + h + .09)], .1, GALV, 16)
        m.tube([(x, y, Z_A + h - .02), (x, y, Z_A + h + .06)], .02, GALV, 6)
    pipe_y = 262.8  # insulated pipes on sleepers
    for k, (r, mat) in enumerate(((.05, ALU), (.035, ALU), (.022, COPPER))):
        m.tube([(417.98, pipe_y + 2.6 + k * .16, Z_A + .6), (417.6, pipe_y + 2.6 + k * .16, Z_A + .6), (417.6 - k * .02, pipe_y + 2.6 + k * .16, Z_A + .16), (410.3 - k * .16, pipe_y + 2.6 + k * .16, Z_A + .16),
                (410.3 - k * .16, 256 - k * .1, Z_A + .16), (410.3 - k * .16, 255, Z_A + .3)], r, mat, 14)
    for x in np.arange(411.2, 417.4, 1.5):
        m.box((x - .05, pipe_y + 2.48, Z_A), (x + .05, pipe_y + 3.05, Z_A + .1), RUBBER, .01, chart=False)
    for p in ((405.0, 268.9), (411.0, 268.9)):  # drying line
        m.box((p[0] - .2, p[1] - .2, Z_A), (p[0] + .2, p[1] + .2, Z_A + .12), RAW, .015)
        m.tube([(*p, Z_A), (*p, Z_A + 2.0)], .022, GALV, 10)
        m.tube([(p[0], p[1] - .45, Z_A + 1.97), (p[0], p[1] + .45, Z_A + 1.97)], .016, GALV, 8)
    for y in (-.4, 0, .4):
        laundry(np.array([405.05, 268.9 + y, Z_A + 1.98]), X, 5.9, (5, 0, 6)[round((y + .4) / .4)] or 2, .95)
    for x, y, r in ((417.2, 270.2, .17), (416.6, 270.5, .14), (417.3, 270.8, .12)):  # terracotta pots
        m.tube([(x, y, Z_A), (x, y, Z_A + r * 1.7)], r, TERRACOTTA, 20, col=(.3, .4, None, 1))
        m.tube([(x, y, Z_A + r * 1.5), (x, y, Z_A + r * 1.75)], r * 1.12, TERRACOTTA, 20)
        for k in range(70):
            a, e, l = rng.uniform(0, 6.3), rng.uniform(.4, 1.5), r * rng.uniform(1.4, 3)
            d = np.array([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
            s = np.cross(d, Z) * .022
            b = np.array([x, y, Z_A + r * 1.7])
            p = np.array([b + d * l * .4 - s, b + d * l * .4 + s, b + d * l + Z * -.02])
            for q in (p, p[::-1]):
                m.add(q, np.tile(np.cross(q[1] - q[0], q[2] - q[0]) / np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])), (3, 1)), q[:, :2], [(0, 1, 2)], FOLIAGE, col=(0, 0, None, .8))
    m.box((412.2, 270.6, Z_A), (412.75, 271.2, Z_A + .42), PLASTIC, .03, col=(.2, .4, .2, 1))
    m.box((412.2, 271.15, Z_A + .4), (412.75, 271.22, Z_A + .86), PLASTIC, .03, col=(.2, .3, .2, 1))
    for x in (401.8, 407, 419.5):  # cable tray along the north parapet
        m.box((x, 275.5, Z_A + .1), (x + 5.1, 275.62, Z_A + .16), GALV, .004)
    m.tube([(400.4, 275.68, Z_A + .5), (418.2, 275.68, Z_A + .5), (418.2, 275.68, Z_A + .2)], .016, PLASTIC, 8)

    # --- Building B: across a 4 m lane to the north, lower, membrane roof with solar rows ------------
    facade((400, 280, 0), X, 26, Z_B + .5, WARM, 5, 3.0, 8, dirt=.8, balcony={(f, b) for f in range(1, 5) for b in (1, 5)})
    facade((400, 298, 0), -Y, 18, Z_B + .5, WARM, 5, 3.0, 5, dirt=.6)
    facade((426, 280, 0), Y, 18, Z_B + .5, RENDER, 5, 3.0, 5, dirt=.6)
    m.plane((426, 298, 0), -X, Z, 26, Z_B + .5, WARM, step=3, density=4)
    parapet(400, 280, 426, 298, Z_B, .5, .24, WARM, KERB)
    m.plane((400.24, 280.24, Z_B), X, Y, 25.52, 17.52, MEMBRANE, step=1.6, col=(0, .35, None, 1))
    railing([(400.6, 280.7, Z_B + .56), (425.4, 280.7, Z_B + .56)], .75, 1.2, GALV)
    for r in range(4):
        solar_row((404, 285 + r * 2.7, Z_B), 12 if r else 9)
    bulkhead(420, 288, 424.5, 293, Z_B, 2.6, WARM)
    ac_unit((402.4, 283, Z_B), 90)
    ac_unit((402.4, 284.8, Z_B), 90)
    m.tube([(418, 282.2, Z_B), (418, 282.2, Z_B + 1.25)], .55, GALV, 40, col=(.2, .3, None, 1))
    m.tube([(418, 282.2, Z_B + 1.25), (418, 282.2, Z_B + 1.4)], .3, GALV, 32)

    # --- Building D: party wall to the east, higher, brick patch and precast -------------------------
    m.plane((426, 276, Z_A - 2), -Y, Z, 26, Z_D + .5 - Z_A + 2, BRICK, step=1.2, col=streaks(.9, .7), density=8)
    facade((426, 250, 0), X, 18, Z_D + .5, PRECAST, 7, 3.0, 6, kind="dark", dirt=.6)
    facade((444, 250, 0), Y, 26, Z_D + .5, PRECAST, 7, 3.0, 8, kind="dark", dirt=.6)
    facade((444, 276, 0), -X, 18, Z_D + .5, PRECAST, 7, 3.0, 6, kind="dark", dirt=.8)
    parapet(426, 250, 444, 276, Z_D, .5, .24, PRECAST)
    m.plane((426.24, 250.24, Z_D), X, Y, 17.52, 25.52, BITUMEN, step=1.6, col=(0, .4, None, 1))
    bulkhead(436, 260, 441, 264, Z_D, 2.6)
    m.box((429, 266, Z_D + .3), (432.4, 268.2, Z_D + 2.1), ENAMEL, .02, col=(.2, .4, None, 1))
    for i in range(12):
        m.box((429.2 + i * .26, 265.97, Z_D + .5), (429.4 + i * .26, 266.02, Z_D + 1.9), ALU, .003, chart=False)

    # --- Building C: blue curtain wall across the west street ----------------------------------------
    CZ, CW = 31.0, 3.6
    for o, u, w in (((392, 246, 0), Y, 44), ((370, 246, 0), X, 22), ((392, 290, 0), -X, 22), ((370, 290, 0), -Y, 44)):
        o = np.asarray(o, float)
        n = np.cross(u, Z)
        m.plane(o, u, Z, w, 4.2, PRECAST, [(2 + 6 * i, 0.1, 6.6 + 6 * i, 3.5) for i in range(int((w - 2) / 6))], step=1.5, col=streaks(.5, .5))
        m.plane(o + Z * .1 - n * .35 + u * 2, u, Z, w - 4, 3.4, FACADE, step=60, col=(4.2 / 8, 6 / 16, None, .7), uv0=(0, 0))
        cols, rows = int(w / 1.5), 7
        ins = (w - cols * 1.5) / 2
        for r in range(rows):
            z = 4.2 + r * CW
            m.plane(o + Z * (z + .75) + u * ins, u, Z, cols * 1.5, CW - .75, FACADE, step=60, col=(CW / 8, 3.0 / 16, None, 1), uv0=(0, .75), chart=False)
            m.plane(o + Z * z + u * ins + n * .01, u, Z, cols * 1.5, .75, FACADE, step=60, col=(1, 1, None, 1), uv0=(0, 0), chart=False)
            m.box(o + Z * (z - .03) + u * ins, o + Z * (z + .03) + u * (w - ins) + n * .07, ALU, .004, chart=False)
            m.box(o + Z * (z + .72) + u * ins, o + Z * (z + .78) + u * (w - ins) + n * .07, ALU, .004, chart=False)
        for i in range(cols + 1):
            x = ins + i * 1.5
            m.box(o + Z * 4.2 + u * (x - .03), o + Z * (4.2 + rows * CW) + u * (x + .03) + n * .13, ALU, .006, chart=False)
        m.plane(o + Z * (4.2 + rows * CW), u, Z, w, CZ - 4.2 - rows * CW, ENAMEL, step=1.5, col=streaks(.4))
    m.plane((370, 246, CZ), X, Y, 22, 44, MEMBRANE, step=4, density=4)
    m.box((376, 256, CZ), (387, 270, CZ + 3.4), ENAMEL, .03, skip="z")

    floor = lambda name, x, y, z, **k: decal(name, (x, y, z), Z, up=rot_z(rng.uniform(0, 360)) @ X, **k)
    for _ in range(26):
        floor("puddle_stain", rng.uniform(402, 424), rng.uniform(282, 296), Z_B, scale=rng.uniform(.7, 1.6), opacity=rng.uniform(.4, .9))
        floor("puddle_stain", rng.uniform(428, 442), rng.uniform(252, 274), Z_D, scale=rng.uniform(.6, 1.4), opacity=rng.uniform(.3, .7))
        floor("oil_stain", rng.uniform(372, 446), rng.uniform(224, 235), 0, opacity=rng.uniform(.4, .9))
        floor("gum", rng.uniform(397, 446), rng.uniform(238, 249), .12, opacity=.7)
        floor("bird", rng.uniform(401, 425), rng.uniform(281, 297), Z_B, scale=rng.uniform(.4, .9))
        floor("puddle_stain", rng.uniform(401, 425), rng.uniform(277, 279), .12, scale=rng.uniform(.5, .9), opacity=rng.uniform(.4, .8))
    for i in range(24):
        decal("moss_edge", (400.8 + i * 1.02, 297.68, Z_B), Z, up=Y, opacity=rng.uniform(.4, 1), chance=.7)
        decal("moss_edge", (426.8 + i * .7, 275.68, Z_D), Z, up=Y, opacity=rng.uniform(.4, 1), chance=.7)
    for i in range(5):
        decal("trench_patch", (376 + i * 13, 229 + (i % 2) * 2.5, 0), Z, up=Y)
        decal("tar_strip", (380 + i * 11, 232.4, 0), Z, up=Y, scale=1.3)
        decal("tyre_marks", (384 + i * 12, 226.5, 0), Z, up=Y)

    # --- Street level ------------------------------------------------------------------------------
    m.plane((396, 236, .12), X, Y, 52, 14, CALCADA, step=2, col=(0, .4, None, 1), density=6)
    m.plane((396, 250, .12), X, Y, 4, 62, CALCADA, step=2, col=(0, .4, None, 1), density=6)
    m.plane((400, 276, .12), X, Y, 26, 4, CALCADA, step=1, col=lambda l, p: (0, .35 + .5 * np.exp(-np.abs(l[:, 1] - 2) / .4), .5, 1))
    m.plane((426, 276, .12), X, Y, 22, 36, CALCADA, step=2, density=5)
    m.plane((392, 236, 0), X, Y, 4, 76, ASPHALT, step=2, density=5)
    m.plane((370, 222, 0), X, Y, 90, 14, ASPHALT, step=2, density=5)
    for i in range(38):
        m.box((395.85, 236 + i * 2, 0), (396.02, 237.99 + i * 2, .13), KERB, .012, col=(.4, .5, None, 1))
    for i in range(26):
        m.box((396 + i * 2, 235.85, 0), (397.99 + i * 2, 236.02, .13), KERB, .012, col=(.4, .5, None, 1))
    for x, y in ((400.12, 279.8), (425.6, 276.2), (399.9, 249.9), (412.9, 249.9), (413, 279.8)):  # downpipes
        s = 1 if y in (276.2,) else -1
        m.tube([(x, y + (0 if s > 0 else 0) + .05 * s, z) for z in np.linspace(.15, 15, 6)], .05, WHITE_STEEL, 12, col=(.2, .5, None, 1))
        for z in np.arange(1.5, 15, 2.5):
            m.tube([(x, y + .05 * s, z), (x, y + .05 * s, z + .05)], .06, GALV, 12)
    for x in (404, 415):  # cables sagging across the lane, a line of washing on one of them
        t = np.linspace(0, 1, 9)
        m.tube(np.stack([x + t * .6, 276 + 4 * t, 12.6 - .35 * np.sin(np.pi * t)], 1), .008, BITUMEN, 6)
    for x in np.arange(398, 446, 2.4):
        m.tube([(x, 237, .12), (x, 237, 1.0)], .045, DARK_STEEL, 14)
    for x, y in ((406, 238.6), (409, 238.5)):  # wheeled bins
        m.box((x, y, .2), (x + .6, y + .7, 1.1), PLASTIC, .05, col=(.2, .5, .1, 1))
        m.box((x - .03, y - .05, 1.1), (x + .63, y + .73, 1.18), PLASTIC, .03, col=(.2, .4, .1, 1))

    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "decals.json").write_text(json.dumps(decals))
    print(len(decals), "decals")
    return coherent(m.finish(2048))



def build_glass():
    """Clear glass has no lightmap: a balustrade along the south edge of roof B."""
    global m
    m = Mesh(5)
    for i in range(16):
        x = 401 + i * 1.5
        m.box((x + .02, 280.9, Z_B + .1), (x + 1.48, 280.918, Z_B + 1.15), CLEAR, .003, chart=False, col=(0, .4, None, 1))
        m.box((x - .02, 280.88, Z_B), (x + .02, 280.94, Z_B + 1.18), ALU, .004, chart=False)
    m.tube([(400.98, 280.91, Z_B + 1.18), (425.02, 280.91, Z_B + 1.18)], .021, ALU, 12)
    return coherent(m.finish(64))


def build_backdrop():
    # --- Backdrop: ordinary white buildings to the hills, windows as inset quads -----------------------
    global m
    m = Mesh(77)
    m.density = .6


    def simple(x0, y0, w, d, h, z=0.0, wall=None, windows=True):
        wall = wall if wall is not None else int(rng.choice([RENDER, WARM, PRECAST, TILE, ENAMEL], p=[.45, .25, .15, .08, .07]))
        st, cz = rng.uniform(2.9, 3.4), (x0 + w / 2 - 420, y0 + d / 2 - 260)
        far = np.hypot(*cz)
        sill, ww, wh = rng.uniform(.85, 1.0), rng.uniform(.95, 1.5), rng.uniform(1.25, 1.55)
        frame = WHITE_STEEL if rng.random() < .7 else DARK_STEEL
        for o, u, ln, n in (((x0, y0), X, w, -Y), ((x0 + w, y0), Y, d, X), ((x0 + w, y0 + d), -X, w, Y), ((x0, y0 + d), -Y, d, -X)):
            o = np.array([*o, z])
            m.plane(o, u, Z, ln, h, wall, step=max(6, far / 12), col=streaks(.5, .2))
            if n @ [*cz, 0] > 0 and far > 260 or not windows:
                continue  # nobody ever sees the far side of a distant block
            nb, nf = max(1, int(ln / rng.uniform(2.8, 3.6))), int((h - .8) / st)
            if nf < 1:
                continue
            F, B = (q.ravel() for q in np.meshgrid(np.arange(nf), np.arange(nb)))
            corner = o + u * (ln * (B + .5) / nb - ww / 2)[:, None] + Z * (F * st + sill)[:, None]
            k = len(F)
            tone = np.repeat(rng.random(k), 4)

            def quads(x0_, z0_, x1_, z1_, out, mat, col):
                """One quad per window, in window coordinates; bounds may be arrays."""
                x0_, z0_, x1_, z1_ = (np.broadcast_to(np.asarray(v, float), k)[:, None] for v in (x0_, z0_, x1_, z1_))
                p = np.stack([corner + u * x + Z * zz + n * out for x, zz in ((x0_, z0_), (x1_, z0_), (x1_, z1_), (x0_, z1_))], 1).reshape(-1, 3)
                uv = np.stack([np.concatenate([x, zz + sill], 1) for x, zz in ((x0_, z0_), (x1_, z0_), (x1_, z1_), (x0_, z1_))], 1).reshape(-1, 2)
                m.add(p, np.tile(n, (len(p), 1)), uv, (np.arange(k)[:, None, None] * 4 + [(0, 1, 2), (0, 2, 3)]).reshape(-1, 3), mat, col=col)
            glass = (st / 8, 3.4 / 16, tone, .5)
            if far > 420:
                quads(0, 0, ww, wh, .03, FACADE, glass)
            else:  # frame, two lights, a roller shutter part of the way down, a sill that throws a shadow
                quads(0, 0, ww, wh, .02, frame, (.1, .2, .5, .7))
                quads(.06, .06, ww / 2 - .03, wh - .06, .024, FACADE, glass)
                quads(ww / 2 + .03, .06, ww - .06, wh - .06, .024, FACADE, glass)
                drop = np.where(rng.random(k) < .55, rng.choice([.12, .25, .4, .7, 1.0], k), .06) * (wh - .04)
                quads(.03, wh - drop, ww - .03, wh, .034, PLASTIC, (0, .25, .3, .8))
                first, c = len(m.parts), corner[0] - u * .06 - Z * .06
                w_, d_, h_ = ww + .12, .11, .055
                for o_, v_, ln_, fn in ((c + n * d_, Z, h_, n), (c + n * d_ + Z * h_, -n, d_, Z), (c, n, d_, -Z)):  # front, top, underside
                    p = np.array([o_, o_ + u * w_, o_ + u * w_ + v_ * ln_, o_ + v_ * ln_])
                    m.add(p, np.tile(fn, (4, 1)), np.array([(0, 0), (w_, 0), (w_, ln_), (0, ln_)]), [(0, 1, 2), (0, 2, 3)], PRECAST, col=(.3, .4, .5, .9))
                if k > 1:
                    m.repeat(first, corner[1:] - corner[0])
        m.plane((x0, y0, z + h - .7), X, Y, w, d, int(rng.choice([GRAVEL, MEMBRANE, BITUMEN, PAVER])), step=max(8, far / 10))
        for o, u, ln in (((x0 + .3, y0 + .3), X, w - .6), ((x0 + w - .3, y0 + .3), Y, d - .6), ((x0 + w - .3, y0 + d - .3), -X, w - .6), ((x0 + .3, y0 + d - .3), -Y, d - .6)):
            o = np.array([*o, z + h - .7])
            m.plane(o + u * ln, -u, Z, ln, .7, wall, step=20)
            m.box(o - np.cross(Z, u) * .33 + Z * .69 - u * .3, o + u * (ln + .3) + np.cross(Z, u) * .03 + Z * .76, wall, .01, chart=False)
        if w > 9 and d > 9:
            bx, by = x0 + rng.uniform(2, w - 6), y0 + rng.uniform(2, d - 6)
            m.box((bx, by, z + h - .7), (bx + rng.uniform(3, 5), by + rng.uniform(3, 4), z + h + 2.1), wall, .02, skip="z", col=(.2, .4, None, 1))
            for _ in range(int(rng.integers(1, 7)) if far < 900 else 0):
                q = np.array([x0 + rng.uniform(1, w - 3), y0 + rng.uniform(1, d - 3), z + h - .7])
                s = rng.uniform((.8, .4, .6), (2.4, 1.2, 1.4))
                m.box(q, q + s, int(rng.choice([PLASTIC, GALV, ENAMEL])), .02, chart=False, col=(.1, .3, None, 1))
            if far < 700 and rng.random() < .5:
                q = np.array([bx + .5, by + .5, z + h + 2.1])
                m.tube([q, q + Z * rng.uniform(2, 6)], .03, GALV, 5)


    def terrain(x, y):
        """Metres above the sea: flat city, escarpment to the north, ridges beyond, sea to the south."""
        esc = np.clip((y - 760) / 260, 0, 1) ** 1.3 * 95
        r = 210 * np.exp(-((y - 3300 - 500 * np.sin(x / 1900)) / 1100) ** 2) + 620 * np.exp(-((y - 8200 - 900 * np.sin(x / 2700 + 1)) / 2000) ** 2)
        e = 480 * np.exp(-((x - 7600 - 700 * np.sin(y / 1500)) / 1900) ** 2) + 160 * np.exp(-((x - 3000 - 300 * np.sin(y / 900 + 2)) / 700) ** 2)
        w = 260 * np.exp(-((x + 6200 + 500 * np.sin(y / 1300)) / 1500) ** 2)
        n = 60 * np.sin(x / 410 + np.sin(y / 330)) * np.sin(y / 370 + 1.3) + 26 * np.sin(x / 130 + y / 210) * np.sin(y / 120) + 11 * np.sin(x / 47 + 2 * np.sin(y / 71)) * np.sin(y / 53)
        land = np.clip((y + 60 + 50 * np.sin(x / 700)) / 200, 0, 1)
        big = esc + r + e + w
        return big * land + n * np.clip(big / 160, 0, 1) * land


    for gx in range(-14, 27):
        for gy in range(0, 22):
            x, y = gx * 62 - 60 + 420 - 7 * 62 // 2, gy * 58 + 14
            x, y = gx * 62 + 14, gy * 58 + 14
            dist = np.hypot(x + 25 - 420, y + 22 - 260)
            if dist > 1500 or (330 < x + 50 and x < 452 and 196 < y + 40 and y < 312):
                continue
            ground = terrain(x + 25, y + 22)
            split = rng.random()
            w, d = 48, 44
            base = rng.choice([12, 15, 18, 21, 24], p=[.2, .3, .25, .15, .1])
            if split < .75:
                for i in range(2):
                    for j in range(2):
                        simple(x + i * 24.1, y + j * 22.1, 23.4, 21.4, base + rng.choice([-3, 0, 0, 3]) + rng.uniform(-.6, .6), ground)
            else:
                simple(x, y, w, d, base + rng.choice([0, 6]), ground)
            if rng.random() < .035 and dist > 200:
                simple(x + 10, y + 8, 22, 22, rng.uniform(42, 78), ground, ENAMEL)
    # Neighbours that the player really looks at, and the south side of the main street.
    for x, w, h in ((398, 21, 17), (420, 26, 20.4), (447, 24, 14.5), (372, 24, 23)):
        simple(x, 204, w, 17.5, h)
    simple(397, 300 + 14, 25, 26, 19.5)
    simple(424, 300 + 14, 25, 26, 13)
    simple(450, 240, 24, 36, 16.5)
    simple(450, 280, 24, 30, 24.5)
    simple(340, 246, 26, 44, 22)
    m.plane((-900, 2, -.02), X, Y, 2700, 1010, ASPHALT, step=60, density=.25, chart=False)
    gx, gy = np.concatenate([np.linspace(-9500, -1200, 60), np.linspace(-1150, 2000, 90), np.linspace(2100, 11500, 90)]), np.concatenate([np.linspace(-60, 2200, 90), np.linspace(2260, 11000, 110)])
    GX, GY = np.meshgrid(gx, gy)
    GZ = terrain(GX, GY) - .6
    p = np.stack([GX, GY, GZ], -1)
    n = np.cross(np.gradient(p, axis=1), np.gradient(p, axis=0))
    n /= np.linalg.norm(n, axis=-1)[..., None]
    r, c = GX.shape
    j, i = np.meshgrid(np.arange(r - 1), np.arange(c - 1), indexing="ij")
    a = (j * c + i).ravel()
    m.add(p.reshape(-1, 3), n.reshape(-1, 3), p[..., :2].reshape(-1, 2), np.concatenate([np.stack([a, a + 1, a + c + 1], 1), np.stack([a, a + c + 1, a + c], 1)]), FOLIAGE, col=(0, .5, .5, 1))
    return coherent(m.finish(2048, pad=1))



name = sys.argv[1] if len(sys.argv) > 1 else "all"
if name in ("all", "near"):  # the two chunks are independent, so build them side by side; "near" skips the slow backdrop
    jobs = [subprocess.Popen([sys.executable, __file__, n]) for n in (("block", "glass", "backdrop") if name == "all" else ("block", "glass"))]
    if any([j.wait() for j in jobs]):
        sys.exit("block generation failed")
    chunks = []
    for name in ("block", "glass", "backdrop"):
        lo, hi = np.load(BUILD / f"{name}-bounds.npy")
        chunks.append(dict(id=name, kind="backdrop" if name == "backdrop" else "building", lightmap="block" if name == "glass" else name, lods=[dict(file=f"{name}.glb", distance=0)], min=[float(lo[0]), float(lo[2]), float(-hi[1])], max=[float(hi[0]), float(hi[2]), float(-lo[1])]))
    world = dict(version=1, decals=json.loads((BUILD / "decals.json").read_text()), chunks=chunks, lightmaps=dict(block=dict(size=2048), backdrop=dict(size=2048)),
                 probeVolumes=[dict(id="block", min=[394, 0, -300], max=[446, 28, -236], spacing=2.0)],
                 reflectionProbes=[dict(id="roof", pos=[413, 20.4, -263], min=[370, 0, -312], max=[446, 60, -236]), dict(id="lane", pos=[412, 5, -278], min=[392, 0, -281], max=[448, 22, -275]),
                                   dict(id="street", pos=[394.5, 9, -262], min=[391.8, 0, -312], max=[400, 40, -236]), dict(id="roof_b", pos=[412, 17.6, -283.2], min=[392, 0, -314], max=[446, 50, -276])],
                 reviewArea=[dict(min=[400.8, 18.0, -275.2], max=[425.4, 18.0, -250.8]), dict(min=[400.8, 15.5, -297], max=[425.4, 15.5, -281]), dict(min=[396.5, .12, -279], max=[430, .12, -277]), dict(min=[427, 21.6, -275], max=[443, 21.6, -251])])
    world["reflectionProbes"].sort(key=lambda p: np.prod(np.subtract(p["max"], p["min"])))
    (OUT / "world.json").write_text(json.dumps(world, indent=1))
else:
    g = dict(block=build_block, glass=build_glass, backdrop=build_backdrop)[name]()
    bad = ~np.isfinite(g["position"]).all(1) | ~np.isfinite(g["normal"]).all(1)
    if bad.any():
        sys.exit(f"{name}: {bad.sum()} broken vertices, materials {np.unique(g['mat'][bad])}, first index {np.nonzero(bad)[0][0]}")
    BUILD.mkdir(parents=True, exist_ok=True)
    np.save(BUILD / f"{name}-bounds.npy", np.stack([g["position"].min(0), g["position"].max(0)]))
    write_glb(OUT / f"{name}.glb", g)
