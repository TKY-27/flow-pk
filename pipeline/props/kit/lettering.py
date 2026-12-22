"""Hand lettering: capitals and figures written with a pen by one careful person, never the same twice."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

#: Strokes on a cell 1 wide and 1 high, origin bottom left. Curves are sampled polylines.
_arc = lambda cx, cy, rx, ry, a0, a1, n=12: [(cx + rx * np.cos(np.radians(a)), cy + ry * np.sin(np.radians(a))) for a in np.linspace(a0, a1, n)]
GLYPHS = {
    "A": (0.72, [[(0, 0), (0.36, 1)], [(0.36, 1), (0.72, 0)], [(0.12, 0.34), (0.60, 0.36)]]),
    "C": (0.70, [_arc(0.42, 0.5, 0.42, 0.5, 48, 312, 16)]),
    "D": (0.70, [[(0.05, 1), (0.05, 0)], [(0, 1), *_arc(0.12, 0.5, 0.56, 0.5, 85, -85, 14), (0, 0)]]),
    "E": (0.60, [[(0.05, 1), (0.03, 0), (0.6, 0.02)], [(0.05, 1), (0.58, 1)], [(0.04, 0.52), (0.48, 0.53)]]),
    "I": (0.12, [[(0.06, 1), (0.06, 0)]]),
    "L": (0.55, [[(0.05, 1), (0.04, 0), (0.55, 0.02)]]),
    "M": (0.90, [[(0.02, 0), (0.08, 1), (0.45, 0.30), (0.82, 1), (0.88, 0)]]),
    "N": (0.72, [[(0.03, 0), (0.04, 1), (0.68, 0.02), (0.70, 1)]]),
    "O": (0.80, [_arc(0.40, 0.5, 0.40, 0.51, 100, 468, 22)]),
    "P": (0.60, [[(0.05, 0), (0.05, 1)], [(0.02, 0.98), *_arc(0.22, 0.74, 0.36, 0.25, 85, -85, 12), (0.04, 0.48)]]),
    "R": (0.66, [[(0.05, 0), (0.05, 1)], [(0.02, 0.98), *_arc(0.22, 0.74, 0.36, 0.25, 85, -85, 12), (0.06, 0.49)], [(0.24, 0.49), (0.66, 0)]]),
    "S": (0.58, [[*_arc(0.30, 0.75, 0.26, 0.25, 35, 260, 12), *_arc(0.28, 0.25, 0.28, 0.26, 80, -150, 14)]]),
    "T": (0.70, [[(0, 1), (0.70, 0.99)], [(0.36, 1), (0.34, 0)]]),
    "U": (0.70, [[(0.03, 1), (0.03, 0.35), *_arc(0.35, 0.32, 0.32, 0.32, 185, 355, 10), (0.68, 1)]]),
    "V": (0.70, [[(0, 1), (0.35, 0), (0.70, 1)]]),
    "0": (0.62, [_arc(0.31, 0.5, 0.31, 0.5, 100, 465, 20)]),
    "1": (0.30, [[(0.0, 0.78), (0.20, 1), (0.20, 0)]]),
    "2": (0.60, [[*_arc(0.30, 0.72, 0.28, 0.28, 165, -20, 12), (0.02, 0.02), (0.60, 0.03)]]),
    "4": (0.66, [[(0.46, 0), (0.46, 1), (0.0, 0.32), (0.66, 0.33)]]),
    "/": (0.45, [[(0, -0.05), (0.45, 1.05)]]),
    ".": (0.08, [[(0.03, 0), (0.05, 0.02)]]),
    "-": (0.40, [[(0.02, 0.48), (0.38, 0.50)]]),
    " ": (0.42, []),
}


def write(img, text, x, y, cap, pen, px, rng, slant=0.05, gap=0.24, rise=0.0):
    """Draws into a float ink image (h, w), baseline start x, y in mm from the bottom left. Returns the end x."""
    h, w = img.shape
    for ch in text:
        width, strokes = GLYPHS[ch]
        size = cap * rng.normal(1, 0.035)
        dy = rng.normal(0, 0.03 * cap)
        tilt = slant + rng.normal(0, 0.025)
        for s in strokes:
            p = np.array(s, float)
            # Resample, add the wobble of a hand and pressure at both ends.
            seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
            t = np.concatenate([[0], np.cumsum(seg)])
            n = max(4, int(t[-1] * cap * px / 2))
            u = np.linspace(0, t[-1], n)
            q = np.column_stack([np.interp(u, t, p[:, k]) for k in (0, 1)])
            q += np.column_stack([ndimage.gaussian_filter1d(rng.normal(0, 1, n), n / 5, mode="nearest") for _ in (0, 1)]) * 0.035 + rng.normal(0, 0.012, 2)
            r = pen / 2 * (0.86 + 0.22 * np.abs(np.linspace(-1, 1, n)) ** 3 + 0.06 * ndimage.gaussian_filter1d(rng.normal(0, 1, n), 6))
            X = (x + (q[:, 0] + tilt * q[:, 1]) * size) * px
            Y = h - (y + dy + q[:, 1] * size + rise * (x)) * px
            layer = Image.new("L", (w * 2, h * 2), 0)
            d = ImageDraw.Draw(layer)
            for a, b, c in zip(X, Y, r * px):
                d.ellipse(((a - c) * 2, (b - c) * 2, (a + c) * 2, (b + c) * 2), fill=255)
            a = np.asarray(layer.resize((w, h), Image.LANCZOS), np.float32) / 255
            img += (1 - img) * a * 0.86  # crossing strokes go darker, as felt pens do
        x += (width + gap * rng.normal(1, 0.12)) * size
    return x
