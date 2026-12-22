"""Washing: garments cut from flat patterns, sewn, pegged to a line and dropped, so that their folds come from their weight.

The origin is on the line, the cloth hangs down -Z and the line runs along X. COLOR_0.r carries how far a point may swing
in the wind: 0 at the line, 1 at 1.2 m below it.
"""
from __future__ import annotations

import numba
import numpy as np
from shapely.geometry import Polygon

from props.kit import mesh as km
from props.kit import sdf as s

from .core import Skin, Thing, bar, box, cached, join, lathe, mesh, tube, unit
from .roof import tone
from .sheets import Art, item, on, srgb

C, K = "sheet_cloth", "sheet_kit"


@numba.njit(cache=True)
def _settle(X, W, E, L, B, D, pairs, gap, steps, wind, g):
    """Position-based cloth: edges keep their length, bending is weak, two layers keep apart, air slows everything."""
    V = np.zeros_like(X)
    h = 1 / 90
    for it in range(steps):
        damp = .985 if it < steps * .6 else .94
        for i in range(len(X)):
            if W[i] > 0:
                V[i] = (V[i] + g * h + wind[i] * h * (1 if it < steps * .5 else .25)) * damp
        P = X + V * h
        for _ in range(14):
            for e in range(len(E)):
                a, b = E[e, 0], E[e, 1]
                w = W[a] + W[b]
                if w == 0:
                    continue
                d = P[b] - P[a]
                q = np.sqrt((d * d).sum()) + 1e-12
                f = (q - L[e]) / q / w
                P[a] += d * f * W[a]
                P[b] -= d * f * W[b]
            for e in range(len(B)):
                a, b = B[e, 0], B[e, 1]
                w = W[a] + W[b]
                if w == 0:
                    continue
                d = P[b] - P[a]
                q = np.sqrt((d * d).sum()) + 1e-12
                f = (q - D[e]) / q / w * .05
                P[a] += d * f * W[a]
                P[b] -= d * f * W[b]
            for e in range(len(pairs)):
                a, b = pairs[e, 0], pairs[e, 1]
                y = P[a, 1] - P[b, 1] + gap
                if y > 0:
                    w = W[a] + W[b]
                    if w > 0:
                        P[a, 1] -= y * W[a] / w
                        P[b, 1] += y * W[b] / w
        V = (P - X) / h
        X = P
    return X


def drop(X, T, pins, pairs=np.zeros((0, 2), np.int64), gap=.006, steps=420, seed=0, breeze=.5, rest=None):
    """Lets a mesh fall from the pose X. `rest` is the pose that gives the edge lengths."""
    R = X if rest is None else rest
    e = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    # Bending: the two corners across each shared edge.
    ed = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    opp = np.concatenate([T[:, 2], T[:, 0], T[:, 1]])
    key = ed[:, 0] * len(X) + ed[:, 1]
    o = np.argsort(key, kind="stable")
    same = np.nonzero(key[o][1:] == key[o][:-1])[0]
    b = np.stack([opp[o][same], opp[o][same + 1]], 1)
    n = lambda q: np.linalg.norm(R[q[:, 0]] - R[q[:, 1]], axis=1)
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(e))
    W = np.ones(len(X))
    W[pins] = 0
    wind = np.zeros_like(X)
    for _ in range(4):
        k = rng.normal(0, 4, 2)
        wind[:, 1] += np.sin(R[:, 0] * k[0] + R[:, 2] * k[1] + rng.uniform(0, 6)) * breeze * 3
    Z = _settle(X.copy(), W, e[order].astype(np.int64), n(e[order]), b.astype(np.int64), n(b), np.asarray(pairs, np.int64), gap, steps, wind, np.array([0, .25 * breeze, -9.81]))
    for _ in range(3):  # the zigzag of the triangles along a seam is not cloth
        m, c = Z.copy(), np.ones(len(Z))
        for a, b in ((0, 1), (1, 0)):
            np.add.at(m, e[:, a], Z[e[:, b]])
            np.add.at(c, e[:, a], 1)
        Z = np.where(W[:, None] > 0, .4 * Z + .6 * m / c[:, None], Z)
    return Z


