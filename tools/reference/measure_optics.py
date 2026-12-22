# /// script
# dependencies = ["pillow", "numpy"]
# ///
"""Measurements behind docs/reference/visual-standard.md that need a hand-picked frame.

  uv run tools/reference/measure_optics.py bands IMAGE y0,y1 [y0,y1 ...]   contrast and black level of horizontal bands
  uv run tools/reference/measure_optics.py corners DIR                     mean corner to centre luminance of many frames
  uv run tools/reference/measure_optics.py horizon IMAGE x0,x1,y0,y1      bow of the strongest edge inside a window
All positions are fractions of the image.
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("compare", Path(__file__).with_name("compare.py"))
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def bands(path, *ranges):
    linear = compare.to_linear(compare.load(path))
    y = linear @ compare.LUMA
    for r in ranges:
        a, b = (int(float(v) * len(y)) for v in r.split(","))
        lo, mid, hi = np.percentile(y[a:b], [2, 50, 98])
        dark = linear[a:b][y[a:b] <= lo].mean(0)
        print(f"{r:12s} p2 {lo:.3f}  p50 {mid:.3f}  p98 {hi:.3f}  contrast {(hi - lo) / (hi + lo):.2f}  dark blue/red {dark[2] / max(dark[0], 1e-4):.2f}")


def corners(folder):
    ratios = []
    for path in compare.pictures([folder]):
        y = compare.to_linear(compare.load(path)) @ compare.LUMA
        h, w = y.shape
        r = np.hypot(*np.meshgrid(np.linspace(-1, 1, w), np.linspace(-1, 1, h))) / np.sqrt(2)
        ratios.append(np.log2((y[r > 0.85].mean() + 1e-3) / (y[r < 0.35].mean() + 1e-3)))
    q = np.percentile(ratios, [25, 50, 75])
    print(f"{len(ratios)} frames, corner against centre in stops: median {q[1]:+.2f}, middle half {q[0]:+.2f} to {q[2]:+.2f}")


def horizon(path, window):
    grey = compare.load(path) @ compare.LUMA
    h, w = grey.shape
    x0, x1, y0, y1 = (float(v) for v in window.split(","))
    part = grey[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    row = np.abs(part[4:] - part[:-4]).argmax(0) + 2 + int(y0 * h)
    x = (np.arange(part.shape[1]) + int(x0 * w)) / w * 2 - 1
    keep = np.ones(len(x), bool)
    for _ in range(4):
        fit = np.polyfit(x[keep], row[keep], 2)
        error = np.abs(np.polyval(fit, x) - row)
        keep = error < max(3 * np.median(error[keep]), 1.5)
    centre = np.polyval(fit, 0)
    print(f"{Path(path).name}: edge {(centre / h - 0.5) * 100:+.1f} % of height from the centre, bow over the full width "
          f"{fit[0] / h * 100:+.2f} % of height, inliers {keep.mean():.0%}, residual {error[keep].mean():.1f} px")


if __name__ == "__main__":
    commands = {"bands": bands, "corners": corners, "horizon": horizon}
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        raise SystemExit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
