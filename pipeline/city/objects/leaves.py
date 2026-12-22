"""Leaves and sprigs. One leaf model serves twice: placed as triangles where a player comes close, and photographed in
bunches for the alpha-tested cards that fill a crown.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from props.kit import sdf as s

from .cards import card, picture, save
from .core import Skin, grid, join, tube, unit
from .sheets import Art, item, on, srgb

L = "sheet_leaf"


@dataclass(frozen=True)
class Kind:
    top: str
    vein: str
    edge: str            # colour of margins and spots as the leaf ages
    ratio: float         # width over length
    belly: float = .45   # where along the leaf it is widest
    tip: float = 1.0     # above 1 a drawn-out tip, below 1 a blunt one
    veins: int = 8
    rake: float = .5     # how far side veins lean towards the tip
    fold: float = .35    # radians each half rises from the midrib
    curl: float = .5     # radians the blade bends down along its length
    wave: float = .0     # ripple of the margin, share of the width
    rough: float = .45
    thin: float = .8
    lobes: int = 0       # above 0 the leaf is a palm: a disc with that many lobes
    depth: float = .0    # how deep the lobes cut
    ring: str = ""       # darker zone of a geranium leaf


KINDS = {
    "olive": Kind("#66724f", "#a8ad8e", "#8f8557", .215, .5, 1.0, 5, .9, .28, .35, rough=.50, thin=.35),
    "orange": Kind("#3f5c26", "#7f9146", "#8c7a35", .47, .45, 1.15, 9, .45, .38, .55, .02, rough=.30, thin=.7),
    "laurel": Kind("#4c6630", "#93a15c", "#8a7b3e", .36, .62, .75, 8, .5, .30, .45, .02, rough=.30, thin=.6),
    "bougain": Kind("#4b6a34", "#8c9c5d", "#7e7a40", .62, .38, 1.35, 6, .55, .30, .5, .03, rough=.5, thin=.9),
    "bract": Kind("#a5447c", "#7d3262", "#b77f88", .70, .42, 1.25, 6, .6, .35, .35, .05, rough=.65, thin=1.0),
    "ivy": Kind("#35502a", "#8d9d6c", "#6f6a3c", 1.0, rough=.38, fold=.12, curl=.35, thin=.5, lobes=5, depth=.42, veins=5),
    "geranium": Kind("#587a38", "#93a765", "#a08c47", 1.0, rough=.65, fold=.22, curl=.25, wave=.06, thin=.85, lobes=9, depth=.10, veins=9, ring="#37502a"),
    "petal": Kind("#d98e94", "#c06f7c", "#e6b5b2", .75, .62, .7, 4, .3, .15, .5, .04, rough=.6, thin=1.0),
    "plane_dry": Kind("#8c6d45", "#a98d62", "#5f4a30", 1.0, rough=.8, fold=.3, curl=.9, wave=.08, thin=.7, lobes=5, depth=.45, veins=5),
    "weed": Kind("#5d7a3a", "#94a767", "#9a8d4a", .22, .55, 1.0, 5, .8, .25, .8, .10, rough=.6, thin=.9),
    "fern": Kind("#567a33", "#87a058", "#8a7740", .24, .25, 1.1, 10, .4, .12, .3, .0, rough=.55, thin=.95),
}


def _hash(x, y, seed):
    q = np.sin(x * 12.9898 + y * 78.233 + seed * 37.719) * 43758.5453
    return q - np.floor(q)


def _noise(x, y, seed):
    i, j = np.floor(x), np.floor(y)
    u, v = x - i, y - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    a, b, c, d = (_hash(i + p, j + q, seed) for p, q in ((0, 0), (1, 0), (0, 1), (1, 1)))
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def colour(kind, u, v, seed=0.0, age=.3):
    """Linear colour and roughness at a point of the blade: u -1..1 across, v 0..1 from stalk to tip."""
    k = KINDS[kind]
    top, vein, edge = srgb(k.top), srgb(k.vein), srgb(k.edge)
    if k.lobes:
        r, a = np.hypot(u, v * 2 - 1), np.arctan2(v * 2 - 1, u)
        ray = np.abs(((a / (2 * np.pi) * k.veins + .25) % 1) - .5) * 2 * np.maximum(r, .05) * np.pi / k.veins * 1.4
        rib = np.exp(-(ray / .035) ** 2) * np.clip(1.1 - r, 0, 1)
        side = np.exp(-((np.abs((r * 5 + np.abs(ray) * 3) % 1 - .5)) / .10) ** 2) * .35
        rim = np.clip((r - .82) / .18, 0, 1)
    else:
        rib = np.exp(-(u / .07) ** 2) * (1 - .6 * v)
        side = np.exp(-(((v - np.abs(u) * k.rake * .35) * k.veins % 1 - .5) / .11) ** 2) * .5
        rim = np.clip((np.abs(u) - .80) / .2, 0, 1) + np.clip((v - .93) / .07, 0, 1)
        r = np.abs(u)
    blot = _noise(u * 2.5 + 7, v * 5, seed) * .6 + _noise(u * 8, v * 14, seed + 1) * .4
    c = top[None] * (.72 + .56 * blot)[:, None]
    if k.ring:
        zone = np.exp(-((r - .52) / .10) ** 2) * .7
        c = c + (srgb(k.ring) - c) * zone[:, None]
    c = c + (vein - c) * np.clip(.75 * rib + .45 * side, 0, 1)[:, None]
    spot = np.clip((_noise(u * 6 + 3, v * 9, seed + 2) - .78 + .25 * age) * 6, 0, 1) * age
    worn = np.clip(rim * (.25 + age) * blot * 1.4 + spot, 0, 1)
    c = c + (edge - c) * worn[:, None]
    return np.clip(c, 0, 1), np.clip(k.rough + .25 * worn - .05 * rib, .1, 1)


def _picture(a: Art, kind):
    c, r = colour(kind, a.u.ravel() * 2 - 1, a.v.ravel(), 3.0, .35)
    a.rgb[:], a.rough[:] = c.reshape(a.h, a.w, 3), r.reshape(a.h, a.w)
    k = KINDS[kind]
    lum = a.rgb.mean(-1)
    a.mm = .5
    a.height = np.clip((lum - lum.mean()) / max(lum.std(), 1e-6), -2, 2) * (-.05 if k.lobes == 0 else -.04)


for _k in KINDS:
    item(L, "leaf_" + _k, 128 if KINDS[_k].lobes or KINDS[_k].ratio > .3 else 64, 128 if KINDS[_k].lobes else 192, kind=_k)(_picture)


@item(L, "agave", 96, 384)
def _agave(a: Art):
    """Thick blade: blue-green with a wax bloom, the print of its neighbours, brown spines along the edge."""
    u = np.abs(a.u * 2 - 1)
    a.rgb[:] = srgb("#7f9a86")
    a.rgb += (srgb("#5d7a66") - a.rgb) * np.clip(.5 + .5 * a.noise(30, 4), 0, 1)[..., None]
    a.lay(np.exp(-(((a.v - .25 - .5 * u ** 2) % .33 - .16) / .012) ** 2) * .5, srgb("#a9bba6"))
    a.lay(np.clip((u - .88) / .06, 0, 1), srgb("#b8ad72"))
    a.lay(np.clip((u - .93) / .04, 0, 1) * ((a.y % 17) < 7), srgb("#4b3123"))
    a.lay(np.clip((a.v - .965) / .02, 0, 1), srgb("#3a261c"))
    a.lay(np.clip(a.noise(20, 3, 5) - 1.35, 0, 1) * 2, srgb("#9a835a"))
    a.rough[:] = .55


@item(L, "bark_twig", 64, 256)
def _twig(a: Art):
    a.rgb[:] = srgb("#7b6f5e")
    a.rgb *= (1 + .22 * a.noise(12, 4))[..., None]
    a.rough[:] = .9


# --- geometry ------------------------------------------------------------------------------------------------------------------
def blade(kind, length, rng, n=(7, 5), curl=1.0, coarse=False):
    """One leaf along +Y from its stalk, upper side towards +Z. uv01 is kept in `uv` for `on` or `colour`."""
    k = KINDS[kind]
    n = (5, 3) if coarse else n
    v, u = np.meshgrid(np.linspace(0, 1, n[0]), np.linspace(-1, 1, n[1]), indexing="ij")
    if k.lobes:
        return _palm(k, length, rng, curl, coarse)
    shape = np.sin(np.pi * np.clip(v, 0, 1) ** (np.log(.5) / np.log(k.belly))) ** (.75 if k.tip <= 1 else .9)
    shape = shape * np.where(v > k.belly, np.clip((1 - v) / (1 - k.belly), 0, 1) ** (.45 * (k.tip - 1) if k.tip > 1 else 0), 1)
    half = length * k.ratio / 2 * np.maximum(shape, .015)
    fold = k.fold * rng.uniform(.5, 1.4)
    x = u * half * np.cos(fold)
    lift = np.abs(u) * half * np.sin(fold) + k.wave * length * k.ratio * np.sin(v * 17 + rng.uniform(0, 6)) * np.abs(u) ** 2
    bend = k.curl * curl * rng.uniform(.3, 1.6)
    a = -bend * v ** 1.4 + rng.normal(0, .06)
    dv = np.gradient(v[:, 0]) * length
    y = np.cumsum(np.cos(a[:, 0]) * dv) - dv[0] * np.cos(a[0, 0])
    z = np.cumsum(np.sin(a[:, 0]) * dv) - dv[0] * np.sin(a[0, 0])
    roll = rng.normal(0, .25) * v
    P = np.stack([x * np.cos(roll) + lift * np.sin(roll), y[:, None] - lift * np.sin(a), z[:, None] + lift * np.cos(a) * np.cos(roll) - x * np.sin(roll)], -1)
    g = grid(P, uv=np.stack([(u + 1) / 2, v], -1))
    return g if g.N[:, 2].mean() > 0 else g.flipped()


def _palm(k, size, rng, curl, coarse=False):
    """Round or lobed leaf on a stalk that meets it at the notch; `size` is its width."""
    m = 19 if coarse else 31 if k.lobes < 7 else 28
    a, r = np.meshgrid(np.linspace(-.5 * np.pi + .10, 1.5 * np.pi - .10, m), np.array([.02, .55, 1.0] if coarse else [.02, .38, .72, 1.0]), indexing="xy")
    lobe = np.abs(np.cos((a - np.pi / 2) * k.lobes / 2)) ** (.8 if k.depth > .3 else .5)
    if k.depth > .3:  # pointed lobes, the middle one longest
        lobe = np.abs(np.abs(((a - np.pi / 2) * k.lobes / (2 * np.pi)) % 1 - .5) * 2) ** 1.3
    R = 1 - k.depth * (1 - lobe) - (.30 if k.depth > .3 else .0) * np.abs(np.sin((a - np.pi / 2) / 2)) ** 1.5
    q = r * np.where(r > .5, R, 1)
    x, y = q * np.cos(a), q * np.sin(a)
    h = size / 2
    z = (k.fold * rng.uniform(.4, 1.5) * np.abs(x) * .8 - k.curl * curl * rng.uniform(.4, 1.5) * q ** 2 * .6 + k.wave * 2 * np.sin(a * k.lobes + 1) * r ** 2 + .05 * np.cos(a * 3 + rng.uniform(0, 6)) * r)
    P = np.stack([x * h, (y + .0) * h, z * h], -1)
    g = grid(P, uv=np.stack([(x + 1) / 2, (y + 1) / 2], -1))
    return g if g.N[:, 2].mean() > 0 else g.flipped()


def seat(k: Skin, at, along, face, scale=1.0) -> Skin:
    """Puts a leaf with its stalk at `at`, growing `along`, its upper side towards `face`."""
    y = unit(np.asarray(along, float))
    z = np.asarray(face, float)
    z = z - y * (z @ y)
    z = unit(z if np.linalg.norm(z) > 1e-3 else np.cross(y, (1, .3, 0)))
    return k.moved(at, np.stack([np.cross(y, z), y, z], 1), scale)


def twin(k: Skin, gap=.0006) -> Skin:
    """Both faces of a blade."""
    return join(k, k.pushed(-gap).flipped())


def pictured(k: Skin, kind) -> Skin:
    return on(k, "leaf_" + kind, k.uv)


# --- sprigs: lists of (skin, kind) lying near the XY plane, stem from the origin along +Y ---------------------------------------
def wander(rng, start, angle, length, bend, n=14, wob=5.0):
    t = np.linspace(0, 1, n)
    a = np.radians(angle + bend * t + wob * np.cumsum(rng.normal(0, 1, n)) / np.sqrt(n))
    return np.asarray(start, float) + np.stack([np.cumsum(np.cos(a)), np.cumsum(np.sin(a)), np.cumsum(rng.normal(0, .12, n))], 1) * length / n, a


def paired(rng, kind, size, pairs, h, spread=(62, 28), opposite=True, side=2, whorl=False, r=.0016, tilt=.5, coarse=False):
    """Twig with leaves in pairs or by turns, side twigs from its lower half."""
    out, stems = [], [wander(rng, (0, 0, 0), 90, h * .86, rng.uniform(-16, 16))]
    for i in range(side):
        p, a = stems[0]
        j = int(len(p) * (.18 + .5 * i / max(side, 1)))
        stems.append(wander(rng, p[j], np.degrees(a[j]) + (-1) ** i * rng.uniform(30, 50), h * rng.uniform(.30, .46), (-1) ** (i + 1) * rng.uniform(5, 25)))
    for q, (p, a) in enumerate(stems):
        out.append((tube(p, r if q == 0 else r * .7, 5, taper=r * .45), None))
        m = pairs if q == 0 else max(pairs // 2, 3)
        for i in range(m):
            f = i / (m - 1)
            j = int((.10 + .88 * f) * (len(p) - 1))
            grow = np.interp(f, [0, .3, .85, 1], [.75, 1, .85, .55]) * size
            for sg in (-1, 1) if opposite else ((-1) ** i,):
                b = a[j] + sg * np.radians(np.interp(f, [0, 1], spread) + rng.normal(0, 9))
                out.append((_seated(rng, kind, grow * rng.uniform(.8, 1.15), p[j], b, tilt, coarse), kind))
        for _ in range(3 if whorl else 1):
            out.append((_seated(rng, kind, size * .6 * rng.uniform(.8, 1.1), p[-1], a[-1] + rng.normal(0, .5 if whorl else .12), tilt, coarse), kind))
    return out


def _seated(rng, kind, size, at, angle, tilt, coarse=False):
    d = np.array([np.cos(angle), np.sin(angle), rng.normal(.05, .28)])
    face = np.array([rng.normal(0, tilt), rng.normal(0, tilt), 1.0])
    return seat(blade(kind, size, rng, coarse=coarse), np.asarray(at) + (0, 0, rng.uniform(-.004, .012)), d, face)


def shot(name, parts, w, h, px=1000, rng=None, bark="#7b6f5e", anchor="bottom"):
    """Photographs a sprig and stores it as a card."""
    rng = rng or np.random.default_rng(len(parts))
    V, N, C, F, n = [], [], [], [], 0
    for k, kind in parts:
        if kind is None or kind.startswith("#"):
            c = np.tile(srgb(kind or bark), (len(k.V), 1)) * (.8 + .4 * rng.random((len(k.V), 1)))
            r, th = np.full(len(k.V), .85), .15
        else:
            c, r = colour(kind, k.uv[:, 0] * 2 - 1, k.uv[:, 1], float(rng.integers(1, 90)), float(np.clip(rng.gamma(1.3, .22), 0, 1)))
            c, th = c * rng.uniform(.78, 1.2), KINDS[kind].thin
        V.append(k.V), N.append(k.N), F.append(k.F + n), C.append(np.column_stack([c, r, np.full(len(k.V), th)]))
        n += len(k.V)
    V = np.concatenate(V)
    V[:, 0] *= min(1, w * .49 / np.abs(V[:, 0]).max())  # nothing may be cut by the edge of the card
    V[:, 1] *= min(1, h * .99 / V[:, 1].max())
    rgb, alpha, nrm, rough, thin = picture(V, np.concatenate(N), np.concatenate(C), np.concatenate(F), (w, h), px)
    save(name, (w, h), rgb, alpha, nrm, rough, thin, anchor)


def sprig(name, w, h, seed, px=1000, **kw):
    """Registers a card made of one paired twig."""
    def make(n):
        rng = np.random.default_rng(seed)
        shot(n, paired(rng, h=h, **kw), w, h, px, rng)
    card(name, w, h)(make)


for _i, _side in enumerate((2, 3, 1)):
    sprig("olive_" + "abc"[_i], .24, .42, 11 + _i, kind="olive", size=.060, pairs=24 + _i, spread=(64, 24), side=_side + 2, tilt=.8)
    sprig("orange_" + "abc"[_i], .28, .36, 21 + _i, kind="orange", size=.082, pairs=12, spread=(66, 30), opposite=False, side=_side + 1, tilt=.6)
    sprig("laurel_" + "abc"[_i], .26, .32, 31 + _i, kind="laurel", size=.060, pairs=11, spread=(70, 30), opposite=False, side=4, whorl=True, tilt=.6)


def _bougain(name):
    rng = np.random.default_rng(41 + ord(name[-1]))
    parts = paired(rng, "bougain", .050, 7, .40, (70, 40), False, 3)
    for _ in range(19 if name[-1] == "a" else 9):  # three bracts round three small cream tubes
        at = np.array([rng.normal(0, .062), .23 + rng.normal(0, .085), rng.uniform(.008, .035)])
        turn = rng.uniform(0, 6.28)
        up = unit(np.array([rng.normal(0, .5), rng.normal(0, .5), 1.0]))
        x = unit(np.cross(up, (0, 1, .2)))
        y = np.cross(up, x)
        for i in range(3):
            a = turn + i * 2.094
            d = np.cos(a) * x + np.sin(a) * y
            parts.append((seat(blade("bract", .036 * rng.uniform(.85, 1.15), rng), at, d + up * .5, up - d * .3), "bract"))
            parts.append((tube([at, at + up * .016 + d * .004], .0011, 4), "#d9cfa8"))
    shot(name, parts, .30, .42, 1000, rng)


card("bougainvillea_a", .30, .42)(_bougain)
card("bougainvillea_b", .30, .42)(_bougain)


@card("ivy_a", .30, .40)
@card("ivy_b", .30, .40)
def _ivy(name):
    rng = np.random.default_rng(61 + ord(name[-1]))
    parts = []
    for i in range(4):
        p, a = wander(rng, (rng.uniform(-.07, .07), 0, 0), 90 + rng.uniform(-16, 16), .37, rng.uniform(-30, 30))
        parts.append((tube(p, .0014, 4), "#6a5a45"))
        for j in range(1, len(p), 1):
            b = a[j] + (-1) ** j * rng.uniform(.5, 1.3)
            q = p[j] + np.array([np.cos(b), np.sin(b), .3]) * .022
            parts.append((tube([p[j], q], .0008, 4), "#7d8a4e"))
            size = rng.uniform(.030, .062) * np.interp(j / len(p), [0, .8, 1], [1, .9, .5])
            parts.append((seat(blade("ivy", size, rng), q + (0, 0, rng.uniform(0, .012)), (np.cos(b), np.sin(b) - .6, 0), (rng.normal(0, .35), rng.normal(.1, .35), 1)), "ivy"))
    shot(name, parts, .30, .40, 1000, rng)


@card("plane_twig_a", .62, .70)
@card("plane_twig_b", .62, .70)
def _plane(name):
    """Winter: zigzag shoots with fat buds, a seed ball or two on strings, one dead leaf that never dropped."""
    rng = np.random.default_rng(71 + ord(name[-1]))
    parts = []

    def shoot(p0, angle, length, r, level):
        n = max(6, int(length / .035))
        p, a = [np.asarray(p0, float)], np.radians(angle)
        z = rng.uniform(-.2, .2)
        for i in range(n):
            a += (-1) ** i * .16 + rng.normal(0, .06) + .05 * (np.pi / 2 - a)
            p.append(p[-1] + np.array([np.cos(a), np.sin(a), z]) * length / n)
        p = np.array(p)
        parts.append((tube(p, r, 5, taper=r * .5), "#7f715c" if level else "#8b806d"))
        for i in range(2, n, 1 if level == 2 else 2):
            if level < 2 and rng.random() < .97:
                shoot(p[i], np.degrees(a) + (-1) ** i * rng.uniform(28, 55), length * rng.uniform(.34, .58), r * .62, level + 1)
            parts.append((tube([p[i], p[i] + (rng.normal(0, .004), .007, .003)], [.0021, .0008], 5), "#6b4a34"))
        parts.append((tube([p[-1], p[-1] + (p[-1] - p[-2]) * .3], [.0022, .0006], 5), "#6b4a34"))
        return p
    main = shoot((0, 0, 0), 90 + rng.uniform(-10, 10), .62, .0042, 0)
    from .core import mesh
    for i in range(3):
        at = main[rng.integers(5, len(main))] + (rng.uniform(-.10, .10), -.01, .01)
        parts.append((tube([at + (0, .0, 0), at + (.004, -.07, 0)], .0008, 4), "#6f5c44"))
        ball = mesh(s.sphere((0, 0, 0), 14), (-16, -16, -16), (16, 16, 16), 3, .3)
        ball.V *= 1 + .10 * rng.random((len(ball.V), 1))
        parts.append((ball.moved(at + (.004, -.084, 0)), "#7a5c38"))
    if name[-1] == "b":
        at = main[8] + (.05, 0, .02)
        parts.append((seat(blade("plane_dry", .13, rng, curl=1.4), at, (.3, -1, 0), (.2, .3, 1)), "plane_dry"))
    # "panel": thin wood keeps its true coverage at a distance. Sharpened like leaves it would vanish.
    shot(name, parts, .62, .70, 760, rng, anchor="panel")


@card("cypress_a", .20, .40)
@card("cypress_b", .20, .40)
def _cypress(name):
    """Flat sprays of scale leaves, each shoot a little cord."""
    rng = np.random.default_rng(81 + ord(name[-1]))
    parts = []

    def spray(p0, angle, length, r, level):
        p, a = wander(rng, p0, angle, length, rng.uniform(-14, 14), 9, 4)
        green = ("#4a5f3a", "#3f5533", "#5b6e42")[rng.integers(3)] if level else "#6b5a44"
        parts.append((tube(p, r, 5, taper=r * .6), green))
        if level < 3:
            m = (19, 10, 5)[level]
            for i in range(m):
                j = int((.12 + .84 * i / m) * (len(p) - 1))
                spray(p[j] + (0, 0, rng.normal(0, .003)), np.degrees(a[j]) + (-1) ** i * rng.uniform(26, 46), length * rng.uniform(.26, .42) * (1.1 - .5 * i / m), (.0026, .0023, .0019)[level], level + 1)
    spray((0, 0, 0), 90, .37, .0022, 0)
    shot(name, parts, .20, .40, 1000, rng)


@card("grass_a", .24, .22)
@card("grass_b", .24, .22)
def _grass(name):
    """A tuft from a joint: blades of all ages, last year's still straw, seed heads on one."""
    rng = np.random.default_rng(91 + ord(name[-1]))
    parts = []
    for _ in range(64):
        a = np.radians(90 + rng.normal(0, 26))
        n = 8
        t = np.linspace(0, 1, n)
        h = rng.uniform(.06, .20)
        lean = (a - np.pi / 2) * (1 + 1.6 * t ** 1.5)
        p = np.array([rng.normal(0, .016), 0, rng.uniform(-.02, .02)]) + np.stack([-np.sin(lean) * t * h * (1 + .3 * t), np.cos(lean) * t * h, rng.normal(0, .02) * t], 1)
        w = rng.uniform(.0011, .0022) * (1 - t ** 2.2) + .0002
        side = np.array([1.0, 0, .35 * rng.normal()])
        P = np.stack([p - side * w[:, None], p + side * w[:, None] + (0, 0, .001)], 1)
        k = grid(P, uv=np.zeros((n, 2, 2)))
        k = k if k.N[:, 2].mean() > 0 else k.flipped()
        parts.append((k, ("#6f8a45", "#59773a", "#8a9a55", "#b3a26c", "#7d9050")[rng.integers(5)]))
        if name[-1] == "b" and rng.random() < .16:
            for i in range(9):
                q = p[-1] - (p[-1] - p[-2]) * i * .16
                parts.append((tube([q, q + (rng.normal(0, .004), .007, .001)], [.0011, .0004], 4), "#a89763"))
    shot(name, parts, .24, .22, 1200, rng)
