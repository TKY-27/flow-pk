# /// script
# dependencies = ["pillow", "numpy"]
# ///
"""Compare a game screenshot with reference photographs.

  uv run tools/reference/compare.py SHOT REF [REF ...] [--out sheet.jpg] [--box name=x,y,w,h ...]
  uv run tools/reference/compare.py --calibrate DIR [DIR ...]      rewrite photo_ranges.json from photographs
  uv run tools/reference/compare.py --separate PHOTOS -- GAMES     how well each metric tells the two sets apart
  uv run tools/reference/compare.py --self-test

--box measures a named patch of SHOT, in fractions of its width and height. Two boxes named lit and shade also give
their ratio. Prefix with an image number to measure a reference, for example 1:lit=0.2,0.3,0.05,0.05 (0 is SHOT).

Metrics are display-referred: they describe the finished 8-bit picture. Red cells fall outside the 10-90 % range of the
calibrated photographs. That is a reason to look, not a verdict. docs/reference/visual-standard.md says which to trust.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

RANGES = Path(__file__).with_name("photo_ranges.json")
WIDTH = 1920  # wider images are reduced to the game's output width; narrower ones are never enlarged
LUMA = np.array([0.2126, 0.7152, 0.0722])


def load(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if im.width > WIDTH:
            im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
        return np.asarray(im, np.float32)


def to_linear(srgb):
    s = srgb / 255
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def to_lab(linear):
    xyz = linear @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / [0.9505, 1, 1.089]
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def blocks(plane, n=8):
    h, w = (s // n * n for s in plane.shape)
    return plane[:h, :w].reshape(h // n, n, w // n, n).swapaxes(1, 2).reshape(-1, n, n)


def sky_mask(lab, grey):
    """Blue pixels connected to the top edge by an unbroken column."""
    step = np.abs(np.diff(grey, axis=0, prepend=grey[:1])) < 6
    return np.logical_and.accumulate((lab[..., 2] < -8) & (lab[..., 0] > 20) & step, axis=0)


def edge_profiles(grey, count=600, reach=9):
    """Luma profiles across strong, isolated, nearly axis-aligned edges, normalised so the plateaus sit at 0 and 1."""
    rows = []
    for plane in (grey, grey.T):
        grad = np.zeros_like(plane)
        grad[:, 1:-1] = plane[:, 2:] - plane[:, :-2]
        across = np.abs(np.gradient(plane, axis=0))
        inner = np.abs(grad[:, reach:-reach])
        peak = (inner > 50) & (inner >= np.abs(grad[:, reach - 1:-reach - 1])) & (inner > np.abs(grad[:, reach + 1:-reach + 1]))
        peak &= across[:, reach:-reach] < inner * 0.15
        ys, xs = np.nonzero(peak)
        if len(ys) == 0:
            continue
        pick = np.linspace(0, len(ys) - 1, min(count, len(ys))).astype(int)
        p = plane[ys[pick, None], xs[pick, None] + reach + np.arange(-reach, reach + 1)]
        rows.append(np.where(p[:, :1] > p[:, -1:], 255 - p, p))
    if not rows:
        return np.empty((0, 2 * reach + 1))
    p = np.concatenate(rows)
    low, high = np.median(p[:, :4], 1), np.median(p[:, -4:], 1)
    quiet = (np.ptp(p[:, :4], 1) < 10) & (np.ptp(p[:, -4:], 1) < 10) & (high - low > 40) & (high < 250) & (low > 5)
    return (p[quiet] - low[quiet, None]) / (high - low)[quiet, None]


def metrics(srgb):
    linear = to_linear(srgb)
    lab = to_lab(linear)
    grey = srgb @ LUMA.astype(np.float32)
    light, chroma = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    sky = sky_mask(lab, grey)
    ground = ~sky
    m = {}

    m["clipped_%"] = 100 * np.mean(srgb.min(-1) >= 253)
    m["crushed_%"] = 100 * np.mean(srgb.max(-1) <= 4)
    m["L_p1"], m["L_p50"], m["L_p99"] = np.percentile(light, [1, 50, 99])
    top = np.histogram(srgb.max(-1), bins=[225, 240, 253, 256])[0] / [15, 13, 3]
    m["white_spike"] = top[2] / (top[0] + top[1] + 1) * 2 if srgb.max() >= 253 else 0.0  # pile-up at the limit against the shoulder

    if ground.sum() > 1000:
        m["chroma_p50"], m["chroma_p95"] = np.percentile(chroma[ground], [50, 95])
        m["vivid_%"] = 100 * np.mean(chroma[ground] > 60)

    if sky.mean() > 0.03:
        rows = np.nonzero(sky.sum(1) > 0.1 * sky.shape[1])[0]
        if len(rows) > 40:
            y = np.where(sky, linear @ LUMA, np.nan)
            band = max(len(rows) // 10, 4)
            high, low = (np.nanmedian(y[r]) for r in (rows[:band], rows[-band:]))
            m["sky_low/high"] = low / high
            m["sky_chroma_high"] = np.median(chroma[rows[:band]][sky[rows[:band]]])
            m["sky_chroma_low"] = np.median(chroma[rows[-band:]][sky[rows[-band:]]])

    b = blocks(grey)
    # Second differences cancel shading gradients; their deviation is 6 times that of the pixel noise.
    d2 = b[:, :-2, :-2] - 2 * b[:, :-2, 1:-1] + b[:, :-2, 2:] - 2 * (b[:, 1:-1, :-2] - 2 * b[:, 1:-1, 1:-1] + b[:, 1:-1, 2:]) \
        + b[:, 2:, :-2] - 2 * b[:, 2:, 1:-1] + b[:, 2:, 2:]
    noise, level = d2.std((1, 2)) / 6, b.mean((1, 2))
    usable = (level > 12) & (level < 243)
    if usable.sum() > 100:
        m["noise_floor"] = np.percentile(noise[usable], 10)
        m["dead_flat_%"] = 100 * np.mean(b[usable].std((1, 2)) < 0.35)
        m["texture_p50"] = np.median(b[usable].std((1, 2)))
        quiet = noise[usable] <= np.percentile(noise[usable], 30)
        big = blocks(grey, 64)
        tone = big.mean((1, 2))
        fine = np.median(np.abs(np.diff(big, axis=2)), (1, 2))
        calm = (fine < 2.5) & (tone > 60) & (tone < 245)
        if calm.sum() >= 8:  # slow unevenness on surfaces that look plain
            m["plain_drift_%"] = 100 * np.median(big[calm].reshape(calm.sum(), 8, 8, 8, 8).mean((2, 4)).std((1, 2)) / tone[calm])
        dark = quiet & (level[usable] < 90)
        bright = quiet & (level[usable] > 160)
        if dark.sum() > 50 and bright.sum() > 50:
            m["noise_dark/bright"] = np.median(noise[usable][dark]) / max(np.median(noise[usable][bright]), 0.05)

    p = edge_profiles(grey)
    if len(p) >= 30:
        fine = np.linspace(0, p.shape[1] - 1, 181)
        middle = np.median([np.interp(fine, np.arange(p.shape[1]), row) for row in p], 0)
        m["edge_width_px"] = (np.argmax(middle > 0.9) - np.argmax(middle > 0.1)) / 10
        m["halo_%"] = 100 * np.median(p[:, 10:16].max(1) - 1 + -p[:, 3:9].min(1)) / 2

    size = 2 ** int(np.log2(min(grey.shape)))
    cy, cx = (s // 2 for s in grey.shape)
    square = grey[cy - size // 2:cy + size // 2, cx - size // 2:cx + size // 2]
    window = np.hanning(size)
    power = np.abs(np.fft.rfft2((square - square.mean()) * window * window[:, None])) ** 2
    radius = np.hypot(np.fft.fftfreq(size)[:, None], np.fft.rfftfreq(size))
    centres = np.geomspace(4 / size, 0.35, 14)
    ring = [power[(radius >= lo) & (radius < hi)].mean() for lo, hi in zip(centres[:-1], centres[1:])]
    m["spectrum_slope"] = np.polyfit(np.log(np.sqrt(centres[:-1] * centres[1:])), np.log(np.array(ring) + 1e-6), 1)[0]
    return {k: float(v) for k, v in m.items()}


def measure_box(srgb, spec):
    h, w = srgb.shape[:2]
    x, y, bw, bh = (float(v) for v in spec.split(","))
    patch = srgb[int(y * h):max(int((y + bh) * h), int(y * h) + 1), int(x * w):max(int((x + bw) * w), int(x * w) + 1)]
    if patch.size == 0:
        raise SystemExit(f"box outside the image: {spec}")
    linear = to_linear(patch).reshape(-1, 3)
    lum = linear @ LUMA
    lab = to_lab(linear.mean(0))
    return {"Y": round(float(lum.mean()), 3), "rgb": patch.reshape(-1, 3).mean(0).round().astype(int).tolist(), "Lab": lab.round(1).tolist(),
            "contrast": round(float(np.subtract(*np.percentile(lum, [95, 5])) / max(np.add(*np.percentile(lum, [95, 5])), 1e-6)), 3)}


def ranges_for(name):
    return json.loads(RANGES.read_text())["ranges"].get(name) if RANGES.exists() else None


def table(names, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    lines = [["metric", *names, "photo range"]]
    flags = [[False] * (len(names) + 2)]
    for k in keys:
        band = ranges_for(k)
        lines.append([k, *(f"{r[k]:.2f}" if k in r else "-" for r in rows), f"{band[0]:.2f} .. {band[1]:.2f}" if band else "-"])
        flags.append([False, *(bool(band) and k in r and not band[0] <= r[k] <= band[1] for r in rows), False])
    return lines, flags


def sheet(images, names, rows, out):
    width = 760
    height = max(round(im.shape[0] * width / im.shape[1]) for im in images)
    lines, flags = table(names, rows)
    font, step = ImageFont.load_default(20), 28
    columns = min(len(images), 3)
    grid = -(-len(images) // columns)
    label = 210
    cell = max(170, (max(columns, 2) * width - label - 190) // len(images))
    total = max(columns * width, label + cell * len(images) + 190)
    canvas = Image.new("RGB", (total, grid * (height + 94) + step * len(lines) + 12), (18, 18, 18))
    draw = ImageDraw.Draw(canvas)
    for i, im in enumerate(images):
        x, y = i % columns * width, i // columns * (height + 94)
        small = Image.fromarray(im.astype(np.uint8))
        small.thumbnail((width - 6, height))
        canvas.paste(small, (x, y))
        counts = np.histogram(im @ LUMA, bins=128, range=(0, 256))[0].astype(float)
        counts = np.sqrt(counts / counts.max()) * 58
        for j, c in enumerate(counts):
            draw.rectangle((x + j * 5, y + height + 62 - c, x + j * 5 + 3, y + height + 62), fill=(200, 200, 200))
        draw.text((x + 4, y + height + 66), names[i], fill=(255, 220, 90), font=font)
    top = grid * (height + 94) + 6
    for r, (line, bad) in enumerate(zip(lines, flags)):
        for c, (text, red) in enumerate(zip(line, bad)):
            x = 6 if c == 0 else label + (c - 1) * cell
            draw.text((x, top + r * step), text[:cell // 11], fill=(255, 90, 80) if red else (225, 225, 225), font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, quality=92)


def pictures(paths):
    return sorted(f for p in map(Path, paths) for f in (p.iterdir() if p.is_dir() else [p])
                  if f.suffix.lower() in (".jpg", ".jpeg", ".png"))


def measure_all(paths):
    from concurrent.futures import ProcessPoolExecutor
    files = pictures(paths)
    with ProcessPoolExecutor(4) as pool:  # the machine is shared
        return files, list(pool.map(measure_file, files, chunksize=4))


def measure_file(path):
    return metrics(load(path))


def calibrate(paths):
    files, rows = measure_all(paths)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    bands = {k: [round(float(v), 3) for v in np.percentile([r[k] for r in rows if k in r], [10, 90])] for k in keys}
    RANGES.write_text(json.dumps({"photographs": len(files), "percentiles": [10, 90], "ranges": bands}, indent=1) + "\n")
    print(RANGES.read_text())


def separate(photos, games):
    """AUC: chance that a random photo scores above a random game frame. 0.5 means the metric is useless."""
    (pf, photo), (gf, game) = measure_all(photos), measure_all(games)
    print(f"{len(pf)} photographs, {len(gf)} game frames\n{'metric':20s}{'photo med':>10s}{'game med':>10s}{'AUC':>7s}")
    for k in dict.fromkeys(k for r in photo + game for k in r):
        a, b = (np.array([r[k] for r in rows if k in r]) for rows in (photo, game))
        if len(a) and len(b):
            auc = np.mean((a[:, None] > b) + 0.5 * (a[:, None] == b))
            print(f"{k:20s}{np.median(a):10.2f}{np.median(b):10.2f}{auc:7.2f}")


def self_test():
    rng = np.random.default_rng(1)
    ramp = np.repeat(np.linspace(80, 160, 512)[None, :, None], 512, 0).repeat(3, 2)
    clean, noisy = metrics(ramp.astype(np.float32)), metrics((ramp + rng.normal(0, 3, (512, 512, 1))).astype(np.float32))
    assert clean["noise_floor"] < 0.1 and 2 < noisy["noise_floor"] < 3.2, (clean["noise_floor"], noisy["noise_floor"])
    step = np.full((512, 512), 60.0)
    step[:, 256:] = 180
    assert metrics(np.repeat(step[..., None], 3, 2).astype(np.float32))["halo_%"] < 0.5
    step[:, 256:258], step[:, 254:256] = 204, 36
    halo = metrics(np.repeat(step[..., None], 3, 2).astype(np.float32))["halo_%"]
    assert 15 < halo < 25, halo
    white = metrics(np.full((512, 512, 3), 255, np.float32))
    assert white["clipped_%"] == 100
    assert abs(measure_box(ramp.astype(np.float32), "0,0,1,1")["Lab"][1]) < 0.2
    print("ok")


def main():
    if "--self-test" in sys.argv:
        return self_test()
    if "--separate" in sys.argv:
        rest = sys.argv[sys.argv.index("--separate") + 1:]
        return separate(rest[:rest.index("--")], rest[rest.index("--") + 1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("images", nargs="+")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("build/reference/compare.jpg"))
    parser.add_argument("--box", action="append", default=[], metavar="[N:]name=x,y,w,h")
    args = parser.parse_args()
    if args.calibrate:
        return calibrate(args.images)

    images = [load(p) for p in args.images]
    names = [("SHOT " if i == 0 else f"REF{i} ") + Path(p).parent.name[:10] + "/" + Path(p).stem[:14] for i, p in enumerate(args.images)]
    rows = [metrics(im) for im in images]
    sheet(images, names, rows, args.out)
    for line, bad in zip(*table(names, rows)):
        print("  ".join(f"{t + ('*' if b else ''):>22s}" for t, b in zip(line, bad)))
    print("* outside the 10-90 % range of the calibrated photographs")

    measured = {}
    for spec in args.box:
        name, box = spec.split("=")
        index, _, label = name.rpartition(":")
        i = int(index or 0)
        measured[i, label] = measure_box(images[i], box)
        print(names[i], label, measured[i, label])
    for i in range(len(images)):
        if (i, "lit") in measured and (i, "shade") in measured:
            lit, shade = measured[i, "lit"], measured[i, "shade"]
            print(f"{names[i]}: lit/shade {lit['Y'] / max(shade['Y'], 1e-4):.2f}, shade b* shift {shade['Lab'][2] - lit['Lab'][2]:+.1f}")
    print("sheet:", args.out)


if __name__ == "__main__":
    main()
