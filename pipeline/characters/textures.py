"""Small shared character textures.

uv run --project pipeline python -I pipeline/characters/textures.py cloth                fabric heights, one kind per channel
uv run --project pipeline python -I pipeline/characters/textures.py shoe SOURCE COLOUR   a colourway of a shoe
uv run --project pipeline python -I pipeline/characters/textures.py hair STYLE           a MakeHuman hairstyle
Writes PNGs to build/characters/maps; ktx2.mjs turns them into shipped files.
"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gltf_in import Glb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / "build/characters/maps"

# Colourways: per-zone linear gains by hue class of the source (cool suede, warm trim, light sole), plus saturation.
SHOES = {
    "grey": dict(cool=[1.0, 1.0, 1.0], warm=[0.55, 0.6, 0.65], light=[1.0, 1.0, 1.0], sat=0.35),
    "black": dict(cool=[0.16, 0.16, 0.17], warm=[0.12, 0.12, 0.13], light=[0.75, 0.75, 0.74], sat=0.1),
    "sand": dict(cool=[2.1, 1.7, 1.15], warm=[1.0, 0.95, 0.9], light=[1.0, 0.98, 0.94], sat=0.25),
    "navy": dict(cool=[0.45, 0.6, 1.0], warm=[0.9, 0.9, 0.9], light=[1.0, 1.0, 1.0], sat=1.0),
}


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def cloth(n=1024):
    """The tile covers 40 mm. R jersey (weft-knit loops), G twill, B plain ripstop, A fleece."""
    y, x = np.mgrid[0:n, 0:n] / n
    rng = np.random.default_rng(7)

    def tile_noise(cells, seed):
        g = np.random.default_rng(seed).normal(size=(cells, cells)).astype(np.float32)
        g = np.tile(g, (3, 3))
        big = cv2.resize(g, (n * 3, n * 3), interpolation=cv2.INTER_CUBIC)
        return big[n:2 * n, n:2 * n]

    wobble = 0.0016 * tile_noise(24, 1)
    u, v = x + wobble, y + 0.0016 * tile_noise(24, 2)
    tau = 2 * np.pi
    # Jersey: columns of V shapes, 40 wales and 56 courses in 40 mm.
    wale = np.abs(((u * 40) % 1) - 0.5) * 2
    jersey = np.cos(tau * (v * 56 + 0.32 * wale)) * 0.5 * (1 - 0.35 * wale) - 0.55 * wale ** 2
    # Twill: diagonal ribs 0.8 mm apart, broken by the crossing yarns.
    rib = (u * 36 + v * 50) % 1
    twill = np.sin(np.pi * rib) ** 0.7 + 0.22 * np.cos(tau * (u * 100)) * np.cos(tau * v * 100)
    # Ripstop: fine plain weave with a thicker thread every 5 mm.
    plain = np.cos(tau * u * 96) * np.cos(tau * v * 96) * 0.25
    grid = np.exp(-(((u * 8) % 1 - 0.5) / 0.045) ** 2) + np.exp(-(((v * 8) % 1 - 0.5) / 0.045) ** 2)
    ripstop = plain + 0.75 * np.clip(grid, 0, 1)
    fleece = 0.5 * tile_noise(220, 3) + 0.35 * tile_noise(110, 4) + 0.3 * tile_noise(48, 5)
    out = []
    for h in (jersey, twill, ripstop, fleece):
        h = h + 0.12 * h.std() * rng.normal(size=h.shape)
        h = cv2.GaussianBlur(np.tile(h, (3, 3)).astype(np.float32), (0, 0), 0.8)[n:2 * n, n:2 * n]
        out.append(np.clip(0.5 + (h - h.mean()) / (6 * h.std()), 0, 1))
    MAPS.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.dstack(out) * 255).astype(np.uint8), "RGBA").save(MAPS / "cloth.png")


def shoe(source, colour):
    g = Glb(ROOT / "vendor-eval/objaverse" / source / "model.glb")
    index = next(p.images["color"] for p in g.parts())
    c = lin(np.asarray(g.image(index).convert("RGB"), np.float32) / 255)
    import wardrobe  # needs torch, which the other textures do not

    c = wardrobe.shoe_texture(source, c)
    k = SHOES[colour]
    lum = c.mean(2, keepdims=True)
    warmth = np.clip((c[..., :1] - c[..., 2:3]) / (lum + 0.02) * 1.6, 0, 1)
    light = np.clip((lum - 0.32) / 0.2, 0, 1) * (1 - 0.5 * warmth)
    base = lum + (c - lum) * k["sat"]
    out = base * ((np.array(k["cool"]) * (1 - warmth) + np.array(k["warm"]) * warmth) * (1 - light) + np.array(k["light"]) * light)
    Image.fromarray((srgb(np.clip(out, 0, 0.8)) * 255 + 0.5).astype(np.uint8)).save(MAPS / f"{source}-{colour}.png")
    print("shoe texture", c.shape, "mean linear", out.reshape(-1, 3).mean(0).round(3))


def hair(style):
    """Strand brightness in RGB, centred on 0.5 so the runtime can tint it, and coverage in alpha."""
    folder = next((ROOT / "vendor-eval/makehuman").glob(f"*/*/{style}"))
    im = Image.open(max((p for p in folder.iterdir() if p.suffix.lower() == ".png" and "norm" not in p.name.lower()), key=lambda p: "diffuse" in p.name.lower())).convert("RGBA")
    a = np.asarray(im.resize((1024, 1024), Image.LANCZOS), np.float32) / 255
    lum, alpha = lin(a[..., :3]).mean(2), a[..., 3]
    level = np.exp(np.log(lum[alpha > 0.5] + 1e-3).mean())
    v = np.clip(0.5 * ((lum + 1e-3) / level) ** 0.75, 0, 1)
    # Colour under transparent texels must not darken the edges in the mip maps.
    v = np.where(alpha > 0.1, v, 0.45)
    Image.fromarray((np.dstack([v, v, v, alpha]) * 255 + 0.5).astype(np.uint8), "RGBA").save(MAPS / f"hair-{style}.png")


if __name__ == "__main__":
    if sys.argv[1] == "cloth":
        cloth()
    elif sys.argv[1] == "hair":
        hair(sys.argv[2])
    else:
        shoe(sys.argv[2], sys.argv[3])
