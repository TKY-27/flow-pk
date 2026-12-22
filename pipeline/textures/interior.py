"""Rooms, glass, cloth, plastic and ground."""
import numpy as np

from .core import mix, rank, rgb, smooth, solid_noise, write, write_detail
from .events import drag, power_radii, scatter, spots, weep
from .registry import detail, surface
from .stones import Pile


@detail("roller", 300, scale=2)
def roller_detail(tile, name):
    """Lambswool-roller stipple: emulsion pulled into soft peaks that slump before they set."""
    peak = tile.noise("peak", 1.6, 5.5, 0.6)
    h = 0.045 * np.maximum(peak, -0.8) + 0.03 * tile.noise("coat", 6, 40, 1.8)
    return write_detail(name, tile, h, 1 + 0.008 * peak, 0.01 * peak)


@surface("plasterboard")
def plasterboard(tile, name):
    x, _ = tile.grid()
    rng = tile.rng("main")
    # taped joints every 1.2 m: a hand-wide swell of filler that only raking light finds
    d = np.minimum(x % 1200, 1200 - x % 1200)
    h = 0.35 * np.exp(-(d / 95) ** 2) + tile.noise("board", 250, 2400, 2.5) * 0.28 + tile.noise("sanding", 30, 160, 1.8) * np.exp(-(d / 120) ** 2) * 0.05
    marks, sid, _ = drag(tile, "scuff", tile.zeros(), 26, (1.5, 9), (30, 280), (300, 3000), 1.0, 0.0, 0.0, heading=(0, 20), base=tile.zeros() + 1)
    scuff = tile.blur(marks, 0.8) * smooth(-0.2, 1.6, tile.noise("rub", 2, 40, 1.0))
    hands = smooth(0.8, 2.4, tile.noise("hands", 30, 500, 1.8))
    colour = rgb("e0ded8") * (1 + 0.008 * tile.noise("lap", 60, 900, 1.8))[..., None]
    colour = mix(colour, rgb("6d6963"), np.clip(0.30 * scuff + 0.07 * hands, 0, 0.6))
    return write(name, tile, np.clip(colour, 0.05, 0.78), h, 0.82 - 0.12 * hands, reach=15)