def dress(X, T, uv, name, thick=.0010) -> tuple[Skin, Skin]:
    """Both faces of the cloth with smooth normals."""
    g = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    N = np.zeros_like(X)
    for k in range(3):
        np.add.at(N, T[:, k], g)
    N = unit(N)
    a = on(Skin(X, N, T), name, uv)
    return Skin(X + N * thick, N, T, a.uv), Skin(X - N * thick, -N, T[:, ::-1], a.uv)


# --- patterns: outline in metres, z = 0 at the pegs and downwards negative -----------------------------------------------------
def hung(outline, pegs, h=.026, layers=2, seam=None, seed=0, breeze=.5, steps=420, squeeze=.97):
    """A garment of two layers sewn where `seam(p)` says so, hanging from points of its upper edge."""
    P, T, counts = km.fill(km.polygon(outline, h=h), h)
    n = len(P)
    rim = _rim(T, n)
    X = np.column_stack([P[:, 0], np.full(n, -.004), P[:, 1]])
    if layers == 1:
        Y, F, uv, pairs = X, T, P, np.zeros((0, 2), int)
    else:
        sewn = np.zeros(n, bool)
        sewn[rim] = seam(P[rim])
        twin = np.where(sewn, np.arange(n), 0)
        free = np.nonzero(~sewn)[0]
        twin[free] = n + np.arange(len(free))
        back = X[free] + (0, .010, 0)
        Y, F = np.vstack([X, back]), np.vstack([T, twin[T][:, ::-1]])
        uv = np.vstack([P, P[free]])
        pairs = np.stack([free, twin[free]], 1)
    pins = []
    for x in pegs:
        d = np.hypot(uv[:, 0] - x, uv[:, 1])
        pins.append(np.nonzero(d < .024)[0])
    pins = np.unique(np.concatenate(pins))
    rest = Y.copy()
    Z = Y.copy()
    Z[:, 0] *= squeeze  # pegged a little closer than its width, so the edge sags between the pegs
    Z = drop(Z, F, pins, pairs, seed=seed, breeze=breeze, steps=steps, rest=rest)
    if layers == 2:  # a seam is stiffer than the cloth: iron out the ripple of its points, which come first and in order
        m = counts[0]
        ok = sewn[:m] & np.roll(sewn[:m], 1) & np.roll(sewn[:m], -1)
        for _ in range(10):
            q = Z[:m]
            Z[:m] = np.where(ok[:, None], .5 * q + .25 * (np.roll(q, 1, 0) + np.roll(q, -1, 0)), q)
    return Z, F, uv


def _rim(T, n):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    k = e[:, 0] * n + e[:, 1]
    return np.unique(e[~np.isin(k, e[:, 1] * n + e[:, 0])])


def over(width, front, back, pegs, h=.034, seed=0, breeze=.5, sag=.02, steps=420):
    """A cloth folded over the line: x along it, s from the front hem over the top to the back hem."""
    nx, ns = int(width / h) + 1, int((front + back) / h) + 1
    x, q = np.meshgrid(np.linspace(-width / 2, width / 2, nx), np.linspace(0, front + back, ns), indexing="xy")
    z = np.where(q < front, q - front, front - q)
    y = np.where(q < front, -.006, .006)
    X = np.stack([x, y, z], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(ns - 1), np.arange(nx - 1), indexing="ij")
    k = (i * nx + j).ravel()
    flip = ((i + j) % 2 == 0).ravel()[:, None]
    T = np.concatenate([np.where(flip, np.stack([k, k + 1, k + nx + 1], 1), np.stack([k, k + 1, k + nx], 1)), np.where(flip, np.stack([k, k + nx + 1, k + nx], 1), np.stack([k + 1, k + nx + 1, k + nx], 1))])
    uv = np.stack([x, q], -1).reshape(-1, 2)
    top = np.abs(uv[:, 1] - front) < h * .55
    pin = np.zeros(len(X), bool)
    for p in pegs:
        pin |= top & (np.abs(uv[:, 0] - p) < .018)
    X[top, 2] -= sag * .3 * np.abs(np.sin(uv[top, 0] * 17))
    row = np.nonzero(top)[0]
    rest = X.copy()
    # Bunched a little on the line: the spare width falls as folds.
    wave = np.sin(uv[:, 0] * 23 + seed) * .6 + np.sin(uv[:, 0] * 39 + 2 * seed) * .4
    X[:, 0] *= .945
    X[:, 1] += .014 * wave * np.clip(1 - np.abs(X[:, 2]) * .8, .3, 1)
    X[row, 1] = .009 * wave[row]
    Z = drop(X, T, np.nonzero(pin | top)[0], seed=seed, breeze=breeze, steps=steps, rest=rest)
    return Z, T, uv


