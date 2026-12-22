"""Building site: rubble chute, debris netting. Hung props have their origin at the top and hang down -Z."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .cards import CARDS, save
from .core import Skin, Thing, bar, box, grid, join, lathe, tube, unit
from .sheets import Art, item, on, srgb, swatch

K = "sheet_kit"


# --- chute ---------------------------------------------------------------------------------------------------------------------
@item(K, "chute", 512, 384)
def chute_art(a: Art):
    """Tapered bucket unrolled: once round by 1.15 m. Sun-bleached yellow, scoured by rubble, plaster dust in runs."""
    a.mm = 3.0
    base = np.array([.50, .305, .040])
    bleach = np.clip(.5 + .3 * a.noise(120, 4) + .25 * np.cos(a.u * 2 * np.pi), 0, 1)
    a.lay(np.ones((a.h, a.w)), base * 1.0, .52, 0)
    a.rgb += (np.array([.56, .42, .17]) - a.rgb) * (.55 * bleach)[..., None]
    z = a.y * 3.0  # mm from the top
    for at, out in ((22, 7), (60, 4), (380, 5), (400, 5), (760, 5), (780, 5), (1120, 4)):
        a.height += out * np.exp(-((z - at) / 9) ** 2)
    scour = ndimage.gaussian_filter(a.rng.normal(size=(a.h, a.w)), (40, .8))
    scour = np.clip(scour / scour.std() - 1.1, 0, 1)
    a.lay(scour * .55, (.62, .55, .40), .7)
    dust = np.clip(.65 * ndimage.gaussian_filter(a.rng.normal(size=(a.h, a.w)), (60, 5)) / .02 * .35 + .5 * a.noise(70, 4) - .15 + .5 * np.exp(-z / 130), 0, 1)
    a.lay(dust * .75, (.50, .48, .44), .92)
    a.lay(np.clip(a.noise(14, 3) - 1.0, 0, 1) * 1.5, (.58, .56, .52), .95, None, None)
    a.lay(np.exp(-((z - 1140) / 22) ** 2) * .6, (.09, .08, .07), .9)
    # Moulded maker's plate: load and care, no brand.
    m = a.text("NÃO PASSAR POR BAIXO", a.w * .25, a.h * .56, 24)
    a.lay(m * .8 * (a.noise(9, 2, 4) > -1.2), (.06, .055, .05), .6)


def shell(r0, r1, h, wall=.007, sides=28, seed=0, oval=.0, picture="chute"):
    """Bucket hanging from z = 0: outside, rolled rim, inside. Rim radius r0, foot radius r1."""
    rng = np.random.default_rng(seed)
    z = np.array([0, -.010, -.022, -.034, -.06, -.36, -.385, -.40, -.74, -.765, -.78, -h + .03, -h])
    bead = np.array([.004, .009, .010, .004, 0, 0, .005, 0, 0, .005, 0, 0, .003])
    a = np.linspace(0, 2 * np.pi, sides + 1)
    A, Z = np.meshgrid(a, z)
    dent = sum(d * np.exp(-((np.angle(np.exp(1j * (A - p)))) / .35) ** 2 - ((Z - q) / .16) ** 2) for p, q, d in zip(rng.uniform(0, 6.28, 3), rng.uniform(-h, -.2, 3), rng.uniform(-.026, -.006, 3)))
    R = r0 + (r1 - r0) * (-Z / h) + bead[:, None] + oval * np.cos(2 * A) * (.3 - Z / h * .7) + dent * (oval > 0)
    P = np.stack([R * np.cos(A), R * np.sin(A), Z], -1)
    k = grid(P, uv=np.zeros((len(z), sides + 1, 2)))
    if (k.N * P.reshape(-1, 3) * (1, 1, 0)).sum() < 0:
        k = k.flipped()
    uv = np.stack([(A / (2 * np.pi)).ravel(), 1 + (Z / 1.15).ravel()], 1)
    outer = on(k, picture, uv)
    I = np.stack([(R - wall - bead[:, None]) * np.cos(A), (R - wall - bead[:, None]) * np.sin(A), Z], -1)[[0, 5, 8, 12]]
    q = grid(I, uv=np.zeros((4, sides + 1, 2)))
    if (q.N * I.reshape(-1, 3) * (1, 1, 0)).sum() > 0:
        q = q.flipped()
    inner = on(q, picture, np.stack([(A[[0, 5, 8, 12]] / (2 * np.pi)).ravel(), .5 + (Z[[0, 5, 8, 12]] / 2.3).ravel()], 1))
    lip = grid(np.stack([P[0], I[0]]), np.tile([0, 0, 1.0], (2, sides + 1, 1)), np.zeros((2, sides + 1, 2)))
    lip = on(lip, picture, np.full((len(lip.V), 2), (.3, .97)))
    foot = grid(np.stack([P[-1], I[-1]]), np.tile([0, 0, -1.0], (2, sides + 1, 1)), np.zeros((2, sides + 1, 2)))
    return join(outer, lip), join(inner, on(foot, picture, np.full((len(foot.V), 2), (.3, .03))))


def chain(t: Thing, p, q, link=.052, wire=.0042, levels=(0,)):
    """Welded links from p to q, each turned a quarter against the last; one rod stands for them further away."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    L = np.linalg.norm(q - p)
    d = (q - p) / L
    u = unit(np.cross(d, (0, 1, 0) if abs(d[1]) < .9 else (1, 0, 0)))
    w = np.cross(d, u)
    n = max(2, int(L / (link * .72)))
    a = np.linspace(0, 2 * np.pi, 11)
    for i in range(n):
        s_ = u if i % 2 else w
        c = p + d * L * (i + .5) / n
        ring = c + np.outer(np.sin(a) * link * .27, s_) + np.outer(np.cos(a) * link * .5, d)
        t.add(tube(ring, wire, 4, caps=False), "galvanised", levels, rate=0, ao=.8)
    t.add(tube([p, q], wire * 1.6, 4), "galvanised", (1, 2), rate=0, ao=.8)


