"""Laid units: slabs, setts, brick, tile, and the joints between them."""
import numpy as np
from numba import njit, prange

from .core import mix, rank, rgb, smooth, solid_noise, unit, write, write_detail
from .events import cracks, drag, lines, power_radii, runoff, scatter, spots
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
def calcada(tile, name):
    rng = tile.rng("main")
    # setts bedded by eye on a diagonal: a jittered lattice at 45 degrees, period 44 half-steps
    k = 44
    i, j = np.meshgrid(np.arange(k), np.arange(k))
    keep = (i + j) % 2 == 0
    a = tile.size / k
    x0, y0 = i[keep] * a, j[keep] * a
    drift = lambda key: tile.noise(key, 300, 2000, 2)[(y0 / tile.px).astype(int) % tile.n, (x0 / tile.px).astype(int) % tile.n]
    x0 = (x0 + rng.normal(0, 6.0, x0.size) + drift("dx") * 5) % tile.size
    y0 = (y0 + rng.normal(0, 6.0, y0.size) + drift("dy") * 5) % tile.size
    count = x0.size
    wall, who, u, v = cells(tile, x0, y0)
    pick = lambda a_: np.asarray(a_, np.float32)[who]
    # hammer-dressed sides: not quite the cell, and never quite straight
    ragged = 1.2 * tile.noise("ragged", 9, 40, 1.8) + 0.22 * tile.noise("nick", 3, 9, 1.2)
    side = wall - pick(np.clip(rng.gamma(3.0, 0.75, count), 0.8, 6.0)) + ragged
    # an upper face split along the bed, then rounded by a century of shoes
    shift = rng.uniform(0, 4000, (count, 3))
    p = [u + pick(shift[:, 0]), v + pick(shift[:, 1]), pick(shift[:, 2])]
    cleft = solid_noise(p[0], p[1], p[2], 26.0, 4, 41)
    facet = solid_noise(p[0], p[1], p[2], 9.0, 3, 43)
    face = pick(rng.normal(0, 1.1, count)) + u * pick(rng.normal(0, 0.028, count)) + v * pick(rng.normal(0, 0.028, count))
    face = face + 1.3 * cleft + 0.35 * facet - 2.2 * ((u * u + v * v) / 1100) * pick(rng.uniform(0.2, 0.9, count))
    rounding = pick(rng.uniform(3.5, 8.5, count))
    t = np.clip(1 - side / rounding, 0, 1)
    face = face - rounding * 0.75 * (1 - np.sqrt(np.clip(1 - t * t, 0, 1)))
    face = np.where(side > 0, face, -30.0)
    bed = -4.4 + 1.1 * tile.noise("bedlevel", 30, 400, 1.7) + 0.5 * tile.noise("grains", 2, 7, 0.5) + 0.25 * tile.noise("sand", 1, 2.2, 0)
    stone = smooth(-0.3, 1.0, face - bed)
    h = np.maximum(face, bed)

    # limestone from two or three beds: ivory, pale grey, a warmer one
    body = np.stack([rgb(c) for c in ("d5d0c4", "cac7bf", "cbc0ab", "bbb7ae")])[rng.choice(4, count, p=(0.42, 0.33, 0.10, 0.15))]
    body = body * np.exp(rng.normal(0, 0.07, (count, 1)))
    colour = pick(body) * np.exp(0.10 * solid_noise(p[0], p[1], p[2], 18.0, 3, 47) + 0.05 * solid_noise(p[0], p[1], p[2], 2.2, 2, 49))[..., None]
    vein = np.exp(-(solid_noise(p[0], p[1], p[2], 40.0, 3, 53) / 0.02) ** 2) * pick(rng.random(count) < 0.3)
    colour = mix(colour, rgb("9a8567"), 0.45 * vein)
    low = smooth(0.4, -3.2, face) + smooth(6.5, 0.5, side) * 0.55
    grime = np.clip(0.55 * low + 0.22 * rank(tile.noise("walk", 100, 2000, 1.9)) + 0.05 * tile.noise("smut", 4, 40, 1.2), 0, 0.85)
    colour = mix(colour, rgb("756a5a"), grime * 0.62)
    rng2 = tile.rng("gum")
    gx, gy = scatter(tile, rng2, 9)
    gum = smooth(1.05, 0.9, spots(tile, gx, gy, rng2.uniform(8, 15, 9), rng2, wobble=0.12))
    colour = mix(colour, rgb("4c4843"), gum * 0.62)
    dirt = mix(rgb("6b6152"), rgb("8d816d"), smooth(-1, 1.2, tile.noise("dry", 20, 500, 1.6))) * np.exp(0.16 * tile.noise("speck", 1, 5, 0.3))[..., None]
    moss = smooth(0.7, 1.7, tile.noise("moss", 10, 500, 1.6))
    dirt = mix(dirt, rgb("56592f"), 0.6 * moss)
    h = h + (1 - stone) * moss * 1.1 * (1 + 0.4 * tile.noise("tuft", 1.5, 5, 0.4))
    colour = mix(dirt, colour, stone)
    shine = smooth(-1.6, 0.8, face) * stone
    rough = mix(0.93, 0.70 - 0.24 * shine + 0.16 * grime, stone)
    return write(name, tile, np.clip(colour, 0.03, 0.75), h, np.clip(rough, 0.34, 0.97), reach=22, res=2048)
