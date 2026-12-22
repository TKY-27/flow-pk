"""Zinc, coated steel, rust, aluminium and copper."""
import numpy as np

from .core import mix, rank, rgb, smooth, unit, write, write_detail
from .events import drag, power_radii, runoff, scatter, spots, weep
from .paving import cells
from .registry import detail, surface


@detail("paint_film", 200, scale=2)
def paint_film(tile, name):
    """Brushed and sprayed enamel: orange peel, brush lines nearly levelled out, dust nibs, hairline scratches."""
    h = tile.noise("peel", 1.6, 6, 0.8) * 0.011
    brush, _, _ = drag(tile, "brush", tile.zeros(), 60, (20, 45), (60, 220), (400, 4000), 1.0, 0.012, 0.01, heading=(90, 6), rough=0.5, base=tile.zeros())
    h += tile.blur(brush, 0.3) * 0.7
    rng = tile.rng("nib")
    x, y = scatter(tile, rng, 260)
    h += 0.05 * smooth(1, 0, spots(tile, x, y, power_radii(rng, 260, 0.15, 0.6), rng))
    scratched, sid, _ = drag(tile, "scratch", tile.zeros(), 170, (0.12, 0.4), (5, 90), (200, 5000), 1.0, 0.0, 0.002, base=tile.zeros() - 0.018)
    mark = (sid >= 0).astype(np.float32)
    return write_detail(name, tile, h + scratched, 1 + 0.012 * tile.noise("tone", 1, 20, 1) - 0.05 * mark, 0.12 * tile.blur(mark, 0.2) + 0.012 * tile.noise("haze", 2, 30, 1.2))


@detail("zinc", 200, scale=2)
def zinc_detail(tile, name):
    """Weathered galvanising: dull carbonate bloom in the grain of each crystal, handling scratches."""
    bloom = tile.noise("bloom", 0.6, 8, 1.2)
    h = 0.010 * bloom + tile.noise("dross", 4, 30, 1.8) * 0.02
    rng = tile.rng("nib")
    x, y = scatter(tile, rng, 500)
    h += 0.07 * smooth(1, 0, spots(tile, x, y, power_radii(rng, 500, 0.15, 0.7), rng))
    s, sid, _ = drag(tile, "scratch", tile.zeros(), 220, (0.12, 0.45), (5, 120), (200, 5000), 1.0, 0.0, 0.002, base=tile.zeros() - 0.012)
    mark = tile.blur((sid >= 0).astype(np.float32), 0.15)
    return write_detail(name, tile, h + s, 1 + 0.035 * bloom + 0.12 * mark, 0.045 * bloom - 0.06 * mark)


@surface("galvanised", scale=2)
def galvanised(tile, name):
    rng = tile.rng("main")
    # crystals nucleate at random and grow until they meet, so the boundaries are Voronoi walls, frayed by dendrites
    count = 5200
    wall, who, u, v = cells(tile, *rng.uniform(0, tile.size, (2, count)))
    fray = [tile.noise(k, 0.9, 7, 0.9) * 0.75 for k in ("fx", "fy")]
    who = tile.warp(who, *fray)
    turn = rng.uniform(0, np.pi / 3, count)[who]
    a = np.arctan2(v, u) - turn
    sector = np.round(a / (np.pi / 3)) * (np.pi / 3)
    r = np.hypot(u, v)
    arm = np.abs(r * np.sin(a - sector))
    along = r * np.cos(a - sector)
    fern = np.sin((along - arm * 0.9) * 2 * np.pi / 1.15 + tile.noise("jitter", 2, 8, 1) * 0.9) * smooth(0.0, 0.5, arm)
    tone = rng.normal(0, 1, count)[who]
    fresh = 0.45 + 0.55 * smooth(1.8, -1.4, tile.noise("aged", 150, 1000, 2.0))
    h = tile.noise("pull", 120, 1000, 2.3) * 0.25 + tile.noise("drain", 14, 160, 2.0, stretch=3, angle=90) * 0.035 + fern * 0.0035
    tilt = np.stack([rng.normal(0, 0.006, count), rng.normal(0, 0.006, count)])
    h = h + (tilt[0][who] * u + tilt[1][who] * v) * 0.35
    # a year outdoors turns the zinc to a matt grey carbonate film; white rust belongs at seams, so it is a decal
    runs = weep(tile, "stain", h, 160, (60, 700), 3.0, 500)
    film = 0.5 + 0.25 * tile.noise("film", 20, 400, 1.7).clip(-1.5, 1.5)
    dust = 0.28 * runs + 0.14 * rank(tile.noise("dust", 60, 1000, 1.9))
    bright = 1 + (0.115 * tone + 0.05 * fern) * (0.35 + 0.65 * fresh)
    colour = rgb("bfc2c4") * bright[..., None]
    colour = mix(colour, rgb("a3a5a5"), (1 - fresh) * 0.5)
    colour = mix(colour, rgb("8b867b"), 0.28 * dust)
    rough = 0.52 + 0.05 * tone * fresh + 0.05 * (1 - fresh) + 0.07 * (film - 0.5) + 0.10 * dust + 0.02 * fern
    return write(name, tile, np.clip(colour, 0.05, 0.9), h, np.clip(rough, 0.4, 0.8), np.clip(0.78 - 0.26 * film - 0.15 * dust, 0, 1), reach=10, res=1024)