def chute_section(b, seed=1, oval=.004):
    t = Thing(b, errors=(.0004, .002, .008, .03), distances=(0, 6, 20, 60), dirt=lambda P, N, ao: .15 + .5 * (1 - ao), ground=False)
    outer, inner = shell(.235, .197, 1.17, seed=seed, oval=oval)
    t.add(outer, K, (0, 1, 2))
    t.add(inner, K, (0, 1, 2), ao=.35)
    far = lathe([(.197, -1.17), (.235, 0)], 10, flat=1)
    t.add(on(far, "chute", np.stack([np.arctan2(far.V[:, 1], far.V[:, 0]) / 6.283 % 1, 1 + far.V[:, 2] / 1.15], 1)), K, (3,))
    t.hit(far, "plastic_white", 0)
    # Steel hoop under the rim with lugs; two chains carry the next section.
    for z, r in ((-.045, .238), (-.95, .2075)):
        t.add(lathe([(r - .003, z - .016), (r + .003, z - .016), (r + .003, z + .016), (r - .003, z + .016)], 28, flat=.1), "galvanised", (0, 1), dirt=1.2)
    for sg in (1, -1):
        t.add(box((sg * .246 - .016, -.022, -.075), (sg * .246 + .016, .022, -.015), .003), "galvanised", (0, 1))
        chain(t, (sg * .262, 0, -.06), (sg * .250, 0, -1.02))
        t.add(tube([(sg * .240, 0, -.055), (sg * .262, 0, -.055), (sg * .266, 0, -.075), (sg * .256, 0, -.085)], .005, 6), "galvanised", (0,))
    return t.finish()


