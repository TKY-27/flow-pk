"""Marks that belong to a place, not to a surface: cracks, leaks, rust, patches, spills, survey marks, footprints.

Each decal is build/textures/decals/<name>/ with albedo.png (RGBA, straight alpha), normal.png, orm.png and meta.json
giving its size in metres. Normals are tangent-space offsets to blend over the surface below by alpha.
`anchor` says which edge belongs against the thing that caused it: a leak hangs from its top edge.
"""
import json

import numpy as np

from .core import OUT, Tile, mix, normals, png, rgb, smooth, to_srgb8
from .events import cracks, drag, lines, power_radii, runoff, scatter, spots

DECALS = {}
FOLDER = OUT / "decals"


def decal(names, size, px=1024, crop=None, anchor="centre", surface="any"):
    """Register one function for several seeds. size: working square in mm. crop: (width, height) kept, in mm."""
    def add(fn):
        for i, n in enumerate(names.split()):
            DECALS[n] = (fn, size, px, crop, anchor, surface, i)
        return fn
    return add


def write_decal(name, tile, colour, alpha, height=0.0, rough=0.85, metal=0.0, crop=None, anchor="centre", surface="any"):
    n = tile.n
    height = np.broadcast_to(np.asarray(height, np.float32), (n, n))
    w, h = crop or (tile.size, tile.size)
    cw, ch = int(round(w / tile.px)) // 4 * 4, int(round(h / tile.px)) // 4 * 4
    x0 = (n - cw) // 2
    window = (slice(0, ch), slice(x0, x0 + cw))
    pick = lambda a: np.ascontiguousarray(a[window])
    alpha = pick(np.broadcast_to(np.asarray(alpha, np.float32), (n, n)))
    # nothing may touch the frame, or the quad shows. An anchored edge is meant to be hidden and stays full.
    ex = smooth(0, 0.05, np.minimum(np.arange(cw) + 0.5, cw - np.arange(cw) - 0.5) / cw)[None, :]
    up, down = (np.arange(ch) + 0.5) / ch, 1 - (np.arange(ch) + 0.5) / ch
    ey = np.ones(ch) if anchor == "strip" else smooth(0, 0.05, down if anchor == "top" else np.minimum(up, down))
    alpha = alpha * (1 if anchor == "strip" else ex) * ey[:, None]
    nrm = pick(normals(tile, height))
    colour = pick(np.broadcast_to(np.asarray(colour, np.float32), (n, n, 3)))
    orm = np.stack([np.ones_like(alpha), pick(np.broadcast_to(np.asarray(rough, np.float32), (n, n))), pick(np.broadcast_to(np.asarray(metal, np.float32), (n, n)))], -1)
    folder = FOLDER / name
    a8 = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
    png(folder / "albedo.png", np.dstack([to_srgb8(colour), a8]))
    png(folder / "normal.png", ((nrm * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8))
    png(folder / "orm.png", (np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8))
    meta = {"size_m": [round(cw * tile.px / 1000, 4), round(ch * tile.px / 1000, 4)], "anchor": anchor, "surface": surface, "coverage": round(float(alpha.mean()), 4)}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def build(name):
    fn, size, px, crop, anchor, surface, i = DECALS[name]
    tile = Tile(px, size, 9000 + 37 * i + sum(map(ord, fn.__name__)))
    out = fn(tile, i)
    return write_decal(name, tile, crop=crop, anchor=anchor, surface=surface, **out)


# ---------------------------------------------------------------- walls

def fracture(tile, x0, y0, y1, wander, jog, branches, reach=60):
    """One break from top to bottom: a wandering line that jogs round hard spots and throws short side cracks.

    Returns distance in mm and relative width.
    """
    rng = tile.rng("path")
    y = np.arange(y0, y1, 5.0)
    n = len(y)
    walk = np.cumsum(rng.normal(0, wander, n)) + np.cumsum((rng.random(n) < 0.02) * rng.choice([-1, 1], n) * rng.uniform(0.25, 1, n) * jog)
    x = x0 + (walk - walk.mean()) * 0.8 + (y - (y0 + y1) / 2) * rng.uniform(-0.15, 0.15)
    seg = [np.stack([x[:-1], y[:-1], x[1:], y[1:]], 1)]
    val = [np.interp(np.arange(n - 1) / n, [0, 0.25, 0.7, 1], [0.2, 1, 0.8, 0.15])]
    for k in rng.integers(n // 9, n - n // 9, branches):
        side, l = rng.choice([0, np.pi]) + rng.uniform(-0.6, 0.6), rng.integers(14, 60)
        px, py = x[k] + np.cumsum(np.cos(side + rng.normal(0, 0.35, l)) * 5), y[k] + np.cumsum(np.sin(side + 0.5 + rng.normal(0, 0.35, l)) * 5)
        seg.append(np.stack([np.r_[x[k], px[:-1]], np.r_[y[k], py[:-1]], px, py], 1))
        val.append(np.linspace(0.6, 0.1, l))
    return lines(tile, np.concatenate(seg), np.concatenate(val), reach)


@decal("crack_long_a crack_long_b crack_long_c", 2000, 2048, (1000, 1900), surface="wall")
def crack_long(tile, i):
    """Settlement crack in render. It loses flakes on the way and dirt spreads from it."""
    d, w = fracture(tile, 1000, 60, 1840, 2.4, 60, 4)
    d = d + 0.45 * tile.noise("rag", 2, 9, 0.8)
    gap = smooth(1.3 * w + 0.7, 0.35 * w, d) * (w > 0)
    lost = smooth(0.2, 0.5, 14 * w - d + 5 * tile.noise("flake", 6, 60, 1.3) - 9)
    stain = np.exp(-d / 26) * 0.32 * w * (1 + 0.5 * tile.noise("stain", 6, 90, 1.4))
    colour = mix(rgb("6f675a"), rgb("9a8f7d") * np.exp(0.10 * tile.noise("mortar", 1.5, 8, 0.4))[..., None], lost)
    colour = mix(colour, rgb("1e1b18"), gap)
    return dict(colour=colour, alpha=np.maximum(np.maximum(gap, lost), stain), height=-2.6 * gap - 1.5 * lost, rough=0.92)


@decal("crack_floor_a crack_floor_b crack_floor_c", 3000, 2048, (1000, 2900), surface="floor")
def crack_floor(tile, i):
    """Slab or asphalt crack: ravelled edges with dirt packed in."""
    d, w = fracture(tile, 1500, 60, 2840, 3.4, 70, 3)
    ragged = d + 1.3 * tile.noise("ravel", 3.5, 18, 0.9)
    gap = smooth(1.2 + 3.0 * w, 0.8 * w, ragged) * (w > 0)
    crumble = smooth(9, 3, ragged) * smooth(0.6, 1.4, tile.noise("crumble", 12, 160, 1.4))
    colour = mix(rgb("5a544b") * np.exp(0.12 * tile.noise("grit", 3, 12, 0.5))[..., None], rgb("1b1917"), gap)
    return dict(colour=colour, alpha=np.maximum(gap * 0.95, 0.6 * crumble), height=-3.5 * gap - 1.2 * crumble, rough=0.93)


@decal("crack_map_a crack_map_b", 1000, 1024, surface="wall")
def crack_map(tile, i):
    d, w = cracks(tile, "map", 26, (120, 520), tile.noise("weak", 40, 300, 1.5), turn=0.14)
    x, y = tile.grid()
    r = np.hypot(x - 500, y - 500) / 500 + 0.16 * tile.noise("edge", 60, 500, 1.6)
    keep = smooth(0.95, 0.45, r)
    line = np.exp(-(d / 0.9) ** 2) * smooth(0, 0.4, w) * keep
    halo = np.exp(-d / 9) * 0.20 * keep
    return dict(colour=mix(rgb("7d7365"), rgb("2f2a25"), line), alpha=np.maximum(line * 0.85, halo), height=-0.8 * line, rough=0.9)


def streaks(tile, x, load, length, width, stray=0.05):
    h = tile.noise("wall", 8, 200, 1.6) * 0.25
    count = len(x)
    acc = tile.blur(runoff(tile, "run", h, x, np.zeros(count) + 1.0, length, load, stray), width, width * 5)
    return np.maximum(acc, 0) / np.percentile(acc[acc > acc.max() * 1e-3], 98.5)


@decal("leak_a leak_b leak_c leak_d", 2000, 1024, (1000, 1900), "top", "wall")
def leak(tile, i):
    """Dirty water over a coping: a band of black algae at the lip, then fingers that thin as they dry."""
    rng = tile.rng("main")
    n = 900
    mids = rng.uniform(560, 1440, 7)
    pick = rng.integers(0, 7, n)
    x = np.clip(rng.normal(mids[pick], rng.uniform(8, 60, 7)[pick]), 510, 1490)
    s = streaks(tile, x, 1.0, rng.gamma(2.6, 1, n) * rng.uniform(180, 760, 7)[pick], 3.0)
    x_, y_ = tile.grid()
    down = 2000 - y_
    lip = np.exp(-down / 55) * smooth(470, 300, np.abs(x_ - 1000) + 60 * tile.noise("lip", 30, 400, 1.6))
    wet = np.clip(0.75 * s ** 0.8 + 0.9 * lip * (0.7 + 0.4 * tile.noise("algae", 4, 60, 1.0)), 0, 1)
    dark = smooth(0.35, 1.0, wet)
    colour = mix(rgb("8a7f6d"), rgb("3b3a30"), dark)
    return dict(colour=colour, alpha=np.clip(wet * 0.72, 0, 0.8), rough=0.88)


@decal("sill_runs_a sill_runs_b", 2000, 1024, (1500, 1100), "top", "wall")
def sill_runs(tile, i):
    """Water leaves a window sill at its two ends, so the wall below shows two beards and a pale middle."""
    rng = tile.rng("main")
    n = 700
    end = rng.choice([400, 1600], n)
    inward = np.where(end == 400, 1, -1)
    x = end + inward * rng.exponential(26, n)
    x[: n // 6] = rng.uniform(420, 1580, n // 6)
    length = rng.gamma(2.2, 1, n) * 330
    length[: n // 6] *= 0.35
    s = streaks(tile, x, 1.0, length, 3.2)
    wet = np.clip(0.8 * s ** 0.8, 0, 1)
    return dict(colour=mix(rgb("857a69"), rgb("45423a"), smooth(0.3, 1, wet)), alpha=0.7 * wet, rough=0.88)


@decal("rust_weep_a rust_weep_b rust_weep_c rust_weep_d", 1000, 1024, (320, 960), "top", "wall")
def rust_weep(tile, i):
    """Iron salts from one or two fixings: dense orange at the source, yellowing as they spread."""
    rng = tile.rng("main")
    n = 340
    src = rng.uniform(440, 560, 1 + i % 3)
    x = rng.normal(src[rng.integers(0, len(src), n)], 5.5)
    s = streaks(tile, x, 1.0, rng.gamma(2.6, 1, n) * 230, 2.0, 0.07)
    x_, y_ = tile.grid()
    r = np.min([np.hypot(x_ - c, 1000 - y_) for c in src], 0)
    core = np.exp(-(r / 13) ** 2) * (1 + 0.2 * tile.noise("scab", 2, 10, 0.8))
    halo = np.exp(-r / 24) * 0.5
    a = np.clip(0.85 * s ** 0.75 + halo + core, 0, 1)
    colour = mix(rgb("b98a55"), rgb("8f4f26"), smooth(0.25, 0.8, a))
    colour = mix(colour, rgb("4c2a1c"), np.clip(core, 0, 1))
    return dict(colour=colour, alpha=0.86 * a, rough=0.9)


@decal("patch_render_a patch_render_b patch_render_c", 1200, 1024, surface="wall")
def patch_render(tile, i):
    """A repair by someone without the right paint: feathered trowel edges, a slightly wrong white."""
    x, y = tile.grid()
    rng = tile.rng("main")
    w, h_ = rng.uniform(260, 430), rng.uniform(200, 420)
    q = np.maximum(np.abs(x - 600) - w, np.abs(y - 600) - h_) + 16 * tile.noise("edge", 120, 900, 2.4) + 3 * tile.noise("rag", 5, 40, 1.2)
    inside = smooth(6, -5, q)
    h, _, score = drag(tile, "trowel", tile.zeros(), 130, (90, 200), (150, 500), (250, 900), (0.4, 0.9), (0.03, 0.12), (0.05, 0.3), 0.002)
    tint = [rgb("d6d1c3"), rgb("cbcac5"), rgb("dfd6c1")][i % 3]
    colour = tint * np.exp(0.025 * tile.noise("tone", 10, 300, 1.6))[..., None]
    return dict(colour=np.minimum(colour, 0.78), alpha=0.94 * inside, height=(h + 0.9) * smooth(14, -14, q), rough=0.84)


@decal("buffed_paint_a buffed_paint_b", 2000, 1024, (1800, 1100), surface="wall")
def buffed(tile, i):
    """Graffiti rolled over by the council: wide overlapping roller strokes in the wrong white."""
    rng = tile.rng("main")
    cover = tile.zeros()
    n = 16
    y = 550 + rng.normal(0, 150, n)
    x = 1000 + rng.normal(0, 190, n)
    X, Y = tile.grid()
    Y = 2000 - Y
    for k in range(n):
        l = rng.uniform(260, 520)
        ends = np.abs(X - x[k]) - l + 16 * tile.noise(f"end{k}", 5, 60, 1.0)
        dry = smooth(-90, 30, ends) * smooth(0.2, 1.2, tile.noise(f"dry{k}", 2, 16, 0.6, stretch=5))
        cover = np.maximum(cover, smooth(6, -4, ends) * smooth(2, -3, np.abs(Y - y[k]) - 112 + 2 * tile.noise(f"w{k}", 6, 90, 1.5)) * (1 - 0.8 * dry))
    colour = [rgb("d5d6d2"), rgb("ded7c6")][i % 2] * np.exp(0.02 * tile.noise("tone", 6, 200, 1.4))[..., None]
    return dict(colour=colour, alpha=0.92 * cover, height=0.05 * tile.noise("stipple", 2.2, 6, 0.6) * cover, rough=0.7)


@decal("poster_remains_a poster_remains_b poster_remains_c", 800, 1024, (640, 780), surface="wall")
def poster(tile, i):
    """Paste and the paper that would not come off with it."""
    x, y = tile.grid()
    q = np.maximum(np.abs(x - 400) - 210, np.abs(800 - y - 390) - 297) + 1.2 * tile.noise("cut", 20, 200, 1.6)
    sheet = smooth(1.5, -0.5, q)
    corner = np.minimum(np.abs(np.abs(x - 400) - 210), 60) + np.minimum(np.abs(np.abs(800 - y - 390) - 297), 60)
    torn = tile.noise("torn", 25, 500, 2.7) + 0.10 * tile.noise("fibre", 2, 14, 0.9) + 0.9 * np.exp(-corner / 45)
    paper = sheet * smooth(0.75, 0.8, torn)
    core = sheet * smooth(0.62, 0.68, torn)
    paste = sheet * (0.24 + 0.10 * tile.noise("paste", 8, 60, 1.2, stretch=3, angle=80))
    tint = [rgb("d9d2bf"), rgb("9fb3bd"), rgb("d6c08a")][i % 3]
    colour = mix(rgb("a59a83"), rgb("dad4c5"), core)
    colour = mix(colour, tint * np.exp(0.05 * tile.noise("fade", 20, 300, 1.6))[..., None], paper)
    return dict(colour=colour, alpha=np.maximum(core, np.clip(paste, 0, 0.4)), height=0.12 * core + 0.1 * paper + 0.12 * core * tile.noise("wrinkle", 8, 90, 1.8), rough=0.85)


@decal("hand_grime_a hand_grime_b", 600, 512, surface="wall")
def hand_grime(tile, i):
    rng = tile.rng("main")
    X, Y = tile.grid()
    a = tile.zeros()
    for _ in range(46):
        cx, cy = rng.normal(300, 48), rng.normal(300, 85)
        t = rng.uniform(-0.6, 0.6)
        for f in range(4):
            fx, fy = cx + (f - 1.5) * 19 * np.cos(t), cy + (f - 1.5) * 19 * np.sin(t) + 60 - abs(f - 1.3) * 7
            a += 0.055 * np.exp(-(((X - fx) / 7.5) ** 2 + ((Y - fy) / 12) ** 2))
        a += 0.045 * np.exp(-(((X - cx) / 38) ** 2 + ((Y - cy) / 42) ** 2) ** 2)
    a = a * (0.8 + 0.35 * tile.noise("skin", 2, 40, 1.0))
    return dict(colour=rgb("5b5145"), alpha=np.clip(a, 0, 0.55), rough=0.55)


@decal("splash_base_a splash_base_b", 2000, 1024, (2000, 520), "strip", "wall")
def splash_base(tile, i):
    """Foot of a wall: rain rebounds off the ground, salts climb and dry in a scalloped line. Repeats along x."""
    _, y = tile.grid()
    up = y - 1480.0
    line = 210 + 60 * tile.noise("tide", 90, 1200, 1.9)
    damp = smooth(line + 25, line - 90, up)
    salt = np.exp(-((up - line) / 9) ** 2) * smooth(-0.6, 1, tile.noise("salt", 10, 200, 1.2))
    speck = smooth(1.1, 2.0, tile.noise("mud", 2, 16, 0.6) + 1.7 * np.exp(-up / 90) - 0.2)
    a = np.clip(0.42 * damp * (0.7 + 0.3 * tile.noise("mott", 6, 200, 1.3)) + 0.5 * speck + 0.65 * np.exp(-up / 26) + 0.45 * salt, 0, 0.9)
    colour = mix(rgb("7a6f5e"), rgb("4e473c"), np.exp(-np.maximum(up, 0) / 60))
    colour = mix(colour, rgb("dcd8cd"), 0.85 * salt * (1 - speck))
    a = a * smooth(500, 380, up)
    return dict(colour=colour, alpha=a, height=0.12 * salt, rough=0.92)


# ---------------------------------------------------------------- floors

@decal("white_rust_a white_rust_b white_rust_c", 600, 512, (600, 260), "top", "metal")
def white_rust(tile, i):
    """Zinc carbonate where water sits in a seam: a powdery band at the joint, flecks and thin runs below it."""
    _, y = tile.grid()
    down = 600 - y
    band = np.exp(-down / 26) * smooth(-0.7, 0.9, tile.noise("band", 18, 300, 1.5))
    fleck = smooth(1.0, 1.7, tile.noise("fleck", 2.4, 26, 1.1) + 1.5 * np.exp(-down / 55) - 0.5)
    rng = tile.rng("main")
    s = streaks(tile, rng.uniform(30, 570, 60), 1.0, rng.gamma(2, 1, 60) * 45, 2.0)
    a = np.clip(1.25 * band + 1.0 * fleck * np.exp(-down / 110) + 0.5 * s, 0, 0.95)
    return dict(colour=rgb("e6e7e2") * np.exp(0.04 * tile.noise("powder", 2, 14, 0.8))[..., None], alpha=a, height=0.12 * a, rough=0.93)


def blot(tile, reach, wobble=0.2, lobes=1):
    rng = tile.rng("blot")
    c = tile.size / 2
    x, y = c + rng.normal(0, reach * 0.5, lobes) * (lobes > 1), c + rng.normal(0, reach * 0.5, lobes) * (lobes > 1)
    rho = spots(tile, x, y, rng.uniform(0.6, 1.0, lobes) * reach, rng, squash=1.25, wobble=wobble)
    return rho + 0.07 * tile.noise("shore", reach / 5, reach * 1.5, 2.6)


@decal("puddle_stain_a puddle_stain_b puddle_stain_c", 1600, 1024, surface="floor")
def puddle(tile, i):
    """Silt left by a dried puddle: a dark outer line, paler inner ones, a skin of dust in the middle."""
    rho = blot(tile, 430, 0.24, 1 + i)
    a = tile.zeros()
    for r, k in ((1.0, 0.62), (0.83, 0.26), (0.62, 0.2)):
        a += k * np.exp(-((rho - r) / 0.017) ** 2) + 0.4 * k * smooth(r - 0.2, r, rho) * (rho < r)
    a += 0.16 * smooth(1, 0.9, rho) * (1 + 0.6 * tile.noise("silt", 4, 160, 1.2))
    return dict(colour=mix(rgb("9a8d78"), rgb("5d5445"), smooth(0.7, 1.0, rho)), alpha=np.clip(a, 0, 0.75), rough=0.93)


@decal("ceiling_leak_a ceiling_leak_b", 800, 512, surface="any")
def ceiling_leak(tile, i):
    """Water through a mineral-fibre tile: tannin brown at the drying edge, one ring for each time it leaked."""
    rho = blot(tile, 210, 0.2, 1 + i)
    a = 0.14 * smooth(1.0, 0.9, rho)
    for r, k in ((1.0, 0.60), (0.80, 0.35)):
        a = a + k * np.exp(-((rho - r) / 0.03) ** 2) + 0.25 * k * smooth(r - 0.25, r, rho) * (rho < r)
    return dict(colour=mix(rgb("b59a6a"), rgb("7f6239"), smooth(0.7, 1.0, rho)), alpha=np.clip(a, 0, 0.7), rough=0.92)


@decal("oil_stain_a oil_stain_b oil_stain_c", 900, 512, surface="floor")
def oil(tile, i):
    rng = tile.rng("drip")
    rho = blot(tile, 150, 0.2, 3)
    n = 90
    x, y = 450 + rng.normal(0, 110, n), 450 + rng.normal(0, 110, n)
    drip = smooth(1.15, 0.8, spots(tile, x, y, power_radii(rng, n, 3, 22, 2.2), rng, wobble=0.1))
    a = np.clip(0.75 * smooth(1.25, 0.35, rho) + 0.6 * drip, 0, 0.88)
    return dict(colour=rgb("1d1b19"), alpha=a * (0.85 + 0.15 * tile.noise("soak", 3, 30, 0.8)), rough=0.35 + 0.35 * (1 - a))


@decal("bird_a bird_b bird_c bird_d", 400, 512, surface="floor")
def bird(tile, i):
    """Uric white over dark matter, thrown from height: a wet centre, rays and satellites."""
    rng = tile.rng("main")
    n = 2 + i
    x, y = 200 + rng.normal(0, 45, n), 200 + rng.normal(0, 45, n)
    r = rng.uniform(5, 17, n)
    rho = spots(tile, x, y, r, rng, squash=rng.uniform(1.1, 2.6, n), wobble=0.12) + 0.05 * tile.noise("edge", 3, 20, 1.6)
    m = 170
    k = rng.integers(0, n, m)
    a, d = rng.uniform(0, 2 * np.pi, m), rng.exponential(1.0, m) + 1.0
    sat = spots(tile, x[k] + np.cos(a) * r[k] * d * 1.4, y[k] + np.sin(a) * r[k] * d * 1.4, power_radii(rng, m, 0.4, 3.2, 2.3), rng, squash=rng.uniform(1, 3.5, m), angle=a, wobble=0.15)
    white = np.maximum(smooth(1.04, 0.94, rho), smooth(1.1, 0.9, sat))
    dark = smooth(0.55, 0.30, rho + 0.10 * tile.noise("mix", 6, 30, 2.0)) * (rng.random() < 0.8)
    colour = mix(rgb("dcdbd2"), rgb("4b4a3c"), 0.85 * dark) * np.exp(0.05 * tile.noise("chalk", 1, 8, 0.6))[..., None]
    return dict(colour=colour, alpha=0.93 * white, height=0.5 * np.sqrt(np.clip(1 - rho, 0, 1)) * white, rough=0.75)


@decal("gum_a gum_b", 900, 512, surface="floor")
def gum(tile, i):
    rng = tile.rng("main")
    n = 24
    x, y = scatter(tile, rng, n)
    rho = spots(tile, x, y, rng.uniform(7, 15, n), rng, squash=rng.uniform(1, 1.4, n), wobble=0.12)
    a = smooth(1.05, 0.9, rho)
    return dict(colour=mix(rgb("37342f"), rgb("8b877e"), (rng.random(1) * 0.2).item()), alpha=0.75 * a, height=0.9 * np.sqrt(np.clip(1 - rho, 0, 1)), rough=0.8)


@decal("tar_strip_a tar_strip_b", 2000, 2048, (2000, 160), "strip", "floor")
def tar_strip(tile, i):
    """Hot-poured crack sealant, squeegeed over a wandering joint. Repeats along x."""
    x, y = tile.grid()
    mid = 1920 + tile.noise("path", 160, 2000, 2.4)[0][None, :] * 13
    half = 21 + 5 * tile.noise("w1", 30, 600, 1.8)[1][None, :]
    d = np.abs(y - mid) - half + 1.6 * tile.noise("edge", 4, 60, 1.4)
    a = smooth(1.2, -0.6, d)
    grit = smooth(1.0, 1.8, tile.noise("grit", 2, 7, 0.4))
    colour = mix(rgb("232120"), rgb("6d675e"), 0.35 * grit + 0.12 * tile.noise("dust", 10, 200, 1.5).clip(0, 2))
    h = 1.6 * smooth(4, -9, d) + 0.25 * tile.noise("melt", 8, 60, 1.6) * a
    return dict(colour=colour, alpha=0.97 * a, height=h, rough=0.52 + 0.3 * grit)


@decal("trench_patch_a trench_patch_b", 2400, 2048, (2300, 1300), surface="floor")
def trench(tile, i):
    """Utility trench reinstated in newer, blacker asphalt with a sealed edge."""
    x, y = tile.grid()
    rng = tile.rng("main")
    q = np.maximum(np.abs(x - 1200) - rng.uniform(850, 1050), np.abs(2400 - y - 650) - rng.uniform(300, 520)) + 5 * tile.noise("saw", 60, 900, 1.8)
    inside = smooth(3, -2, q)
    seal = smooth(24, 18, np.abs(q + 3) + 3 * tile.noise("seal", 40, 400, 2.0))
    stone = tile.noise("stone", 4, 13, 0.4)
    colour = rgb("3a3836") * np.exp(0.16 * stone + 0.05 * tile.noise("roll", 60, 900, 1.8))[..., None]
    colour = mix(colour, rgb("8c877d"), 0.35 * smooth(1.2, 2.0, stone))
    colour = mix(colour, rgb("1c1b1a"), 0.92 * seal)
    h = 0.55 * np.minimum(stone, 0.5) * inside * (1 - seal) + 2.0 * inside + 1.0 * seal
    return dict(colour=colour, alpha=np.maximum(inside, seal), height=h, rough=0.86 - 0.35 * seal)


@decal("patch_membrane_a patch_membrane_b", 1000, 1024, surface="membrane")
def patch_membrane(tile, i):
    """A new sheet welded over a hole: clean white, round corners, a pressed weld track and a grey rim of old silt."""
    x, y = tile.grid()
    rng = tile.rng("main")
    w, h_ = rng.uniform(200, 380), rng.uniform(170, 330)
    a = rng.uniform(-0.12, 0.12)
    u, v = x - 500 + a * (y - 500), y - 500 - a * (x - 500)
    r = 45.0
    q = np.hypot(np.maximum(np.abs(u) - w + r, 0), np.maximum(np.abs(v) - h_ + r, 0)) - r + np.minimum(np.maximum(np.abs(u) - w + r, np.abs(v) - h_ + r), 0)
    inside = smooth(0.8, -0.8, q)
    track = smooth(-46, -42, q) * smooth(-6, -10, q)
    rim = np.exp(-np.maximum(q, 0) / 11) * (1 - inside) * smooth(-1.0, 0.8, tile.noise("rim", 12, 200, 1.5))
    colour = rgb("e4e4e0") * (1 - 0.05 * track + 0.01 * tile.noise("tone", 10, 200, 1.5))[..., None]
    colour = mix(rgb("6f6757"), colour, inside)
    h = 1.5 * smooth(1.5, -1.5, q) - 0.2 * track + 0.15 * tile.noise("lay", 60, 500, 2.4) * inside
    return dict(colour=np.minimum(colour, 0.79), alpha=np.maximum(inside, 0.6 * rim), height=h, rough=0.45 + 0.4 * (1 - inside))


@decal("moss_edge_a moss_edge_b", 1000, 1024, (1000, 140), "strip", "floor")
def moss_edge(tile, i):
    """Moss, grit and leaf crumbs along the foot of an upstand. Repeats along x."""
    _, y = tile.grid()
    up = y - 860.0
    reach = 34 + 26 * tile.noise("reach", 20, 400, 1.5)
    cushion = smooth(8, -14, up - reach) * smooth(-0.9, 0.5, tile.noise("patch", 14, 300, 1.4))
    tuft = tile.noise("tuft", 1.8, 8, 0.6)
    grit = smooth(0.9, 1.6, tile.noise("grit", 1.8, 8, 0.4) + 1.2 * np.exp(-up / 24) - 0.3)
    colour = mix(rgb("5a5f33"), rgb("7d7c48"), smooth(-1, 1.5, tuft)) * np.exp(0.12 * tuft)[..., None]
    colour = mix(rgb("6f6455"), colour, cushion)
    return dict(colour=colour, alpha=np.clip(np.maximum(cushion, 0.8 * grit * np.exp(-up / 60)), 0, 1), height=cushion * (3.0 + 1.1 * tuft) + 0.7 * grit, rough=0.95)


@decal("tyre_marks_a tyre_marks_b", 3000, 1024, (3000, 700), "strip", "floor")
def tyres(tile, i):
    """A van that braked: two tracks of rubber with tread ribs. Repeats along x."""
    x, y = tile.grid()
    a = tile.zeros()
    for c, k in ((2820, 1.0), (2480, 0.8)):
        t = y - c - 10 * tile.noise(f"wander{k}", 900, 3000, 2.4)[0][None, :]
        rib = 0.75 + 0.25 * np.cos(t / 30 * 2 * np.pi)
        a += k * smooth(92, 80, np.abs(t)) * rib
    a *= smooth(-1.6, 1.0, tile.noise("grip", 200, 2600, 1.8, stretch=4)) * (0.75 + 0.3 * tile.noise("speck", 6, 30, 0.6))
    return dict(colour=rgb("1f1d1c"), alpha=np.clip(0.5 * a, 0, 0.62), rough=0.7)


@decal("footprint_left footprint_right", 360, 512, (150, 330), surface="floor")
def footprint(tile, i):
    """A running shoe in roof dust: the lugs lift the dust and leave the floor showing darker."""
    x, y = tile.grid()
    u, v = (x - 180) * (1 if i == 0 else -1), 360 - y - 165
    # sole outline, 285 mm long: heel, waist, ball
    half = np.interp(-v, [-143, -128, -95, -40, 10, 55, 95, 125, 142], [0, 24, 33, 28, 31, 45, 46, 34, 0])
    bend = np.interp(-v, [-143, -40, 60, 142], [-2, 3, 0, -9])
    t = (u - bend) / np.maximum(half, 1)
    sole = smooth(1.02, 0.94, np.abs(t)) * (half > 0.5)
    chevron = ((-v + 14 * np.abs(t)) / 13.5) % 1
    lug = smooth(0.12, 0.2, chevron) * smooth(0.72, 0.62, chevron) * (1 - np.exp(-(t / 0.07) ** 2))
    rim = smooth(0.80, 0.88, np.abs(t))
    press = sole * np.maximum(lug, 0.8 * rim) * smooth(-1.6, 0.4, tile.noise("contact", 12, 160, 1.5))
    ridge = np.exp(-((np.abs(t) - 1.07) / 0.04) ** 2) * (half > 6)
    colour = mix(rgb("4f483d"), rgb("b7ac99"), ridge)
    return dict(colour=colour, alpha=np.clip(0.52 * press + 0.32 * ridge, 0, 0.7), height=-0.5 * press + 0.4 * ridge, rough=0.9)