def coated(tile, name, coat, primer, gloss, chips, rust, spread, dirt_colour, peel=0.012, sag=0.05, dirt_gain=1.0, dust=0.2):
    """Paint over primer over steel. Impacts take the coat, then the primer; bare steel rusts, swells and weeps."""
    rng = tile.rng("main")
    h = tile.noise("plate", 200, 1000, 2.4) * 0.22 + tile.noise("peel", 2.4, 9, 1.0) * peel + tile.noise("roll", 12, 90, 1.8, stretch=2, angle=90) * 0.02
    # sags where the coat was laid too wet
    x, y = scatter(tile, rng, 9)
    runs = tile.blur(runoff(tile, "sag", h * 0, x, y, rng.uniform(25, 140, 9), 1.0, 0.0), 2.2, 5)
    h += sag * np.clip(runs / (runs.max() + 1e-6), 0, 1)
    # knocks cluster where people and tools pass; a chip breaks back to a sharp irregular edge
    habit = tile.noise("habit", 90, 900, 1.6)
    field = tile.noise("chip", 2.2, 60, 1.55) + 0.35 * habit
    n = 26
    x, y = scatter(tile, rng, n)
    knock = spots(tile, x, y, power_radii(rng, n, 0.7, 7, 2.6), rng, squash=rng.uniform(1, 3.0, n), wobble=0.13)
    knock = knock + 0.16 * tile.noise("break", 1.6, 9, 1.1)
    field = np.maximum(field, chips + 0.9 * (1.05 - knock))
    bare_coat = smooth(chips, chips + 0.05, field)
    core = smooth(chips + spread, chips + spread + 0.10, field + 0.12 * tile.noise("eat", 2, 12, 1.0))
    halo = smooth(chips - 0.22, chips, field) * (1 - bare_coat)
    scab = tile.noise("scab", 2, 14, 1.2)
    h += -0.13 * bare_coat - 0.07 * core + 0.05 * halo * core.max() + core * rust * (0.12 + 0.09 * scab)
    # only some chips have been open long enough to weep
    bleed_src = core * rust * smooth(0.9, 1.5, tile.noise("old", 60, 500, 1.5))
    x, y = scatter(tile, tile.rng("bleed"), 900, density=bleed_src + 1e-7)
    bleed = tile.blur(runoff(tile, "bleedrun", h, x, y, tile.rng("bl").uniform(10, 200, 900)), 1.3, 6)
    bleed = np.clip(bleed / (np.percentile(bleed, 99.3) + 1e-6), 0, 1) * rust
    grime = weep(tile, "grime", h, 900, (60, 700), 1.8, 200)
    hands = rank(tile.noise("hands", 40, 800, 1.8))
    soil = np.clip((0.20 * grime + 0.14 * hands ** 2 + 0.05 * tile.noise("smut", 3, 40, 1.1)) * dirt_gain, 0, 0.8)

    colour = coat * (1 + 0.012 * tile.noise("fade", 60, 900, 1.8))[..., None]
    colour = mix(colour, dirt_colour, soil * 0.6)
    colour = mix(colour, rgb("a5602c"), np.clip(bleed * 0.40 + 0.35 * halo * core.max() * rust, 0, 0.8))
    rusty = mix(rgb("5a3322"), rgb("9b5528"), smooth(-1.2, 1.4, scab + 0.6 * tile.noise("ochre", 4, 30, 1)))
    steel = mix(rgb("77757a") * 0.8, rusty, rust)
    colour = mix(colour, primer * (1 + 0.05 * scab)[..., None], bare_coat)
    colour = mix(colour, steel, core)
    rough = gloss + 0.03 * tile.noise("sheen", 20, 400, 1.8) + 0.32 * soil + 0.35 * bleed
    rough = mix(mix(rough, 0.72, bare_coat), 0.5 + 0.4 * rust, core)
    metal = core * (1 - rust) * 0.9
    colour = mix(colour, dirt_colour * 1.3, dust * smooth(0.2, 1.8, tile.noise("dust", 60, 600, 1.9)) * 0.5)
    return write(name, tile, np.clip(colour, 0.01, 0.8), h, np.clip(rough, 0.12, 0.95), metal, reach=6, res=1024)