def peg(t: Thing, x, colour, seed=0):
    """Sprung peg gripping the line, 72 mm long."""
    rng = np.random.default_rng(seed + int(x * 1000) % 997)
    a = np.radians(rng.normal(0, 9))
    R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    for sg in (1, -1):
        k = join(box((-.0055, .0015, -.034), (.0055, .0070, .012), .0015), bar((0, .0045, .010), (0, .0095, .040), .011, .0045, .0012, up=(0, 1, 0)))
        k = k if sg > 0 else k.moved(R=np.diag([1.0, -1, 1]))
        t.add(tone(k.moved((x, 0, 0), R), colour), K, (0, 1), dirt=.4, ao=.9)
    t.add(tone(lathe([(.0062, -.0035), (.0068, 0), (.0062, .0035)], 8, axis="x").moved((x, 0, .006), R), "zinc"), K, (0,), ao=.9)


def finish(b, parts, pegs, colour="yellow", seed=0):
    t = Thing(b, errors=(.0012, .004, .012, .035), distances=(0, 6, 18, 50), dirt=lambda P, N, ao: .05 + .25 * (1 - ao), ground=False)
    for (X, T, uv01), name in parts:
        for k, lv in zip(dress(X, T, uv01, name), ((0, 1, 2, 3), (0, 1, 2, 3))):
            t.add(k, C, lv, wear=lambda P: np.clip(-P[:, 2] / 1.2, 0, 1), bend=.35)
    for x in pegs:
        peg(t, x, colour, seed)
    return t.finish()


def _frac(uv, x0, z0, w, h):
    return np.stack([(uv[:, 0] - x0) / w, (uv[:, 1] - z0) / h], 1)


# --- the pieces ------------------------------------------------------------------------------------------------------------------
PEGS = ("yellow", "blue", "green", "zinc", "cream")


def sheet(b, art="linen_white", seed=1, front=1.12, back=.95, width=1.5):
    pegs = (-width * .47, -width * .16, width * .15, width * .47)
    X, T, uv = over(width, front, back, pegs, seed=seed, breeze=.9)
    return finish(b, [((X, T, _frac(uv, -width / 2, 0, width, front + back)), art)], pegs, PEGS[seed % 5], seed)


def towel(b, art="towel_white", seed=2):
    pegs = (-.23, .23)
    X, T, uv = over(.55, .82, .22, pegs, h=.026, seed=seed, breeze=.5)
    return finish(b, [((X, T, _frac(uv, -.275, 0, .55, 1.04)), art)], pegs, PEGS[seed % 5], seed)


def small(b, art="tea_towel", seed=3):
    """Tea towel by two corners, or a pair of socks."""
    if art == "socks":
        parts, pegs = [], (-.06, .06)
        for i, x in enumerate(pegs):
            o = [(x - .042, 0), (x + .042, 0), (x + .040, -.20), (x + .085, -.255), (x + .075, -.30), (x + .01, -.295), (x - .042, -.235)]
            X, T, uv = hung(o, (x - .02, x + .02), h=.014, seam=lambda p: p[:, 1] < -.004, seed=seed + i, breeze=.4, steps=300)
            parts.append(((X, T, _frac(uv, x - .045, -.31, .14, .31)), art))
        return finish(b, parts, pegs, PEGS[seed % 5], seed)
    o = [(-.14, 0), (.14, 0), (.14, -.32), (-.14, -.32)]
    X, T, uv = hung(o, (-.13, .13), h=.018, layers=1, seed=seed, breeze=.5, squeeze=.93)
    return finish(b, [((X, T, _frac(uv, -.14, -.32, .28, .32)), art)], (-.12, .12), PEGS[seed % 5], seed)


