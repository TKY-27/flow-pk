"""Leaves, bark and fired clay. Cards go to build/textures/foliage/, tileable sets to the material library.

A leaf is a lamina with a midrib, lateral veins at the angle of its species, a waxy bloom and a pale underside.
A card is a twig with leaves placed by the plant's own rule: opposite pairs, a spiral, or bundles of needles.
"""
import json

import cv2
import numpy as np

from .core import OUT, Tile, mix, normals, png, rank, rgb, smooth, solid_noise, to_srgb8, write
from .events import cracks, weep
from .registry import surface

FOLDER = OUT / "foliage"


class Card:
    """A canvas in mm, centre bottom at (w/2, 0), y up, painted back to front."""

    def __init__(self, w, h, px, seed):
        self.w, self.h, self.px = w, h, w / px
        self.shape = (round(h / self.px), px)
        self.rgb = np.zeros((*self.shape, 3), np.float32)
        self.alpha = np.zeros(self.shape, np.float32)
        self.height = np.zeros(self.shape, np.float32)
        self.rough = np.full(self.shape, 0.6, np.float32)
        self.thin = np.zeros(self.shape, np.float32)
        self.rng = np.random.default_rng(seed)
        self.depth = 0.0

    def box(self, x, y, r):
        j0, j1 = max(int((x - r) / self.px), 0), min(int((x + r) / self.px) + 2, self.shape[1])
        i0, i1 = max(int((self.h - y - r) / self.px), 0), min(int((self.h - y + r) / self.px) + 2, self.shape[0])
        jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
        return (slice(i0, i1), slice(j0, j1)), (jj + 0.5) * self.px - x, self.h - (ii + 0.5) * self.px - y

    def paint(self, at, cover, colour, height, rough, thin):
        if not cover.size:
            return
        self.depth += 0.35
        k = cover[..., None]
        shade = 1 - 0.45 * cv2.GaussianBlur(cover, (0, 0), 2.2 / self.px) * (1 - cover)
        self.rgb[at] = self.rgb[at] * shade[..., None] * (1 - k) + colour * k
        self.alpha[at] = np.maximum(self.alpha[at], cover)
        self.height[at] = self.height[at] * (1 - cover) + (height + self.depth) * cover
        self.rough[at] = self.rough[at] * (1 - cover) + rough * cover
        self.thin[at] = self.thin[at] * (1 - cover) + thin * cover

    def twig(self, pts, r0, r1, colour):
        pts = np.asarray(pts, float)
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]
            r = r0 + (r1 - r0) * k / len(pts)
            l = np.hypot(*(b - a)) + 1e-6
            at, x, y = self.box(*((a + b) / 2), l / 2 + r + 1)
            t = np.clip(((x + (b - a)[0] / 2) * (b - a)[0] + (y + (b - a)[1] / 2) * (b - a)[1]) / l ** 2, 0, 1)
            d = np.hypot(x + (b - a)[0] / 2 - t * (b - a)[0], y + (b - a)[1] / 2 - t * (b - a)[1])
            cover = np.clip((r - d) / self.px + 0.5, 0, 1).astype(np.float32)
            bark = colour * np.exp(0.25 * self.rng.normal(0, 1, x.shape)[..., None] * 0.4)
            self.depth -= 0.33
            self.paint(at, cover, bark, np.sqrt(np.maximum(r * r - d * d, 0)), 0.85, 0.0)

    def leaf(self, x, y, angle, length, width, kind, tone=1.0, curl=0.0, under=False):
        """angle: direction of the tip in degrees from +x. kind: a species row of LEAVES."""
        s = LEAVES[kind]
        r = self.rng
        at, dx, dy = self.box(x, y, length * 1.15)
        if not dx.size:
            return
        c, si = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        u, v = (dx * c + dy * si) / length, (-dx * si + dy * c) / length
        v = v - curl * u * (1 - u)
        if kind == "plane":
            # five pointed lobes, coarse teeth between them
            a, rad = np.arctan2(v, u - 0.18), np.hypot(u - 0.18, v)
            lobe = np.max([p * np.exp(-((a - q) / 0.33) ** 2) for q, p in ((0, .66), (.85, .60), (-.85, .60), (1.75, .42), (-1.75, .42))], 0)
            edge = 0.30 + lobe * 0.72 + 0.05 * np.abs(((a * 7) % 1) - 0.5)
            half, side = edge - rad, edge
            ribs = np.min([np.abs(np.sin(a - q)) * rad + (np.cos(a - q) < 0) * 9 for q in (0, .85, -.85, 1.75, -1.75)], 0)
            t = rad / edge
        else:
            uu = np.clip(u, 0, 1)
            prof = (np.sin(np.pi * uu ** s["belly"]) ** s["blunt"]) * width / length / 2
            half, side = np.where((u > 0) & (u < 1), prof - np.abs(v), -1), prof
            ribs = np.abs(v)
            t = np.abs(v) / np.maximum(prof, 1e-4)
        cover = np.clip(half * length / self.px + 0.5, 0, 1).astype(np.float32)
        lateral = np.abs((((u - np.abs(v) * s["rake"]) * s["veins"]) % 1) - 0.5)
        vein = np.maximum(np.exp(-(ribs * length / s["rib"]) ** 2), 0.55 * smooth(0.10, 0.02, lateral) * smooth(1.0, 0.75, t))
        noise = cv2.GaussianBlur(r.normal(0, 1, u.shape).astype(np.float32), (0, 0), 1.6 / self.px + 0.6)
        noise /= noise.std() + 1e-6
        body, rib = rgb(s["under"] if under else s["top"]), rgb(s["vein"])
        col = body * tone * np.exp(0.07 * noise + 0.10 * r.normal() + s["fade"] * smooth(0.5, 1.0, u) * r.uniform(0, 1))[..., None]
        col = mix(col, rib, 0.55 * vein)
        dry = r.random() < 0.10
        col = mix(col, rgb("8a6a3c"), (smooth(0.75, 1.05, t + 0.25 * noise * 0.4) * (0.7 if dry else 0.12)))
        h = length * (0.10 * (1 - np.clip(t, 0, 1) ** 2) * s["cup"]) - 0.12 * vein * s["rib"]
        self.paint(at, cover, col, h, (s["rough"] + 0.2 * under + 0.04 * noise), 1 - 0.75 * vein)

    def save(self, name):
        n = max(self.shape)
        tile = Tile(n, n * self.px, 1)
        full = np.zeros((n, n), np.float32)
        full[:self.shape[0], :self.shape[1]] = cv2.GaussianBlur(self.height, (0, 0), 0.8)
        nrm = normals(tile, full)[:self.shape[0], :self.shape[1]]
        nrm = np.where(cv2.erode(self.alpha, np.ones((3, 3)))[..., None] > 0.5, nrm, (0, 0, 1))
        # bleed colour outward so mips and bilinear taps never pull in black
        rgb_, a = self.rgb / np.maximum(self.alpha, 1e-3)[..., None] * (self.alpha > 0.02)[..., None], self.alpha
        out, weight = rgb_ * a[..., None], a.copy()
        for k in range(1, 8):
            s = 2.0 ** k / 2
            w = cv2.GaussianBlur(a, (0, 0), s)
            c = cv2.GaussianBlur(rgb_ * a[..., None], (0, 0), s)
            out = np.where(weight[..., None] > 0.5, out, c / np.maximum(w, 1e-5)[..., None])
            weight = np.where(weight > 0.5, weight, np.where(w > 1e-4, 1.0, 0.0))
        folder = FOLDER / name
        png(folder / "albedo.png", np.dstack([to_srgb8(np.clip(out, 0, 0.8)), (a * 255 + 0.5).astype(np.uint8)]))
        png(folder / "normal.png", ((nrm * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8))
        png(folder / "orm.png", (np.stack([self.thin, np.clip(self.rough, 0, 1), np.zeros_like(a)], -1) * 255 + 0.5).astype(np.uint8))
        meta = {"size_m": [round(self.w / 1000, 4), round(self.h / 1000, 4)], "anchor": "bottom", "surface": "any", "orm_r": "transmission",
                "coverage": round(float(a.mean()), 4)}
        (folder / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")


LEAVES = {  # belly: where the leaf is widest, blunt: how square the ends are, rake: vein angle, cup: dishing
    "olive": dict(top="5f6b4c", under="a3a996", vein="b0b093", belly=0.95, blunt=0.85, veins=9, rake=0.8, rib=0.55, rough=0.52, cup=0.45, fade=-0.10),
    "orange": dict(top="3d4f30", under="74825c", vein="8fa05e", belly=0.90, blunt=0.62, veins=11, rake=0.55, rib=0.9, rough=0.34, cup=0.6, fade=-0.15),
    "oleander": dict(top="50614a", under="7c8c66", vein="aab487", belly=0.95, blunt=0.75, veins=34, rake=0.12, rib=1.0, rough=0.48, cup=0.5, fade=0.0),
    "bougainvillea": dict(top="4f6440", under="7e8d68", vein="93a56b", belly=0.72, blunt=0.70, veins=8, rake=0.7, rib=0.7, rough=0.5, cup=0.7, fade=0.0),
    "bract": dict(top="a04a74", under="b06f8c", vein="853f62", belly=0.75, blunt=0.62, veins=8, rake=0.7, rib=0.6, rough=0.7, cup=0.9, fade=0.25),
    "plane": dict(top="6d7a3f", under="98a070", vein="a9ab72", belly=1, blunt=1, veins=7, rake=0.8, rib=1.6, rough=0.58, cup=0.35, fade=0.1),
}


def curve(rng, x, y, angle, length, bend, n=40, droop=0.0):
    t = np.linspace(0, 1, n)
    a = np.radians(angle + bend * t + 6 * np.cumsum(rng.normal(0, 1, n)) / np.sqrt(n)) - np.radians(droop) * t ** 2 * np.sign(np.cos(np.radians(angle)) + 1e-3)
    step = length / n
    return np.stack([x + np.cumsum(np.cos(a)) * step, y + np.cumsum(np.sin(a)) * step], 1), np.degrees(a)


def opposite(name, seed, w, h, kind, pairs, size, ratio, spread, bark, side_twigs=0, px=512):
    c = Card(w, h, px, seed)
    r = c.rng
    stems = [curve(r, w / 2, 0, 90, h * 0.86, r.uniform(-14, 14))]
    for k in range(side_twigs):
        p, a = stems[0]
        i = int(len(p) * (0.18 + 0.6 * k / max(side_twigs, 1)))
        stems.append(curve(r, *p[i], a[i] + (-1) ** k * r.uniform(32, 52), h * r.uniform(0.28, 0.42), (-1) ** (k + 1) * r.uniform(5, 25)))
    for p, _ in stems:
        c.twig(p, 1.7, 0.7, rgb(bark))
    todo = []
    for q, (p, a) in enumerate(stems):
        m = pairs if q == 0 else max(pairs // 2, 3)
        for k in range(m):
            i = int((0.10 + 0.88 * k / (m - 1)) * (len(p) - 1))
            grow = np.interp(k / (m - 1), [0, 0.3, 0.85, 1], [0.75, 1, 0.8, 0.5])
            for side in (-1, 1):
                l = size * grow * r.uniform(0.82, 1.12)
                todo.append((*p[i], a[i] + side * np.interp(k / (m - 1), [0, 1], spread) + r.normal(0, 8), l, l * ratio * r.uniform(0.85, 1.1), kind,
                             r.uniform(0.82, 1.15), r.normal(0, 0.35), r.random() < 0.22))
        todo.append((*p[-1], a[-1] + r.normal(0, 6), size * 0.55, size * 0.55 * ratio, kind, 1.12, 0, False))
    for i in r.permutation(len(todo)):
        c.leaf(*todo[i])
    return c


def pine(name, seed):
    """Umbrella pine: paired needles 110 mm long in tufts at the shoot tips."""
    c = Card(360, 360, 1024, seed)
    r = c.rng
    p, a = curve(r, 180, 0, 90, 230, r.uniform(-20, 20))
    c.twig(p, 4.0, 2.4, rgb("7a6350"))
    for k in range(620):
        i = int(len(p) * min(0.999, 0.42 + 0.58 * r.beta(2.6, 1.0)))
        ang = a[i] + r.normal(0, 46)
        q, _ = curve(r, *p[i], ang, r.uniform(75, 125), r.normal(0, 14), n=14)
        c.twig(q, 0.62, 0.40, rgb(["41562f", "546a3a", "6b7d49", "38492b"][r.integers(0, 4)]) * r.uniform(0.8, 1.2))
    return c


def bougainvillea(name, seed):
    c = opposite(name, seed, 300, 420, "bougainvillea", 7, 46, 0.68, (70, 40), "7d6a52", 3)
    r = c.rng
    for _ in range(17):
        x, y = 150 + r.normal(0, 62), 250 + r.normal(0, 85)
        a = r.uniform(0, 360)
        for k in range(3):
            c.leaf(x, y, a + 120 * k + r.normal(0, 7), 33 * r.uniform(0.85, 1.1), 25, "bract", r.uniform(0.85, 1.2), r.normal(0, 0.2), r.random() < 0.3)
        for k in range(3):
            at, dx, dy = c.box(x + r.normal(0, 3), y + r.normal(0, 3), 3)
            c.paint(at, np.clip((1.9 - np.hypot(dx, dy)) / c.px + 0.5, 0, 1).astype(np.float32), rgb("e6dfc0"), 1.0, 0.7, 0.4)
    return c


def plane_tree(name, seed):
    c = Card(420, 460, 512, seed)
    r = c.rng
    p, a = curve(r, 210, 0, 90, 290, r.uniform(-16, 16))
    c.twig(p, 2.6, 1.1, rgb("6d5b45"))
    for k in range(8):
        i = int((0.22 + 0.76 * k / 7) * (len(p) - 1))
        ang = a[i] + (-1) ** k * np.interp(k, [0, 7], [78, 20]) + r.normal(0, 8)
        q, b = curve(r, *p[i], ang, r.uniform(30, 48), r.normal(0, 14), n=10)
        c.twig(q, 0.9, 0.7, rgb("8b8a55"))
        c.leaf(*q[-1], b[-1], r.uniform(90, 125), 1, "plane", r.uniform(0.82, 1.15), 0, r.random() < 0.2)
    return c


CARDS = {
    "olive_a": lambda: opposite("olive_a", 11, 240, 420, "olive", 12, 58, 0.21, (52, 24), "8b8474", 2),
    "olive_b": lambda: opposite("olive_b", 12, 240, 420, "olive", 14, 52, 0.20, (56, 28), "8b8474", 3),
    "orange_a": lambda: opposite("orange_a", 21, 280, 380, "orange", 7, 88, 0.46, (62, 34), "5e6a40", 1),
    "orange_b": lambda: opposite("orange_b", 22, 280, 380, "orange", 8, 80, 0.48, (66, 34), "5e6a40", 2),
    "oleander_a": lambda: opposite("oleander_a", 31, 260, 460, "oleander", 9, 135, 0.17, (46, 16), "7d8560", 0),
    "bougainvillea_a": lambda: bougainvillea("bougainvillea_a", 41),
    "bougainvillea_b": lambda: bougainvillea("bougainvillea_b", 42),
    "plane_a": lambda: plane_tree("plane_a", 51),
    "stone_pine_a": lambda: pine("stone_pine_a", 61),
    "stone_pine_b": lambda: pine("stone_pine_b", 62),
}


def build_card(name):
    CARDS[name]().save(name)


# ---------------------------------------------------------------- tileable

@surface("foliage")
def foliage(tile, name):
    """Lamina for modelled leaves: a leathery olive green with a midrib-scale vein net and dust, no orientation."""
    f1, f2, _ = tile.worley("net", 5.5, 0.9)
    g1, g2, _ = tile.worley("fine", 1.8, 0.9)
    vein = np.maximum(0.8 * np.exp(-((f2 - f1) / 0.55) ** 2), 0.4 * np.exp(-((g2 - g1) / 0.4) ** 2))
    tone = tile.noise("tone", 40, 500, 1.4)
    colour = mix(rgb("56633f"), rgb("7d875d"), smooth(-1.8, 1.8, tone))
    colour = mix(colour, rgb("9aa179"), 0.45 * vein)
    colour = mix(colour, rgb("a39a83"), 0.22 * rank(tile.noise("dust", 8, 300, 1.4)))
    colour = mix(colour, rgb("8d6f40"), 0.6 * smooth(1.9, 2.6, tile.noise("spot", 3, 60, 1.3)))
    h = tile.noise("pucker", 5, 26, 1.6) * 0.16 - 0.06 * vein
    return write(name, tile, colour, h, 0.52 + 0.08 * tile.noise("wax", 10, 200, 1.5).clip(-1, 1), reach=4)


def furrowed(tile, name, ridge, pale, deep, cell, stretch, depth, scale_step, lichen=0.0):
    """Cork grows, the trunk swells, the old skin splits. Splits follow the zero lines of a field stretched up the
    trunk, which run together and part again, leaving long lens-shaped plates."""
    lines_ = [np.abs(tile.noise(f"split{k}", c, c * 5, 1.3, stretch=stretch, angle=90) + 0.10 * tile.noise(f"rag{k}", 3, 26, 1.5)) for k, c in enumerate((cell * 1.4, cell * 0.7))]
    furrow = np.maximum(smooth(0.42, 0.04, lines_[0]), 0.62 * smooth(0.30, 0.03, lines_[1]))
    plates = np.floor(tile.noise("plates", 7, 90, 1.9, stretch=2.0, angle=90) * 1.6 + 0.2 * tile.noise("ragged", 3, 16, 1.0)) * scale_step
    fibre = tile.noise("fibre", 1.6, 24, 0.9, stretch=4, angle=90)
    swell = tile.noise("swell", 40, 400, 2.0, stretch=2, angle=90)
    h = depth * (1 - furrow) + tile.blur(plates, 0.6) * (1 - furrow) + 0.30 * fibre + depth * 0.16 * swell
    colour = mix(ridge, pale, smooth(-1.0, 1.6, tile.noise("grey", 8, 260, 1.5) - 0.4 * plates / max(scale_step, 1e-3)))
    colour = mix(colour, deep, 0.88 * furrow ** 0.8) * np.exp(0.09 * fibre)[..., None]
    if lichen:
        l = smooth(1.0, 1.5, tile.noise("lichen", 6, 160, 1.4)) * (1 - furrow)
        colour = mix(colour, rgb("a9ad93"), lichen * l)
    return write(name, tile, np.clip(colour, 0.015, 0.6), h, 0.93, reach=30, res=1024)


@surface("bark", scale=2)
def bark(tile, name):
    """Olive: grey, ropey, knotted."""
    return furrowed(tile, name, rgb("7b7265"), rgb("9b9488"), rgb("3a322a"), 20, 3.6, 7.0, 0.6, 0.5)


@surface("bark@pine", scale=2)
def bark_pine(tile, name):
    """Umbrella pine: broad plates of red-brown flakes, deep dark splits."""
    return furrowed(tile, name, rgb("7f6350"), rgb("a08c7c"), rgb("33271f"), 52, 2.6, 15.0, 1.3)


@surface("bark@plane", scale=2)
def bark_plane(tile, name):
    """Plane tree: the skin drops in jigsaw plates, so each patch shows its own age."""
    f = [tile.noise(f"layer{k}", 34, 420, 2.3) + 0.10 * tile.noise(f"rag{k}", 4, 24, 1.4) for k in range(4)]
    colour = rgb("cfc7a4") * np.exp(0.05 * tile.noise("fresh", 4, 80, 1.3))[..., None]
    h = tile.noise("limb", 120, 1000, 2.5) * 1.2
    for k, (t, c) in enumerate(((-0.75, "b3ad86"), (-0.15, "9a9a7a"), (0.35, "83806c"), (0.95, "6d6558"))):
        on = smooth(t, t + 0.03, f[k])
        colour = mix(colour, rgb(c) * np.exp(0.07 * tile.noise(f"t{k}", 3, 60, 1.2))[..., None], on)
        h = h + on * 0.75
    lent = smooth(1.5, 2.0, tile.noise("lenticel", 2.5, 14, 0.8, stretch=2.2))
    colour = mix(colour, rgb("5b5243"), 0.45 * lent)
    return write(name, tile, np.clip(colour, 0.02, 0.65), h + 0.10 * lent, 0.86, reach=8, res=1024)


@surface("terracotta", scale=2)
def terracotta(tile, name):
    """Thrown or extruded clay: finger rings, grog, lime bloom from hard water, a green foot."""
    ring = tile.noise("ring", 3, 24, 1.0, stretch=40)
    grog = tile.noise("grog", 1.8, 7, 0.4)
    h = 0.10 * ring + 0.05 * grog + tile.noise("thumb", 60, 700, 2.4) * 0.5
    fire = tile.noise("fire", 80, 1000, 1.9)
    colour = mix(rgb("b77a58"), rgb("a3623f"), smooth(-1.4, 1.4, fire)) * np.exp(0.05 * grog + 0.03 * ring)[..., None]
    bloom = smooth(-0.6, 2.8, tile.noise("bloom", 14, 420, 2.0) + 0.35 * grog)
    colour = mix(colour, rgb("d8c9b4"), 0.75 * bloom)
    run = weep(tile, "run", h, 700, (80, 800), 3.0, 260)
    colour = mix(colour, rgb("5e5a48"), 0.35 * run + 0.18 * smooth(0.4, 1.8, tile.noise("algae", 20, 500, 1.6)))
    d, w = cracks(tile, "craze", 5, (60, 260), tile.noise("weak", 30, 300, 1.6))
    line = np.exp(-(d / 0.7) ** 2) * w
    colour = mix(colour, rgb("4d3a2d"), 0.7 * line)
    return write(name, tile, np.clip(colour, 0.03, 0.65), h - 0.3 * line, 0.88 - 0.05 * run, reach=6, res=1024)
