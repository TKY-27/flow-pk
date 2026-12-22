"""Finishes of vehicles and small machines: clear-coated paint and weathered black plastic."""
import numpy as np

from .core import rank, write
from .registry import surface


@surface("car_paint")
def car_paint(tile, name):
    """Neutral clear coat, the hue comes from the [tint] table. Orange peel, wiped arcs in a film of dust, dried drops."""
    h = tile.noise("sheet", 300, 2000, 2.6) * 0.05 + tile.noise("peel", 6, 22, 1.2) * 0.0016
    film = rank(tile.noise("film", 120, 1600, 1.8))
    drops = rank(tile.noise("drops", 7, 16, 0.6)) > 0.955
    drops = tile.blur(drops * 1.0, 0.8) * (0.3 + 0.7 * film)
    wiped = rank(tile.noise("wipe", 14, 500, 1.4, stretch=7.0, angle=0.35))
    dust = np.clip(0.30 * film + 0.16 * wiped * film + 0.22 * drops, 0, 0.6)
    colour = np.full((*h.shape, 3), 0.80) * (1 - 0.22 * dust)[..., None]
    return write(name, tile, colour, h, 0.17 + 0.34 * dust, reach=6)


@surface("polymer_black")
def polymer_black(tile, name):
    """Bumper plastic and tyre rubber after fifteen summers: greyed in patches, darker where hands and water pass."""
    h = tile.noise("grain", 1.2, 4, 0.6) * 0.02 + tile.noise("wave", 120, 900, 2.2) * 0.12
    chalk = rank(tile.noise("chalk", 250, 1000, 2.2))
    scuff = rank(tile.noise("scuff", 3, 160, 1.1, stretch=9.0)) > 0.985
    v = 0.030 + 0.007 * chalk + 0.03 * tile.blur(scuff * 1.0, 0.7)
    colour = v[..., None] * np.array([1.0, 0.995, 0.985])
    return write(name, tile, colour, h, 0.60 + 0.08 * chalk, reach=6)
