"""Texture pages for props: small pictures of real parts packed into one material each, placed by name.

The layout depends only on the sizes below, so geometry can be built without painting. Paint with
    uv run python -m city.objects.sheets [sheet_vehicle ...]      writes build/textures/<sheet>/
A page spans 16 m of texture space (`tile_m`), so a texel is wide enough for the exporter's steps.
"""
from __future__ import annotations

import functools
import hashlib
import json
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .core import SHEET, Skin

PX, PAD = 2048, 8
LOCK = Path(__file__).with_name("layout.json")
#: sheet -> item -> (width, height, painter). Painters are registered beside the props that use them.
SHEETS: dict[str, dict] = {"sheet_vehicle": {}, "sheet_kit": {}, "sheet_cloth": {}, "sheet_leaf": {}}


def item(sheet, name, w, h, **kw):
    def keep(f):
        SHEETS[sheet][name] = (w, h, functools.partial(f, **kw) if kw else f)
        return f
    return keep


@dataclass
class Art:
    """A picture w x h pixels at `mm` millimetres per pixel. Row 0 is the top."""
    w: int
    h: int
    mm: float = 1.0
    seed: int = 1
    rgb: np.ndarray = field(init=False)
    height: np.ndarray = field(init=False)
    rough: np.ndarray = field(init=False)
    metal: np.ndarray = field(init=False)
    normal: np.ndarray | None = None  # overrides the slope of `height`

    def __post_init__(self):
        self.rgb = np.full((self.h, self.w, 3), .5)
        self.height = np.zeros((self.h, self.w))
        self.rough, self.metal = np.full((self.h, self.w), .5), np.zeros((self.h, self.w))
        self.rng = np.random.default_rng(self.seed)
        self.y, self.x = np.mgrid[0:self.h, 0:self.w] + .5
        self.u, self.v = self.x / self.w, 1 - self.y / self.h  # 0..1, v upwards

    def lay(self, mask, rgb=None, rough=None, metal=None, height=None):
        m = np.clip(np.asarray(mask, float), 0, 1)
        if rgb is not None:
            self.rgb += (np.asarray(rgb, float) - self.rgb) * m[..., None]
        for name, val in (("rough", rough), ("metal", metal), ("height", height)):
            if val is not None:
                a = getattr(self, name)
                a += (np.asarray(val, float) - a) * m
        return self

    def rect(self, x0, y0, x1, y1, r=0.0, soft=1.0):
        """Rounded box in pixels, y downwards, as an antialiased mask."""
        qx, qy = np.abs(self.x - (x0 + x1) / 2) - (x1 - x0) / 2 + r, np.abs(self.y - (y0 + y1) / 2) - (y1 - y0) / 2 + r
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
        return np.clip(.5 - d / soft, 0, 1)

    def disc(self, x, y, r, soft=1.0):
        return np.clip(.5 - (np.hypot(self.x - x, self.y - y) - r) / soft, 0, 1)

    def noise(self, scale, octaves=3, seed=0):
        """Smooth noise in about -1..1 with features of `scale` pixels."""
        rng = np.random.default_rng([self.seed, seed])
        out = np.zeros((self.h, self.w))
        for k in range(octaves):
            q = max(scale / 2 ** k, 1)
            g = rng.normal(size=(int(self.h / q) + 4, int(self.w / q) + 4))
            out += ndimage.map_coordinates(ndimage.spline_filter(g), [self.y / q + 1, self.x / q + 1], order=3, prefilter=False) / 2 ** k
        return out / 1.6

    def text(self, words, x, y, size, face="BarlowCondensed-SemiBold", anchor="mm", spacing=0.0):
        from textures.signs import font
        from PIL import ImageDraw
        k = 3
        im = Image.new("L", (self.w * k, self.h * k), 0)
        f = font(face, int(size * k))
        d = ImageDraw.Draw(im)
        if spacing:
            total = sum(d.textlength(c, f) + spacing * k for c in words)
            q = x * k - total / 2
            for c in words:
                d.text((q, y * k), c, 255, f, anchor="lm")
                q += d.textlength(c, f) + spacing * k
        else:
            d.text((x * k, y * k), words, 255, f, anchor=anchor)
        return np.asarray(im.resize((self.w, self.h), Image.LANCZOS), float) / 255

    def poly(self, pts):
        from PIL import ImageDraw
        k = 4
        im = Image.new("L", (self.w * k, self.h * k), 0)
        ImageDraw.Draw(im).polygon([(a * k, b * k) for a, b in pts], 255)
        return np.asarray(im.resize((self.w, self.h), Image.BOX), float) / 255

    def lines(self, paths, width):
        """Antialiased strokes in pixels."""
        from PIL import ImageDraw
        k = 4
        im = Image.new("L", (self.w * k, self.h * k), 0)
        d = ImageDraw.Draw(im)
        for p in paths:
            d.line([(a * k, b * k) for a, b in p], 255, max(1, round(width * k)), joint="curve")
        return np.asarray(im.resize((self.w, self.h), Image.BOX), float) / 255

    def maps(self):
        """albedo (linear), normal xy, roughness, metalness."""
        gx, gy = np.gradient(self.height / self.mm, axis=1), -np.gradient(self.height / self.mm, axis=0)
        n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        n = n if self.normal is None else self.normal
        return np.clip(self.rgb, 0, 1), n, np.clip(self.rough, .04, 1), np.clip(self.metal, 0, 1)