@surface("steel_painted_white", scale=2)
def steel_painted_white(tile, name):
    return coated(tile, name, rgb("e2e1db"), rgb("8a4a3a"), 0.36, 2.95, 0.85, 0.30, rgb("6f675b"))


@surface("steel_painted_dark", scale=2)
def steel_painted_dark(tile, name):
    return coated(tile, name, rgb("35383b"), rgb("8d8f90"), 0.44, 3.1, 0.0, 0.45, rgb("8a8377"), peel=0.009, sag=0.0, dirt_gain=0.55, dust=0.0)


@surface("enamel_white", scale=1)
def enamel_white(tile, name):
    # rolled sheet held at its edges: elastic buckles a hand wide, half a millimetre deep
    h = tile.noise("oilcan", 320, 1500, 3.0) * 0.55 + tile.noise("roll", 60, 260, 2.4, stretch=4, angle=90) * 0.02
    streak = 0.7 * weep(tile, "rain", h, 130, (120, 1900), 4.5, 700) + 0.4 * weep(tile, "fine", h, 260, (60, 700), 1.8, 400)
    film = rank(tile.noise("film", 200, 2400, 2.0, stretch=2, angle=90))
    soil = np.clip(0.24 * streak + 0.16 * film + 0.035 * tile.noise("spots", 4, 30, 0.9), 0, 0.7)
    colour = mix(rgb("e3e4e2"), rgb("847e73"), soil * 0.55)
    rough = 0.27 + 0.30 * soil + 0.02 * tile.noise("sheen", 100, 900, 2)
    return write(name, tile, np.clip(colour, 0.05, 0.8), h, np.clip(rough, 0.16, 0.8), reach=10)


@detail("brushed", 150, scale=2)
def brushed_detail(tile, name):
    line = tile.noise("line", 0.16, 1.6, 0.4, stretch=90) + 0.6 * tile.noise("line2", 0.3, 5, 0.9, stretch=40)
    h = 0.0022 * line
    s, sid, _ = drag(tile, "scratch", tile.zeros(), 60, (0.12, 0.35), (4, 60), (200, 5000), 1.0, 0.0, 0.001, base=tile.zeros() - 0.006)
    mark = tile.blur((sid >= 0).astype(np.float32), 0.12)
    return write_detail(name, tile, h + s, 1 + 0.03 * line + 0.08 * mark, 0.03 * line)


@surface("aluminium_brushed", scale=1)
def aluminium_brushed(tile, name):
    line = tile.noise("grain", 1.9, 9, 0.5, stretch=60) + 0.5 * tile.noise("band", 6, 60, 1.2, stretch=30)
    smear = 0.5 + 0.2 * tile.noise("smear", 5, 60, 1.2).clip(-2, 2)
    dust = rank(tile.noise("dust", 20, 250, 1.6)) * 0.3
    h = tile.noise("flat", 200, 1000, 2.6) * 0.10 + line * 0.0018
    colour = rgb("d0d0ce") * (1 + 0.025 * line)[..., None]
    colour = mix(colour, rgb("a49d92"), 0.22 * dust + 0.10 * smear)
    rough = 0.36 + 0.03 * line + 0.06 * smear + 0.08 * dust
    return write(name, tile, np.clip(colour, 0.05, 0.9), h, np.clip(rough, 0.2, 0.8), 0.95 - 0.1 * dust, reach=6)


@detail("rust_fine", 200, scale=2)
def rust_detail(tile, name):
    grain = tile.noise("grain", 0.4, 2.2, 0.5)
    scale_ = tile.noise("scale", 1.6, 22, 1.5)
    plate = tile.blur(np.floor(scale_ * 2.2 + 0.25 * grain) * 0.09, 0.22)
    rng = tile.rng("pit")
    x, y = scatter(tile, rng, 2600)
    pit = np.sqrt(np.clip(1 - spots(tile, x, y, power_radii(rng, 2600, 0.25, 2.2, 2.5), rng, wobble=0.3), 0, 1))
    h = plate + 0.045 * grain - 0.30 * pit
    return write_detail(name, tile, h, 1 + 0.10 * grain + 0.06 * scale_ - 0.35 * pit, 0.03 * grain)


