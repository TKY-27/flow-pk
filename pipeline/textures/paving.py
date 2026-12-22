"""Laid units: slabs, setts, brick, tile, and the joints between them."""
import numpy as np
from numba import njit, prange

from .core import mix, rank, rgb, smooth, solid_noise, write, write_detail
from .events import power_radii, scatter, spots, weep
from .registry import detail, surface


@njit(parallel=True, fastmath=True, cache=True)
def _cells(n, size, px_, py_, bucket, start, m):
    """Voronoi cells of arbitrary periodic points: distance to the cell wall, id, and offset from the site."""
    wall = np.empty((n, n), np.float32)
    who = np.empty((n, n), np.int32)
    ox = np.empty((n, n), np.float32)
    oy = np.empty((n, n), np.float32)
    cell = size / m
    for i in prange(n):
        cand = np.empty(400, np.int64)
        cx = np.empty(400)
        cy = np.empty(400)
        for j in range(n):
            x, y = (j + 0.5) / n * size, (i + 0.5) / n * size
            gx, gy = int(x / cell), int(y / cell)
            k = 0
            best, b = 1e18, 0
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    q = ((gy + dy) % m) * m + (gx + dx) % m
                    for s in range(start[q], start[q + 1]):
                        p = bucket[s]
                        ax, ay = px_[p] - x, py_[p] - y
                        ax -= size * np.round(ax / size)
                        ay -= size * np.round(ay / size)
                        cand[k], cx[k], cy[k] = p, ax, ay
                        d = ax * ax + ay * ay
                        if d < best:
                            best, b = d, k
                        k += 1
            w = 1e9
            for s in range(k):
                if s != b:
                    ex, ey = cx[s] - cx[b], cy[s] - cy[b]
                    l = np.sqrt(ex * ex + ey * ey)
                    if l > 1e-6:
                        w = min(w, ((cx[s] ** 2 + cy[s] ** 2) - best) / (2 * l))
            wall[i, j], who[i, j], ox[i, j], oy[i, j] = w, cand[b], -cx[b], cy[b]
    return wall, who, ox, oy


def cells(tile, x, y):
    m = max(4, int(np.sqrt(len(x) / 1.5)))
    q = (np.floor(y / tile.size * m).astype(int) % m) * m + np.floor(x / tile.size * m).astype(int) % m
    order = np.argsort(q, kind="stable")
    start = np.searchsorted(q[order], np.arange(m * m + 1))
    return _cells(tile.n, tile.size, np.asarray(x, float), np.asarray(y, float), order, start, m)


def lichen(tile, key, count, lo, hi):
    """Crustose lichen: discs that thicken at the growing rim and rot from the middle."""
    rng = tile.rng(key)
    px, py = scatter(tile, rng, count, density=smooth(-0.2, 1.8, tile.noise(key + "hab", 60, 900, 1.6)))
    rho = spots(tile, px, py, power_radii(rng, count, lo, hi, 2.4), rng, wobble=0.22)
    rho = rho + 0.10 * tile.noise(key + "lobes", 2, 12, 0.8)
    return smooth(1.0, 0.86, rho) * (0.55 + 0.45 * smooth(0.25, 0.8, rho))


# ---------------------------------------------------------------- roof pavers