def srgb(h):
    """Hex or 0-255 triple to linear."""
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)] if isinstance(h, str) else h, float) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


# --- layout ---------------------------------------------------------------------------------------------------------------
@functools.cache
def layout(sheet):
    """item -> x, y, w, h in pixels, y from the top. Shelves by height, then by name, so the result is stable."""
    out, x, y, shelf = {}, 0, 0, 0
    for name, (w, h, _) in sorted(SHEETS[sheet].items(), key=lambda q: (-q[1][1], -q[1][0], q[0])):
        if x + w + 2 * PAD > PX:
            x, y, shelf = 0, y + shelf, 0
        out[name] = (x + PAD, y + PAD, w, h)
        x, shelf = x + w + 2 * PAD, max(shelf, h + 2 * PAD)
    assert y + shelf <= PX, f"{sheet} is full: {y + shelf}"
    return out


def digest(sheet) -> str:
    """Names the layout. `layout.json` keeps the one that was last painted, and a test compares the two."""
    return hashlib.sha1(repr(sorted(layout(sheet).items())).encode()).hexdigest()[:12]


def where(name):
    for sheet, items in SHEETS.items():
        if name in items:
            return sheet, layout(sheet)[name]
    raise KeyError(name)


def on(k: Skin, name, uv01) -> Skin:
    """Lays the skin on a named picture: (0, 0) its lower left corner, (1, 1) its upper right."""
    _, (x, y, w, h) = where(name)
    q = np.asarray(uv01, float)
    # Half a texel in from the edge, so filtering never reaches the neighbour.
    u, v = x + .5 + np.clip(q[:, 0], 0, 1) * (w - 1), y + .5 + (1 - np.clip(q[:, 1], 0, 1)) * (h - 1)
    return replace(k, uv=np.stack([u / PX, 1 - v / PX], 1) * SHEET)


def project(k: Skin, name, origin, right, up, size) -> Skin:
    """Picture thrown on the skin along the normal of (right, up). `origin` is its lower left corner, metres."""
    d = k.V - np.asarray(origin, float)
    return on(k, name, np.stack([d @ np.asarray(right, float) / size[0], d @ np.asarray(up, float) / size[1]], 1))


SWATCH = 20


def swatch(k: Skin, name) -> Skin:
    """One flat colour of the vehicle page."""
    return on(k, "sw_" + name, np.full((len(k.V), 2), .5))


def flat(sheet, name, rgb, rough, metal=0.0):
    @item(sheet, name, SWATCH, SWATCH)
    def paint(a):
        a.rgb[:], a.rough[:], a.metal[:] = rgb, rough, metal


# --- painting ---------------------------------------------------------------------------------------------------------------
def paint(sheet):
    from textures.core import OUT, to_srgb8
    rgb, nrm = np.full((PX, PX, 3), .3), np.zeros((PX, PX, 3))
    nrm[..., 2] = 1
    rough, metal = np.full((PX, PX), .6), np.zeros((PX, PX))
    for name, (x, y, w, h) in layout(sheet).items():
        art = Art(w, h, seed=sum(map(ord, name)))
        got = SHEETS[sheet][name][2](art)
        a, n, r, m = (got if isinstance(got, Art) else art).maps()
        ys, xs = np.clip(np.arange(-PAD, h + PAD), 0, h - 1), np.clip(np.arange(-PAD, w + PAD), 0, w - 1)
        at = np.s_[y - PAD:y + h + PAD, x - PAD:x + w + PAD]
        rgb[at], nrm[at], rough[at], metal[at] = (q[ys][:, xs] for q in (a, n, r, m))
    out = OUT / sheet
    out.mkdir(parents=True, exist_ok=True)
    save = lambda f, q: Image.fromarray(q).save(out / f)
    save("albedo.png", to_srgb8(rgb))
    save("normal.png", ((nrm * .5 + .5) * 255 + .5).astype("u1"))
    save("orm.png", (np.stack([np.ones_like(rough), rough, metal], -1) * 255 + .5).astype("u1"))
    save("height.png", np.full((PX, PX), 128, "u1"))
    (out / "meta.json").write_text(json.dumps(dict(name=sheet, albedo_mean=[.3, .3, .3], roughness_mean=.5, height_min_mm=0, height_max_mm=1)))
    LOCK.write_text(json.dumps(json.loads(LOCK.read_text() if LOCK.exists() else "{}") | {sheet: digest(sheet)}, indent=1, sort_keys=True) + "\n")
    print(sheet, len(layout(sheet)), "pictures,", f"{sum(w * h for _, _, w, h in layout(sheet).values()) / PX ** 2:.0%} full")


if __name__ == "__main__":
    import city.objects  # noqa: F401  registers every painter
    from city.objects import sheets as me
    for q in sys.argv[1:] or me.SHEETS:
        me.paint(q)