@surface("ceiling_tile", scale=2)
def ceiling_tile(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    u, v = np.abs(x % 600 - 300), np.abs(y % 600 - 300)
    who = (y > 600) * 2 + (x > 600)
    side = 300 - np.maximum(u, v)
    bar = side < 7.5
    # mineral wool: worm-track fissures and needle holes
    fissure = smooth(1.25, 1.5, tile.noise("fissure", 2.4, 13, 0.9, stretch=2.0) + 0.35 * tile.noise("dens", 20, 200, 1.4))
    n = 26000
    px, py = scatter(tile, rng, n)
    pin = smooth(1.1, 0.6, spots(tile, px, py, rng.uniform(0.45, 0.95, n), rng))
    sag = rng.uniform(0.4, 2.4, 4)[who] * (1 - (u / 300) ** 2) * (1 - (v / 300) ** 2)
    felt = tile.noise("felt", 1.2, 6, 0.5)
    panel = 7.0 + sag * -1 - 1.6 * fissure - 1.8 * pin + 0.10 * felt
    h = np.where(bar, 8.0 + 0.4 * smooth(7.5, 6.0, side), panel)
    colour = rgb("dedcd4") * np.exp(rng.normal(0, 0.018, 4)[who] + 0.012 * felt)[..., None]
    colour = mix(colour, rgb("5e5a52"), np.clip(0.55 * fissure + 0.7 * pin, 0, 0.85))
    leak = tile.warp(spots(tile, [880], [330], [120], rng, wobble=0.25), 14 * tile.noise("lx", 20, 200, 1.6), 14 * tile.noise("ly", 20, 200, 1.6))
    colour = mix(colour, rgb("a58a5e"), 0.45 * np.exp(-((leak - 1) / 0.05) ** 2) + 0.12 * smooth(1.0, 0.9, leak))
    colour = np.where(bar[..., None], rgb("e2e2de") * 0.97, colour)
    colour = mix(colour, rgb("2f2c28"), 0.8 * np.exp(-((side - 7.6) / 0.5) ** 2))
    return write(name, tile, np.clip(colour, 0.03, 0.78), h, np.where(bar, 0.38, 0.92), reach=10, res=1024)


@surface("carpet_office", scale=4)
def carpet_office(tile, name):
    """Loop-pile tiles, quarter-turned: tufts on a 2.6 mm gauge, each loop leaning its own way."""
    x, y = tile.grid()
    rng = tile.rng("main")
    ix, iy = np.minimum((x // 500).astype(int), 1), np.minimum((y // 500).astype(int), 1)
    turn = (ix + iy) % 2 == 1
    u, v = np.where(turn, y, x), np.where(turn, x, y)
    gauge, pitch = 500 / 190, 500 / 150
    row = (u // gauge).astype(int)
    shift = rng.uniform(0, 1, 512)[row % 512] + 0.10 * tile.noise("pull", 6, 60, 1.4)
    c = np.floor(v / pitch + shift).astype(int)
    a, b = (u / gauge) % 1 - 0.5, (v / pitch + shift) % 1 - 0.5
    key = (row * 7919 + c * 104729) % 65536
    r = lambda k: np.random.default_rng([tile.seed, k]).normal(0, 1, 65536).astype(np.float32)[key]
    a = a + 0.10 * r(1)
    loop = np.sqrt(np.clip(1 - (a / 0.62) ** 2 - (b / 0.60) ** 2, 0, 1))
    ply = 0.5 + 0.5 * np.sin((b * 1.0 + a * 0.55) * 2 * np.pi * 3.2)
    crush = smooth(-0.4, 1.8, tile.noise("crush", 60, 700, 1.8))
    h = loop * (2.5 + 0.35 * r(2) - 0.7 * crush) + 0.14 * ply * loop
    yarn = np.random.default_rng([tile.seed, 3]).choice(4, 65536, p=(0.42, 0.3, 0.2, 0.08))[key]
    colour = np.stack([rgb("5d6469"), rgb("4a5157"), rgb("747a7c"), rgb("8b8d88")])[yarn] * np.exp(0.10 * r(4))[..., None]
    colour = colour * (0.50 + 0.50 * loop + 0.10 * (ply - 0.5))[..., None]
    lint = smooth(1.9, 2.3, tile.noise("lint", 2, 14, 0.6))
    colour = mix(colour, rgb("a39f97"), 0.5 * lint + 0.10 * crush)
    seam = np.minimum(np.minimum(x % 500, 500 - x % 500), np.minimum(y % 500, 500 - y % 500))
    h = h - 0.8 * np.exp(-(seam / 1.2) ** 2)
    return write(name, tile, np.clip(colour, 0.02, 0.5), h, 0.95, reach=6, res=1024)


@surface("rubber_floor", scale=2)
def rubber_floor(tile, name):
    x, y = tile.grid()
    p = tile.size / 30
    d = np.hypot((x % p) - p / 2, (y % p) - p / 2)
    stud = smooth(13.4, 12.2, d)
    hollow = smooth(12.5, 14, d)
    h = 0.75 * stud + 0.03 * tile.noise("mould", 2, 30, 1.4)
    walk = rank(tile.noise("walk", 60, 1000, 1.9))
    polish = stud * smooth(0.2, 0.9, walk)
    dirt = hollow * (0.35 + 0.5 * walk) + 0.7 * np.exp(-((d - 13.4) / 0.9) ** 2)
    s, sid, _ = drag(tile, "scuff", tile.zeros(), 60, (0.6, 4), (15, 160), (200, 3000), 1.0, 0.0, 0.0, base=tile.zeros() + 1)
    scuff = s * stud * smooth(-0.3, 1.2, tile.noise("rub", 2, 20, 0.8))
    colour = rgb("3b3d3f") * np.exp(0.05 * tile.noise("marl", 3, 30, 1.0))[..., None]
    colour = mix(colour, rgb("7d766b"), np.clip(0.42 * dirt + 0.22 * scuff + 0.05 * tile.noise("dust", 4, 90, 1.2), 0, 0.7))
    return write(name, tile, np.clip(colour, 0.02, 0.4), h, np.clip(0.72 - 0.2 * polish + 0.18 * dirt, 0.4, 0.95), reach=8, res=1024)


def soiled_glass(tile, name, colour, dirt_amount, wave, prints=0):
    """Glass is only visible by what is on it: rain rings, run marks, a wiped arc, fingers."""
    rng = tile.rng("main")
    n = 2600
    x, y = scatter(tile, rng, n)
    drop = spots(tile, x, y, power_radii(rng, n, 0.7, 6, 2.3), rng, wobble=0.10)
    ring = np.exp(-((drop - 0.93) / 0.09) ** 2) * 0.8 + 0.2 * smooth(1, 0.9, drop)
    run = weep(tile, "run", tile.zeros(), 700, (100, 900), 1.8, 240)
    film = rank(tile.noise("film", 60, 1500, 1.9))
    dirt = np.clip((0.30 * ring + 0.45 * run + 0.35 * film ** 2 + 0.04 * tile.noise("mist", 2, 20, 0.8)) * dirt_amount, 0, 1)
    if prints:
        fx, fy = scatter(tile, rng, prints)
        rho = spots(tile, fx, fy, rng.uniform(6, 9, prints), rng, squash=1.4, wobble=0.08)
        f1, f2, _ = tile.worley("ridge", 1.1, 0.4, 5)
        dirt = np.clip(dirt + 0.35 * smooth(1, 0.7, rho) * smooth(0.1, 0.5, f2 - f1), 0, 1)
    albedo = mix(colour, rgb("a59d90"), 0.55 * dirt)
    h = tile.noise("roll", 250, tile.size, 3.0) * wave
    return write(name, tile, np.clip(albedo, 0.01, 0.8), h, np.clip(0.03 + 0.42 * dirt, 0.03, 0.8), reach=5)


@surface("glass_facade")
def glass_facade(tile, name):
    return soiled_glass(tile, name, rgb("1c2a35"), 0.28, 0.12)


@surface("glass_clear")
def glass_clear(tile, name):
    return soiled_glass(tile, name, rgb("2a302e"), 0.42, 0.04, prints=34)


@surface("solar_glass")
def solar_glass(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    p = tile.size / 6
    ix, iy = np.minimum((x // p).astype(int), 5), np.minimum((y // p).astype(int), 5)
    who = iy * 6 + ix
    u, v = np.abs(x - (ix + 0.5) * p), np.abs(y - (iy + 0.5) * p)
    # pseudo-square monocrystalline wafers, three busbars, hair-fine fingers below the texel size
    cell = (np.maximum(u, v) < 81.4) & (u + v < 154)
    bus = np.minimum(np.abs(u - 52), u) < 0.75
    colour = rgb("171d2e") * np.exp(rng.normal(0, 0.10, 36)[who])[..., None]
    colour = mix(colour, rgb("353b4a"), 0.10 + 0.03 * np.sin(y / 1.9 * 2 * np.pi))
    colour = np.where((cell & bus)[..., None], rgb("a9adb2"), colour)
    colour = np.where(cell[..., None], colour, rgb("b9bcbe"))
    dust = 0.16 + 0.10 * rank(tile.noise("dust", 40, 1000, 1.8)) + 0.22 * weep(tile, "run", tile.zeros(), 500, (100, 900), 2.2, 200)
    colour = mix(colour, rgb("a99f8f"), 0.28 * dust)
    return write(name, tile, np.clip(colour, 0.01, 0.7), tile.noise("wave", 100, 1000, 2.6) * 0.03, 0.09 + 0.4 * dust, reach=5)


def weave(tile, warp_n, weft_n, basket=1, slub=0.12):
    """Plain weave: height, thread id across, thread id along, and whether the warp thread is on top."""
    x, y = tile.grid()
    a, b = x / tile.size * warp_n, y / tile.size * weft_n
    a, b = a + slub * tile.noise("wx", 3, 40, 1.4), b + slub * tile.noise("wy", 3, 40, 1.4)
    i, j = np.floor(a).astype(int) % warp_n, np.floor(b).astype(int) % weft_n
    fa, fb = a % 1 - 0.5, b % 1 - 0.5
    over = ((i // basket) + (j // basket)) % 2 == 0
    dia = tile.size / warp_n
    warp_h = np.sqrt(np.clip(1 - (fa / 0.52) ** 2, 0, 1)) * (0.55 + 0.45 * np.cos(np.pi * fb) * np.where(over, 1, -1))
    weft_h = np.sqrt(np.clip(1 - (fb / 0.52) ** 2, 0, 1)) * (0.55 + 0.45 * np.cos(np.pi * fa) * np.where(over, -1, 1))
    top = warp_h > weft_h
    twist = 0.5 + 0.5 * np.sin(np.where(top, fb * 1.5 + fa, fa * 1.5 + fb) * 2 * np.pi * 2)
    return np.maximum(warp_h, weft_h) * dia * 0.42 + 0.03 * dia * twist, i, j, top


@detail("canvas", 100, scale=4)
def canvas_detail(tile, name):
    h, i, j, top = weave(tile, 180, 150)
    rng = tile.rng("thread")
    tone = np.where(top, rng.normal(0, 0.05, 180)[i], rng.normal(0, 0.05, 150)[j])
    deep = np.clip(h / h.max(), 0, 1)
    return write_detail(name, tile, h, (0.68 + 0.42 * deep) * np.exp(tone), 0.05 * (1 - deep))


def cloth(tile, name, ground, stripe=None, folds=0.0, soil=1.0):
    x, _ = tile.grid()
    band = tile.zeros()
    if stripe is not None:
        p = 250.0
        d = np.abs((x + 0.7 * tile.noise("bleed", 2, 40, 1.2)) % p - p / 2)
        band = smooth(62.9, 62.1, d)
    slub = tile.noise("slub", 2, 60, 0.8, stretch=30) + tile.noise("slub2", 2, 60, 0.8, stretch=30, angle=90)
    fade = tile.noise("fade", 100, 1000, 2.0)
    colour = ground if stripe is None else mix(ground, stripe, band)
    colour = np.broadcast_to(colour, (tile.n, tile.n, 3)) * np.exp(0.018 * slub + 0.02 * fade)[..., None]
    water = weep(tile, "run", tile.zeros(), 500, (100, 900), 3, 260)
    dirt = np.clip(0.20 * rank(tile.noise("dirt", 40, 1000, 1.8)) + 0.25 * water, 0, 0.6) * soil
    colour = mix(colour, rgb("877d6c"), dirt * 0.5)
    h = tile.noise("slack", 120, 1000, 2.5) * 1.2 + 0.02 * slub + folds * tile.noise("crease", 20, 300, 2.2, stretch=3, angle=65)
    return write(name, tile, np.clip(colour, 0.02, 0.78), h, 0.88, reach=20)


@surface("fabric_awning")
def fabric_awning(tile, name):
    """Neutral, because the hue comes from COLOR_0.b."""
    return cloth(tile, name, rgb("dcdad3"))


@surface("fabric_awning@stripe_green")
def awning_green(tile, name):
    return cloth(tile, name, rgb("e0dacb"), rgb("4f6b57"))


@surface("fabric_awning@stripe_blue")
def awning_blue(tile, name):
    return cloth(tile, name, rgb("e0dacb"), rgb("456480"))


@surface("fabric_awning@sheet")
def laundry_sheet(tile, name):
    """Cotton off the line: pegged, creased where it was folded, no dirt."""
    return cloth(tile, name, rgb("e2e1dc"), folds=1.1, soil=0.15)


@detail("moulded", 150, scale=2)
def moulded_detail(tile, name):
    """Spark-eroded mould grain, UV chalking and light scratches."""
    grain = tile.noise("grain", 0.45, 1.8, 0.3)
    s, sid, _ = drag(tile, "scratch", tile.zeros(), 160, (0.12, 0.5), (4, 80), (200, 4000), 1.0, 0.0, 0.002, base=tile.zeros() - 0.015)
    mark = tile.blur((sid >= 0).astype(np.float32), 0.15)
    return write_detail(name, tile, 0.016 * grain + s, 1 + 0.012 * grain - 0.05 * mark, 0.02 * grain + 0.05 * mark)


@surface("plastic_white")
def plastic_white(tile, name):
    h = tile.noise("sink", 60, 1000, 2.6) * 0.18
    run = weep(tile, "run", h, 130, (60, 900), 3.0, 500)
    film = rank(tile.noise("film", 60, 1000, 1.8))
    yellow = 0.45 + 0.10 * tile.noise("uv", 40, 400, 1.6)  # a housing yellows as a whole, not in patches
    colour = mix(rgb("dfdfd9"), rgb("dad5c4"), 0.7 * yellow)
    dirt = np.clip(0.26 * run + 0.22 * film + 0.04 * tile.noise("spots", 2, 20, 0.8), 0, 0.7)
    colour = mix(colour, rgb("7b7365"), dirt * 0.6)
    return write(name, tile, np.clip(colour, 0.05, 0.78), h, 0.46 + 0.25 * dirt + 0.04 * yellow, reach=10)


@surface("soil", scale=2)
def soil(tile, name):
    """Planter soil: crumbs of every size on a rough bed, bark mulch and grit, crusted where rain has beaten it."""
    rng = tile.rng("main")
    bed = tile.noise("bed", 60, 900, 2.2) * 6 + tile.noise("bedfine", 8, 60, 1.8) * 1.8
    pile = Pile(tile)
    pile.h[:] = bed - bed.min()
    area = tile.size ** 2
    for k, (r, cover) in enumerate(((9.0, 0.16), (4.2, 0.5), (1.9, 0.9), (1.0, 0.7))):
        n = int(cover * area / (np.pi * r * r))
        pile.lay(f"crumb{k}", r * np.exp(rng.normal(0, 0.3, n)), soft=0.35, sink=0.35, slide=0.3, faces=9, flat=(0.6, 1.0), tilt=50)
    first_bark = len(pile.radius)
    pile.lay("bark", rng.uniform(6, 14, 420), soft=0.08, sink=0.12, slide=0.3, faces=8, flat=(0.10, 0.2), long=(1.6, 4.5), tilt=14)
    first_grit = len(pile.radius)
    pile.lay("grit", rng.uniform(1.2, 4.5, 900), soft=0.3, sink=0.4, slide=0.3)
    n = len(pile.radius)
    p = [pile.local[..., c] + pile.pick(rng.uniform(0, 4000, n)) for c in range(3)]
    fine = solid_noise(*p, 2.2, 4, 81)
    kind = np.searchsorted([first_bark, first_grit], np.arange(n), side="right")
    body = np.stack([rgb("5b4c3e"), rgb("66503d"), rgb("9d9485")])[kind] * np.exp(rng.normal(0, [0.16, 0.25, 0.2], (n, 3))[np.arange(n), kind])[:, None]
    colour = pile.pick(body, rgb("4a3d32")) * np.exp(0.28 * fine)[..., None]
    h = pile.h + 0.55 * fine * pile.pick(np.where(kind == 0, 1.0, 0.4), 1.0)
    dry = smooth(-0.6, 1.6, tile.noise("dry", 60, 900, 1.8) - 0.12 * tile.cavity(h, 12))
    colour = mix(colour, rgb("8f8374"), 0.45 * dry)
    crust = smooth(0.8, 1.8, tile.noise("crust", 80, 900, 1.8))
    h = mix(h, tile.blur(h, 3), crust * 0.7)
    return write(name, tile, np.clip(colour, 0.02, 0.5), h, 0.94, reach=22, res=1024)