def shirt(b, art="shirt_white", seed=4, tee=False):
    """Hung by the hem, so the shoulders and sleeves hang lowest and swing out."""
    w, ln = .275, .70
    sleeve = .52 if not tee else .19
    cuff = .055 if not tee else .10
    o = [(-w, 0), (w, 0), (w - .01, -ln * .62), (w + sleeve * .80, -ln * .62 - sleeve * .62), (w + sleeve * .80 - cuff * 1.1, -ln * .62 - sleeve * .62 - cuff * 1.5), (w - .075, -ln * .94), (.085, -ln), (-.085, -ln), (-w + .075, -ln * .94),
         (-w - sleeve * .80 + cuff * 1.1, -ln * .62 - sleeve * .62 - cuff * 1.5), (-w - sleeve * .80, -ln * .62 - sleeve * .62), (-w + .01, -ln * .62)]
    lo = np.array(o).min(0)

    def seam(p):  # open at the hem, the cuffs and the neck
        end = np.abs(p[:, 0]) > w + sleeve * .80 - cuff * 1.12
        cuffs = end & (p[:, 1] > lo[1] - .001) & (np.abs(p[:, 0]) - (w + sleeve * .80) + (p[:, 1] + ln * .62 + sleeve * .62) * -.72 > -.012)
        return ~((p[:, 1] > -.004) | cuffs | ((np.abs(p[:, 0]) < .083) & (p[:, 1] < -ln + .003)))
    pegs = (-w * .86, w * .86) if seed % 2 else (-w * .88, 0, w * .88)
    X, T, uv = hung(o, pegs, seam=seam, seed=seed, breeze=.6)
    q = _frac(uv, lo[0], lo[1], -2 * lo[0], -lo[1])
    return finish(b, [((X, T, q), art)], pegs, PEGS[seed % 5], seed)


def trousers(b, art="denim", seed=5):
    """By the waistband, legs falling into their creases."""
    w = .215
    o = [(-w, 0), (w, 0), (w + .035, -.24), (w - .005, -1.0), (w - .185, -1.0), (.012, -.30), (-.012, -.30), (-w + .185, -1.0), (-w + .005, -1.0), (-w - .035, -.24)]
    X, T, uv = hung(o, (-w * .9, 0, w * .9), seam=lambda p: ~((p[:, 1] > -.004) | (p[:, 1] < -.997)), seed=seed, breeze=.35)
    return finish(b, [((X, T, _frac(uv, -w - .035, -1.0, 2 * w + .07, 1.0)), art)], (-w * .9, 0, w * .9), PEGS[seed % 5], seed)


# --- cloth ------------------------------------------------------------------------------------------------------------------------
def weave(a: Art, pitch=3.1, deep=.10):
    a.mm = 3
    w = .5 + .5 * np.sin(a.x * 6.283 / pitch) * np.sin(a.y * 6.283 / pitch)
    a.height += w * deep
    a.rgb *= (.96 + .06 * w)[..., None] * (1 + .018 * a.noise(60, 3, 8))[..., None]


def cotton(a: Art, rgb, rough=.92):
    a.lay(np.ones((a.h, a.w)), rgb, rough, 0)


def hem(a: Art, px, side="all", k=.80):
    d = {"all": np.minimum(np.minimum(a.x, a.w - a.x), np.minimum(a.y, a.h - a.y)), "ends": np.minimum(a.y, a.h - a.y)}[side]
    a.rgb *= (1 - (1 - k) * np.exp(-((d - px) / 1.1) ** 2))[..., None]
    a.height += .35 * (d < px)


WHITES = ((.72, .72, .71), (.70, .695, .665))


@item(C, "linen_white", 384, 528, base=WHITES[0], stripe=None)
@item(C, "linen_blue", 384, 528, base=(.60, .64, .68), stripe=(.30, .40, .50))
@item(C, "linen_ecru", 384, 528, base=(.62, .575, .48), stripe=None)
def linen(a: Art, base, stripe):
    cotton(a, base)
    if stripe:
        a.lay(np.clip(1.4 - np.abs(a.x % 32 - 16) / 3.2, 0, 1), stripe)
    else:  # drawn-thread work along the turned edge
        band = np.exp(-((a.y - 40) / 12) ** 2)
        a.lay(band * (np.abs(np.sin(a.x / 6)) > .82) * .35, np.multiply(base, .72))
    hem(a, 7)
    weave(a)


