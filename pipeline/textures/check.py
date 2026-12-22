"""Contract checks on the built library: run after textures.build.

    uv run python -m textures.check            measures every set in materials.toml
    uv run python -m textures.check --seeds    also rebuilds two sets and compares them byte for byte
"""
import hashlib
import json
import sys

import cv2
import numpy as np

from .build import build, rows
from .core import OUT, luma

WHITE = {"render_white", "render_warm", "enamel_white", "steel_painted_white", "membrane_white", "tile_white_glazed", "plasterboard", "precast_white", "plastic_white"}


def linear(a):
    a = a.astype(np.float32) / 255
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def seam(a):
    """Jump across the wrap edge over the 99th percentile jump between interior neighbours. Above 1 a seam could show."""
    a = a.astype(np.float32)
    a = a.reshape(*a.shape[:2], -1)
    worst = 0
    for axis in (0, 1):
        inner = np.abs(np.diff(a, axis=axis)).mean(axis=(1 - axis, 2))
        wrap = np.abs(np.take(a, 0, axis) - np.take(a, -1, axis)).mean()
        worst = max(worst, wrap / (np.percentile(inner, 99) + 0.5))
    return worst


def check(name, row):
    folder = OUT / name
    meta = json.loads((folder / "meta.json").read_text())
    read = lambda f: cv2.imread(str(folder / f"{f}.png"), cv2.IMREAD_UNCHANGED)
    albedo, normal, orm, height = (read(f) for f in ("albedo", "normal", "orm", "height"))
    bad = []
    for label, a, depth in (("albedo", albedo, np.uint8), ("normal", normal, np.uint8), ("orm", orm, np.uint8), ("height", height, np.uint16)):
        if a.shape[:2] != (row["res"], row["res"]) or a.dtype != depth:
            bad.append(f"{label} is {a.shape} {a.dtype}")
        if seam(a) > 1.35:
            bad.append(f"{label} seam {seam(a):.2f}")
    if abs(meta["tile_m"] - row["tile_m"]) > 1e-6:
        bad.append(f"tile {meta['tile_m']} against {row['tile_m']}")
    length = np.linalg.norm(normal.astype(np.float32) / 127.5 - 1, axis=-1)
    if np.abs(length - 1).max() > 0.02:
        bad.append(f"normal length off by {np.abs(length - 1).max():.3f}")
    y = luma(linear(albedo[..., ::-1]))
    if name in WHITE and not (0.60 <= y.mean() and np.percentile(y, 99.9) <= 0.81):
        bad.append(f"white albedo mean {y.mean():.3f}, p99.9 {np.percentile(y, 99.9):.3f}")
    if y.max() > 0.92 or y.min() < 0.003:
        bad.append(f"albedo range {y.min():.3f}-{y.max():.3f}")
    return bad, y.mean(), y.std()


if __name__ == "__main__":
    failures = 0
    for name, row in rows().items():
        bad, mean, spread = check(name, row)
        failures += bool(bad)
        print(f"{name:22} albedo {mean:.3f} +- {spread:.3f}  {'; '.join(bad) or 'ok'}")
    if "--seeds" in sys.argv:
        for name in ("steel_painted_white", "render_warm"):
            digest = lambda: hashlib.sha256(b"".join((OUT / name / f"{f}.png").read_bytes() for f in ("albedo", "normal", "orm", "height"))).hexdigest()
            before = digest()
            build(name)
            same = before == digest()
            failures += not same
            print(f"{name:22} rebuild {'identical' if same else 'DIFFERS'}")
    raise SystemExit(bool(failures))
