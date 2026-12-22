"""Surfaces made of stones: gravel, ballast, asphalt, terrazzo, soil."""
import numpy as np

from .core import luma, mix, rank, rgb, smooth, solid_noise, write, write_detail
from .events import drag, power_radii, scatter, spots
from .registry import detail, surface
from .stones import Pile

# (body, second colour, vein or speckle scale in mm, contrast, share)
RIVER = [
    ("b7b1a7", "8f8a82", 5.0, 0.7, 0.24),    # grey-beige quartzite
    ("d4cec2", "b9b0a0", 7.0, 0.6, 0.20),    # cream limestone
    ("9a958d", "77736d", 3.0, 0.8, 0.20),    # mid grey greywacke
    ("e4e1da", "cfc8bb", 9.0, 0.5, 0.16),    # milky quartz
    ("a3937d", "857661", 6.0, 0.8, 0.08),    # brown sandstone
    ("73757a", "56585c", 2.5, 0.7, 0.12),    # basalt
    ("a8978a", "877669", 4.0, 0.7, 0.05),    # reddish granite
]


def rock_colour(tile, pile, types, seed, spread=0.16):
    """Mineral body, speckle and veins, evaluated inside each stone's own block of rock."""
    rng = tile.rng("rock")
    count = len(pile.radius)
    share = np.array([t[4] for t in types])
    kind = rng.choice(len(types), count, p=share / share.sum())
    a = np.stack([rgb(t[0]) for t in types])[kind]
    b = np.stack([rgb(t[1]) for t in types])[kind]
    scale = np.array([t[2] for t in types])[kind]
    contrast = np.array([t[3] for t in types])[kind]
    tone = np.exp(rng.normal(0, spread, (count, 1))) * np.exp(rng.normal(0, 0.03, (count, 3)))
    a, b = a * tone, b * tone
    shift = rng.uniform(0, 4000, (count, 3))
    p = [pile.local[..., c] + pile.pick(shift[:, c]) for c in range(3)]
    s = pile.pick(1 / scale)
    cloud = solid_noise(p[0] * s, p[1] * s, p[2] * s * 1.8, 1.0, 4, seed)
    speck = solid_noise(*p, 0.9, 2, seed + 50)
    vein = solid_noise(p[0], p[1], p[2], 14.0, 3, seed + 90)
    t = smooth(-0.35, 0.45, cloud) * pile.pick(contrast)
    colour = mix(pile.pick(a), pile.pick(b), t)
    veined = pile.pick(rng.random(count) < 0.16)
    colour = mix(colour, pile.pick(a * 1.25 + 0.05), np.exp(-(vein / 0.035) ** 2) * veined * 0.6)
    return colour * (1 + 0.16 * speck)[..., None], kind


