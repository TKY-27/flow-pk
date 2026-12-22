"""Oak joinery, weathered decking and formwork plywood, all cut from the same growing log."""
import numpy as np

from .core import mix, rank, rgb, smooth, write, write_detail
from .events import power_radii, scatter, spots, timber, weep
from .registry import detail, surface


def boards(tile, rows, key, min_piece=600):
    """Rows of boards along x with one random butt joint each: along, across, id, distance to edge, distance to butt."""
    x, y = tile.grid()
    rng = tile.rng(key)
    width = tile.size / rows
    row = np.minimum((y // width).astype(int), rows - 1)
    cut = rng.uniform(0, tile.size, rows)
    along = (x - cut[row]) % tile.size
    across = y - (row + 0.5) * width
    butt = np.minimum(along, tile.size - along)
    return along, across, row, width / 2 - np.abs(across), butt, width


@detail("wood_grain", 200, scale=2)
def wood_detail(tile, name):
    """Open pores and fibre, along x."""
    fibre = tile.noise("fibre", 0.35, 3, 0.7, stretch=25)
    rng = tile.rng("pore")
    x, y = scatter(tile, rng, 9000, density=smooth(-0.6, 1.2, tile.noise("ringband", 3, 14, 1.0, stretch=60)))
    pore = smooth(1.0, 0.2, spots(tile, x, y, rng.uniform(0.10, 0.24, 9000), rng, squash=rng.uniform(6, 22, 9000), angle=0.0, wobble=0.1))
    h = 0.02 * fibre - 0.09 * pore
    return write_detail(name, tile, h, 1 + 0.03 * fibre - 0.30 * pore, 0.12 * pore)


@surface("timber_oak")
def timber_oak(tile, name):
    along, across, who, side, butt, width = boards(tile, 12, "staves")
    rng = tile.rng("main")
    late, knot, phase = timber(tile, "oak", along, across, who, 12, width, ring=(1.6, 3.4), knots=1, knot_mm=(3, 8), pith=(20, 160))
    fibre = tile.noise("fibre", 2, 26, 1.0, stretch=22)
    ray = smooth(1.6, 2.2, tile.noise("ray", 3, 30, 1.0, stretch=2.2, angle=78)) * (rng.random(12) < 0.4)[who]
    tone = rng.normal(0, 0.09, 12)[who]
    colour = mix(rgb("c9a981"), rgb("a5835a"), np.clip(late * 0.85 + 0.09 * fibre, 0, 1)) * np.exp(tone + 0.05 * tile.noise("cast", 100, 900, 1.8, stretch=4))[..., None]
    colour = mix(colour, rgb("dcc49d"), 0.35 * ray)
    colour = mix(colour, rgb("5d402a"), (0.45 + 0.4 * late) * knot)
    gap = np.exp(-(np.minimum(side, butt) / 0.8) ** 2)
    colour = mix(colour, rgb("3c2a1c"), 0.55 * gap)
    wear = rank(tile.noise("wear", 60, 1200, 1.8))
    h = -0.03 * late - 0.25 * gap + 0.012 * fibre + rng.normal(0, 0.03, 12)[who]
    rough = 0.42 + 0.14 * wear + 0.06 * late + 0.2 * gap
    return write(name, tile, np.clip(colour, 0.03, 0.7), h, rough, reach=8)


@surface("timber_deck", scale=2)
def timber_deck(tile, name):
    along, across, who, side, butt, width = boards(tile, 14, "deck")
    rng = tile.rng("main")
    late, knot, _ = timber(tile, "pine", along, across, who, 14, width, ring=(2.4, 6.0), knots=3, knot_mm=(7, 19), pith=(10, 90))
    fibre = tile.noise("fibre", 1.6, 22, 0.9, stretch=26)
    # sun and rain eat the early wood, late wood stands proud, drying opens checks along the fibre
    check = smooth(1.75, 2.25, tile.noise("check", 2.2, 14, 0.8, stretch=45) + 0.45 * tile.noise("checked", 60, 900, 1.6, stretch=4))
    face = 0.55 * late + 0.06 * fibre - 1.6 * check + 0.35 * knot
    cup = rng.normal(0, 1.0, 14)[who] * (2 * across / width) ** 2 + rng.normal(0, 0.7, 14)[who]
    gap = np.minimum(side - 3.2, butt - 2.0) + 0.35 * tile.noise("edge", 8, 120, 1.4)
    r = 3.5
    t = np.clip(1 - gap / r, 0, 1)
    top = face + cup - r * (1 - np.sqrt(np.clip(1 - t * t, 0, 1)))
    solid = smooth(-0.3, 0.5, gap)
    h = np.where(gap > 0, top, -16.0)
    # screws at the joists, 500 mm apart, two to a board
    jx = np.repeat(np.arange(4) * 500.0 + 250, 28)
    jy = np.tile(np.r_[(np.arange(14) + 0.22) * width, (np.arange(14) + 0.78) * width], 4)
    n = len(jx)
    screw = spots(tile, jx + rng.normal(0, 3, n), tile.size - jy + rng.normal(0, 2, n), np.full(n, 4.2), rng, wobble=0.0)
    head = smooth(1.05, 0.95, screw)
    h = h - 1.1 * smooth(1.3, 0.95, screw) * solid
    silver = mix(rgb("a49d92"), rgb("857d72"), np.clip(0.55 * late + 0.10 * fibre + 0.3, 0, 1)) * np.exp(rng.normal(0, 0.10, 14)[who])[..., None]
    brown = mix(rgb("a07f5b"), rgb("6e5237"), np.clip(late, 0, 1))
    colour = mix(silver, brown, 0.45 * smooth(0.2, 2.0, tile.noise("worn", 40, 700, 1.6, stretch=3)))
    colour = mix(colour, rgb("4d4238"), np.clip((0.35 + 0.35 * late) * knot + 0.8 * check, 0, 0.9))
    colour = mix(colour, rgb("5c574a"), 0.30 * rank(tile.noise("algae", 50, 1200, 1.8)) + 0.45 * np.exp(-np.maximum(gap, 0) / 5))
    colour = mix(colour, rgb("7d7a76"), 0.85 * head)
    colour = mix(rgb("1c1915"), colour, solid)
    rough = 0.86 - 0.4 * head + 0.04 * fibre * 0.3
    return write(name, tile, np.clip(colour, 0.01, 0.6), h, np.clip(rough, 0.35, 0.97), 0.8 * head * solid, reach=22, res=1024)


@surface("plywood_form", scale=1)
def plywood_form(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    who = (y > 1220).astype(int)
    across = y - 610 - who * 1220
    # rotary-cut face: the knife skims the log almost along its rings, so the grain opens into wild ovals
    wx, wy = 30 * tile.noise("fx", 200, 1400, 2.4, stretch=2.5), 12 * tile.noise("fy", 120, 900, 2.2, stretch=3)
    late, knot, _ = timber(tile, "ply", x + wx, across + wy, who, 2, 1220, ring=(9, 13), knots=9, span=2440, knot_mm=(7, 20), pith=(40, 70))
    fibre = tile.noise("fibre", 3, 34, 0.9, stretch=24)
    colour = mix(rgb("cfae82"), rgb("a87b4c"), np.clip(late + 0.10 * fibre, 0, 1)) * np.exp(0.07 * tile.noise("cast", 150, 1800, 1.8, stretch=2))[..., None]
    colour = mix(colour, rgb("5b3b22"), (0.4 + 0.45 * late) * knot)
    # factory plugs over the worst knots
    n = 7
    px, py = scatter(tile, rng, n)
    plug = spots(tile, px, py, rng.uniform(19, 24, n), rng, squash=1.9, angle=0.0, wobble=0.0)
    inside = smooth(1.02, 0.98, plug)
    colour = mix(colour, mix(rgb("d6ba8f"), rgb("c09a68"), smooth(-1, 1, fibre)), inside)
    seam = np.exp(-((plug - 1) / 0.025) ** 2)
    edge = np.minimum(np.minimum(x, tile.size - x), 610 - np.abs(across))
    joint = smooth(2.2, 0.8, edge)
    # site life: cement splash, footprints of dust, form oil, screw holes
    splash = smooth(1.35, 1.75, tile.noise("splash", 5, 340, 1.5) + 0.2 * tile.noise("spatter", 3, 12, 0.5))
    m = 80
    sx, sy = scatter(tile, rng, m)
    hole = smooth(1.1, 0.8, spots(tile, sx, sy, rng.uniform(1.8, 3.4, m), rng))
    oil = rank(tile.noise("oil", 60, 1500, 1.8)) * 0.3 + 0.20 * weep(tile, "drip", tile.zeros(), 500, (100, 1500), 3, 300)
    colour = mix(colour, rgb("6b5338"), np.clip(oil, 0, 0.6))
    colour = mix(colour, rgb("a9a59b"), 0.72 * splash)
    colour = mix(colour, rgb("2c2018"), np.clip(0.6 * seam + joint + 0.9 * hole, 0, 0.92))
    h = 0.06 * late + 0.03 * fibre + 0.30 * splash - 0.35 * seam - 2.2 * joint - 1.8 * hole + tile.noise("warp", 300, 2400, 2.5) * 0.8
    rough = 0.78 - 0.18 * oil + 0.12 * splash
    return write(name, tile, np.clip(colour, 0.02, 0.7), h, np.clip(rough, 0.5, 0.95), reach=14)
