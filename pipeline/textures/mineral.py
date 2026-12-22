"""Render, limewash and concrete."""
import numpy as np

from .core import mix, rank, rgb, smooth, unit, write, write_detail
from .events import cracks, drag, power_radii, runoff, scatter, spots, timber
from .registry import detail, surface
from .stones import Pile


def sand(tile, key, lo, hi, cover, soft=0.45, proud=0.35):
    """Sand grains standing in a binder: height in mm above the binder surface."""
    rng = tile.rng(key)
    mean = (lo + hi) / 4
    count = int(cover * tile.size ** 2 / (np.pi * mean ** 2))
    r = np.clip(np.exp(rng.normal(np.log(mean), 0.35, count)), lo / 2, hi / 2)
    pile = Pile(tile, base=-1e3).lay("grains", r, soft=soft, level=rng.uniform(-1.0, proud, count) * r, faces=8, flat=(0.6, 0.95), tilt=40)
    return np.maximum(pile.h, 0), pile


@detail("sand_render", 500, scale=2)
def sand_render(tile, name):
    """Sponge-floated sand render under masonry paint."""
    cluster = tile.noise("cluster", 8, 120, 1.6)
    grains, _ = sand(tile, "sand", 0.5, 1.9, 0.75)
    h = 1.25 * grains * smooth(-1.6, 1.0, cluster)
    h += tile.noise("lumps", 2.5, 14, 1.2) * 0.07
    # grains caught under the float score short curved gouges
    h, _, _ = drag(tile, "gouge", h, 420, (0.8, 2.6), (6, 46), (60, 240), (0.5, 0.9), 0.02, (0.02, 0.09), base=tile.blur(h, 6) - 0.13)
    h, _, _ = drag(tile, "float", h, 60, (30, 90), (60, 260), (140, 420), (0.12, 0.4), 0.05, 0.0, base=tile.blur(h, 5) + 0.05)
    px, py = scatter(tile, tile.rng("void"), 1500, density=smooth(0, 1.5, -cluster))
    h -= 0.35 * np.sqrt(np.clip(1 - spots(tile, px, py, power_radii(tile.rng("voidr"), 1500, 0.35, 1.8, 2.4), tile.rng("voids"), wobble=0.3), 0, 1))
    # two coats of paint flow into the hollows and round the grains
    film = np.maximum(tile.blur(h, 0.42), tile.blur(h, 1.6) - 0.16)
    film += tile.noise("stipple", 1.2, 5, 0.6) * 0.022
    pit = np.clip(tile.blur(film, 3) - film, 0, 1)
    gain = 1 - 0.5 * np.clip(pit, 0, 0.35) + 0.012 * tile.noise("tone", 1, 30, 1.2)
    return write_detail(name, tile, film, gain, 0.12 * pit)