def chute_hopper(b):
    """Tipping mouth: a wide funnel in a steel frame, hooked over the edge of the slab on the -Y side."""
    t = Thing(b, errors=(.0004, .002, .008, .03), distances=(0, 6, 20, 60), dirt=lambda P, N, ao: .2 + .5 * (1 - ao), ground=False)
    a = np.linspace(0, 2 * np.pi, 33)
    sq = np.stack([np.clip(np.cos(a) * 1.6, -1, 1) * .50, np.clip(np.sin(a) * 1.6, -1, 1) * .40], 1)
    ci = np.stack([np.cos(a), np.sin(a)], 1)
    rows, uv = [], []
    for f, z in ((1, .62), (1, .56), (.62, .30), (.18, .06), (0, 0), (0, -.38), (0, -.40)):
        r = .235 - (.03 if z < -.1 else 0)
        rows.append(np.column_stack([sq * f + ci * r * (1 - f), np.full(33, z)]))
        uv.append(np.column_stack([a / 6.283, np.full(33, .55 + z * .6)]))
    P = np.array(rows)
    k = grid(P)
    k = k if (k.N * P.reshape(-1, 3) * (1, 1, 0)).sum() > 0 else k.flipped()
    k = on(k, "chute", np.concatenate(uv))
    t.add(k, K, (0, 1, 2, 3))
    t.add(k.pushed(-.006).flipped(), K, (0, 1, 2), ao=.4)
    t.hit(k, "plastic_white", .01, two=True)
    for i in range(4):
        c = np.array([(.52, .42), (-.52, .42), (-.52, -.42), (.52, -.42), (.52, .42)])
        t.add(bar((*c[i], .61), (*c[i + 1], .61), .04, .04, .004), "steel_painted_white", (0, 1, 2), dirt=1.3)
    for sg in (1, -1):  # brackets back to the slab
        t.add(bar((sg * .46, -.42, .61), (sg * .46, -1.0, .61), .04, .05, .004), "galvanised", (0, 1, 2))
        t.add(bar((sg * .46, -.86, .60), (sg * .46, -.40, .02), .03, .03, .003), "galvanised", (0, 1, 2))
        t.add(box((sg * .46 - .06, -1.02, .40), (sg * .46 + .06, -.98, .64), .004), "galvanised", (0, 1))
        chain(t, (sg * .30, .0, .02), (sg * .250, 0, -.42))
    return t.finish()


# --- netting ----------------------------------------------------------------------------------------------------------------------
NET = (2.4, 2.0, 8)  # one bay by one lift, in horizontal strips so that it can belly


def _net(torn):
    """Knitted debris net: dense enough to hold a pebble, open enough to see the sky through. 2.5 mm a pixel."""
    mm = 2.5
    w, h = int(NET[0] * 1000 / mm), int(NET[1] * 1000 / mm)
    rng = np.random.default_rng(12 + torn)
    y, x = (np.mgrid[0:h, 0:w] + .5) * mm
    wob = ndimage.gaussian_filter(rng.normal(size=(h, w)), 30)
    wob = wob / wob.std() * 5
    xx, yy = x + wob, y + ndimage.gaussian_filter(rng.normal(size=(h, w)), 40) * 160
    warp = np.abs((xx / 9) % 1 - .5) * 2     # chains of loops every 9 mm
    weft = np.abs((yy / 6 + .25 * np.sin(xx / 9 * 3.14)) % 1 - .5) * 2
    cover = np.clip(.30 + .75 * np.clip(warp - .45, 0, 1) + .42 * np.clip(weft - .4, 0, 1), 0, 1)
    band = np.exp(-((xx % 600 - 300) / 7) ** 2) + np.exp(-((x - 14) / 13) ** 4) + np.exp(-((x - 2386) / 13) ** 4) + np.exp(-((y - 14) / 14) ** 4) + np.exp(-((y - 1986) / 14) ** 4)
    cover = np.maximum(cover, np.clip(band, 0, 1))
    clog = ndimage.gaussian_filter(rng.normal(size=(h, w)), (40, 26))
    clog = np.clip(.5 + .3 * clog / clog.std(), 0, 1)
    cover = np.clip(cover + .16 * clog, 0, 1)
    if torn:  # one corner came loose, the wind did the rest
        d = np.hypot((x - 2400) / 1.15, y - 0) + 90 * ndimage.gaussian_filter(rng.normal(size=(h, w)), 14) * 18
        cover = np.where(d < 640, 0, cover)
        fray = (d > 560) & (d < 720)
        strands = ndimage.gaussian_filter1d(rng.normal(size=(h, w)), 22, axis=0)
        cover = np.where(fray & (strands < .02), cover * .15, cover)
        for px, py, r in ((720, 1210, 60), (1500, 700, 38), (980, 420, 24)):
            q = np.hypot((x - px) / 1.7, y - py) + 14 * wob / 5
            cover = np.where(q < r, 0, np.maximum(cover, np.clip(1.3 - np.abs(q - r) / 5, 0, 1) * .9))
    fade = np.clip(.5 + .28 * ndimage.gaussian_filter(rng.normal(size=(h, w)), 60) * 200, 0, 1)
    rgb = srgb("#5f8271")[None, None] * (1 - fade[..., None]) + srgb("#8fa594")[None, None] * fade[..., None]
    rgb = rgb * (.72 + .4 * np.clip(warp, 0, 1))[..., None]
    dust = np.clip(.45 * clog + .35 * (y / 2000) ** 3, 0, 1)[..., None]
    rgb = rgb * (1 - .6 * dust) + srgb("#b5ad9d") * .6 * dust
    # Wind has pulled it: soft folds hang from the lacing points.
    fold = np.sin(x / 300 * np.pi + 1.2 * np.sin(y / 700)) * .10 * np.exp(-y / 900) + .10 * wob / 5 * .5
    n = unit(np.dstack([np.gradient(fold, axis=1) * 26, -np.gradient(fold, axis=0) * 26, np.ones_like(x)]))
    return rgb, cover, n, np.full_like(x, .85)


