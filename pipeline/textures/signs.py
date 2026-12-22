"""Signs, plates, papers and road markings. Wording comes from src/game/story/world.json, so a sign is never invented here.

    uv run python -m textures.signs [signs:road ...]

Writes build/textures/signs/<name>/ in the decal format. Lettering is set from OFL fonts in fonts/; the municipal
mark and the pictograms are drawn by this file. Red appears only on fire equipment and prohibitions.
"""
import json
import pathlib
import sys
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .core import OUT, Tile, mix, normals, png, rgb, smooth, to_srgb8, unit
from .events import power_radii, scatter, spots

FONTS = pathlib.Path(__file__).parent / "fonts"
WORLD = json.loads((pathlib.Path(__file__).resolve().parents[2] / "src/game/story/world.json").read_text())
FOLDER = OUT / "signs"
SS = 3
SIGNS = {}

BLUE, GREEN, RED, YELLOW = "1f4e79", "1d7a4c", "b3202c", "e8b90f"
INK, PAPER, WHITE = "23272b", "ece9e0", "f0efea"


def font(name, size, weight=None):
    f = ImageFont.truetype(str(FONTS / f"{name}.ttf"), int(size))
    if weight:
        axes = f.get_variation_axes()
        f.set_variation_by_axes([32, weight] if len(axes) == 2 else [weight])
    return f