@surface("render_white")
def render_white(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    # the plasterer's wall: out of plane by a millimetre or two, then worked with a float in overlapping arcs
    flat = tile.noise("wall", 380, 2600, 2.4) * 1.0 + tile.noise("hand", 90, 420, 2.2) * 0.42
    h = flat + tile.noise("skim", 6, 60, 1.6) * 0.05
    h, _, _ = drag(tile, "float", h, 900, (110, 260), (220, 750), (350, 1100), (0.25, 0.7), (0.02, 0.09), (0.04, 0.2), 0.0014,
                   base=tile.blur(h, 40))
    h += tile.noise("tooth", 3, 9, 0.8) * 0.045
    # blow holes and knocks, some filled by later coats
    px, py = scatter(tile, rng, 900)
    pits = spots(tile, px, py, power_radii(rng, 900, 0.9, 6, 2.8), rng, wobble=0.2)
    h -= 0.7 * np.sqrt(np.clip(1 - pits, 0, 1)) * smooth(-0.5, 0.6, tile.noise("filled", 100, 700, 1.5))
    weak = tile.noise("weak", 40, 500, 1.6)
    d, w = cracks(tile, "hairline", 4, (150, 600), weak)
    open_ = np.exp(-(d / 0.75) ** 2) * w * smooth(-1.1, 0.4, tile.noise("healed", 60, 400, 1.6))
    h -= 0.35 * open_

    sx, sy = tile.slope(h)
    # roller laps and touch-ups: slightly different white, slightly different film
    lap, lap_id, _ = drag(tile, "roller", tile.zeros(), 130, (190, 235), (500, 1500), 60000, 0.75, 0.05, 0.25, heading=(90, 4), base=tile.zeros())
    tone = np.r_[tile.rng("coat").normal(0, 1, 130), 0][lap_id]
    coat = unit(tile.blur(tone, 7)) * 0.55 + tile.noise("cover", 60, 900, 1.8) * 0.45
    # dust lies on what faces the sky, rain wipes what faces down, damp darkens hollows
    ledge = smooth(0.0, 0.03, tile.blur(sy, 2.5) * -1)
    hollow = smooth(0.0, 0.35, tile.cavity(h, 14))
    sx0, sy0 = scatter(tile, rng, 2600, density=smooth(0.6, 1.6, tile.noise("drip", 12, 220, 1.0)))
    wash = tile.blur(runoff(tile, "wash", h, sx0, sy0, rng.uniform(150, 1300, 2600)), 2.2, 9)
    wash = np.clip(wash / np.percentile(wash, 99.5), 0, 1)
    haze = rank(tile.noise("haze", 250, 2600, 2.2))
    dirt = 0.10 * ledge + 0.16 * hollow + 0.25 * wash * (0.35 + haze) + 0.14 * haze + 0.05 * tile.noise("speck", 3, 40, 0.8)
    dirt = np.clip(dirt, 0, 0.7)
    white = mix(rgb("e3e0d9"), rgb("e0dfd9"), smooth(-1, 1, tile.noise("batch", 400, 3000, 1.5)))
    colour = white * (1 + 0.018 * coat)[..., None]
    colour = mix(colour, rgb("9b968d"), dirt * 0.56)
    colour = mix(colour, rgb("6e665b"), np.clip(open_ * 0.5, 0, 0.42))
    rough = 0.74 + 0.03 * coat + 0.16 * dirt
    return write(name, tile, np.clip(colour, 0.05, 0.80), h, rough, reach=30)


# ---------------------------------------------------------------- limewash

@detail("limewash", 500, scale=2)
def limewash_detail(tile, name):
    """Many thin brushed coats of lime over a coarse render: bristle marks, dried curds, dusting surface."""
    base, _ = sand(tile, "sand", 0.8, 3.2, 0.5)
    h = tile.blur(base, 0.8) * 0.9 + tile.noise("lumps", 4, 40, 1.8) * 0.16
    for k, turn in enumerate((78, 12, 95)):
        coat, _, _ = drag(tile, f"brush{k}", tile.zeros(), 150, (45, 90), (90, 300), (300, 1500), 1.0, (0.03, 0.07), 0.05, heading=(turn, 16), rough=0.45,
                          base=tile.zeros())
        h = tile.blur(h, 0.35) + coat * 0.8
    curd = smooth(0.9, 1.6, tile.noise("curd", 1.2, 5, 0.6))
    h += curd * 0.12 + tile.noise("chalk", 0.5, 2.5, 0.4) * 0.018
    pit = np.clip(tile.cavity(h, 3), 0, 1)
    return write_detail(name, tile, h, 1 - 0.35 * np.clip(pit, 0, 0.4) + 0.016 * tile.noise("tone", 1, 20, 1), 0.1 * pit)


@surface("render_warm")
def render_warm(tile, name):
    rng = tile.rng("main")
    # an older wall: rubble behind, hand-thrown coats, repairs, then years of brushed lime
    h = tile.noise("wall", 300, 2400, 2.6) * 2.0 + tile.noise("rubble", 120, 420, 2.4) * 0.75 + tile.noise("lump", 12, 90, 2.0) * 0.12
    h, _, _ = drag(tile, "float", h, 420, (120, 260), (180, 600), (300, 900), (0.2, 0.6), (0.03, 0.12), (0.05, 0.3), 0.002, base=tile.blur(h, 45))
    coats = tile.zeros()
    tone = tile.zeros()
    for k, turn in enumerate((85, 5, 100, 75)):
        lay_, ident, score = drag(tile, f"coat{k}", tile.zeros(), 520, (90, 150), (350, 900), (900, 5000), 1.0, 0.05, 0.06, heading=(turn, 13), rough=0.55, base=tile.zeros())
        load = np.r_[tile.rng(f"load{k}").normal(0, 1, 520), 0][ident]
        coats = tile.blur(coats, 1.5) * 0.7 + lay_
        tone = tone * 0.55 + load * 0.55 + unit(score) * 0.45
    tone = unit(tone)
    h += coats * 0.7
    # the topmost lime scales off in patches, edges a third of a millimetre high
    peel = tile.noise("peel", 14, 700, 1.75) + 0.35 * tile.noise("peelfine", 4, 30, 1.2)
    lost = smooth(1.92, 1.98, peel)
    h -= lost * (0.38 + 0.05 * tile.noise("under", 3, 12, 1))
    d, w = cracks(tile, "crack", 4, (200, 800), tile.noise("weak", 60, 500, 1.6))
    open_ = np.exp(-(d / 0.9) ** 2) * w
    h -= 0.5 * open_
    px, py = scatter(tile, rng, 500)
    h -= 0.9 * np.sqrt(np.clip(1 - spots(tile, px, py, power_radii(rng, 500, 1.2, 9, 2.7), rng, wobble=0.25), 0, 1))

    _, sy = tile.slope(h)
    haze = rank(tile.noise("haze", 200, 2600, 2.2))
    sx0, sy0 = scatter(tile, rng, 2400, density=smooth(0.5, 1.6, tile.noise("drip", 15, 260, 1.0)))
    wash = tile.blur(runoff(tile, "wash", h, sx0, sy0, rng.uniform(150, 1400, 2400)), 2.6, 12)
    wash = np.clip(wash / np.percentile(wash, 99.3), 0, 1)
    hollow = smooth(0.0, 0.6, tile.cavity(h, 16))
    ledge = smooth(0.0, 0.04, -tile.blur(sy, 2.5))
    dirt = np.clip(0.18 * hollow + 0.12 * ledge + 0.24 * wash * (0.3 + haze) + 0.14 * haze, 0, 0.75)
    lime = mix(rgb("ddd6c6"), rgb("e2dccf"), smooth(-1.2, 1.2, tile.noise("batch", 300, 3000, 1.6)))
    colour = lime * (1 + 0.032 * tone)[..., None]
    colour = mix(colour, rgb("cdbfa4") * (1 + 0.05 * tile.noise("oldcoat", 6, 200, 1.4))[..., None], lost * 0.8)
    colour = mix(colour, rgb("93866f"), dirt * 0.6)
    colour = mix(colour, rgb("6b6050"), open_ * 0.65)
    return write(name, tile, np.clip(colour, 0.05, 0.79), h, 0.86 + 0.03 * tone + 0.07 * dirt, reach=40)


# ---------------------------------------------------------------- cast concrete

@detail("cast_concrete", 400, scale=2)
def cast_detail(tile, name):
    """Form-cast skin: laitance with pinholes, and patches where it has weathered back to sand."""
    rng = tile.rng("main")
    lost = smooth(0.2, 1.5, tile.noise("lost", 10, 160, 1.7))
    grains, _ = sand(tile, "sand", 0.35, 1.7, 0.9)
    h = lost * (tile.blur(grains, 0.3) - 0.35) + tile.noise("skin", 1.5, 12, 1.6) * 0.03 + tile.noise("fine", 0.5, 2, 0.5) * 0.008
    count = 5200
    px, py = scatter(tile, rng, count, density=0.3 + smooth(0, 1.5, tile.noise("air", 20, 200, 1.5)))
    void = spots(tile, px, py, power_radii(rng, count, 0.16, 1.6, 2.7), rng, wobble=0.15, sphere=True)
    h -= void * 0.9
    tone = tile.noise("tone", 1.5, 60, 1.3)
    gain = 1 + 0.028 * tone - 0.55 * np.clip(void, 0, 0.8) + 0.05 * lost * tile.noise("grain", 0.6, 2, 0.4)
    return write_detail(name, tile, h, gain, 0.10 * lost + 0.05 * (void > 0) - 0.02 * tone)


def cast_colour(tile, base, h, rng, strength=1.0):
    """Hydration clouds, bleed streaks, lime bloom. What makes grey concrete look poured, not painted."""
    cloud = tile.noise("cloud", 60, 800, 2.0)
    fleck = tile.noise("fleck", 4, 60, 1.4)
    bleed = tile.noise("bleed", 14, 260, 1.7, stretch=5, angle=90)
    tone = 0.085 * cloud + 0.03 * fleck + 0.035 * bleed
    warm = tile.noise("warm", 200, 2500, 2)
    c = base * np.exp(strength * tone)[..., None] * (1 + 0.003 * warm[..., None] * np.array([1, 0, -1.3], np.float32))
    return c, tone


@surface("precast_white")
def precast_white(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    pw, ph = 1200.0, 1800.0
    ix, iy = (x // pw).astype(int), (y // ph).astype(int)
    who = iy * 3 + ix
    u, v = x - ix * pw, y - iy * ph
    # sheets sit a fraction of a millimetre out of plane and bow between their supports
    step, tx, ty = rng.normal(0, 0.28, 6)[who], rng.normal(0, 0.35, 6)[who], rng.normal(0, 0.35, 6)[who]
    h = step + tx * (u / pw - 0.5) + ty * (v / ph - 0.5) + tile.noise("bow", 200, 1200, 2.4) * 0.22 + tile.noise("ply", 12, 120, 2.0) * 0.022
    edge = np.minimum(np.minimum(u, pw - u), np.minimum(v, ph - v)) + tile.noise("seamwobble", 20, 300, 1.5) * 0.35
    leak = smooth(-0.4, 1.4, tile.noise("leak", 30, 600, 1.4))
    fin = np.exp(-(edge / 1.1) ** 2)
    h += fin * (0.9 * smooth(0.0, 1.2, tile.noise("fin", 15, 260, 1.2)) - 1.1)
    # grout loss leaves a sandy band either side of the seam
    sandy = np.exp(-(edge / 7) ** 2) * leak
    h -= sandy * (0.14 + 0.09 * tile.noise("sandy", 3, 8, 0.4))
    # air trapped against the form, thickest under each lift
    count = 5200
    top = smooth(0.35, 1.0, v / ph)
    px, py = scatter(tile, rng, count, density=(0.12 + top) * smooth(-0.8, 1.6, tile.noise("air", 60, 700, 1.6)))
    void = spots(tile, px, py, power_radii(rng, count, 0.9, 7.5, 3.0), rng, squash=1.12, angle=0.0, wobble=0.14, sphere=True)
    h -= void * 0.75
    # tie holes: a shallow cone, then a recessed plug
    tx0, ty0 = np.meshgrid([300, 900, 1500, 2100, 2700, 3300], [450, 1350, 2250, 3150])
    n = tx0.size
    hole = spots(tile, tx0.ravel() + rng.normal(0, 2, n), ty0.ravel() + rng.normal(0, 2, n), np.full(n, 15.0), rng, wobble=0.012)
    plug = smooth(1.0, 0.8, hole)
    rim = np.exp(-((hole - 1.02) / 0.07) ** 2)
    h += -11 * plug + rim * 0.12 + (hole < 0.78) * tile.noise("plug", 3, 14, 1) * 0.12

    colour, tone = cast_colour(tile, rgb("d5d2ca"), h, rng, 0.62)
    colour = colour * (1 + rng.normal(0, 0.022, 6)[who])[..., None]
    colour = mix(colour, rgb("aaa59a"), 0.5 * sandy + 0.55 * fin)
    colour = mix(colour, rgb("7d776c"), np.clip(void / 2.2, 0, 0.7))
    colour = mix(colour, rgb("8f8a80"), 0.8 * plug)
    # tie holes and voids weep down the face
    src = rng.integers(0, n, 420)
    drips_x = np.r_[tx0.ravel()[src] + rng.normal(0, 7, 420), rng.uniform(0, tile.size, 1500)]
    drips_y = np.r_[ty0.ravel()[src] + 14, rng.uniform(0, tile.size, 1500)]
    wash = tile.blur(runoff(tile, "wash", h, drips_x, drips_y, rng.uniform(150, 1200, 1920)), 2.0, 9)
    wash = np.clip(wash / np.percentile(wash, 99.6), 0, 1)
    haze = rank(tile.noise("haze", 300, 3000, 2.2))
    dirt = np.clip(0.36 * wash * (0.25 + haze) + 0.10 * haze + 0.1 * smooth(0, 0.3, tile.cavity(h, 10)), 0, 0.7)
    colour = mix(colour, rgb("8f897d"), dirt * 0.55)
    rough = 0.60 + 0.06 * tone / 0.09 * 0.4 + 0.22 * sandy + 0.18 * dirt
    return write(name, tile, np.clip(colour, 0.05, 0.78), h, rough, reach=30)


@surface("concrete_raw")
def concrete_raw(tile, name):
    x, y = tile.grid()
    rng = tile.rng("main")
    rows, width = 24, tile.size / 24
    row = np.minimum((y // width).astype(int), rows - 1)
    across = y - (row + 0.5) * width
    # sawn boards, butted at random, some rows a single full length
    cut = rng.uniform(0, tile.size, (rows, 2))
    cut.sort(1)
    cut[cut[:, 1] - cut[:, 0] < 500, 1] = cut[cut[:, 1] - cut[:, 0] < 500, 0]
    second = (x > cut[row, 0]) & (x <= cut[row, 1])
    board = row * 2 + second
    count = rows * 2
    along = np.where(second, x - cut[row, 0], (x - cut[row, 1]) % tile.size)
    late, knot, _ = timber(tile, "boards", along + rng.uniform(0, 3000, count)[board], across, board, count, width, ring=(2.4, 6.0), knots=2, span=6000)
    side = np.stack([np.abs(across - width / 2), np.abs(across + width / 2)]).min(0)
    butt = np.minimum(np.abs((x - cut[row, 0] + tile.size / 2) % tile.size - tile.size / 2), np.abs((x - cut[row, 1] + tile.size / 2) % tile.size - tile.size / 2))
    edge = np.minimum(side, butt) + 0.45 * tile.noise("edge", 8, 160, 1.4)
    grain = rng.uniform(0.35, 1.0, count)[board]
    h = rng.normal(0, 0.95, count)[board] + rng.normal(0, 0.8, count)[board] * across / width + rng.normal(0, 0.6, count)[board] * (across / width) ** 2 * 4
    h += tile.noise("sag", 300, 2400, 2.4) * 0.9
    fibre = tile.noise("fibre", 2.4, 60, 1.0, stretch=14, angle=0)
    h -= grain * (late * 0.70 + 0.11 * fibre) - 0.25 * knot
    # band-saw chatter across the board
    rough_sawn = smooth(0.35, 0.8, rng.random(count))[board]
    tooth = tile.noise("tooth", 2.9, 9, 0.7, stretch=5, angle=90)
    h += rough_sawn * (0.17 * tooth + 0.10 * np.sin(2 * np.pi * (along / rng.uniform(5, 11, count)[board] + 0.4 * across / width))) * smooth(-1.0, 1.2, tile.noise("saw", 60, 500, 1.5))
    # grout runs into the gaps: broken fins here, sand-lined grooves there
    leak = tile.noise("leak", 40, 700, 1.5)
    fin = np.exp(-(edge / 1.5) ** 2)
    h += fin * (2.4 * smooth(0.2, 1.3, leak) * smooth(-0.5, 0.9, tile.noise("broken", 6, 90, 1.0)) - 2.2 * smooth(1.0, -0.6, leak))
    sandy = np.exp(-(edge / 10) ** 2) * smooth(-0.4, -1.7, leak)
    pebbles, pile = sand(tile, "exposed", 3, 11, 0.8, proud=0.1)
    honey = smooth(1.7, 2.3, tile.noise("honey", 30, 420, 1.7) - 0.05 * np.minimum(edge, 25))
    h += -sandy * (0.7 + 0.35 * tile.noise("sandy", 3, 9, 0.4)) + honey * (pebbles - 4.0)
    n = 4200
    px, py = scatter(tile, rng, n, density=0.15 + smooth(-0.4, 1.5, tile.noise("air", 50, 700, 1.6)))
    void = spots(tile, px, py, power_radii(rng, n, 1.0, 9, 2.8), rng, squash=1.2, angle=0.0, wobble=0.18, sphere=True)
    h -= void * 0.8

    colour, tone = cast_colour(tile, rgb("a19c93"), h, rng)
    # each board drank a different amount of water
    colour = colour * np.exp(rng.normal(0, 0.085, count)[board])[..., None]
    colour = colour * (1 - 0.13 * grain * late - 0.035 * fibre * grain - 0.12 * knot)[..., None]
    colour = mix(colour, rgb("77726a"), 0.55 * sandy)
    colour = mix(colour, rgb("46423b"), 0.75 * fin * smooth(0.8, -0.6, leak))
    colour = mix(colour, rgb("b8b3aa"), 0.45 * fin * smooth(0.2, 1.2, leak))
    colour = mix(colour, pile.pick(mix(rgb("9a948a"), rgb("6f6a63"), rng.random(len(pile.radius)))), honey * 0.7)
    colour = mix(colour, rgb("4a463f"), np.clip(void / 3, 0, 0.7))
    s = 2200
    sx0, sy0 = scatter(tile, rng, s, density=smooth(0.6, 1.8, tile.noise("drip", 15, 260, 1.0)))
    wash = tile.blur(runoff(tile, "wash", h, sx0, sy0, rng.uniform(150, 1500, s)), 2.6, 10)
    wash = np.clip(wash / np.percentile(wash, 99.3), 0, 1)
    bloom = smooth(0.9, 2.2, tile.noise("bloom", 20, 500, 1.6, stretch=2.5, angle=90)) * 0.5
    colour = mix(colour, rgb("5d5850"), wash * 0.30)
    colour = mix(colour, rgb("cdc9c0"), bloom * 0.28)
    rough = 0.80 + 0.12 * sandy + 0.05 * grain * late - 0.05 * tone / 0.09 * 0.5
    return write(name, tile, np.clip(colour, 0.04, 0.75), h, np.clip(rough, 0.6, 0.97), reach=30)


# ---------------------------------------------------------------- floors

@detail("floor_concrete", 400, scale=2)
def floor_detail(tile, name):
    """Trowelled skin worn by feet: burnished paste, sand grains emerging, fine scratches both ways."""
    rng = tile.rng("main")
    worn = smooth(-0.6, 1.4, tile.noise("worn", 8, 140, 1.7))
    grains, pile = sand(tile, "sand", 0.4, 2.2, 0.9, proud=0.05)
    level = np.minimum(tile.blur(grains, 0.25), 0.32)
    h = worn * (level - 0.3) * 0.55 + tile.noise("skin", 2, 25, 1.8) * 0.035
    px, py = scatter(tile, rng, 1300)
    pit = spots(tile, px, py, power_radii(rng, 1300, 0.25, 2.4, 2.5), rng, wobble=0.3)
    pit = np.sqrt(np.clip(1 - pit, 0, 1))
    h -= pit * 0.45
    h, _, _ = drag(tile, "scratch", h, 260, (0.4, 1.1), (15, 160), (300, 4000), (0.4, 0.9), 0.0, 0.0, base=h - 0.03)
    tone = tile.noise("tone", 1.5, 50, 1.3)
    speck = pile.pick(rng.normal(0, 0.09, len(pile.radius))) * worn
    return write_detail(name, tile, h, 1 + speck + 0.022 * tone - 0.3 * pit, 0.10 * worn - 0.02 * tone)


@surface("concrete_screed")
def concrete_screed(tile, name):
    """Power-floated slab. The blades close a thin skin of paste; feet and wheels wear it through where the blade
    chattered, so the darker, sandier paste below shows in crisp patches that follow the strokes."""
    rng = tile.rng("main")
    h = tile.noise("level", 500, 3000, 2.4) * 0.9 + tile.noise("ripple", 30, 250, 2.0) * 0.06
    chatter, tone = tile.zeros(), tile.zeros()
    for k in range(2):
        h, ident, score = drag(tile, f"blade{k}", h, 420, (90, 190), (250, 1300), (360, 520), (0.2, 0.5), (0.012, 0.04), (0.02, 0.10), 0.0006,
                               rough=0.35, base=tile.blur(h, 40))
        chatter = chatter * 0.5 + unit(score)
        tone = tone * 0.5 + np.r_[tile.rng(f"b{k}").normal(0, 1, 420), 0][ident]
    walk = tile.noise("walk", 120, 1500, 1.9)
    skin = 0.55 * tile.noise("skin", 3, 45, 1.15) + 0.42 * unit(chatter) + 0.55 * tile.noise("weak", 40, 420, 1.7) + 0.35 * walk
    skin = unit(skin)
    worn = 0.55 * smooth(0.35, 0.60, skin) + 0.45 * smooth(1.25, 1.45, skin)
    sand_, pile = sand(tile, "grit", 3, 9, 0.5, proud=0.0)
    shown = (pile.id >= 0) & (skin > 1.35)
    h += -0.16 * worn + 0.05 * tile.noise("tooth", 3, 8, 0.4) * worn + shown * 0.12

    f1, f2, _ = tile.worley("craze", 26, 0.95)
    wx, wy = tile.noise("wx", 6, 60, 1.6) * 2.2, tile.noise("wy", 6, 60, 1.6) * 2.2
    craze = tile.warp(np.exp(-((f2 - f1) / 0.8) ** 2), wx, wy) * smooth(0.5, 1.5, tile.noise("crazed", 120, 900, 1.8))
    d, w = cracks(tile, "crack", 2, (500, 1500), tile.noise("weakness", 300, 1500, 2.0), turn=0.035)
    open_ = np.exp(-(d / 1.0) ** 2) * w
    n = 2200
    px, py = scatter(tile, rng, n)
    pit = np.sqrt(np.clip(1 - spots(tile, px, py, power_radii(rng, n, 1.1, 8, 2.9), rng, wobble=0.35), 0, 1))
    h -= 0.6 * open_ + 0.9 * pit + 0.05 * craze

    colour, _ = cast_colour(tile, rgb("a19c92"), h, rng, 0.55)
    colour = colour * np.exp(-0.022 * unit(tone))[..., None]
    colour = mix(colour, colour * 0.79 * np.exp(0.07 * tile.noise("pepper", 2.9, 9, 0.4))[..., None], worn)
    colour = mix(colour, pile.pick(mix(rgb("a9a296"), rgb("6d6860"), rng.random(len(pile.radius)))), 0.75 * shown)
    m = 14
    px, py = scatter(tile, rng, m)
    ring = tile.warp(spots(tile, px, py, power_radii(rng, m, 25, 170, 1.8), rng, wobble=0.3), wx * 3, wy * 3)
    tide = np.exp(-((ring - 1) / 0.03) ** 2) * 0.3 + smooth(1.0, 0.8, ring) * 0.10
    dirt = np.clip(0.30 * craze + 0.75 * open_ + 0.7 * pit + 0.6 * tide, 0, 0.85)
    colour = mix(colour, rgb("59544c"), dirt)
    marks, _, _ = drag(tile, "scuff", tile.zeros(), 46, (1.5, 14), (40, 420), (400, 6000), 1.0, 0.0, 0.0, base=tile.zeros() + 1)
    colour = mix(colour, rgb("4d4944"), 0.22 * marks * smooth(-0.2, 1.5, tile.noise("rub", 2.9, 24, 0.8)))
    dust = smooth(-0.6, 2.2, tile.noise("dust", 12, 700, 1.5) - 0.5 * h) * 0.4
    colour = mix(colour, rgb("b0a89b"), dust * 0.42)
    rough = 0.56 + 0.16 * worn + 0.20 * dust + 0.15 * pit + 0.1 * craze
    return write(name, tile, np.clip(colour, 0.04, 0.7), h, np.clip(rough, 0.38, 0.95), reach=30)