@surface("paver_roof")
def paver_roof(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    s = 500.0
    ix, iy = np.minimum((x // s).astype(int), 3), np.minimum((y // s).astype(int), 3)
    who = iy * 4 + ix
    # each slab sits a little askew on its pedestals
    u, v = x - (ix + 0.5) * s, y - (iy + 0.5) * s
    a = rng.normal(0, 0.0022, 16)[who]
    ox, oy = rng.normal(0, 0.6, 16)[who], rng.normal(0, 0.6, 16)[who]
    u, v = u + a * v + ox, v - a * u + oy
    chip = np.clip(tile.noise("chip", 5, 40, 1.2) - 1.3, 0, 3) * 1.6 * smooth(-0.3, 1.2, tile.noise("chipped", 80, 900, 1.5))
    side = 247.6 - np.maximum(np.abs(u), np.abs(v)) - 0.25 * np.abs(tile.noise("arris", 3, 30, 1.0)) - chip
    corner = (247.6 - np.abs(u)) + (247.6 - np.abs(v))
    knocked = (rng.random(16) < 0.35)[who] & (u * rng.choice([-1, 1], 16)[who] > 0) & (v * rng.choice([-1, 1], 16)[who] > 0)
    side = np.where(knocked, np.minimum(side, (corner - 16 - 5 * tile.noise("break", 4, 40, 1.5)) * 0.7), side)
    slab = smooth(-0.7, 0.4, side)
    top = rng.normal(0, 0.8, 16)[who] + rng.normal(0, 0.9, 16)[who] * u / s + rng.normal(0, 0.9, 16)[who] * v / s
    top = top - 2.8 * (1 - smooth(0, 4.0, side)) + tile.noise("cast", 60, 500, 2.2) * 0.12
    grit = tile.noise("grit", 2.4, 6, 0.4)
    top += 0.16 * grit * (0.6 + 0.4 * tile.noise("open", 40, 400, 1.5))
    debris = -17 + 3 * tile.noise("debris", 3, 30, 1.4)
    h = np.where(slab > 0.5, top, np.minimum(top, debris))

    tone = rng.uniform(-0.055, 0.055, 16)[who]
    colour = rgb("a9a59c") * np.exp(tone + 0.05 * tile.noise("cloud", 40, 480, 1.8) + 0.05 * grit)[..., None]
    fines = tile.noise("fine", 2, 4, 0)
    colour = mix(colour, rgb("6d6964"), 0.55 * smooth(1.3, 1.9, fines))
    colour = mix(colour, rgb("cbc6bc"), 0.5 * smooth(1.5, 2.1, -fines))
    # slabs dry from the centre, so grime and algae live in a band along the joints
    damp = np.exp(-np.maximum(side, 0) / 26) * (0.55 + 0.35 * tile.noise("damp", 20, 260, 1.5))
    wet = rank(tile.noise("wet", 100, 1800, 1.9)) * 0.35
    colour = mix(colour, rgb("5f5b4f"), np.clip(0.62 * damp + 0.30 * wet, 0, 0.75))
    pale, gold = lichen(tile, "pale", 210, 2.5, 19), lichen(tile, "gold", 46, 2, 9)
    colour = mix(colour, rgb("c6c6b8"), 0.62 * pale)
    colour = mix(colour, rgb("b98f3c"), 0.6 * gold)
    h = h + 0.25 * pale + 0.3 * gold
    colour = mix(rgb("3a352d") * np.exp(0.25 * tile.noise("mulch", 2, 14, 0.8))[..., None], colour, slab)
    rough = 0.84 + 0.05 * tone / 0.075 * 0.3 + 0.08 * damp + 0.05 * pale
    return write(name, tile, np.clip(colour, 0.02, 0.72), h, np.clip(rough, 0.6, 0.97), reach=30)


# ---------------------------------------------------------------- calcada

@detail("stone_rough", 250, scale=2)
def stone_rough(tile, name):
    """Cleft and foot-polished limestone: broken grain in the lows, a shine on the highs."""
    h = tile.noise("cleft", 6, 60, 2.0) * 0.20 + tile.noise("step", 1.5, 14, 1.5) * 0.09
    plate = np.floor(tile.noise("plate", 6, 50, 2.0) * 2.5 + 0.3 * tile.noise("ragged", 1.5, 8, 1)) * 0.10
    h += tile.blur(plate, 0.45)
    polish = np.minimum(h, 0.20 + 0.03 * tile.noise("hone", 2, 20, 1))
    h = polish + 0.02 * tile.noise("fine", 0.5, 1.6, 0.2)
    rng = tile.rng("pit")
    px, py = scatter(tile, rng, 2400)
    pit = np.sqrt(np.clip(1 - spots(tile, px, py, power_radii(rng, 2400, 0.25, 1.9, 2.6), rng, wobble=0.35), 0, 1))
    h -= 0.35 * pit
    high = smooth(0.0, 0.2, h)
    return write_detail(name, tile, h, 1 + 0.03 * tile.noise("tone", 1, 25, 1.2) - 0.32 * pit + 0.03 * high, 0.10 * (1 - high) + 0.1 * pit)


@surface("calcada", scale=2)
def calcada(tile, name, beds=("d5d0c4", "cac7bf", "cbc0ab", "bbb7ae"), soiling=1.0):
    rng = tile.rng("main")
    # setts bedded by eye on a diagonal: a jittered lattice at 45 degrees, period 44 half-steps
    k = 44
    i, j = np.meshgrid(np.arange(k), np.arange(k))
    keep = (i + j) % 2 == 0
    a = tile.size / k
    x0, y0 = i[keep] * a, j[keep] * a
    drift = lambda key: tile.noise(key, 300, 2000, 2)[(y0 / tile.px).astype(int) % tile.n, (x0 / tile.px).astype(int) % tile.n]
    x0 = (x0 + rng.normal(0, 7.2, x0.size) + drift("dx") * 5) % tile.size
    y0 = (y0 + rng.normal(0, 7.2, y0.size) + drift("dy") * 5) % tile.size
    count = x0.size
    wall, who, u, v = cells(tile, x0, y0)
    pick = lambda a_: np.asarray(a_, np.float32)[who]
    # hammer-dressed sides: not quite the cell, and never quite straight
    ragged = 1.0 * tile.noise("ragged", 16, 60, 2.2) + 0.12 * tile.noise("nick", 4, 14, 1.6)
    side = wall - pick(np.clip(rng.gamma(3.0, 0.75, count), 0.8, 6.0)) + ragged
    # an upper face split along the bed, then rounded by a century of shoes
    shift = rng.uniform(0, 4000, (count, 3))
    p = [u + pick(shift[:, 0]), v + pick(shift[:, 1]), pick(shift[:, 2])]
    cleft = solid_noise(p[0], p[1], p[2], 26.0, 4, 41)
    facet = solid_noise(p[0], p[1], p[2], 9.0, 3, 43)
    face = pick(rng.normal(0, 1.1, count)) + u * pick(rng.normal(0, 0.028, count)) + v * pick(rng.normal(0, 0.028, count))
    face = face + 1.3 * cleft + 0.35 * facet - 2.2 * ((u * u + v * v) / 1100) * pick(rng.uniform(0.4, 1.3, count))
    rounding = pick(rng.uniform(5.0, 11.0, count))
    t = np.clip(1 - side / rounding, 0, 1)
    face = face - rounding * 0.75 * (1 - np.sqrt(np.clip(1 - t * t, 0, 1)))
    face = np.where(side > 0, face, -30.0)
    bed = -6.4 + 1.5 * tile.noise("bedlevel", 30, 400, 1.7) + 0.5 * tile.noise("grains", 2, 7, 0.5) + 0.25 * tile.noise("sand", 1, 2.2, 0)
    stone = smooth(-0.3, 1.0, face - bed)
    h = np.maximum(face, bed)

    # limestone from two or three beds: ivory, pale grey, a warmer one
    body = np.stack([rgb(c) for c in beds])[rng.choice(4, count, p=(0.42, 0.33, 0.10, 0.15))]
    body = body * np.exp(rng.normal(0, 0.07, (count, 1)))
    colour = pick(body) * np.exp(0.10 * solid_noise(p[0], p[1], p[2], 18.0, 3, 47) + 0.05 * solid_noise(p[0], p[1], p[2], 2.2, 2, 49))[..., None]
    vein = np.exp(-(solid_noise(p[0], p[1], p[2], 40.0, 3, 53) / 0.02) ** 2) * pick(rng.random(count) < 0.3)
    colour = mix(colour, rgb("9a8567"), 0.45 * vein)
    low = smooth(0.4, -3.2, face) + smooth(6.5, 0.5, side) * 0.55
    grime = np.clip(0.55 * low + 0.22 * rank(tile.noise("walk", 100, 2000, 1.9)) + 0.05 * tile.noise("smut", 4, 40, 1.2), 0, 0.85)
    colour = mix(colour, rgb("756a5a"), grime * 0.62 * soiling)
    rng2 = tile.rng("gum")
    gx, gy = scatter(tile, rng2, 9)
    gum = smooth(1.05, 0.9, spots(tile, gx, gy, rng2.uniform(8, 15, 9), rng2, wobble=0.12))
    colour = mix(colour, rgb("4c4843"), gum * 0.62)
    dirt = mix(rgb("4f473b"), rgb("857a67"), smooth(-1, 1.2, tile.noise("dry", 20, 500, 1.6))) * np.exp(0.16 * tile.noise("speck", 1, 5, 0.3))[..., None]
    moss = smooth(0.7, 1.7, tile.noise("moss", 10, 500, 1.6))
    dirt = mix(dirt, rgb("56592f"), 0.6 * moss)
    h = h + (1 - stone) * moss * 1.1 * (1 + 0.4 * tile.noise("tuft", 1.5, 5, 0.4))
    colour = mix(dirt, colour, stone)
    shine = smooth(-1.6, 0.8, face) * stone
    rough = mix(0.93, 0.70 - 0.24 * shine + 0.16 * grime, stone)
    return write(name, tile, np.clip(colour, 0.03, 0.75), h, np.clip(rough, 0.34, 0.97), reach=22, res=2048)


@surface("calcada@basalt", scale=2)
def calcada_basalt(tile, name):
    """The black stone of patterned pavements. Same bed and same setts as calcada, so a pattern can switch between them."""
    return calcada(tile, name, ("3f4144", "4a4b4d", "36383b", "54534f"), 0.35)


# ---------------------------------------------------------------- masonry, tile and cut stone

@surface("brick_common", scale=2)
def brick_common(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    L, H = 250.0, 75.0
    row = np.minimum((y // H).astype(int), 19)
    wob = rng.normal(0, 3.0, 20)[row]
    xs = (x + (row % 2) * L / 2 + wob) % tile.size
    col = np.minimum((xs // L).astype(int), 5)
    who = row * 6 + col
    n = 120
    u, v = xs - (col + 0.5) * L, y - (row + 0.5) * H
    pick = lambda a: np.asarray(a, np.float32)[who]
    a = pick(rng.normal(0, 0.007, n))
    u, v = u + a * v + pick(rng.normal(0, 1.4, n)), v - a * u + pick(rng.normal(0, 1.1, n))
    hw, hh = pick(rng.normal(119, 1.6, n)), pick(rng.normal(32.3, 0.9, n))
    corner = np.hypot(np.maximum(np.abs(u) - hw + 7, 0), np.maximum(np.abs(v) - hh + 7, 0))
    side = np.where((np.abs(u) > hw - 7) & (np.abs(v) > hh - 7), 7 - corner, np.minimum(hw - np.abs(u), hh - np.abs(v)))
    side = side + 1.3 * tile.noise("edge", 4, 40, 1.4) - np.clip(tile.noise("spall", 6, 70, 1.4) - 1.5, 0, 2) * 14
    p = [u + pick(rng.uniform(0, 5000, n)), v + pick(rng.uniform(0, 5000, n)), pick(rng.uniform(0, 5000, n))]
    # wire-cut face: drag marks and torn grit
    drag_ = solid_noise(p[0] / 9, p[1], p[2], 4.0, 3, 5)
    grit = solid_noise(p[0], p[1], p[2], 2.4, 3, 7)
    crease = smooth(0.42, 0.62, solid_noise(p[0] / 3, p[1], p[2], 16.0, 3, 9))
    face = pick(rng.normal(0, 1.3, n)) + u * pick(rng.normal(0, 0.012, n)) + 0.35 * drag_ + 0.4 * grit - 1.5 * crease
    face = face - 2.6 * (1 - np.sqrt(np.clip(1 - np.clip(1 - side / 3.4, 0, 1) ** 2, 0, 1)))
    # struck mortar, smeared over some brick edges and lost from other joints
    mortar = -3.6 + 1.5 * tile.noise("joint", 12, 200, 1.5) + 0.5 * tile.noise("msand", 1.5, 5, 0.4)
    brick = smooth(-0.4, 0.6, side) * smooth(-0.3, 0.5, face - mortar)
    h = np.where(side > -0.2, np.maximum(face, mortar), mortar)
    burn = pick(rng.normal(0, 1, n))
    body = mix(rgb("a06a52"), rgb("774839"), smooth(-1.6, 1.9, burn) * 0.85)
    body = mix(body, rgb("b98a66"), pick((rng.random(n) < 0.14) * 0.4))
    body = body * np.exp(0.14 * grit + 0.10 * drag_ + 0.16 * solid_noise(p[0], p[1], p[2], 45.0, 3, 13))[..., None]
    smear = smooth(0.7, 2.0, tile.noise("smear", 6, 120, 1.3) + 1.1 * np.exp(-np.maximum(side, 0) / 5))
    lime = rgb("a8a094") * np.exp(0.08 * tile.noise("mtone", 2, 60, 0.9))[..., None]
    colour = mix(lime, body, brick * (1 - 0.62 * smear))
    white = smooth(0.8, 2.3, tile.noise("efflo", 12, 220, 1.4))
    colour = mix(colour, rgb("cbc6bb"), 0.35 * white)
    soot = 0.28 * rank(tile.noise("soot", 40, 400, 1.6))
    colour = mix(colour, rgb("463c34"), soot)
    return write(name, tile, np.clip(colour, 0.02, 0.6), h, np.clip(0.90 - 0.05 * grit * 0.3, 0.7, 0.97), reach=20, res=1024)


@detail("glaze", 150, scale=2)
def glaze_detail(tile, name):
    """Crazed glaze: a net of hairlines stained by a century of soot, pinholes, and the pull of the melt."""
    net = tile.zeros()
    for k, (cell, weight) in enumerate(((13, 1.0), (6.5, 0.55))):
        f1, f2, _ = tile.worley(f"craze{k}", cell, 0.95)
        net = np.maximum(net, tile.warp(np.exp(-((f2 - f1) / 0.16) ** 2), 1.2 * tile.noise(f"x{k}", 3, 20, 1.6), 1.2 * tile.noise(f"y{k}", 3, 20, 1.6)) * weight)
    rng = tile.rng("pin")
    x, y = scatter(tile, rng, 170)
    pin = np.sqrt(np.clip(1 - spots(tile, x, y, power_radii(rng, 170, 0.12, 0.55), rng), 0, 1))
    h = tile.noise("pull", 5, 40, 2.0) * 0.012 - 0.008 * net - 0.05 * pin
    return write_detail(name, tile, h, 1 - 0.16 * net - 0.35 * pin, 0.10 * net + 0.2 * pin)


@surface("tile_white_glazed", scale=2)
def tile_white_glazed(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    s = 150.0
    ix, iy = np.minimum((x // s).astype(int), 7), np.minimum((y // s).astype(int), 7)
    who = iy * 8 + ix
    pick = lambda a: np.asarray(a, np.float32)[who]
    a = pick(rng.normal(0, 0.004, 64))
    u, v = x - (ix + 0.5) * s, y - (iy + 0.5) * s
    u, v = u + a * v + pick(rng.normal(0, 0.35, 64)), v - a * u + pick(rng.normal(0, 0.35, 64))
    side = 73.6 - np.maximum(np.abs(u), np.abs(v)) + 0.18 * tile.noise("edge", 6, 60, 1.6)
    chip = np.clip(tile.noise("chip", 3, 26, 1.2) - 2.1, 0, 2) * 4
    glazed = smooth(-0.15, 0.35, side - chip)
    # hand-pressed biscuit warps in the kiln, and each tile is bedded by thumb
    bow = pick(rng.normal(0.25, 0.3, 64)) * (1 - (u * u + v * v) / 5600)
    top = pick(rng.normal(0, 0.35, 64)) + u * pick(rng.normal(0, 0.0065, 64)) + v * pick(rng.normal(0, 0.0065, 64)) + bow
    top += 0.045 * tile.noise("wave", 18, 110, 2.0) - 1.2 * (1 - np.sqrt(np.clip(1 - np.clip(1 - side / 1.9, 0, 1) ** 2, 0, 1)))
    grout = -1.7 + 0.22 * tile.noise("grout", 1.5, 14, 0.8)
    h = np.where(side > 0, top, grout) - (1 - glazed) * (side > 0) * 0.9
    colour = rgb("e2e2dc") * np.exp(pick(rng.normal(0, 0.030, 64)))[..., None]
    colour = colour * (1 + pick(rng.normal(0, 1, 64))[..., None] * np.array([0.008, 0.0, -0.014], np.float32))
    pool = smooth(6, 0.5, side) * 0.10
    colour = mix(colour, rgb("b9bdb2"), pool)
    run = weep(tile, "rain", h, 1000, (80, 900), 2.0, 220)
    biscuit = mix(rgb("c9a88a"), rgb("8c8172"), smooth(-1, 1, tile.noise("bis", 2, 14, 0.7)))
    colour = mix(biscuit, colour, np.where(side > 0, glazed, 1))
    joint = mix(rgb("aaa59b"), rgb("757065"), rank(tile.noise("gdirt", 8, 500, 1.5)))
    colour = mix(joint, colour, smooth(-0.2, 0.3, side))
    colour = mix(colour, rgb("79715f"), 0.26 * run)
    rough = mix(0.88, 0.10 + 0.30 * run + 0.02 * tile.noise("film", 40, 600, 1.7), glazed * (side > 0))
    return write(name, tile, np.clip(colour, 0.05, 0.8), h, np.clip(rough, 0.06, 0.95), reach=8, res=1024)


@surface("granite_kerb", scale=2)
def granite_kerb(tile, name):
    """Bush-hammered grey granite. Crystals crowd each other, so grains are Voronoi cells of three sizes."""
    rng = tile.rng("main")
    n = 120000
    wall, who, u, v = cells(tile, *rng.uniform(0, tile.size, (2, n)))
    who = tile.warp(who, 0.9 * tile.noise("fx", 2, 9, 0.8), 0.9 * tile.noise("fy", 2, 9, 0.8))
    band = tile.noise("band", 80, 900, 1.7)
    kind = rng.choice(4, n, p=(0.46, 0.30, 0.17, 0.07))[who]
    minerals = np.stack([rgb("c3bdb3"), rgb("918f8c"), rgb("3a3937"), rgb("bfa390")])
    colour = minerals[kind] * np.exp(rng.normal(0, 0.14, n)[who] + 0.05 * band + 0.05 * tile.noise("fine", 1.6, 4, 0.3))[..., None]
    hammer = tile.noise("hammer", 5, 16, 0.9)
    h = 0.45 * hammer + 0.35 * tile.noise("chisel", 2, 7, 0.4) + rng.normal(0, 0.07, n)[who] + tile.noise("dressed", 60, 700, 2.0) * 0.7
    worn = smooth(-0.2, 1.4, tile.noise("worn", 60, 1000, 1.7))
    h = mix(h, np.minimum(h, 0.15), worn * 0.8)
    low = smooth(0.1, 1.1, tile.cavity(h, 7))
    colour = mix(colour, rgb("5d574c"), np.clip(0.55 * low + 0.24 * rank(tile.noise("soil", 60, 1400, 1.9)), 0, 0.7))
    return write(name, tile, np.clip(colour, 0.03, 0.7), h, np.clip(0.80 - 0.18 * worn + 0.08 * low, 0.4, 0.95), reach=12, res=1024)


@surface("terrazzo", scale=2)
def terrazzo(tile, name):
    """Marble chips in white cement, ground flat: what the grinder cuts is a slice through real stones."""
    from .stones import Pile
    rng = tile.rng("main")
    r = np.sort(np.clip(np.exp(rng.normal(np.log(3.4), 0.62, 90000)), 1.1, 13))[::-1]
    pile = Pile(tile, base=-50.0).lay("chips", r, soft=0.03, level=rng.uniform(-0.55, 0.0, len(r)) * r * 0.5 - 0.2 * r, apart=0.35, faces=9, flat=(0.6, 1.0), long=(1.0, 1.9), cut=(0.45, 0.95), tilt=60)
    inside = smooth(-0.2, 0.2, pile.h) * (pile.id >= 0)
    n = len(pile.radius)
    kind = rng.choice(5, n, p=(0.40, 0.25, 0.17, 0.10, 0.08))
    body = np.stack([rgb(c) for c in ("ddd6c8", "b3aca0", "8c8880", "57544f", "b39a7c")])[kind] * np.exp(rng.normal(0, 0.09, (n, 1)))
    p = [pile.local[..., c] + pile.pick(rng.uniform(0, 3000, n)) for c in range(3)]
    stone = pile.pick(body) * np.exp(0.10 * solid_noise(*p, 5.0, 3, 61))[..., None]
    matrix = rgb("cfcac0") * np.exp(0.03 * tile.noise("cement", 2, 60, 1.2))[..., None]
    colour = mix(matrix, stone, inside)
    hole = smooth(1.0, 0.6, spots(tile, *scatter(tile, rng, 700), power_radii(rng, 700, 0.35, 1.6), rng, wobble=0.25))
    traffic = rank(tile.noise("traffic", 120, 1700, 1.9))
    colour = mix(colour, rgb("8d8575"), 0.16 * traffic)
    colour = mix(colour, rgb("5a5348"), 0.7 * hole)
    h = 0.012 * inside + 0.02 * tile.noise("grind", 60, 900, 2.0) - 0.4 * hole
    rough = 0.24 + 0.16 * traffic + 0.05 * (1 - inside) + 0.3 * hole + 0.015 * tile.noise("polish", 4, 60, 1.2)
    return write(name, tile, np.clip(colour, 0.03, 0.78), h, np.clip(rough, 0.12, 0.8), reach=6, res=1024)
