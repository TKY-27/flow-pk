"""Plants of early March: evergreens in leaf, planes and vines bare or nearly so. Base at z = 0 on the soil or the ground.

Crowns are sprig cards from `leaves` on real branches. Within a few metres some sprigs are modelled leaves, so the outside
of a bush has depth when a hand goes into it.
"""
from __future__ import annotations

import numpy as np

from props.kit import sdf as s

from .cards import CARDS
from .core import Skin, Thing, box, grid, join, lathe, mesh, tube, unit
from .leaves import blade, paired, pictured, seat, twin
from .sheets import Art, item, on, srgb

L, K = "sheet_leaf", "sheet_kit"
UP = np.array([0, 0, 1.0])


def soil_dirt(P, N, ao):
    return np.clip(.12 + .5 * (1 - ao) + .35 * np.exp(-np.clip(P[:, 2], 0, None) / .10), 0, 1)


def plant(b, distances=(0, 4, 14, 45), errors=(.0005, .003, .010, .03), dirt=soil_dirt, ground=True):
    return Thing(b, errors=errors, distances=distances, dirt=dirt, ground=ground)


def put_card(t: Thing, name, at, grow, face, scale=1.0):
    w, h, _ = CARDS[name]
    g = unit(np.asarray(grow, float))
    n = np.asarray(face, float)
    n = n - g * (n @ g)
    n = unit(n if np.linalg.norm(n) > 1e-3 else np.cross(g, (.3, 1, .2)))
    t.card(name, at, n, g, (w * scale, h * scale))


def put_sprig(t: Thing, rng, kind, at, grow, face, size, pairs, h, levels=(0,), **kw):
    """The same sprig as on the cards, as triangles."""
    y = unit(np.asarray(grow, float))
    z = unit(np.asarray(face, float) - y * (np.asarray(face, float) @ y))
    R = np.stack([np.cross(y, z), y, z], 1)
    leaves, wood = [], []
    for k, q in paired(rng, kind, size, pairs, h, coarse=True, **kw):
        (wood if q is None else leaves).append(k if q is None else twin(pictured(k, q)))
    t.add(join(*leaves).moved(at, R), L, levels, rate=0, dirt=.3)
    k = join(*wood)
    t.add(on(k, "bark_twig", np.stack([k.uv[:, 0] * 20 % 1, k.uv[:, 1] % 1], 1)).moved(at, R), L, levels, rate=0)


# --- wood -----------------------------------------------------------------------------------------------------------------------
def limb(rng, p, d, length, r0, r1, wob=.12, lift=.0, n=None):
    """Bent branch from p along d: points and radii."""
    n = n or max(4, int(length / .16))
    P, d = [np.asarray(p, float)], unit(np.asarray(d, float))
    for _ in range(n):
        d = unit(d + rng.normal(0, wob, 3) + UP * lift)
        P.append(P[-1] + d * length / n)
    return np.array(P), np.linspace(r0, r1, n + 1)