def _strip(name):
    kind, i = name[4:-1], int(name[-1])
    rgb, a, n, r = _nets(kind == "torn")
    h = len(a) // NET[2]
    q = np.s_[len(a) - (i + 1) * h:len(a) - i * h]  # strip 0 is the lowest
    save(name, (NET[0], NET[1] / NET[2]), rgb[q], a[q], n[q], r[q], anchor="panel")


_nets_made: dict = {}


def _nets(torn):
    if torn not in _nets_made:
        _nets_made[torn] = _net(torn)
    return _nets_made[torn]


for _kind in ("taut", "torn"):
    for _i in range(NET[2]):
        CARDS[f"net_{_kind}{_i}"] = (NET[0], NET[1] / NET[2], _strip)


def net_panel(b, kind="taut", belly=.06, seed=0):
    """One bay by one lift of debris netting, laced to the scaffold with cord. Origin in the middle of the top edge, seen from -Y."""
    t = Thing(b, errors=(.0004, .002, .01, .03), distances=(0, 8, 25, 70), dirt=lambda P, N, ao: .2 + 0 * ao, ground=False)
    W, H, n = NET
    rng = np.random.default_rng(seed + 3)
    # The same bow over the whole width, so that the strips join without a step. It hangs lowest below the middle.
    s_ = np.linspace(0, 1, n + 1)
    out = -belly * np.sin(np.pi * s_ ** 1.25) ** 1.1
    y = out
    z = -H * s_
    for i in range(n):  # from the top; strip numbers count from below
        p, q = np.array([0, y[i + 1], z[i + 1]]), np.array([0, y[i], z[i]])
        up = q - p
        L = np.linalg.norm(up)
        t.card(f"net_{kind}{n - 1 - i}", p, np.cross((1, 0, 0), up / L), up / L, (W, L + .003))
    loose = kind == "torn"
    for sg in (1, -1):  # hem cords, a loop round the tube every 300 mm
        edge = np.stack([np.full(n + 1, sg * W / 2), y, z], 1)
        t.add(tube(edge[(3 if loose and sg > 0 else 0):], .005, 5), "plastic_white", (0, 1, 2), rate=.5)
        for f in np.arange(.06, .99, .15):
            if loose and sg > 0 and f < .4:
                continue
            p = np.array([sg * W / 2, np.interp(f, s_, y), np.interp(f, s_, z)])
            a = np.linspace(0, 2 * np.pi, 9)
            t.add(tube(p + np.stack([sg * (.018 + .030 * np.cos(a)), .030 * np.sin(a), .012 * np.sin(a / 2)], 1), .0025, 4, caps=False), "plastic_white", (0, 1), rate=0)
    for x in np.arange(-W / 2 + .15, W / 2, .30):
        if loose and x > W / 2 - .7:
            continue
        a = np.linspace(0, 2 * np.pi, 9)
        t.add(tube(np.stack([x + .008 * np.sin(a / 2), .030 * np.sin(a), .020 + .030 * np.cos(a)], 1), .0025, 4, caps=False), "plastic_white", (0, 1), rate=0)
    t.add(tube([(-W / 2, 0, 0), (W / 2 - (.72 if loose else 0), 0, -.004)], .006, 5), "plastic_white", (0, 1, 2, 3))
    if loose:  # the freed cord dangles
        p = np.cumsum(np.vstack([[W / 2 - .72, 0, 0], rng.normal(0, .02, (9, 3)) + (.012, -.015, -.075)]), 0)
        t.add(tube(p, .005, 5), "plastic_white", (0, 1))
    return t.finish()