class Board:
    """A drawing surface in millimetres. Origin top left."""

    def __init__(self, w, h, ground, px_per_mm):
        self.w, self.h, self.k = w, h, px_per_mm * SS
        self.im = Image.new("RGB", (round(w * self.k), round(h * self.k)), "#" + ground)
        self.d = ImageDraw.Draw(self.im)

    def _p(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def rect(self, x, y, w, h, fill=None, line=None, width=0.0, r=0.0):
        self.d.rounded_rectangle([x * self.k, y * self.k, (x + w) * self.k, (y + h) * self.k], r * self.k,
                                 fill=fill and "#" + fill, outline=line and "#" + line, width=round(width * self.k))

    def disc(self, x, y, r, fill=None, line=None, width=0.0):
        self.d.ellipse([(x - r) * self.k, (y - r) * self.k, (x + r) * self.k, (y + r) * self.k], fill=fill and "#" + fill,
                       outline=line and "#" + line, width=round(width * self.k))

    def poly(self, pts, fill):
        self.d.polygon(self._p(pts), fill="#" + fill)

    def line(self, pts, fill, width):
        self.d.line(self._p(pts), fill="#" + fill, width=round(width * self.k), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.disc(x, y, width / 2, fill)

    def text(self, x, y, s, size, fill, face="Inter", weight=600, anchor="ls", fit=None, leading=1.22):
        """size is the em in mm. `fit` shrinks a line to a width. Newlines set further lines."""
        f = font(face, size * self.k, weight if face in ("Inter", "Caveat", "PlayfairDisplay") else None)
        if fit:
            wide = max(self.d.textlength(t, font=f) for t in s.split("\n"))
            if wide > fit * self.k:
                return self.text(x, y, s, size * fit * self.k / wide * 0.995, fill, face, weight, anchor, None, leading)
        for i, t in enumerate(s.split("\n")):
            self.d.text((x * self.k, (y + i * size * leading) * self.k), t, font=f, fill="#" + fill, anchor=anchor)
        return size

    def array(self):
        w, h = round(self.im.width / SS) // 4 * 4, round(self.im.height / SS) // 4 * 4
        s = np.asarray(self.im.resize((w, h), Image.LANCZOS), np.float32) / 255
        return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4).astype(np.float32)


def mark(b, x, y, s, fill):
    """The city's mark: a rooftop line over water, in a square of side s."""
    u = s / 10
    b.poly([(x, y + 5.4 * u), (x + 5 * u, y + 0.6 * u), (x + 10 * u, y + 5.4 * u), (x + 8.2 * u, y + 5.4 * u), (x + 5 * u, y + 2.4 * u), (x + 1.8 * u, y + 5.4 * u)], fill)
    for k in range(2):
        yy = y + (7.0 + 1.9 * k) * u
        t = np.linspace(0, 1, 40)
        b.line([(x + 10 * u * v, yy + 0.42 * u * np.sin(v * 4 * np.pi)) for v in t], fill, 0.85 * u)


# ---------------------------------------------------------------- what time does to a sign

def finish(name, b, kind, seed, thickness=0.0, alpha=None, surface="wall", wear=1.0):
    """kind: enamel, print (vinyl on aluminium), brass, paper, card, road."""
    a = b.array()
    h, w = a.shape[:2]
    n = 1 << int(np.ceil(np.log2(max(h, w))))
    tile = Tile(n, n * (b.w / w), 5000 + seed)
    cut = lambda m: m[:h, :w]
    x, y = np.meshgrid((np.arange(w) + 0.5) * tile.px, (np.arange(h) + 0.5) * tile.px)
    edge = np.minimum(np.minimum(x, b.w - x), np.minimum(y, b.h - y))
    ink = np.abs(a - a[h // 2, 2]).sum(-1).clip(0, 1)
    if kind == "brass":
        ink = smooth(0.1, 0.5, ink)
    height = tile.zeros()[:h, :w]
    metal = np.zeros((h, w), np.float32)
    alpha = np.ones((h, w), np.float32) if alpha is None else alpha(a)
    rng = tile.rng("wear")
    if kind == "enamel":
        wear *= rng.uniform(0.15, 1.1)  # some plates were replaced last year
    dust = cut(0.5 + 0.3 * tile.noise("dust", 15, 500, 1.7)).clip(0, 1) * 0.22 * wear + 0.25 * wear * smooth(5, 0, edge)
    if kind == "enamel":
        # vitreous enamel: domed, glossy; chips at the fixings and rim go to black oxide, then rust
        height = height + 1.2 * smooth(0, 12, edge) + 0.10 * ink + 0.02 * cut(tile.noise("orange", 2, 9, 1))
        m = int(26 * wear)
        cx, cy = scatter(tile, rng, m)
        near = [(8, 8), (b.w - 8, 8), (8, b.h - 8), (b.w - 8, b.h - 8)]
        hx, hy = np.array(near).T
        cx, cy = np.r_[cx % b.w, hx + rng.normal(0, 2, 4)], np.r_[cy % b.h, hy + rng.normal(0, 2, 4)]
        pull = np.r_[power_radii(rng, m, 0.5, 5, 2.4), rng.uniform(1.5, 6.5, 4) * wear]
        chip = cut(spots(tile, cx, cy, pull, rng, wobble=0.16)) + 0.12 * cut(tile.noise("chip", 1.5, 8, 1))
        a = mix(a, rgb("2c2a2b"), smooth(1.05, 0.98, chip))
        a = mix(a, rgb("7d4526"), smooth(0.78, 0.60, chip))
        a = mix(a, rgb("9a6a3c"), 0.35 * smooth(1.9, 1.0, chip) * smooth(0.98, 1.05, chip))
        height -= 0.35 * smooth(1.05, 0.98, chip)
        rough = 0.14 + 0.6 * smooth(1.05, 0.98, chip) + 0.5 * dust
        for c in near:
            r = np.hypot(x - c[0], y - c[1])
            a = mix(a, rgb("77736c"), smooth(3.6, 3.2, r))
            height += 0.9 * np.sqrt(np.clip(1 - (r / 3.6) ** 2, 0, 1))
    elif kind == "brass":
        brushed = cut(tile.noise("brush", 0.6, 6, 0.6, stretch=50))
        tarnish = smooth(-0.6, 1.6, cut(tile.noise("tarnish", 10, 300, 1.7)) + 1.4 * smooth(9, 0, edge))
        a = mix(mix(rgb("b08d4f"), rgb("6f5531"), tarnish * 0.45) * (1 + 0.04 * brushed)[..., None], rgb("1f1a14"), ink)
        height = -0.35 * ink + 0.004 * brushed
        rough = 0.30 + 0.25 * tarnish + 0.4 * ink
        metal = (1 - ink) * (1 - 0.35 * tarnish)
    elif kind in ("paper", "card"):
        fold = np.exp(-((y - b.h * 0.5) / 0.7) ** 2) + np.exp(-((x - b.w * 0.5) / 0.7) ** 2) * (kind == "paper")
        cockle = cut(tile.noise("cockle", 30, 300, 2.6))
        height = 0.5 * cockle - 0.25 * fold
        a = a * (1 - 0.06 * fold - 0.015 * cut(tile.noise("fibre", 0.8, 4, 0.5)))[..., None]
        a = mix(a, rgb("b9a47c"), (0.20 * smooth(14, 0, edge) + 0.05) * wear)
        for tx, ty in ((14, 5), (b.w - 14, 5), (14, b.h - 5), (b.w - 14, b.h - 5)) if kind == "paper" else ():
            tape = smooth(0.6, -0.2, np.maximum(np.abs(x - tx) - 13, np.abs(y - ty) - 8))
            a = mix(a, rgb("d9cfae"), 0.45 * tape)
        rough = np.full((h, w), 0.82, np.float32)
    else:  # print
        fade = smooth(-1, 1.5, cut(tile.noise("fade", 80, 900, 2.0)))
        grey = (a @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        a = a + (grey * 1.05 + 0.03 - a) * (0.22 * wear * fade)[..., None]
        scratch = cut(tile.noise("scratch", 0.5, 9, 0.7, stretch=60, angle=float(rng.uniform(-30, 30)))) > 3.1
        a = mix(a, rgb("a9a8a4"), 0.5 * scratch)
        height = height + 0.06 * ink + 0.15 * cut(tile.noise("bend", 60, 700, 2.6)) + thickness * 0
        rough = 0.38 + 0.3 * dust + 0.1 * scratch
    a = mix(a, rgb("8b8374"), dust * (0.55 if kind != "paper" else 0.2))
    full = np.zeros((n, n), np.float32)
    full[:h, :w] = height
    nrm = normals(tile, full)[:h, :w]
    nrm[[0, -1]] = nrm[:, [0, -1]] = (0, 0, 1)
    save(name, a, alpha, nrm, rough, metal, (b.w / 1000, b.h / 1000), surface)


def save(name, a, alpha, nrm, rough, metal, size, surface):
    folder = FOLDER / name
    png(folder / "albedo.png", np.dstack([to_srgb8(np.minimum(a, 0.82)), (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)]))
    png(folder / "normal.png", ((nrm * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8))
    png(folder / "orm.png", (np.clip(np.stack([np.ones_like(rough), rough, np.broadcast_to(metal, rough.shape)], -1), 0, 1) * 255 + 0.5).astype(np.uint8))
    (folder / "meta.json").write_text(json.dumps({"size_m": [round(v, 4) for v in size], "anchor": "centre", "surface": surface}, indent=1) + "\n")


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "_".join("".join(c if c.isalnum() else " " for c in s).split())[:40]


def seed_of(name):
    return sum(ord(c) * (i + 3) for i, c in enumerate(name)) % 100000


# ---------------------------------------------------------------- layouts

def street_plate(al):
    """Enamel plate on a corner: small word for the kind of street, the name large, the parish below."""
    kinds = ("Avenida", "Rua", "Travessa", "Beco", "Largo", "Escadinhas", "Praça")
    kind = next(k for k in kinds if al.startswith(k))
    rest = al[len(kind) + 1:]
    b = Board(480, 280, WHITE, 2.1)
    b.rect(7, 7, 466, 266, line=BLUE, width=5, r=5)
    b.rect(15, 15, 450, 250, line=BLUE, width=1.3, r=2)
    b.text(240, 88, kind.upper(), 40, BLUE, "BarlowCondensed-SemiBold", anchor="ms")
    b.text(240, 172, rest, 78, BLUE, "PlayfairDisplay", 700, "ms", fit=410)
    b.line([(200, 200), (280, 200)], BLUE, 1.2)
    b.text(240, 234, "ALVAR", 22, BLUE, "BarlowCondensed-SemiBold", anchor="ms")
    finish("street_" + slug(al), b, "enamel", seed_of(al))


def house_number(n):
    b = Board(140, 120, BLUE, 4)
    b.rect(5, 5, 130, 110, line=WHITE, width=2.6, r=3)
    b.text(70, 88, str(n), 84, WHITE, "BarlowCondensed-SemiBold", anchor="ms", fit=108)
    finish(f"number_{n}", b, "enamel", 40 + n)


def wrap(b, s, size, width, weight):
    f = font("Inter", size * b.k, weight)
    out, line = [], ""
    for word in s.split():
        t = (line + " " + word).strip()
        if b.d.textlength(t, font=f) > width * b.k and line:
            out.append(line)
            line = word
        else:
            line = t
    return out + [line]


def safety(al, en, colour, picture, w=300, h=200):
    """Panel with a pictogram field, Alvarese large, English small."""
    fg = INK if colour == YELLOW else WHITE
    b = Board(w, h, colour, 3.2)
    b.rect(4, 4, w - 8, h - 8, line=fg, width=1.6, r=7)
    s = h * 0.56
    picture(b, 18, (h - s) / 2, s, fg, colour)
    x = 18 + s + 16
    size = h * 0.135
    lines_ = wrap(b, al, size, w - x - 16, 700)
    while len(lines_) > 3 or max(b.d.textlength(t, font=font("Inter", size * b.k, 700)) for t in lines_) > (w - x - 14) * b.k:
        size *= 0.93
        lines_ = wrap(b, al, size, w - x - 16, 700)
    small = wrap(b, en, size * 0.62, w - x - 16, 450)
    tall = len(lines_) * size * 1.16 + size * 0.3 + len(small) * size * 0.76
    y = (h - tall) / 2 + size * 0.88
    b.text(x, y, "\n".join(lines_), size, fg, weight=700, leading=1.16)
    b.text(x, y + len(lines_) * size * 1.16 - size * 0.10, "\n".join(small), size * 0.62, fg, weight=450)
    return b


def person(b, x, y, u, fill, run=True):
    """A stick figure in the ISO manner, u units tall 10."""
    b.disc(x + 5.7 * u, y + 1.0 * u, 0.95 * u, fill)
    if run:
        b.line([(x + 5.3 * u, y + 2.7 * u), (x + 4.4 * u, y + 5.7 * u)], fill, 1.55 * u)
        b.line([(x + 5.2 * u, y + 2.9 * u), (x + 3.0 * u, y + 3.3 * u), (x + 2.2 * u, y + 4.7 * u)], fill, 0.75 * u)
        b.line([(x + 5.3 * u, y + 3.0 * u), (x + 6.8 * u, y + 4.5 * u), (x + 8.1 * u, y + 4.0 * u)], fill, 0.75 * u)
        b.line([(x + 4.5 * u, y + 5.7 * u), (x + 6.4 * u, y + 7.0 * u), (x + 6.0 * u, y + 9.4 * u)], fill, 0.95 * u)
        b.line([(x + 4.3 * u, y + 5.8 * u), (x + 3.6 * u, y + 7.9 * u), (x + 1.4 * u, y + 8.2 * u)], fill, 0.95 * u)


def pic_exit(b, x, y, s, fg, bg):
    u = s / 10
    b.rect(x + 5.2 * u, y, 4.8 * u, 10 * u, fill=fg)
    person(b, x - 0.6 * u, y + 0.3 * u, u * 0.94, fg)
    b.d.line([], fill=None)
    b.line([(x + 5.2 * u, y), (x + 5.2 * u, y + 10 * u)], bg, 0.5 * u)


def triangle(b, x, y, s, fg, bg, inner):
    h = s * 0.90
    p = [(x + s / 2, y + 0.02 * s), (x + s, y + h), (x, y + h)]
    b.poly(p, fg)
    c = (x + s / 2, y + h * 0.66)
    b.poly([(c[0] + (q[0] - c[0]) * 0.80, c[1] + (q[1] - c[1]) * 0.80) for q in p], bg)
    inner(b, x + s * 0.27, y + h * 0.34, s * 0.46, fg)


def bolt(b, x, y, s, fg):
    b.poly([(x + .58 * s, y), (x + .26 * s, y + .62 * s), (x + .48 * s, y + .62 * s), (x + .36 * s, y + 1.12 * s), (x + .74 * s, y + .44 * s), (x + .52 * s, y + .44 * s), (x + .70 * s, y)], fg)


def bang(b, x, y, s, fg):
    b.poly([(x + .40 * s, y), (x + .60 * s, y), (x + .56 * s, y + .76 * s), (x + .44 * s, y + .76 * s)], fg)
    b.disc(x + .5 * s, y + .97 * s, .095 * s, fg)


def falling(b, x, y, s, fg):
    b.poly([(x - .2 * s, y + 1.12 * s), (x - .2 * s, y + .55 * s), (x + .28 * s, y + .55 * s), (x + .28 * s, y + 1.12 * s)], fg)
    b.disc(x + .86 * s, y + .22 * s, .10 * s, fg)
    b.line([(x + .72 * s, y + .36 * s), (x + .46 * s, y + .62 * s)], fg, .13 * s)
    b.line([(x + .72 * s, y + .36 * s), (x + .52 * s, y + .24 * s)], fg, .07 * s)
    b.line([(x + .46 * s, y + .62 * s), (x + .44 * s, y + .34 * s)], fg, .08 * s)


warn = lambda inner: (lambda b, x, y, s, fg, bg: triangle(b, x, y, s, fg, bg, inner))


def pic_prohibit(b, x, y, s, fg, bg):
    c = (x + s / 2, y + s / 2)
    b.disc(*c, s / 2, WHITE)
    b.disc(*c, s / 2, line=RED, width=s * 0.10)
    person(b, x + s * 0.20, y + s * 0.17, s * 0.066, INK)
    k = s * 0.5 * 0.70
    b.line([(c[0] - k * .88, c[1] - k * .88), (c[0] + k * .88, c[1] + k * .88)], RED, s * 0.09)


def pic_helmet(b, x, y, s, fg, bg):
    c = (x + s / 2, y + s / 2)
    b.disc(*c, s / 2, BLUE)
    b.disc(c[0], c[1] + .10 * s, .19 * s, WHITE)
    b.d.pieslice([(c[0] - .29 * s) * b.k, (c[1] - .33 * s) * b.k, (c[0] + .29 * s) * b.k, (c[1] + .25 * s) * b.k], 180, 360, fill="#" + WHITE)
    b.rect(c[0] - .35 * s, c[1] - .055 * s, .70 * s, .055 * s, fill=WHITE)
    b.rect(c[0] - .35 * s, c[1], .70 * s, .02 * s, fill=BLUE)


def pic_stairs(b, x, y, s, fg, bg):
    u = s / 6
    pts = [(x, y + s)]
    for k in range(5):
        pts += [(x + k * u, y + s - (k + 1) * u * 0.95), (x + (k + 1) * u, y + s - (k + 1) * u * 0.95)]
    b.poly(pts + [(x + 5 * u, y + s)], fg)
    b.line([(x + 1.0 * u, y + 2.2 * u), (x + 3.4 * u, y + .1 * u)], fg, .42 * u)
    b.poly([(x + 4.2 * u, y - .6 * u), (x + 3.9 * u, y + .9 * u), (x + 2.7 * u, y - .4 * u)], fg)


def pic_hydrant(b, x, y, s, fg, bg):
    u = s / 10
    b.rect(x + 3.3 * u, y + 2.2 * u, 3.4 * u, 6.8 * u, fill=fg, r=.4 * u)
    b.disc(x + 5 * u, y + 2.3 * u, 1.7 * u, fg)
    b.rect(x + 1.7 * u, y + 4.0 * u, 6.6 * u, 1.6 * u, fill=fg, r=.3 * u)
    b.rect(x + 2.4 * u, y + 8.7 * u, 5.2 * u, 1.3 * u, fill=fg, r=.2 * u)
    b.disc(x + 5 * u, y + 4.8 * u, .75 * u, bg)


def pic_mark(b, x, y, s, fg, bg):
    mark(b, x, y, s, fg)


STYLE = {  # English wording in world.json -> colour, pictogram, size
    "Roof access": (BLUE, pic_stairs, 300, 200), "Keep this door closed": (BLUE, pic_mark, 300, 140),
    "Emergency exit": (GREEN, pic_exit, 400, 200), "Fall hazard": (YELLOW, warn(falling), 300, 200),
    "Fragile roof. Use the walkways.": (YELLOW, warn(bang), 420, 220), "Lift motor room": (WHITE, pic_mark, 300, 120),
    "Electrical panel": (YELLOW, warn(bolt), 300, 160), "Fire hydrant": (RED, pic_hydrant, 240, 160),
    "No entry except site staff": (WHITE, pic_prohibit, 500, 250), "Helmets must be worn": (WHITE, pic_helmet, 400, 220),
    "Mind the step": (YELLOW, warn(bang), 260, 110), "Post no bills": (WHITE, pic_mark, 420, 130),
    "Do not feed the pigeons": (BLUE, pic_mark, 380, 150), "Helipad. Keep clear.": (YELLOW, warn(bang), 600, 260),
    "Slippery surface": (YELLOW, warn(bang), 380, 200), "No through road": (BLUE, pic_mark, 500, 200),
    "Lost property": (WHITE, pic_mark, 420, 130), "Take a number": (BLUE, pic_mark, 260, 120),
    "Bridge closed": (WHITE, pic_prohibit, 900, 360), "Coaches only": (YELLOW, pic_mark, 800, 320),
    "Closed for maintenance": (WHITE, pic_mark, 420, 180), "Maximum load 400 kg/m²": (WHITE, pic_mark, 320, 120),
}


def notices():
    for s in WORLD["signs"]:
        al, en, name = s["al"], s["en"], "sign_" + slug(s["en"])
        if en == "Tested load: 4 t":
            b = Board(220, 120, "b08d4f", 4)
            b.rect(5, 5, 210, 110, line="1f1a14", width=0.8)
            b.text(110, 50, al.upper(), 17, "1f1a14", "BarlowCondensed-SemiBold", anchor="ms", fit=180)
            b.text(110, 74, en, 9, "1f1a14", weight=450, anchor="ms")
            b.text(110, 98, "M. R. VIDAL   1998", 11, "1f1a14", "BarlowCondensed-SemiBold", anchor="ms")
            finish(name, b, "brass", 11)
        elif en == "Back soon":
            b = Board(210, 148, "e6dfc9", 4.5)
            b.text(105, 82, al, 58, "28324a", "Caveat", 600, "ms")
            b.text(105, 116, en, 24, "28324a", "Caveat", 400, "ms")
            finish(name, b, "card", 12)
        elif en == "Lift out of service":
            b = Board(297, 210, PAPER, 3.6)
            mark(b, 20, 18, 20, INK)
            b.text(46, 34, "Serviço Municipal de Redes", 9, INK, weight=600)
            b.text(148, 110, "\n".join(wrap(b, al, 27, 255, 700)), 27, INK, weight=700, anchor="ms", leading=1.15)
            b.text(148, 176, en, 14, INK, weight=400, anchor="ms")
            finish(name, b, "paper", 13)
        else:
            colour, pic, w, h = STYLE[en]
            b = safety(al, en, colour, pic, w, h) if colour != WHITE else light(al, en, pic, w, h)
            finish(name, b, "print", seed_of(en))


def light(al, en, picture, w, h):
    b = Board(w, h, WHITE, 3.0 if w < 600 else 1.8)
    b.rect(3, 3, w - 6, h - 6, line=INK, width=1.0, r=4)
    s = h * 0.62
    picture(b, 14, (h - s) / 2, s, BLUE, WHITE)
    x = 14 + s + h * 0.10
    size = h * 0.19
    lines_ = wrap(b, al, size, w - x - 12, 650)
    while len(lines_) * size * 1.15 > h * 0.58 or max(b.d.textlength(t, font=font("Inter", size * b.k, 650)) for t in lines_) > (w - x - 10) * b.k:
        size *= 0.93
        lines_ = wrap(b, al, size, w - x - 12, 650)
    tall = len(lines_) * size * 1.15 + size * 0.85
    y = (h - tall) / 2 + size * 0.85
    b.text(x, y, "\n".join(lines_), size, INK, weight=650, leading=1.15)
    b.text(x, y + len(lines_) * size * 1.15 - size * 0.08, en, size * 0.60, "5b6166", weight=450, fit=w - x - 10)
    return b


SHOPS = {  # face, ground, ink, width, height
    "Padaria Central": ("PlayfairDisplay", "e9e2d2", "5a3d26"), "Farmácia do Relógio": ("Inter", "f0efea", "1d7a4c"),
    "Papelaria Prensa": ("BarlowCondensed-SemiBold", "2f3e4d", "ece6d6"), "Sapataria Lima": ("PlayfairDisplay", "39423a", "d9cba6"),
    "Lavandaria Branca": ("Inter", "dfe7ea", "2c5f7c"), "Tasca do Sal": ("PlayfairDisplay", "ddd3bf", "2b3a44"),
    "Armazéns Nobre": ("PlayfairDisplay", "26282b", "d8c79c"), "Teatro Aurora": ("BarlowCondensed-SemiBold", "e8e2d6", "26282b"),
}


def fascias():
    for e in WORLD["institutions"]:
        al, en = e["al"], e["en"]
        if al in SHOPS:
            face, ground, ink = SHOPS[al]
            b = Board(2400, 420, ground, 0.85)
            b.rect(26, 26, 2348, 368, line=ink, width=5)
            b.text(1200, 272, al.upper() if face != "PlayfairDisplay" else al, 230, ink, face, 700, "ms", fit=2100)
            finish("shop_" + slug(al), b, "print", seed_of(al), wear=1.3)
        else:
            b = Board(900, 260, WHITE, 1.8)
            b.rect(0, 0, 18, 260, fill=BLUE)
            mark(b, 52, 78, 104, BLUE)
            b.text(196, 134, al, 62, INK, weight=650, fit=670)
            b.text(196, 184, en, 34, "5b6166", weight=400, fit=670)
            finish("office_" + slug(al), b, "print", seed_of(al), wear=0.7)
    names = {p["id"]: p for p in WORLD["places"]}
    for key, w in (("annex", 1400), ("directorate", 1600), ("obra", 2400), ("hospital", 1800)):
        p = names[key]
        b = Board(w, w * 0.25, WHITE if key != "directorate" else "3b4147", 1.2)
        fg = INK if key != "directorate" else "e9e9e6"
        mark(b, w * 0.035, w * 0.075, w * 0.10, BLUE if key != "directorate" else fg)
        b.text(w * 0.17, w * 0.135, p["al"], w * 0.062, fg, weight=600, fit=w * 0.79)
        b.text(w * 0.17, w * 0.185, p["en"], w * 0.032, "7d858b", weight=400, fit=w * 0.79)
        finish("place_" + key, b, "print", seed_of(key), wear=0.6)
    line = names["viaduct"]
    b = Board(1500, 300, WHITE, 1.4)
    b.rect(0, 0, 300, 300, fill=BLUE)
    b.text(150, 232, "2", 240, WHITE, weight=700, anchor="ms")
    b.text(350, 160, line["al"], 110, INK, weight=650)
    b.text(350, 226, line["en"], 52, "5b6166", weight=400)
    finish("metro_line_2", b, "print", 77, wear=0.7)


def notice():
    """The paper taped inside every street door. Only the English body exists in world.json; the heading is Alvarese."""
    d = next(x for x in WORLD["documents"] if x["id"] == "notice")
    body = d["text"]["en"].split("\n")
    b = Board(210, 297, PAPER, 5)
    mark(b, 18, 16, 13, INK)
    b.text(36, 25, "Serviço Municipal de Redes", 5.0, INK, weight=600)
    b.text(18, 58, d["al"], 11.5, INK, weight=750, fit=174)
    b.text(18, 68, body[0].capitalize(), 6.0, "5b6166", weight=450)
    y = 86.0
    for t in body[1:]:
        for q in wrap(b, t, 5.2, 172, 450) if t else [""]:
            b.text(18, y, q, 5.2, INK, weight=450)
            y += 8.2 if q else 5.0
    finish("paper_notice", b, "paper", 91)


# ---------------------------------------------------------------- painted on the ground

def road(name, w, h, draw, colour="d9d8d2", worn=0.5, px_per_mm=0.5, size=None):
    """Thermoplastic or paint on asphalt: worn off the stone tops, cracked, dirty from the edges."""
    b = Board(w, h, "000000", px_per_mm)
    draw(b)
    shape = b.array()[..., 0]
    hh, ww = shape.shape
    n = 1 << int(np.ceil(np.log2(max(hh, ww))))
    tile = Tile(n, n * w / ww, seed_of(name))
    cut = lambda m: m[:hh, :ww]
    stone = cut(tile.noise("stone", 4, 16, 0.4))
    patch = cut(unit(tile.noise("patch", 60, 1500, 1.7)))
    gone = smooth(0.25, 0.75, 0.42 * stone + 0.55 * patch + worn * 1.6 - 1.0)
    crack = cut(tile.noise("crack", 12, 200, 1.4))
    gone = np.maximum(gone, 0.85 * np.exp(-(crack / 0.03) ** 2) * smooth(-0.5, 1, patch))
    a = np.clip(shape + 0.06 * stone * (shape > 0.02) * (shape < 0.98), 0, 1)
    alpha = smooth(0.42, 0.58, a) * (1 - gone * 0.95)
    c = rgb(colour) * np.exp(0.03 * stone)[..., None]
    c = mix(c, rgb("6f6a60"), np.clip(0.26 + 0.16 * patch, 0, 0.6))
    full = np.zeros((n, n), np.float32)
    full[:hh, :ww] = 1.2 * alpha + 0.3 * stone * alpha
    nrm = normals(tile, full)[:hh, :ww]
    nrm[[0, -1]] = nrm[:, [0, -1]] = (0, 0, 1)
    save(name, c, alpha, nrm, np.full_like(alpha, 0.72), 0.0, (w / 1000, h / 1000), "road")


def arrow(b, x, y, w, h):
    b.poly([(x + w * .41, y + h), (x + w * .41, y + h * .40), (x + w * .1, y + h * .40), (x + w * .5, y), (x + w * .9, y + h * .40), (x + w * .59, y + h * .40), (x + w * .59, y + h)], "ffffff")


def markings():
    road("road_zebra_bar", 560, 4000, lambda b: b.rect(30, 30, 500, 3940, fill="ffffff"), px_per_mm=0.4)
    road("road_line_solid", 4000, 180, lambda b: b.rect(-20, 30, 4040, 120, fill="ffffff"), px_per_mm=0.5)
    road("road_line_dash", 2160, 180, lambda b: b.rect(80, 30, 2000, 120, fill="ffffff"), px_per_mm=0.8)
    road("road_stop_line", 3000, 560, lambda b: b.rect(30, 30, 2940, 500, fill="ffffff"), px_per_mm=0.5)
    road("road_arrow_ahead", 900, 4000, lambda b: arrow(b, 60, 60, 780, 3880), px_per_mm=0.4)
    road("road_bus", 2400, 1700, lambda b: b.text(1200, 1540, "BUS", 1900, "ffffff", "BarlowCondensed-SemiBold", anchor="ms", fit=2240), px_per_mm=0.6)
    road("road_30", 1500, 2000, lambda b: b.text(750, 1820, "30", 2400, "ffffff", "BarlowCondensed-SemiBold", anchor="ms", fit=1380), px_per_mm=0.6)

    def bay(b):
        b.rect(30, 30, 2440, 100, fill="ffffff")
        b.rect(30, 30, 100, 4940, fill="ffffff")
    road("road_parking_bay", 2500, 5000, bay, px_per_mm=0.4)

    def hatch(b):
        for k in range(-4, 9):
            b.poly([(k * 500, 2000), (k * 500 + 220, 2000), (k * 500 + 2220, 0), (k * 500 + 2000, 0)], "ffffff")
    road("road_hatch_yellow", 3000, 2000, hatch, "d9a916", 0.55, 0.5)
    for n in (4, 7, 12, 31):
        road(f"road_bay_number_{n}", 600, 600, lambda b, n=n: b.text(300, 500, str(n), 560, "ffffff", "BarlowCondensed-SemiBold", anchor="ms", fit=520), px_per_mm=0.8)

    def helipad(b):
        b.disc(4500, 4500, 4350, line="ffffff", width=400)
        for x in (2900, 5500):
            b.rect(x, 2700, 600, 3600, fill="ffffff")
        b.rect(3400, 4200, 2200, 600, fill="ffffff")
    road("helipad_h", 9000, 9000, helipad, "dcdbd5", 0.35, 0.22)


def survey():
    """What surveyors and utility crews leave: datum marks in chalk, coloured spray for buried services."""
    def hand(name, w, h, strokes, colour, width, texts=(), dry=0.55, face="Caveat"):
        b = Board(w, h, "000000", 2.0)
        rng = np.random.default_rng(seed_of(name))
        for pts in strokes:
            p = np.array(pts, float)
            t = np.linspace(0, 1, 24)
            q = np.stack([np.interp(t, np.linspace(0, 1, len(p)), p[:, i]) for i in (0, 1)], 1)
            q += np.cumsum(rng.normal(0, width * 0.05, q.shape), 0)
            b.line([tuple(v) for v in q], "ffffff", width)
        for x, y, s, size in texts:
            b.text(x, y, s, size, "ffffff", face, 700)
        m = b.array()[..., 0]
        hh, ww = m.shape
        n = 1 << int(np.ceil(np.log2(max(hh, ww))))
        tile = Tile(n, n * w / ww, seed_of(name))
        grain = tile.noise("grain", 1.2, 6, 0.4)[:hh, :ww]
        spray = "spray" in name
        soft = tile.blur(np.pad(m, ((0, n - hh), (0, n - ww))), width * (0.16 if spray else 0.05))[:hh, :ww]
        alpha = (np.clip(soft * 1.5, 0, 1) * 0.86 + 0.35 * (tile.noise("mist", 1.2, 4, 0)[:hh, :ww] > 1.5) * smooth(0.02, 0.3, soft)) if spray else soft * smooth(dry - 1.1, dry + 0.2, grain)
        nrm = np.zeros((hh, ww, 3), np.float32)
        nrm[..., 2] = 1
        save(name, np.broadcast_to(rgb(colour), (hh, ww, 3)), np.clip(alpha, 0, 1), nrm, np.full((hh, ww), 0.9 if not spray else 0.6, np.float32), 0.0, (w / 1000, h / 1000), "any")

    hand("chalk_datum", 420, 220, [[(30, 120), (390, 116)], [(150, 60), (210, 112), (270, 58)], [(150, 60), (270, 58)]], "e9e8e2", 5, [(285, 104, "+1,00", 58)])
    hand("chalk_level_n9", 520, 240, [[(30, 180), (490, 176)]], "e9e8e2", 5, [(60, 150, "N.9  +27,40", 92)])
    hand("chalk_cross", 260, 260, [[(40, 45), (218, 214)], [(216, 40), (44, 220)]], "e9e8e2", 6)
    hand("chalk_axis_c4", 260, 260, [[(130, 20), (128, 240)], [(20, 130), (240, 132)]], "3a63a8", 4, [(150, 110, "C4", 80)])
    hand("spray_water", 900, 320, [[(60, 230), (840, 224)], [(760, 170), (845, 224), (765, 285)]], "2b6fb0", 26, [(120, 170, "ÁGUA", 150)], face="BarlowCondensed-SemiBold")
    hand("spray_gas", 900, 320, [[(60, 230), (840, 236)]], "d8a51a", 26, [(120, 170, "GÁS", 150)], face="BarlowCondensed-SemiBold")
    hand("spray_square", 700, 700, [[(80, 90), (610, 80), (620, 600), (90, 615), (80, 90)]], "e8e6de", 24)
    hand("spray_arrow", 700, 300, [[(60, 160), (620, 150)], [(500, 60), (628, 150), (505, 245)]], "e8e6de", 26)


def plates():
    for s in WORLD["streets"]:
        street_plate(s["al"])
    street_plate(next(p["al"] for p in WORLD["places"] if p["id"] == "relogio"))
    for n in (2, 5, 8, 11, 14, 17, 23, 38, 40):
        house_number(n)


GROUPS = {"signs:plates": plates, "signs:notices": notices, "signs:fascias": fascias, "signs:paper": notice, "signs:road": markings, "signs:survey": survey}


if __name__ == "__main__":
    for group in sys.argv[1:] or GROUPS:
        GROUPS[group]()
    print(len(list(FOLDER.glob("*/meta.json"))), "signs and markings in", FOLDER)