@item(C, "towel_white", 160, 304, base=WHITES[1], band=(.52, .56, .58))
@item(C, "towel_green", 160, 304, base=(.23, .31, .255), band=(.55, .56, .50))
@item(C, "towel_blue", 160, 304, base=(.115, .19, .27), band=(.50, .54, .56))
@item(C, "towel_sand", 160, 304, base=(.50, .385, .25), band=(.62, .56, .46))
def terry(a: Art, base, band):
    cotton(a, base, .98)
    for y in (26, 34, a.h - 26, a.h - 34):
        a.lay(np.clip(3 - np.abs(a.y - y), 0, 1), band)
    pile = a.rng.normal(size=(a.h, a.w))
    a.rgb *= (1 + .07 * pile)[..., None]
    a.height += .5 * pile
    a.mm = 3.4
    hem(a, 4, "ends")


@item(C, "tea_towel", 96, 108)
def tea(a: Art):
    cotton(a, (.68, .67, .63))
    line = lambda q, c, w: np.clip(w - np.abs(q % 24 - 12), 0, 1)
    a.lay(np.maximum(line(a.x, 0, 1.8), line(a.y, 0, 1.8)) * .75, (.12, .22, .36))
    hem(a, 4)
    weave(a)


@item(C, "socks", 64, 128)
def socks(a: Art):
    cotton(a, (.085, .095, .11), .97)
    a.lay(np.clip((a.v - .82) / .02, 0, 1) * (np.abs(np.sin(a.x * .9)) * .4 + .3), (.20, .21, .23))
    a.lay(np.clip((.16 - a.v) / .02, 0, 1) * .7, (.17, .18, .19))


def _shirt(a: Art, base, stripe=None, check=None, denim=False):
    """Upside down like the garment: hem at the top of the picture, collar at the bottom."""
    cotton(a, base)
    if stripe:
        a.lay(np.clip(1.5 - np.abs(a.x % 9 - 4.5), 0, 1) * .85, stripe)
    if check:
        a.lay((a.x % 34 < 15) * .5, check)
        a.lay((a.y % 34 < 15) * .5, check)
        a.lay(np.clip(1.2 - np.abs(a.x % 34 - 24), 0, 1) * .6, (.62, .60, .52))
    cx = a.w / 2
    dark = np.multiply(base, .62)
    a.lay(np.clip(1.2 - np.abs(a.x - cx - 6), 0, 1) * .7 + np.clip(1.2 - np.abs(a.x - cx + 6), 0, 1) * .5, dark)
    a.height += .5 * (np.abs(a.x - cx) < 6)
    for y in np.linspace(a.h * .05, a.h * .74, 7):
        a.lay(a.disc(cx, y, 2.6), (.74, .73, .70), .25, None, 1.6)
        a.lay(a.disc(cx, y, .8), (.2, .2, .2))
    pocket = a.rect(cx + 22, a.h * .44, cx + 62, a.h * .56, 2)
    a.lay(pocket - a.rect(cx + 23.5, a.h * .44 + 1.5, cx + 60.5, a.h * .56 - 1.5, 2), dark)
    a.height += .4 * pocket
    a.lay(np.clip(1.3 - np.abs(a.y - 5), 0, 1) * .5, dark)
    weave(a, deep=.05)


item(C, "shirt_white", 352, 296, base=WHITES[0])(_shirt)
item(C, "shirt_stripe", 352, 296, base=(.64, .65, .66), stripe=(.20, .31, .46))(_shirt)
item(C, "shirt_check", 352, 296, base=(.50, .47, .40), check=(.17, .24, .19))(_shirt)


@item(C, "tee_white", 256, 240, base=WHITES[1], words="")
@item(C, "tee_navy", 256, 240, base=(.032, .050, .085), words="REMO 1974")
def tee(a: Art, base, words):
    cotton(a, base, .95)
    if words:  # printed the right way up for the wearer, so upside down on the line
        m = np.maximum(a.text("CLUBE NAVAL DE ALVAR", a.w / 2, a.h * .47, 15), a.text(words, a.w / 2, a.h * .58, 26))
        a.lay(m[::-1, ::-1] * (a.noise(7, 2) > -1.0), (.58, .57, .52))
    a.lay(np.clip(1.3 - np.abs(a.y - 6), 0, 1) * .4, np.multiply(base, .6))
    weave(a, 2.3, .03)