@surface("rust", scale=2)
def rust(tile, name):
    # mill scale lets go in plates; under it powdery oxide grows, darkens and thickens with age
    scale_ = tile.noise("scale", 3, 160, 1.5) + 0.25 * tile.noise("edge", 2, 9, 0.8)
    age = tile.noise("age", 6, 260, 1.5) + 0.3 * scale_
    powder = tile.noise("powder", 2, 16, 0.8)
    kept = smooth(1.45, 1.55, scale_)
    scab = smooth(0.9, 1.0, age + 0.35 * tile.noise("scabedge", 3, 14, 1.0)) * (1 - kept)
    h = 0.30 * kept + scab * (0.35 + 0.16 * tile.noise("crust", 3, 20, 1.2)) + 0.05 * powder + tile.noise("plate", 200, 1000, 2.4) * 0.2
    rng = tile.rng("pit")
    x, y = scatter(tile, rng, 3000, density=smooth(-0.4, 1.2, age))
    pit = np.sqrt(np.clip(1 - spots(tile, x, y, power_radii(rng, 3000, 0.6, 5, 2.7), rng, wobble=0.3), 0, 1))
    h -= 0.35 * pit
    run = weep(tile, "run", h, 800, (60, 700), 1.8, 180)
    fresh, mid, old = rgb("8b5f45"), rgb("694636"), rgb("43302a")
    colour = mix(fresh, mid, smooth(-1.3, 0.2, age))
    colour = mix(colour, old, np.clip(smooth(0.2, 1.6, age) * 0.7 + scab * 0.5 + 0.5 * pit, 0, 1))
    colour = colour * np.exp(0.10 * powder)[..., None]
    colour = mix(colour, rgb("ac8156"), 0.30 * run)
    colour = mix(colour, rgb("4d4c50") * np.exp(0.08 * powder)[..., None], kept * 0.88)
    rough = 0.90 - 0.10 * scab - 0.34 * kept + 0.02 * powder
    return write(name, tile, np.clip(colour, 0.015, 0.6), h, np.clip(rough, 0.45, 0.98), 0.35 * kept, reach=8, res=1024)


@surface("copper_patina", scale=1)
def copper_patina(tile, name):
    h = tile.noise("sheet", 200, 1600, 2.5) * 0.7 + tile.noise("dent", 40, 200, 2.2) * 0.08
    crust = tile.noise("crust", 3, 26, 1.0)
    run = weep(tile, "run", h, 420, (500, 1900), 7, 500)
    run2 = weep(tile, "dark", h, 160, (400, 1800), 9, 700)
    bloom = tile.noise("bloom", 30, 600, 1.7, stretch=1.8, angle=90) + 0.2 * crust + 0.5 * run
    green = 0.35 + 0.65 * smooth(-3.0, -1.0, bloom)
    colour = mix(rgb("7f9f90"), rgb("a5bcae"), smooth(-0.6, 1.8, bloom))
    colour = mix(colour, rgb("c3cfc4"), 0.45 * run)
    colour = mix(rgb("4b3a2e"), colour, green)
    colour = mix(colour, rgb("3d3a32"), 0.55 * run2)
    colour = colour * np.exp(0.045 * crust)[..., None]
    h += 0.05 * crust * green + 0.03 * run
    rough = 0.82 - 0.25 * (1 - green) + 0.03 * crust
    return write(name, tile, np.clip(colour, 0.02, 0.7), h, np.clip(rough, 0.4, 0.95), 0.35 * (1 - green), reach=8)


@surface("paint_colour")
def paint_colour(tile, name):
    """Neutral enamel for bikes, bins and shutters. The hue comes from COLOR_0.b, so nothing here may carry one."""
    h = tile.noise("sheet", 200, 1000, 2.4) * 0.15 + tile.noise("peel", 2.2, 9, 1.0) * 0.012
    run = weep(tile, "run", h, 110, (60, 800), 3.0, 500)
    chalk = rank(tile.noise("chalk", 60, 1000, 1.8))
    soil = np.clip(0.22 * run + 0.16 * chalk + 0.04 * tile.noise("spots", 3, 30, 1.0), 0, 0.6)
    colour = rgb("e3e3e3") * (1 - 0.42 * soil)[..., None]
    return write(name, tile, np.clip(colour, 0.05, 0.8), h, 0.32 + 0.12 * chalk + 0.35 * soil, reach=6)