def gravel(tile, name, types, lo, hi, soft, seed, faces, flat, cut, dust_colour, layers=3.2, rough_mm=0.12, res=2048, even=1.0):
    """even < 1 pulls every stone towards the mean brightness: self-shadow already supplies contrast in the game."""
    rng = tile.rng("sizes")
    mean = (lo + hi) / 4
    count = int(layers * tile.size ** 2 / (np.pi * mean ** 2))
    # sieve curve: mostly between the named limits, with a tail of fines that sinks between the big stones
    radius = np.clip(np.exp(rng.normal(np.log(mean), 0.36, count)), lo * 0.2, hi * 0.68)
    pile = Pile(tile).lay("stones", radius, soft=soft, faces=faces, flat=flat, cut=cut, tilt=14)
    h = pile.h
    p = [pile.local[..., c] + pile.pick(rng.uniform(0, 999, count)) for c in range(3)]
    grit = pile.pick(rng.uniform(0.4, 1.6, count))
    h += (solid_noise(*p, 3.5, 4, seed) * rough_mm * 2.2 + solid_noise(*p, 0.8, 2, seed + 7) * rough_mm * 0.5) * grit

    colour, kind = rock_colour(tile, pile, types, seed + 11)
    sky = tile.occlusion(h, 40)
    nx, ny = tile.slope(h)
    up = 1 / np.sqrt(1 + nx * nx + ny * ny)
    depth = tile.blur(h, 30) - h
    # rain carries fines down: tops are clean, dust stays on ledges and in the pockets
    dust = smooth(2, 13, depth + tile.noise("dust", 2, 40, 1.5) * 1.5) * 0.75 + 0.14 * smooth(0.75, 1, up)
    dust = np.clip(dust * (0.8 + 0.25 * tile.noise("dustpatch", 200, 1500, 2)), 0, 0.9)
    colour = mix(colour, rgb(dust_colour), dust)
    # the upper faces of each stone carry a grey lichen and soot film
    film = smooth(0.1, 0.9, solid_noise(*p, 11.0, 3, seed + 31)) * smooth(0.6, 1, up) * 0.35
    colour = colour * (1 - film * pile.pick(rng.uniform(0, 1, count)))[..., None]
    y = np.maximum(luma(colour), 0.02)
    colour = colour * ((y / y.mean()) ** (even - 1))[..., None]
    rough = 0.72 + 0.2 * dust + pile.pick(rng.normal(0, 0.06, count)) + 0.05 * solid_noise(*p, 2.0, 2, seed + 3)
    ao = np.clip(sky, 0, 1)
    return write(name, tile, np.clip(colour, 0.02, 0.8), h, np.clip(rough, 0.45, 0.97), reach=40, ao=ao, res=res)


@surface("gravel_roof", scale=2)
def gravel_roof(tile, name):
    return gravel(tile, name, RIVER, 16, 32, soft=0.42, seed=5, faces=9, flat=(0.45, 0.8), cut=(0.72, 1.0), dust_colour="8d8578", even=0.6)


BALLAST = [("8d8983", "6c6965", 4.0, 0.8, 0.45), ("a29a8d", "7e776c", 6.0, 0.7, 0.25), ("6d6a68", "55524f", 3.0, 0.8, 0.2), ("9c8474", "7b675a", 5.0, 0.7, 0.1)]


@surface("ballast_rail", scale=2)
def ballast_rail(tile, name):
    return gravel(tile, name, BALLAST, 30, 62, soft=0.10, seed=23, faces=15, flat=(0.55, 0.95), cut=(0.55, 0.95), dust_colour="6b5442", rough_mm=0.3, res=1024)


# ---------------------------------------------------------------- asphalt

def paving(tile, lo, hi, count_factor, key="agg"):
    """Aggregate rolled into a mat: big stones first, all their tops brought near one plane."""
    rng = tile.rng(key)
    mean = (lo + hi) / 4
    count = int(count_factor * tile.size ** 2 / (np.pi * mean ** 2))
    r = np.sort(np.clip(np.exp(rng.normal(np.log(mean), 0.5, count)), lo / 2, hi / 2))[::-1]
    sunk = rng.exponential(0.55, count)
    return Pile(tile, base=-9.0).lay(key, r, soft=0.05, level=-r * 0.55 - sunk, faces=9, flat=(0.55, 0.9), cut=(0.5, 0.9), tilt=10)


ROAD = [("918e88", "74716c", 3.0, 0.6, 0.38), ("aca69c", "8d887f", 4.0, 0.6, 0.24), ("6c6a69", "565554", 2.0, 0.6, 0.22), ("c9c3b8", "aaa397", 4.0, 0.5, 0.16)]