def grow(rng, p, d, length, r, plan, wob=.14, lift=.03):
    """Branches by levels. `plan` lists per level (children, angle, length share, radius share). Returns limbs and tips."""
    P, R = limb(rng, p, d, length, r, r * .62, wob, lift)
    limbs, tips = [(P, R, len(plan))], []
    if not plan:
        return limbs, [(P[-1], unit(P[-1] - P[-2])), (P[len(P) // 2], unit(P[-1] - P[0]))]
    (m, spread, share, thin), rest = plan[0], plan[1:]
    turn = rng.uniform(0, 6.28)
    for i in range(m):
        f = 1.0 if i < 2 else rng.uniform(.45, .95)
        j = min(int(f * (len(P) - 1)), len(P) - 1)
        axis = unit(P[j] - P[j - 1])
        side = unit(np.cross(axis, (np.cos(turn + i * 2.4), np.sin(turn + i * 2.4), .3)))
        a = np.radians(spread * rng.uniform(.7, 1.25))
        l, q = grow(rng, P[j], axis * np.cos(a) + side * np.sin(a), length * share * rng.uniform(.8, 1.2), R[j] * thin, rest, wob, lift)
        limbs += l
        tips += q
    return limbs, tips


def wood(t: Thing, limbs, mat="bark", hit=2):
    """Tubes with fewer sides and levels as they get thinner. `hit`: levels of thickness that stop a body."""
    top = max(n for *_, n in limbs)
    for P, R, n in limbs:
        big = R[0]
        sides = 14 if big > .06 else 9 if big > .025 else 6 if big > .008 else 4
        levels = (0, 1, 2, 3) if big > .05 else (0, 1, 2) if big > .018 else (0, 1)
        far = tuple(q for q in levels if q >= 2)
        near = tuple(q for q in levels if q < 2)
        Q, S = P, R
        if len(P) > 3:
            Q = s.smooth_path(P, 3)
            S = np.interp(np.linspace(0, 1, len(Q)), np.linspace(0, 1, len(R)), R)
        if big > .05:  # old wood is not round
            k = tube(Q, S, sides)
            a = np.arctan2(k.N[:, 1], k.N[:, 0])
            k.V += k.N * (big * (.10 * np.sin(a * 3 + k.V[:, 2] * 4) + .07 * np.sin(a * 5 - k.V[:, 2] * 7)))[:, None]
        else:
            k = tube(Q, S, sides)
        t.add(k, mat, near, rate=.5)
        if far:
            t.add(tube(P[:: max(1, len(P) // 4)] if len(P) > 5 else P, np.interp(np.linspace(0, 1, len(P[:: max(1, len(P) // 4)] if len(P) > 5 else P)), np.linspace(0, 1, len(R)), R), 5, caps=False), mat, far, rate=0)
        if n > top - hit:
            c = tube(P[:: max(1, len(P) // 3)], float(R.mean()), 6)
            t.b.hit(c.V, c.F, 37)
            if len(P) > 1 and R[0] < .06:
                t.b.rod(P[0], P[-1], float(R.mean()), 37)


# --- pots ------------------------------------------------------------------------------------------------------------------------
@item(K, "tin", 256, 160)
def tin(a: Art):
    """Olive-oil tin, one side and a corner: people plant in them once they are empty."""
    a.mm = 1.6
    a.lay(np.ones((a.h, a.w)), srgb("#c9a83e"), .32, .2)
    a.lay(a.rect(10, 14, a.w - 10, a.h - 14, 5), srgb("#2f5a3f"), .32, .1)
    a.lay(a.text("AZEITE", a.w / 2, 52, 48, spacing=3), srgb("#e8dcae"))
    a.lay(a.text("VIRGEM EXTRA · 5 L", a.w / 2, 88, 19), srgb("#e8dcae"))
    a.lay(a.text("Cooperativa de Alvar", a.w / 2, 116, 20, "PlayfairDisplay"), srgb("#d8c274"))
    rust = np.clip(a.noise(22, 4) - .55 + 1.3 * np.exp(-a.v / .10) + .9 * np.exp(-(1 - a.v) / .05), 0, 1)
    a.lay(rust, srgb("#6d4027"), .9, 0)


def pot(t: Thing, r=.16, h=.28, kind="clay", z=0.0, tray=True):
    """Thrown clay pot with a rolled rim on a saucer, a squared tin, or a cast trough. Returns the height of the soil."""
    rng = np.random.default_rng(int(r * 1000 + h * 100))
    if kind == "clay":
        foot = z + (.018 if tray else 0)
        k = lathe([(r * .66, foot), (r * .70, foot + .004), (r * .90, foot + h * .78), (r * .915, foot + h * .80), (r * 1.0, foot + h * .81), (r * 1.02, foot + h * .985), (r * .985, foot + h), (r * .92, foot + h), (r * .89, foot + h * .86)], 36, flat=.7)
        k.V[:, 0] *= 1 + .008 * rng.normal()
        t.add(k, "terracotta", rate=.6, dirt=1.6)
        t.hit(k, "terracotta", .01)
        if tray:
            t.add(lathe([(0, z), (r * .86, z), (r * .98, z + .03), (r * .94, z + .032), (r * .84, z + .012), (0, z + .012)], 32, flat=.5), "terracotta", (0, 1, 2), dirt=1.8)
        top = foot + h * .88
        inner = r * .90
    elif kind == "tin":
        k = box((-r, -r * .72, z), (r, r * .72, z + h), .012)
        right = np.cross(UP, k.N)  # as seen from outside
        u = (k.V * right).sum(1) / (2 * r) + .5
        t.add(on(k, "tin", np.stack([u, (k.V[:, 2] - z) / h], 1)), K)
        t.hit(k, "paint_colour", 0)
        top, inner = z + h * .93, None
        t.add(dab(box((-r - .003, -r * .72 - .003, z + h - .008), (r + .003, r * .72 + .003, z + h + .003), .002), "kt_zinc"), K, (0, 1))
        q = np.array([[-r + .006, -r * .72 + .006, z + h + .0035], [r - .006, -r * .72 + .006, z + h + .0035], [r - .006, r * .72 - .006, z + h + .0035], [-r + .006, r * .72 - .006, z + h + .0035]])
        t.add(Skin(q, np.tile(UP, (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]), q[:, :2]), "soil", (0, 1, 2))
    else:
        k = mesh(s.cut(s.box((0, 0, (z + h / 2) * 1000), (r * 3600, r * 1700, h * 1000), 14), s.box((0, 0, (z + h) * 1000), (r * 3600 - 70, r * 1700 - 70, h * 500), 8), r=4), (-r * 1850, -r * 900, z * 1000 - 5), (r * 1850, r * 900, (z + h) * 1000 + 5), 14, 1.0)
        t.add(k, "concrete_raw", dirt=1.3)
        t.hit(k, "concrete_raw", .01)
        top = z + h * .84
        inner = None
        q = np.array([[-r * 1.76, -r * .81, top], [r * 1.76, -r * .81, top], [r * 1.76, r * .81, top], [-r * 1.76, r * .81, top]])
        t.add(Skin(q, np.tile(UP, (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]), q[:, :2]), "soil", (0, 1, 2))
    if inner:
        a, q = np.meshgrid(np.linspace(0, 2 * np.pi, 19), np.linspace(0, 1, 4), indexing="xy")
        P = np.stack([q * inner * np.cos(a), q * inner * np.sin(a), top + .010 * np.sin(a * 3 + q * 5) * q * (1 - q) * 3 + .012 * (1 - q)], -1)
        k = grid(P, uv=P[..., :2] * 1.0)
        t.add(k if k.N[:, 2].mean() > 0 else k.flipped(), "soil", (0, 1, 2), rate=0)
    return top


# --- bushes and pots --------------------------------------------------------------------------------------------------------------
def bush(t: Thing, rng, kind, z, radius, height, cards, sprigs, size, h, squash=1.0, stems=7, pairs=8, foot=.05, scale=1.0, **kw):
    """Stems from one foot, sprigs all round them, denser and turned outwards at the surface."""
    names = [n for n in CARDS if n.startswith(kind + "_")]
    centre = np.array([0, 0, z + height * .50])
    axes = np.array([radius, radius * squash, height * .52])
    for i in range(stems):
        a = i * 2.4 + rng.uniform(0, .8)
        e = centre + axes * (np.cos(a) * .55, np.sin(a) * .55, rng.uniform(.1, .7))
        p0 = np.array([np.cos(a), np.sin(a), 0]) * foot * rng.uniform(.2, 1) + (0, 0, z - .01)
        m = (p0 + e) / 2 + (0, 0, height * .10) + rng.normal(0, .02, 3)
        t.add(tube(s.smooth_path([p0, m, e], 4), .006 * np.sqrt(height), 5, taper=.0025), "bark", (0, 1, 2), rate=.5)

    def surface(depth):
        u = unit(rng.normal(size=3))
        u[2] = abs(u[2]) * 1.15 - .28
        u = unit(u)
        lump = 1 + .18 * np.sin(u[0] * 5 + 1) * np.sin(u[1] * 4 + 2) + rng.normal(0, .06)
        return centre + u * axes * lump * depth, u
    for i in range(cards):
        p, u = surface(rng.uniform(.30, .86) if i % 3 else rng.uniform(.05, .5))
        g = unit(u * .8 + UP * .75 + rng.normal(0, .32, 3))
        put_card(t, names[i % len(names)], p - g * h * scale * .55, g, u + rng.normal(0, .55, 3), scale * rng.uniform(.8, 1.12))
    for _ in range(sprigs):
        p, u = surface(rng.uniform(.62, .95))
        g = unit(u * .9 + UP * .6 + rng.normal(0, .3, 3))
        put_sprig(t, rng, kind, p - g * h * .55, g, u + rng.normal(0, .35, 3), size, pairs, h, **kw)


def shrub(b, seed=8):
    """Clipped once, left alone since: pittosporum in a planter, 0.9 m."""
    t = plant(b)
    bush(t, np.random.default_rng(seed), "laurel", 0, .40, .88, 78, 7, .062, .30, stems=9, pairs=7, spread=(70, 30), opposite=False, side=3, whorl=True)
    return t.finish()


def potted_citrus(b, kind="clay", seed=3):
    """Lemon or orange in a pot: a bare stem, a round head, fruit at the tips, a cane and a tie."""
    t = plant(b, distances=(0, 4, 14, 50))
    rng = np.random.default_rng(seed)
    top = pot(t, .23, .40, kind)
    limbs, _ = grow(rng, (0, 0, top - .02), (.04, .02, 1), .62, .016, [(5, 38, .55, .6)], .05, .02)
    wood(t, limbs, hit=1)
    z = top + .42
    bush(t, rng, "orange", z, .44, .92, 72, 6, .085, .32, stems=5, pairs=7, foot=.03, spread=(66, 30), opposite=False, side=2, tilt=.6)
    t.add(tube([(.05, .03, top - .03), (.04, .02, top + .95)], .006, 6), "timber_deck", (0, 1))
    ball = mesh(s.ellipsoid((0, 0, 0), (28, 28, 36)), (-38, -38, -40), (38, 38, 40), 8, .8)
    for i in range(9):
        u = unit(np.abs(rng.normal(size=3)) * (0, 0, 1) * .9 + rng.normal(size=3) * (1, 1, 0) + (0, 0, -.25))
        p = np.array([0, 0, z + .42]) + u * (.40, .40, .40)
        t.add(rind(ball.moved(p), "lemon"), L, (0, 1, 2), rate=1.5, ao=.8, dirt=.2)
    return t.finish()


@item(L, "lemon", 96, 64, skin=("#cfae2e", "#b9a83a"))
@item(L, "fruit", 96, 64, skin=("#cf7f1c", "#bf9428"))
def fruit(a: Art, skin):
    a.mm = 1.2
    a.rgb[:] = srgb(skin[0])
    a.rgb += (srgb(skin[1]) - a.rgb) * np.clip(.4 + .5 * a.noise(40, 3), 0, 1)[..., None]
    a.height = -.25 * np.clip(a.noise(3, 1) - .2, 0, 1)
    a.lay(np.clip((a.v - .93) / .04, 0, 1), srgb("#5a5a2c"))
    a.rough[:] = .42


def rind(ball, name):
    """Peel wrapped round a fruit."""
    return on(ball, name, np.stack([.5 + np.arctan2(ball.N[:, 1], ball.N[:, 0]) / 6.4, .5 + ball.N[:, 2] * .49], 1))


def agave(b, r=.40, count=26, seed=5, kind="clay"):
    """Rosette of thick blades that bend under their own weight, the lowest dry and brown."""
    t = plant(b)
    rng = np.random.default_rng(seed)
    top = pot(t, .20, .26, kind) if kind else 0.0
    for i in range(count):
        f = i / (count - 1)  # 0 outside and old, 1 the spear in the middle
        a = i * 2.39996 + rng.normal(0, .06)
        rise = np.interp(f, [0, .5, 1], [.18, .75, 1.45]) + rng.normal(0, .05)
        ln = r * np.interp(f, [0, .2, .7, 1], [.85, 1.08, 1.0, .75]) * rng.uniform(.92, 1.08)
        w = ln * .13
        v, u = np.meshgrid(np.linspace(0, 1, 11), np.linspace(-1, 1, 7), indexing="ij")
        half = w * np.interp(v, [0, .12, .45, .8, 1], [.62, .60, 1.0, .52, .03])
        thick = .16 * w * (1 - v) ** .6
        bend = -(.95 - .8 * f) * v ** 2 * rng.uniform(.6, 1.2)
        el = rise + bend
        s_ = v[:, 0] * ln
        rr = .02 + np.concatenate([[0], np.cumsum(np.cos(el[1:, 0]) * np.diff(s_))])
        zz = top + .01 + np.concatenate([[0], np.cumsum(np.sin(el[1:, 0]) * np.diff(s_))])
        up = np.stack([-np.sin(el[:, 0]), np.cos(el[:, 0])], 1)
        for face in (1, -1):
            lift = u ** 2 * half * .55 + (thick * (1 - u ** 2) * (.12 if face > 0 else -.9))
            R = rr[:, None] + up[:, :1] * lift
            Z = zz[:, None] + up[:, 1:] * lift
            P = np.stack([R * np.cos(a) - u * half * np.sin(a), R * np.sin(a) + u * half * np.cos(a), Z], -1)
            k = grid(P, uv=np.stack([(u + 1) / 2, v], -1))
            want = np.stack([-np.sin(el) * np.cos(a), -np.sin(el) * np.sin(a), np.cos(el)], -1).reshape(-1, 3) * face
            k = k if (k.N * want).sum() > 0 else k.flipped()
            t.add(on(k, "agave", k.uv), L, (0, 1, 2, 3) if face > 0 else (0, 1, 2), rate=1.0 if f > .1 else .8, dirt=.6)
            if face > 0 and i % 3 == 0:
                t.hit(k, "foliage", .02, two=True)
    return t.finish()


def geranium(b, kind="clay", seed=6, flowers=7, colour="petal"):
    """Sprawling pelargonium: stalks, ruffled round leaves with a dark ring, a few heads of flowers, dead leaves below."""
    t = plant(b)
    rng = np.random.default_rng(seed)
    top = pot(t, .155, .25, kind)
    heads = []
    for i in range(9):
        a = i * 2.4 + rng.normal(0, .2)
        lean = rng.uniform(.25, 1.0)
        n = int(rng.integers(7, 12))
        P = s.smooth_path([(np.cos(a) * .04, np.sin(a) * .04, top), (np.cos(a) * (.05 + .10 * lean), np.sin(a) * (.05 + .10 * lean), top + .10), (np.cos(a) * (.09 + .15 * lean), np.sin(a) * (.09 + .15 * lean), top + .27 - .15 * lean)], 5)
        k = tube(P, .0055, 6, taper=.0035)
        t.add(on(k, "bark_twig", np.stack([k.uv[:, 0] * 12 % 1, k.uv[:, 1] % 1], 1)), L, (0, 1), rate=.6)
        for j in range(n):
            q = P[int((.25 + .75 * j / n) * (len(P) - 1))]
            b_ = a + rng.normal(0, 1.1)
            d = unit(np.array([np.cos(b_), np.sin(b_), rng.uniform(.1, .9)]))
            ln = rng.uniform(.03, .075)
            e = q + d * ln
            t.add(dab(tube([q, (q + e) / 2 + (0, 0, .006), e], .0011, 4, caps=False), "bark_twig"), L, (0,), rate=0)
            size = rng.uniform(.042, .088)
            face = unit(UP + np.array([np.cos(b_), np.sin(b_), 0]) * rng.uniform(.1, .9) + rng.normal(0, .22, 3))
            leaf = twin(pictured(blade("geranium", size, rng, coarse=True), "geranium"), .0008)
            t.add(seat(leaf, e, np.cross(np.cross(face, d), face), face), L, (0, 1, 2, 3) if j % 3 == 0 else (0, 1, 2) if j % 3 == 1 else (0, 1), rate=1.3, dirt=.3)
        if i < flowers:
            heads.append((P[-1], a))
    for p, a in heads:
        c = p + (np.cos(a) * .03, np.sin(a) * .03, rng.uniform(.10, .16))
        t.add(swept(p, c), L, (0, 1), rate=0)
        for _ in range(rng.integers(7, 13)):
            u = unit(rng.normal(size=3) + (0, 0, .6))
            at = c + u * .021
            x = unit(np.cross(u, (.3, .9, .1)))
            y = np.cross(u, x)
            for i in range(5):
                w = i * 1.2566 + rng.uniform(0, .2)
                d = np.cos(w) * x + np.sin(w) * y
                t.add(seat(twin(pictured(blade(colour, .0155, rng, (3, 3)), colour)), at, d + u * .25, u), L, (0, 1) if i % 2 == 0 else (0,), rate=0, ao=.95, dirt=0)
        t.add(dab(lathe([(.034, -.016), (.036, .008), (0, .030)], 7).moved(c), "leaf_" + colour), L, (2,), rate=0, ao=.9)
    for _ in range(5):  # dropped leaves on the soil and in the saucer
        a = rng.uniform(0, 6.28)
        t.add(seat(pictured(blade("plane_dry", .045, rng), "plane_dry"), (np.cos(a) * .10, np.sin(a) * .10, top + .012), (np.cos(a), np.sin(a), 0), UP), L, (0,), rate=0)
    return t.finish()


def dab(k, name):
    """One colour from the middle of a picture."""
    return on(k, name, np.full((len(k.V), 2), .5))


def swept(p, q, r=.0016):
    """A thin green stalk between two points."""
    k = tube([p, (np.asarray(p) + q) / 2 + (.006, 0, .01), q], r, 4, caps=False)
    return on(k, "leaf_weed", np.full((len(k.V), 2), (.4, .4)))


def fern(b, seed=7):
    """Fern in a shaded pot: arching fronds, each with its pinnae."""
    t = plant(b)
    rng = np.random.default_rng(seed)
    top = pot(t, .15, .22, "clay")
    for i in range(17):
        a = i * 2.4 + rng.normal(0, .25)
        ln, arch = rng.uniform(.26, .46), rng.uniform(.9, 1.9)
        v = np.linspace(0, 1, 15)
        el = 1.25 - arch * v
        rr, zz = np.cumsum(np.cos(el)) * ln / 15, np.cumsum(np.sin(el)) * ln / 15
        P = np.stack([rr * np.cos(a), rr * np.sin(a), top + zz], 1)
        t.add(swept(P[0], P[7], .0014), L, (0, 1), rate=0)
        side = np.array([-np.sin(a), np.cos(a), 0])
        for j in range(1, 15):
            f = j / 14
            size = ln * .26 * np.interp(f, [0, .25, .7, 1], [.55, 1, .7, .18])
            along = unit(P[j] - P[j - 1])
            for sg in (1, -1):
                d = side * sg + along * .35 - UP * .12
                t.add(seat(twin(pictured(blade("fern", size, rng, (4, 3)), "fern")), P[j], d, np.cross(along, side) * 1.0 + UP * .4), L, (0,) if j % 3 else (0, 1), rate=0, dirt=.2)
        whole = twin(pictured(blade("fern", ln * 1.0, rng, (6, 3), curl=arch * 1.4), "fern"))
        whole.V *= (1.7, 1, 1)
        t.add(seat(whole, P[0], (np.cos(a), np.sin(a), 2.2), UP - np.array([np.cos(a), np.sin(a), 0]) * .4), L, (1, 2, 3), rate=.6, dirt=.2)
    return t.finish()


def weeds(b, seed=9):
    """What finds a joint: a grass tuft and a rosette flat on the stone."""
    t = plant(b, distances=(0, 4, 10, 30))
    rng = np.random.default_rng(seed)
    for i in range(7):
        a = i * np.pi / 3.5 + rng.normal(0, .2)
        put_card(t, "grass_" + "ab"[i % 2], (np.cos(a) * .012, np.sin(a) * .012, -.006), UP + np.array([np.cos(a), np.sin(a), 0]) * .30, (np.cos(a), np.sin(a), .1), rng.uniform(.5, .85))
    for i in range(12):
        a = i * 2.4
        k = twin(pictured(blade("weed", rng.uniform(.05, .095), rng, (6, 3)), "weed"))
        t.add(seat(k, (.02 + np.cos(a) * .008, np.sin(a) * .008, .004), (np.cos(a), np.sin(a), .22), UP), L, (0, 1, 2, 3) if i % 3 == 0 else (0, 1), rate=.6, dirt=.8)
    return t.finish()


# --- climbers ----------------------------------------------------------------------------------------------------------------------
def vine(b, seed=10):
    """Two metres of climber along a wire on X: old wood, hanging sprays."""
    t = plant(b, ground=False)
    rng = np.random.default_rng(seed)
    x = np.linspace(-1.02, 1.02, 13)
    for q in range(3):
        P = np.stack([x, .02 * np.sin(x * 5 + q * 2) + rng.normal(0, .008, 13), .02 * np.cos(x * 6 + q * 2) - .01 * q], 1)
        t.add(tube(s.smooth_path(P, 3), .009 - .002 * q, 6), "bark", (0, 1, 2) if q == 0 else (0, 1), rate=.6)
    for i in range(38):
        p = np.array([rng.uniform(-1, 1), rng.normal(0, .06), rng.normal(.0, .05)])
        a = rng.uniform(0, 6.28)
        down = rng.random() < .62
        g = np.array([np.cos(a) * .7, np.sin(a) * .7, -1.0 if down else .5]) + rng.normal(0, .25, 3)
        put_card(t, "bougainvillea_" + "ab"[i % 2 if i % 3 else 1], p, g, np.array([np.cos(a), np.sin(a), .6]) + rng.normal(0, .4, 3), rng.uniform(.75, 1.15))
    for _ in range(6):
        a = rng.uniform(0, 6.28)
        put_sprig(t, rng, "bougain", (rng.uniform(-.95, .95), 0, 0), (np.cos(a), np.sin(a), -.5), (np.cos(a), np.sin(a), .8), .05, 6, .32, spread=(70, 40), opposite=False, side=2)
    return t.finish()


def climber(b, kind="bougainvillea", w=2.2, h=3.0, cards=250, seed=12):
    """Climber on a wall at y = 0, facing -Y, rooted at the origin: twisted stems that fan out, foliage in lumps."""
    t = plant(b, distances=(0, 5, 18, 60))
    rng = np.random.default_rng(seed)
    ends = []
    for i in range(5 if kind != "ivy" else 9):
        e = np.array([rng.uniform(-.5, .5) * w, -.05, rng.uniform(.55, .95) * h])
        P = s.smooth_path([(rng.normal(0, .03), -.05, -.02), (e[0] * .15 + rng.normal(0, .06), -.05, h * .22), (e[0] * .55, -.045, h * .5), e], 5)
        r = .024 if kind != "ivy" else .010
        t.add(tube(P, r * rng.uniform(.7, 1.1), 8, taper=.005), "bark", (0, 1, 2, 3) if i == 0 else (0, 1, 2), rate=.7)
        ends.append(P)
    if kind != "ivy":
        t.hit(tube(ends[0], .02, 5), "bark", 0)
    lumps = [(rng.uniform(-.42, .42) * w, rng.uniform(.38, .95) * h, rng.uniform(.25, .5)) for _ in range(9)]
    for i in range(cards):
        if kind == "ivy":
            x, z = rng.uniform(-.5, .5) * w, h * rng.beta(1.3, 1.1)
            if abs(x) > w * .5 * (1 - .45 * (z / h) ** 2) * rng.uniform(.75, 1.05):
                continue
            g, n, y = np.array([rng.normal(0, .5), -.04, rng.choice([1, 1, -.7])]), np.array([rng.normal(0, .22), -1, rng.uniform(.0, .35)]), -.015 - .06 * rng.random() ** 2
        else:
            cx, cz, r = lumps[i % len(lumps)]
            u = unit(rng.normal(size=3))
            u[1] = -abs(u[1])
            x, y, z = cx + u[0] * r, -.08 + u[1] * r * .75, cz + u[2] * r * .8
            g, n = u * .9 + np.array([0, -.25, .15 - .8 * rng.random()]) + rng.normal(0, .3, 3), u + np.array([0, -.4, .3]) + rng.normal(0, .35, 3)
        name = kind + "_" + "ab"[i % 2 if kind == "ivy" or i % 4 else 1]
        put_card(t, name, (x, y, max(z, .02)), g, n, rng.uniform(.7, 1.15))
    return t.finish()


# --- trees ----------------------------------------------------------------------------------------------------------------------------
def crown(t: Thing, rng, names, tips, count, scale=1.0, up=.35, spread=.25, centre=None):
    """Sprigs at the tips of the branches, turned out of the crown."""
    c = np.mean([p for p, _ in tips], 0) if centre is None else np.asarray(centre, float)
    for i in range(count):
        p, d = tips[i % len(tips)]
        out = unit(p - c + rng.normal(0, .2, 3))
        g = unit(d * .5 + out * .55 + UP * up + rng.normal(0, .45, 3))
        put_card(t, names[i % len(names)], p + rng.normal(0, spread, 3) * (1, 1, .8) - g * .08, g, out + UP * .5 + rng.normal(0, .55, 3), scale * rng.uniform(.8, 1.15))


def olive_tree(b, seed=4):
    """Old olive: a twisted, hollowed trunk, three leaders, a grey-green head you can see the sky through."""
    t = plant(b, distances=(0, 8, 30, 90), errors=(.001, .005, .015, .04))
    rng = np.random.default_rng(seed)
    P, R = limb(rng, (0, 0, -.05), (.12, .05, 1), 1.5, .19, .14, .10, .02, 9)
    R = R * (1 + .55 * np.exp(-np.linspace(0, 1, len(R)) * 7))
    limbs, tips = [(P, R, 4)], []
    for i in range(4):
        a = i * 1.65 + rng.uniform(0, .5)
        l, q = grow(rng, P[-1 - i % 2], (np.cos(a) * .8, np.sin(a) * .8, .9), 1.25, .085, [(3, 38, .72, .62), (4, 42, .62, .55), (3, 40, .55, .5)], .13, .03)
        limbs += l
        tips += q
    wood(t, limbs)
    crown(t, rng, ["olive_a", "olive_b", "olive_c"], tips, 640, 1.05)
    return t.finish()


def plane_tree(b, seed=11):
    """Street plane in March: flaking pale bark, knuckles where the council cuts, bare shoots, last year's balls."""
    t = plant(b, distances=(0, 9, 32, 100), errors=(.001, .005, .015, .04))
    rng = np.random.default_rng(seed)
    P, R = limb(rng, (0, 0, -.05), (.02, .01, 1), 2.7, .165, .13, .035, .02, 10)
    R = R * (1 + .4 * np.exp(-np.linspace(0, 1, len(R)) * 9))
    limbs, tips = [(P, R, 4)], []
    for i in range(5):
        a = i * 1.2566 + rng.uniform(0, .4)
        l, q = grow(rng, P[-1 - i % 3], (np.cos(a) * .7, np.sin(a) * .7, 1.1), 1.7, .085, [(3, 30, .70, .66), (3, 34, .62, .6), (2, 32, .6, .6)], .07, .05)
        limbs += l
        tips += q
    wood(t, limbs, "bark@plane")
    for P_, R_, n in limbs:
        if n == 2:  # a knuckle from years of pruning
            k = mesh(s.sphere((0, 0, 0), 60), (-66, -66, -66), (66, 66, 66), 16, 2)
            k.V *= R_[-1] * 1000 * 2.0 / 60 * (1 + .18 * np.sin(k.V * 90).sum(1, keepdims=True) / 3)
            t.add(k.moved(P_[-1]), "bark@plane", (0, 1, 2), rate=1)
    crown(t, rng, ["plane_twig_a", "plane_twig_b"], tips, 330, 1.0, up=.55, spread=.10)
    return t.finish()


def orange_tree(b, seed=15):
    """Street orange: thin straight stem, clipped ball of dark leaves, fruit nobody picks."""
    t = plant(b, distances=(0, 7, 26, 80), errors=(.001, .004, .012, .035))
    rng = np.random.default_rng(seed)
    P, R = limb(rng, (0, 0, -.05), (.03, 0, 1), 1.7, .062, .048, .04, .02, 8)
    limbs, tips = [(P, R, 3)], []
    for i in range(5):
        a = i * 1.2566 + rng.uniform(0, .4)
        l, q = grow(rng, P[-1 - i % 2], (np.cos(a), np.sin(a), 1.0), .72, .030, [(3, 36, .66, .6), (3, 40, .6, .55)], .10, .03)
        limbs += l
        tips += q
    wood(t, limbs, hit=1)
    crown(t, rng, ["orange_a", "orange_b", "orange_c"], tips, 380, 1.0, up=.2, spread=.16)
    c = np.mean([p for p, _ in tips], 0)
    ball = mesh(s.ellipsoid((0, 0, 0), (36, 36, 35)), (-40, -40, -40), (40, 40, 40), 9, .8)
    for i in range(34):
        p, _ = tips[rng.integers(len(tips))]
        q = p + unit(p - c) * rng.uniform(.0, .22) + rng.normal(0, .06, 3)
        t.add(rind(ball.moved(q), "fruit"), L, (0, 1, 2), rate=1.5, ao=.75, dirt=.2)
    return t.finish()


def cypress(b, h=6.5, r=.62, seed=17):
    """Column of dark sprays round one stem."""
    t = plant(b, distances=(0, 8, 30, 100), errors=(.001, .005, .015, .04))
    rng = np.random.default_rng(seed)
    P, R = limb(rng, (0, 0, -.05), (0, 0, 1), h * .95, .085, .012, .012, .01, 14)
    wood(t, [(P, R, 1)])
    n = int(150 * h * r / .62)
    for i in range(n):
        z = h * (.05 + .93 * (i / n) ** 1.05)
        a = i * 2.39996 + rng.normal(0, .3)
        rad = r * np.interp(z / h, [0, .06, .3, .7, 1], [.35, .85, 1, .62, .04]) * rng.uniform(.62, 1.04)
        o = np.array([np.cos(a), np.sin(a), 0])
        put_card(t, "cypress_" + "ab"[i % 2], o * rad * .72 + (0, 0, z - .12), UP * 1.0 + o * .30 + rng.normal(0, .12, 3), o + rng.normal(0, .5, 3), rng.uniform(.9, 1.5))
    return t.finish()


def ficus(b, seed=21):
    """Office plant: leggy, turned towards the window, in a white pot with a dry saucer."""
    t = plant(b)
    rng = np.random.default_rng(seed)
    k = lathe([(.13, 0), (.135, .005), (.19, .33), (.195, .335), (.195, .345), (.18, .345), (.175, .30)], 36, flat=.7)
    t.add(k, "plastic_white", rate=.6)
    t.hit(k, "plastic_white", .01)
    t.add(lathe([(.176, .302), (0, .306)], 20), "soil", (0, 1, 2))
    limbs, tips = [], []
    for i in range(3):
        a = i * 2.1
        l, q = grow(rng, (np.cos(a) * .03, np.sin(a) * .03, .29), (np.cos(a) * .10 + .08, np.sin(a) * .10, 1), .95, .013, [(3, 26, .45, .55), (3, 34, .5, .6)], .06, .05)
        limbs += l
        tips += q
    wood(t, limbs, hit=1)
    crown(t, rng, ["orange_a", "orange_b", "orange_c"], tips, 46, .85, up=.1, spread=.07)
    for i in range(6):
        p, d = tips[rng.integers(len(tips))]
        put_sprig(t, rng, "orange", p, d + UP * .3, d + rng.normal(0, .5, 3), .075, 6, .26, spread=(66, 30), opposite=False, side=1)
    return t.finish()
