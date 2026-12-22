# /// script
# dependencies = ["numpy"]
# ///
"""Scene-linear daylight ratios from equirectangular Radiance panoramas photographed under clear sky.

  uv run tools/reference/measure_hdri.py DIR [--min-sun 30 --max-sun 55]

Photographs are tone mapped, so they cannot give true light ratios. An unclipped panorama can: the script finds the
sun, integrates sun, sky and ground separately over walls of albedo 0.75, and reports how sky and shade relate to a
sunlit white wall. Real clear skies give a sun to sky ratio on the ground near 6 at this sun height, so panoramas
outside 4-10 (clipped or wrongly rebuilt sun, haze, canyon) are listed and left out.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])
ALBEDO = 0.75
ELEVATIONS = (3, 8, 15, 25, 35, 50, 65, 80)
AZIMUTHS = {"toward sun": (15, 45), "side": (75, 105), "away": (150, 180)}


def read_hdr(path):
    data = path.read_bytes()
    header, rest = data.split(b"\n\n", 1)
    size, body = rest.split(b"\n", 1)
    _, h, _, w = size.split()
    h, w, buf, pos = int(h), int(w), np.frombuffer(body, np.uint8), 0
    out = np.empty((h, 4, w), np.uint8)
    for y in range(h):
        if tuple(buf[pos:pos + 2]) != (2, 2):
            raise ValueError("only run-length encoded scanlines are supported")
        pos += 4
        for c in range(4):
            x = 0
            while x < w:
                n = int(buf[pos])
                if n > 128:
                    out[y, c, x:x + n - 128] = buf[pos + 1]
                    x, pos = x + n - 128, pos + 2
                else:
                    out[y, c, x:x + n] = buf[pos + 1:pos + 1 + n]
                    x, pos = x + n, pos + 1 + n
    rgbe = out.swapaxes(1, 2).astype(np.float64)
    return rgbe[..., :3] * np.exp2(rgbe[..., 3:] - 136)


def lab_shift(colour, white):
    """a*, b* of colour with white as the reference white, at equal lightness."""
    m = np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    f = np.cbrt((colour / (colour @ LUMA)) @ m / ((white / (white @ LUMA)) @ m))
    return 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def measure(path):
    image = read_hdr(path)
    h, w, _ = image.shape
    theta = (np.arange(h) + 0.5) / h * np.pi
    phi = (np.arange(w) + 0.5) / w * 2 * np.pi
    up = np.cos(theta)[:, None] * np.ones(w)
    direction = np.stack([np.sin(theta)[:, None] * np.cos(phi), np.sin(theta)[:, None] * np.sin(phi), up], -1)
    solid = (np.pi / h) * (2 * np.pi / w) * np.sin(theta)[:, None] * np.ones(w)
    lum = image @ LUMA

    bright = np.where(lum >= 0.2 * lum.max(), lum * solid, 0)
    sun = np.einsum("yx,yxc->c", bright, direction)
    sun /= np.linalg.norm(sun)
    elevation = np.degrees(np.arcsin(sun[2]))
    near = direction @ sun > np.cos(np.radians(4))
    halo = (direction @ sun > np.cos(np.radians(8))) & ~near
    disc = np.where(near[..., None], np.maximum(image - np.median(image[halo], 0), 0), 0)
    diffuse = image - disc

    def irradiance(normal, light):
        return np.einsum("yxc,yx->c", light, np.maximum(direction @ normal, 0) * solid)

    flat = np.array([sun[0], sun[1], 0]) / np.hypot(sun[0], sun[1])
    side = np.array([-flat[1], flat[0], 0])
    zenith = np.array([0, 0, 1.0])
    whole = image.copy()
    lit, shade = irradiance(flat, whole), irradiance(-flat, whole)
    horizontal, sheltered = irradiance(zenith, whole), irradiance(zenith, diffuse)
    beam = irradiance(sun, disc)
    above = np.where((up > 0)[..., None], diffuse, 0)

    def open_roof(albedo):
        """Lit to shade ratio of a wall that sees half the sky and half a sunlit floor of the given albedo."""
        bounce = albedo / 2 * (horizontal @ LUMA)
        return ((irradiance(flat, disc) + irradiance(flat, above)) @ LUMA + bounce) / (irradiance(-flat, above) @ LUMA + bounce)

    result = {
        "name": path.stem, "sun_elevation": elevation,
        "sun/sky on ground": irradiance(zenith, disc) @ LUMA / (sheltered @ LUMA),
        "lit/shade wall": lit @ LUMA / (shade @ LUMA),
        "lit/side-shade wall": lit @ LUMA / (irradiance(side, diffuse) @ LUMA),
        "lit/shade roof": horizontal @ LUMA / (sheltered @ LUMA),
        "lit/shade, floor 0.2": open_roof(0.2),
        "lit/shade, floor 0.6": open_roof(0.6),
        "roof/wall lit": horizontal @ LUMA / (lit @ LUMA),
        "shade wall b*": lab_shift(shade, lit)[1],
        "shade roof b*": lab_shift(sheltered, horizontal)[1],
        "beam b* vs lit": lab_shift(beam, lit)[1],
    }
    wall = lit @ LUMA * ALBEDO / np.pi
    alt = np.degrees(np.arcsin(np.clip(up, -1, 1)))
    turn = np.degrees(np.arccos(np.clip((direction[..., :2] @ flat[:2]) / np.maximum(np.hypot(direction[..., 0], direction[..., 1]), 1e-9), -1, 1)))
    sky = {}
    for name, (a, b) in AZIMUTHS.items():
        for e in ELEVATIONS:
            pick = (np.abs(alt - e) < 2) & (turn >= a) & (turn <= b)
            colour = np.median(image[pick], 0)
            sky[name, e] = (colour @ LUMA / wall, lab_shift(colour, lit)[1], colour[2] / colour[0])
    return result, sky


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--min-sun", type=float, default=30)
    parser.add_argument("--max-sun", type=float, default=55)
    args = parser.parse_args()
    results, skies = [], []
    with ProcessPoolExecutor(4) as pool:
        measured = list(pool.map(measure, sorted(args.folder.glob("*.hdr"))))
    for r, s in measured:
        ok = args.min_sun <= r["sun_elevation"] <= args.max_sun and 4 <= r["sun/sky on ground"] <= 10
        print(("use  " if ok else "skip ") + "  ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{v:32s}" for k, v in r.items()))
        if ok:
            results.append(r)
            skies.append(s)
    print(f"\n{len(results)} panoramas used. Median, 10 %, 90 %:")
    for k in list(results[0])[1:]:
        print(f"  {k:22s}" + "".join(f"{v:8.2f}" for v in np.percentile([r[k] for r in results], [50, 10, 90])))
    print("\nSky luminance as a multiple of the sunlit white wall (albedo 0.75), then b* relative to that wall, then blue/red")
    for name in AZIMUTHS:
        for e in ELEVATIONS:
            v = np.array([s[name, e] for s in skies])
            mid, lo, hi = np.percentile(v[:, 0], [50, 10, 90])
            print(f"  {name:11s}{e:4d} deg  Y {mid:.2f} ({lo:.2f}-{hi:.2f})   b* {np.median(v[:, 1]):6.1f}   B/R {np.median(v[:, 2]):.2f}")


if __name__ == "__main__":
    main()