@surface("asphalt", scale=2)
def asphalt(tile, name):
    pile = paving(tile, 3.4, 16.0, 1.9)
    p = [pile.local[..., c] for c in range(3)]
    level = tile.noise("roller", 250, 3000, 2.4) * 1.1 + tile.noise("wave", 40, 260, 2) * 0.16
    top = 0.12 * tile.noise("crown", 3, 20, 0.8)
    stone = np.minimum(pile.h, top) * 0.85 + pile.h * 0.15 + 0.05 * solid_noise(*p, 1.6, 3, 3)
    # mastic: bitumen, filler and sand, with voids where the mat never quite closed
    mastic = -1.15 + 0.28 * tile.noise("mastic", 1.6, 6, 0.5) + 0.22 * tile.noise("mastic2", 6, 40, 1.4)
    void = smooth(1.05, 1.9, tile.noise("void", 3.5, 14, 0.9))
    mastic -= 2.2 * void
    bare = smooth(-0.12, 0.12, stone - mastic)
    h = np.maximum(stone, mastic)

    rock, _ = rock_colour(tile, pile, ROAD, 71, spread=0.2)
    aged = tile.noise("aged", 80, 2500, 1.9)
    binder = rgb("4b4946") * np.exp(0.12 * aged + 0.10 * tile.noise("film", 2, 9, 0.6))[..., None]
    # traffic strips the film from the tops first
    worn = bare * smooth(-0.9, 0.1, stone + 0.18 * tile.noise("wear", 5, 120, 1.4))
    colour = mix(binder, rock, worn * 0.88)
    colour = mix(colour, rgb("1f1e1d"), np.clip(0.75 * void, 0, 0.9))
    grit = smooth(0.1, 1.4, tile.cavity(h, 5) + 0.35 * tile.noise("grit", 40, 1200, 1.8))
    colour = mix(colour, rgb("8b8071"), 0.30 * grit * (1 - void))
    n = 16
    rng = tile.rng("oil")
    ox, oy = scatter(tile, rng, n)
    oil = smooth(1.25, 0.2, tile.warp(spots(tile, ox, oy, power_radii(rng, n, 9, 55, 1.8), rng, wobble=0.25), 5 * tile.noise("ow", 10, 60, 1.5), 5 * tile.noise("ov", 10, 60, 1.5)))
    colour = colour * (1 - 0.35 * oil)[..., None]
    rough = 0.86 - 0.10 * worn + 0.05 * grit - 0.22 * oil + 0.03 * aged
    return write(name, tile, np.clip(colour, 0.015, 0.6), h + level, np.clip(rough, 0.45, 0.97), reach=16, res=2048)


@detail("asphalt_fine", 300, scale=2)
def asphalt_fine(tile, name):
    rng = tile.rng("sand")
    count = 90000
    r = np.clip(np.exp(rng.normal(np.log(0.5), 0.4, count)), 0.2, 1.4)
    pile = Pile(tile, base=-3.0).lay("sand", r, soft=0.2, level=-r * 0.6 - rng.exponential(0.25, count), flat=(0.6, 0.95), tilt=40, faces=9)
    h = np.maximum(pile.h, -0.75 + 0.1 * tile.noise("film", 0.8, 4, 0.5))
    gain = 1 + pile.pick(rng.normal(0.02, 0.16, count)) - 0.22 * smooth(-0.35, -0.75, h)
    return write_detail(name, tile, h * 0.75, np.clip(gain, 0.5, 1.6), pile.pick(rng.normal(0, 0.05, count)))


# ---------------------------------------------------------------- roofing

@detail("granules", 250, scale=2)
def granules(tile, name):
    """Crushed slate flakes bedded in bitumen."""
    rng = tile.rng("slate")
    count = 95000
    r = np.clip(np.exp(rng.normal(np.log(0.62), 0.3, count)), 0.25, 1.3)
    pile = Pile(tile, base=-2.0).lay("slate", r, soft=0.08, level=-r * 0.35 - rng.exponential(0.22, count), flat=(0.3, 0.6), cut=(0.5, 0.95), tilt=16, faces=10)
    h = np.maximum(pile.h, -0.8)
    tone = rng.normal(0.02, 0.17, count) + 0.28 * (rng.random(count) < 0.05)
    gain = np.where(h <= -0.79, 0.35, 1 + pile.pick(tone))
    return write_detail(name, tile, h * 0.8, gain, pile.pick(rng.normal(0, 0.09, count)))


