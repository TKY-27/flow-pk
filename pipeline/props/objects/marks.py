"""What years of cloths, sleeves and rain leave on acrylic: one tiling image for every pane.

Red: hairline scratches. Green: their direction over pi. Blue: dust, wiped in arcs. Alpha: grease of hands."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage


def wrap_blur(a, s):
    return ndimage.gaussian_filter(a, s, mode="wrap")


def field(rng, n, s):
    f = wrap_blur(rng.normal(0, 1, (n, n)), s)
    return f / f.std()


def build(out, n=1024, seed=7):
    rng = np.random.default_rng(seed)
    red, green = np.zeros((n, n), np.float32), np.zeros((n, n), np.float32)
    turn = field(rng, n, 120) * .35
    for i in range(5200):
        # A cloth moves in arcs; one grain in it draws a line until it falls out.
        x, y = rng.uniform(0, n, 2)
        length = min(rng.pareto(1.6) * 26 + 10, n * .45)
        a = rng.uniform(0, np.pi) if i % 3 else .55 + rng.normal(0, .25)
        bend = rng.normal(0, .0022)
        s = np.arange(0, length, .7)
        th = a + bend * s
        px, py = x + np.cumsum(np.cos(th)) * .7, y + np.cumsum(np.sin(th)) * .7
        w = rng.uniform(.12, .55) ** 1.5 * np.sin(np.linspace(.15, np.pi - .15, len(s)))
        ix, iy = px.astype(int) % n, py.astype(int) % n
        stronger = w > red[iy, ix]
        red[iy[stronger], ix[stronger]] = w[stronger]
        green[iy[stronger], ix[stronger]] = (np.mod(th[stronger], np.pi)) / np.pi
    # Give the lines the width of a texel and keep their direction next to them.
    grown = ndimage.maximum_filter(red, 2, mode="wrap")
    near = ndimage.distance_transform_edt(red == 0, return_distances=False, return_indices=True)
    green = green[tuple(near)]
    y, x = np.mgrid[:n, :n]
    arcs = np.sin((np.hypot(x - n * .5, y + n * .35) + 9 * turn * 30) / 9.0) * .5 + .5
    dust = np.clip(.30 + .16 * field(rng, n, 60) + .10 * field(rng, n, 9) + .14 * arcs * np.clip(field(rng, n, 90), 0, 2), 0, 1)
    specks = np.zeros((n, n)); k = rng.integers(0, n, (2, 2600)); specks[k[0], k[1]] = rng.uniform(.3, 1, 2600)
    dust = np.clip(dust + wrap_blur(specks, .8) * 3, 0, 1)
    prints = np.zeros((n, n), np.float32)
    for _ in range(22):
        cx, cy = rng.uniform(0, n, 2)
        for j in range(rng.integers(1, 5)):
            u, v = np.mod(x - cx - j * 26 + n / 2, n) - n / 2, np.mod(y - cy - rng.normal(0, 7) + n / 2, n) - n / 2
            r = np.hypot(u / 11, v / 15)
            ridge = .5 + .5 * np.sin((r * 6 + .5 * np.sin(np.arctan2(v, u) * 2)) * 2 * np.pi)
            prints = np.maximum(prints, np.where(r < 1, (.35 + .65 * ridge) * (1 - r ** 4), 0))
    grease = np.clip(.18 * np.clip(field(rng, n, 34), 0, 2) + .8 * wrap_blur(prints, .7), 0, 1)
    img = np.stack([grown, green, dust, grease], -1)
    Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)).save(out / "marks.avif", quality=62, speed=4, subsampling="4:4:4")
    print(f"  marks: {(out / 'marks.avif').stat().st_size / 1e6:.2f} MB")