@item(C, "denim", 176, 336, base=(.055, .085, .135))
@item(C, "chino", 176, 336, base=(.33, .265, .175))
@item(C, "work_blue", 176, 336, base=(.040, .105, .20))
def denim(a: Art, base):
    cotton(a, base, .95)
    worn = np.clip(.5 + .4 * a.noise(60, 3) + .9 * np.exp(-((np.abs(a.u - .5) - .24) / .10) ** 2) * np.exp(-((a.v - .48) / .22) ** 2), 0, 1)
    a.rgb += (np.multiply(base, 2.3) - a.rgb) * (.38 * worn)[..., None]
    twill = np.sin((a.x + a.y) * 1.9)
    a.rgb *= (1 + .10 * twill)[..., None]
    thread = np.multiply(base, .5) if base[2] > base[0] * 3 else np.multiply(base, .65)
    seam = lambda q, w=1.1: np.clip(w - np.abs(q), 0, 1)
    a.lay(seam(a.y - 13) + seam(a.x - 12) + seam(a.w - 12 - a.x) + seam(a.x - a.w * .5) * (a.v > .70), thread)
    a.lay(seam(a.h - 8 - a.y), thread)
    for x0 in (.10, .66):
        a.lay(a.rect(a.w * x0, 22, a.w * (x0 + .24), 74, 6) - a.rect(a.w * x0 + 1.4, 23.4, a.w * (x0 + .24) - 1.4, 72.6, 6), thread)
    a.lay(a.disc(a.w * .5, 7, 3), (.45, .40, .28), .35, .8)


# --- posts and brackets --------------------------------------------------------------------------------------------------------------
def wash_post(b, h=1.95, w=1.3):
    """T-post of a drying place: tube in a concrete foot, cross arm along Y with hooks, a strainer on one line."""
    t = Thing(b, errors=(.0005, .002, .008, .02), distances=(0, 6, 20, 60), dirt=lambda P, N, ao: np.clip(.15 + .5 * np.exp(-P[:, 2] / .15) + .5 * (1 - ao), 0, 1))
    k = tube([(0, 0, 0), (0, 0, h)], .024, 14)
    t.add(k, "steel_painted_white", hit=True)
    b.rod((0, 0, .1), (0, 0, h), .024, 15)
    t.add(bar((0, -w / 2, h - .02), (0, w / 2, h - .02), .04, .04, .004), "steel_painted_white", hit=True)
    b.rod((0, -w / 2, h - .02), (0, w / 2, h - .02), .024, 15)
    for sg in (1, -1):
        t.add(tube([(0, 0, h - .26), (0, sg * .24, h - .035)], .008, 8), "steel_painted_white", (0, 1, 2))
    t.add(lathe([(.10, 0), (.095, .03), (.035, .045), (.025, .045)], 18, flat=.5), "concrete_raw", (0, 1, 2))
    a = np.linspace(-.6, 3.9, 9)
    for y in np.linspace(-w / 2 + .06, w / 2 - .06, 4):
        hook = np.stack([.032 + .012 * np.cos(a), np.full(9, y), h - .012 + .012 * np.sin(a)], 1)
        t.add(tone(tube(np.vstack([[(.0, y, h + .004), (.022, y, h + .004)], hook[::-1]]), .0025, 6), "zinc"), K, (0, 1), rate=.4)
    return t.finish()


def wash_bracket(b, reach=.55):
    """Arm on a wall at y = 0 with a pulley at its end, for a line that is hauled in from the window."""
    t = Thing(b, errors=(.0004, .0015, .006, .02), distances=(0, 6, 18, 50), dirt=lambda P, N, ao: .2 + .5 * (1 - ao), ground=False)
    t.add(box((-.03, -.008, -.16), (.03, 0, .06), .002), "galvanised", (0, 1, 2))
    k = bar((0, 0, .02), (0, -reach, .02), .025, .025, .003)
    t.add(k, "galvanised", hit=True)
    t.add(bar((0, 0, -.13), (0, -reach * .7, .012), .02, .012, .002), "galvanised", (0, 1, 2))
    wheel = lathe([(.012, -.006), (.030, -.007), (.024, 0), (.030, .007), (.012, .006)], 22, axis="x").moved((0, -reach + .02, -.030))
    t.add(tone(wheel, "steel"), K, (0, 1))
    t.add(tone(bar((0, -reach + .02, .008), (0, -reach + .02, -.045), .022, .004, .001, up=(1, 0, 0)), "zinc"), K, (0, 1))
    for z in (-.14, .045):
        t.add(tone(lathe([(.009, 0), (.009, .006), (0, .008)], 6).moved((0, -.008, z), np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])), "zinc"), K, (0,))
    return t.finish()