@surface("bitumen_mineral")
def bitumen_mineral(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    # one-metre rolls, each lapped over the one below, with a torch bead squeezed out along the edge
    wander = tile.noise("lap", 60, 1200, 2.0, stretch=6) * 2.2
    v = (y + wander) % 1000.0
    below = 1000 - v
    bead_w = 7 + 4.5 * tile.noise("bead", 14, 220, 1.5, stretch=2)
    bead = smooth(np.maximum(bead_w, 1) + 2.0, np.maximum(bead_w, 1) - 1.5, below)
    lapped = smooth(130, 95, v)
    h = 4.0 * smooth(0, 3.0, v) * (1 - v / 1000) + tile.noise("bow", 200, 1800, 2.4) * 1.6 + tile.noise("ripple", 40, 300, 2.0, stretch=2, angle=90) * 0.35
    # blisters
    n = 5
    bx, by = scatter(tile, rng, n)
    blister = spots(tile, bx, by, rng.uniform(40, 110, n), rng, squash=1.5, wobble=0.2)
    h += 4.5 * np.clip(1 - blister ** 2, 0, 1) ** 1.5
    h += bead * (1.6 + 0.5 * tile.noise("melt", 5, 40, 1.4))
    fleck = tile.noise("fleck", 2, 5, 0.2)
    h += 0.16 * fleck * (1 - bead)
    # where boots and hail have shed the granules
    shed = smooth(1.35, 2.3, tile.noise("shed", 4, 260, 1.5) + 0.35 * tile.noise("tread", 100, 1500, 1.8))
    h -= 0.7 * shed
    mask = np.clip(bead + 0.85 * shed, 0, 1)

    mineral = rgb("73736f") * np.exp((0.035 * np.where(y % 2000 > 1000, 1, -1)) + 0.05 * tile.noise("batch", 200, 1200, 1.8) + 0.10 * fleck + 0.045 * tile.noise("mix", 5, 60, 1.0))[..., None]
    mineral = mineral * (1 - 0.06 * lapped)[..., None]
    colour = mix(mineral, rgb("2b2927") * np.exp(0.2 * tile.noise("bit", 3, 30, 1))[..., None], mask * 0.9)
    # stray granules pressed in the bead
    stray = (tile.noise("stray", 2, 4, 0) > 1.25) * bead
    colour = mix(colour, rgb("73736f"), stray * 0.8)
    pond = smooth(0.2, 1.6, -tile.noise("bow", 200, 1800, 2.4) + 0.3 * tile.noise("silt", 20, 400, 1.7))
    silt = np.clip(0.55 * pond + 0.7 * np.exp(-((v - 6) / 14) ** 2) * smooth(-0.8, 1, tile.noise("ledge", 20, 300, 1.4)), 0, 0.85)
    colour = mix(colour, rgb("85807a"), silt * 0.42 * (1 - 0.6 * bead))
    rough = np.where(mask > 0.5, 0.52, 0.93) + 0.1 * silt * mask
    return write(name, tile, np.clip(colour, 0.02, 0.7), h, rough, reach=25)


@detail("membrane", 250, scale=2)
def membrane_detail(tile, name):
    """Calendered PVC: a shallow embossed pebble, dust held between the pebbles, fine scuffs."""
    f1, f2, _ = tile.worley("emboss", 1.9, 0.85)
    h = 0.075 * smooth(0.0, 1.0, f2 - f1) + 0.012 * tile.noise("skin", 0.5, 3, 0.6)
    h, _, _ = drag(tile, "scuff", h, 130, (0.3, 0.9), (8, 90), (200, 4000), (0.3, 0.8), 0.0, 0.004, base=tile.blur(h, 1.5) - 0.02)
    x, y = tile.grid()
    p = tile.size / 28
    near = lambda a: np.abs((a + p / 2) % p - p / 2)
    # the polyester scrim shows through as a square net
    net = np.maximum(np.exp(-(near(x + 0.5 * tile.noise("sx", 20, 200, 2)) / 0.9) ** 2), np.exp(-(near(y + 0.5 * tile.noise("sy", 20, 200, 2)) / 0.9) ** 2))
    h += 0.045 * net
    dust = np.clip(smooth(0.6, 0.0, f2 - f1) + 0.9 * (1 - net) * smooth(-0.6, 1.4, tile.noise("held", 8, 120, 1.5)) - 0.3, 0, 1.4)
    return write_detail(name, tile, h, 1 - 0.075 * dust + 0.012 * tile.noise("tone", 2, 40, 1.2), 0.07 * dust)


@surface("membrane_white")
def membrane_white(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    v = (y + tile.noise("snap", 200, 3000, 2.2, stretch=5) * 2.0) % 1500.0
    relief = tile.noise("deck", 600, 3000, 2.8)
    h = relief * 2.2 + tile.noise("wrinkle", 60, 420, 2.2, stretch=3, angle=0) * 0.35
    # the insulation boards below print through, and so do the fixing plates along each lap
    board = np.abs((x + 180) % 1200 - 600)
    h -= 0.5 * np.exp(-((600 - board) / 14) ** 2) * smooth(-0.8, 0.8, tile.noise("print", 200, 1500, 1.6))
    fx = np.arange(0, 3000, 250.0)
    px, py = np.r_[fx, fx + 60] + rng.normal(0, 5, 24), tile.size - (np.r_[fx * 0, fx * 0 + 1500] + 72 + rng.normal(0, 4, 24))
    plate = spots(tile, px, py, np.full(24, 24.0), rng, wobble=0.0)
    h += 0.9 * smooth(1.25, 0.85, plate)
    # upper sheet edge: 1.5 mm step, welded track 40 mm wide, bead of melt at the cut edge
    edge = smooth(0, 1.6, v)
    h += 1.5 * edge * (1 - v / 1500)
    track = smooth(3, 7, v) * smooth(47, 43, v)
    h -= track * (0.18 + 0.05 * np.sin(x / 9.0 * 2 * np.pi / 2) * smooth(0, 1.5, tile.noise("chatter", 100, 900, 1.5)))
    melt = np.exp(-((v + 1.2) % 1500 / 2.2) ** 2) + np.exp(-((v - 1500) / 2.2) ** 2)
    h += melt * 0.5 * smooth(-1, 1, tile.noise("melt", 6, 90, 1.3))

    # rain stands in the low spots and leaves a line of silt each time it stops shrinking
    level = -relief + 0.035 * tile.noise("shore", 25, 240, 2.2)
    silt = tile.zeros()
    for depth, weight in ((0.85, 0.75), (1.12, 0.35), (1.5, 0.25)):
        silt += weight * np.exp(-((level - depth) / 0.035) ** 2) * smooth(-1.2, 1.0, tile.noise(f"tide{depth}", 60, 700, 1.6))
        silt += 0.13 * smooth(depth - 0.05, depth + 0.5, level) * (1 + 0.5 * tile.noise("film", 4, 90, 1.2))
    below = 1500 - v
    against = (np.exp(-below / 7.0) + 0.42 * np.exp(-below / 85.0)) * smooth(-0.9, 1.2, tile.noise("against", 30, 700, 1.6))
    grime = 0.42 * rank(tile.noise("grime", 60, 900, 1.6)) + 0.12 * tile.noise("mottle", 3, 70, 1.1)
    dirt = np.clip(0.6 * silt + 0.65 * against + grime, 0, 0.85)
    colour = rgb("dfdeda") * (1 + 0.012 * tile.noise("sheet", 300, 3000, 2) + 0.012 * np.where(y % 3000 > 1500, 1, -1))[..., None]
    colour = mix(colour, rgb("87827a"), dirt * 0.64)
    colour = mix(colour, rgb("b9b2a4"), 0.25 * track)
    m = 260
    cx, cy = scatter(tile, rng, m)
    crumb = smooth(1.05, 0.9, spots(tile, cx, cy, power_radii(rng, m, 1.0, 6, 2.6), rng, squash=rng.uniform(1, 2.5, m), wobble=0.3))
    colour = mix(colour, rgb("4f473b"), 0.75 * crumb)
    rough = 0.50 + 0.30 * dirt - 0.10 * track + 0.03 * tile.noise("sheen", 100, 900, 1.8)
    return write(name, tile, np.clip(colour, 0.05, 0.8), h, np.clip(rough, 0.3, 0.92), reach=25)
