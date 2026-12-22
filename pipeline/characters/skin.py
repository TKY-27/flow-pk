"""Paint the skin atlas.

uv run --project pipeline --with torch python -I pipeline/characters/skin.py detail          shared normal + roughness
uv run --project pipeline --with torch python -I pipeline/characters/skin.py tone ID [...]   colour of one cast member

Colour starts from a CC0 MakeHuman skin (or a wrapped head), keeps only what that source resolves, and gets the rest from
the hand sculpt and from code: creases, nails, blood mottling, veins, follicles, brows, stubble.
Outputs in build/characters/maps: detail.png (R,G tangent normal, B roughness), <ID>_albedo.png (sRGB).
"""
import json
import sys
import tomllib
from pathlib import Path

import cv2
import numba
import numpy as np
import torch
from PIL import Image
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas  # noqa: E402
from fit import regions, vertex_normals  # noqa: E402
from hand_bake import FLIP, mirror_map, rest_hands  # noqa: E402
from mhr import ROOT, Mhr  # noqa: E402

BUILD = ROOT / "build/characters"
MAPS = BUILD / "maps"
MH = ROOT / "vendor-eval/makehuman"
# Nail plates of the left hand in hands-block pixels: centre x, y, half width, half height.
NAILS = [(76, 863, 23, 34), (296, 860, 22, 35), (507, 861, 21, 29), (717, 857, 23, 29), (911, 850, 19, 31)]


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


@numba.njit(fastmath=True, cache=True)
def _noise(p, cell, g):
    out = np.empty(len(p), np.float32)
    for n in range(len(p)):
        x, y, z = p[n, 0] / cell, p[n, 1] / cell, p[n, 2] / cell
        i, j, k = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
        u, v, w = x - i, y - j, z - k
        u, v, w = u * u * (3 - 2 * u), v * v * (3 - 2 * v), w * w * (3 - 2 * w)
        i, j, k = i & 31, j & 31, k & 31
        i1, j1, k1 = (i + 1) & 31, (j + 1) & 31, (k + 1) & 31
        a = (g[i, j, k] * (1 - u) + g[i1, j, k] * u) * (1 - v) + (g[i, j1, k] * (1 - u) + g[i1, j1, k] * u) * v
        b = (g[i, j, k1] * (1 - u) + g[i1, j, k1] * u) * (1 - v) + (g[i, j1, k1] * (1 - u) + g[i1, j1, k1] * u) * v
        out[n] = a * (1 - w) + b * w
    return out


def noise3(p, cell, seed):
    """Smooth value noise in [-1, 1] at points p (cm) with features about `cell` cm across."""
    g = np.random.default_rng(seed).uniform(-1, 1, (32, 32, 32)).astype(np.float32)
    return _noise(p.astype(np.float32), cell, g)


class Texels:
    """Everything the painters need to know about each used texel of the atlas."""

    def __init__(self):
        m = self.m = Mhr(0, dtype=torch.float64)
        self.px, self.block = atlas.to_pixels(m.uv, m.uv_faces)
        cache = MAPS / "raster.npz"
        if cache.exists():
            z = np.load(cache)
            self.ids, self.yy, self.xx, self.t, self.bary = (z[k] for k in ("ids", "yy", "xx", "t", "bary"))
        else:
            self.ids, (self.yy, self.xx), self.t, self.bary = atlas.rasterise(self.px, np.where(self.block >= 0)[0])
            MAPS.mkdir(parents=True, exist_ok=True)
            np.savez(cache, ids=self.ids, yy=self.yy, xx=self.xx, t=self.t, bary=self.bary.astype(np.float32))
        delta, _ = rest_hands(m)
        self.rest = m.base.numpy() + delta
        self.P = self.interp(self.rest)
        self.vn = vertex_normals(self.rest, m.faces)
        self.reg = {k: self.interp(w[:, None])[:, 0] for k, w in regions(m).items()}
        self.kind = self.block[self.t]

    def interp(self, per_vertex):
        return (per_vertex[self.m.faces[self.t]] * self.bary[..., None]).sum(1)

    def image(self, values, empty=0.0):
        out = np.full((atlas.H, atlas.W, *values.shape[1:]), empty, np.float32)
        out[self.yy, self.xx] = values
        return out

    def blur(self, values, sigma):
        """Blur in the atlas, ignoring empty texels."""
        w = self.image(np.ones(len(self.t)))
        a = cv2.GaussianBlur(self.image(values), (0, 0), sigma)
        b = cv2.GaussianBlur(w, (0, 0), sigma)
        r = a[self.yy, self.xx]
        d = np.maximum(b[self.yy, self.xx], 1e-4)
        return r / (d[:, None] if r.ndim > 1 else d)

    def hand_maps(self):
        z = np.load(MAPS / "hands.npz")
        s, h = np.zeros((len(self.t), 2), np.float32), np.zeros(len(self.t), np.float32)
        k = self.kind == list(atlas.BLOCKS).index("hands")
        s[k] = z["slopes"][self.yy[k] - 512, self.xx[k] - 2048]
        h[k] = z["height"][self.yy[k] - 512, self.xx[k] - 2048]
        return s, h

    def nails(self):
        """Per texel: nail coverage, and position along the nail (0 cuticle, 1 free edge). The right hand mirrors the left."""
        cover, along = np.zeros(len(self.t)), np.zeros(len(self.t))
        k = np.where(self.kind == list(atlas.BLOCKS).index("hands"))[0]
        x, y = self.xx[k] - 2048.0, self.yy[k] - 512.0
        for cx, cy, a, b in NAILS:
            r = (np.abs((x - cx) / a) ** 2.8 + np.abs((y - cy) / b) ** 2.8) ** (1 / 2.8)
            hit = r < 1.25
            c = 1 - smooth(0.93, 1.05, r)
            cover[k[hit]] = np.maximum(cover[k[hit]], c[hit])
            along[k[hit]] = np.clip((cy + b - y[hit]) / (2 * b), 0, 1)
        on = np.where(cover > 0)[0]
        left_is_positive = np.median(self.P[on, 0]) > 0
        other = k[(self.P[k, 0] > 0) != left_is_positive]
        dist, near = cKDTree(self.P[on]).query(self.P[other] * FLIP, distance_upper_bound=0.03, workers=3)
        good = np.isfinite(dist)
        cover[other[good]], along[other[good]] = cover[on[near[good]]], along[on[near[good]]]
        return cover, along


def cells(p, spacing, seed):
    """Two nearest distances to points scattered over the surface about `spacing` cm apart: skin's furrow network.
    Cached, because it depends only on the shared rest pose."""
    cache = MAPS / f"cells_{spacing}_{seed}.npy"
    if cache.exists():
        d = np.load(cache)
    else:
        rng = np.random.default_rng(seed)
        q = np.round(p / spacing).astype(np.int64)
        key = (q[:, 0] + 4096) << 40 | (q[:, 1] + 4096) << 20 | (q[:, 2] + 4096)
        _, first = np.unique(key, return_index=True)
        s = (p[first] + rng.uniform(-0.5, 0.5, (len(first), 3)) * spacing).astype(np.float32)
        d = cKDTree(s).query(p.astype(np.float32), k=2, workers=3)[0].astype(np.float32)
        np.save(cache, d)
    return d[:, 0], d[:, 1]


def slopes_of(tx, height_mm):
    """Tangent-space slopes of a painted height field, from finite differences on the atlas."""
    h = tx.image(height_mm)
    filled = atlas.fill(h, tx.ids)
    gx = cv2.Sobel(filled, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8)
    gy = cv2.Sobel(filled, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8)
    f, px, v = tx.m.faces, tx.px, tx.rest
    e1, e2 = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    d1, d2 = px[:, 1] - px[:, 0], px[:, 2] - px[:, 0]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    r = (1 / np.where(np.abs(det) < 1e-9, 1e-9, det))[:, None]
    mm_x = np.linalg.norm((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r, axis=1) * 10
    mm_y = np.linalg.norm((e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r, axis=1) * 10
    g = np.stack([gx, gy], -1)[tx.yy, tx.xx]
    return -g / np.maximum(np.stack([mm_x, mm_y], 1)[tx.t], 0.02)


def palmar(tx):
    """1 on the palm side of hands and fingers, 0 on the back, from the sculpt's rest pose."""
    n = tx.interp(tx.vn)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    m = tx.m
    with torch.no_grad():
        T, _, _ = m.skeleton(torch.zeros(204, dtype=torch.float64))
    T = T.numpy()
    out = np.zeros(len(tx.t))
    for s, sg in (("l", 1), ("r", -1)):
        w, i, p = (T[m.index[f"{s}_{j}"]] for j in ("wrist", "index1", "pinky1"))
        up = np.cross(i - w, p - w)
        up /= np.linalg.norm(up)
        thumb = T[m.index[f"{s}_thumb3"]]
        if np.dot(thumb - (i + p + w) / 3, up) < 0:
            up = -up  # the thumb sits on the palm side
        side = tx.P[:, 0] * sg > 0
        out[side] = smooth(-0.35, 0.45, (n[side] * up).sum(1))
    return out * smooth(0.3, 0.8, tx.reg["hand"])


def finger_weight(tx):
    m = tx.m
    j = [i for i, n in enumerate(m.joints) if n[2:3] and any(g in n for g in ("thumb2", "thumb3", "index", "middle", "ring", "pinky1", "pinky2", "pinky3"))]
    return tx.interp((np.isin(m.si.numpy(), j) * m.sw.numpy()).sum(1)[:, None])[:, 0]


def detail(tx):
    slope, height = tx.hand_maps()
    nail, _ = tx.nails()
    palm = palmar(tx)
    d1, d2 = cells(tx.P, 0.085, 3)
    furrow = 1 - smooth(0.0, 0.035, d2 - d1)
    fine = noise3(tx.P, 0.045, 5)
    face = tx.reg["head"]
    pores = smooth(0.012, 0.0, cells(tx.P, 0.11, 9)[0]) * face
    h = -0.036 * furrow * (1 - 0.75 * palm) * (1 - 0.6 * face) + 0.008 * fine - 0.05 * pores
    # Forearm and wrist: broad soft unevenness over tendons and muscle.
    h += 0.05 * noise3(tx.P, 0.9, 6) * (1 - face)
    h *= 1 - nail
    wet = np.zeros(len(tx.t))
    for near, inside, _, _ in eye_texels(tx):
        wet[near] = np.maximum(wet[near], smooth(-0.02, 0.03, inside))
    h *= 1 - wet
    s = slopes_of(tx, h.astype(np.float32)) + slope * 1.15
    n = np.dstack([tx.image(s), np.ones((atlas.H, atlas.W), np.float32)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    crease = np.clip(-(height - tx.blur(height, 14)) * 5, 0, 1)
    rough = 0.60 + 0.03 * palm + 0.07 * furrow * (1 - palm) + 0.08 * crease + 0.035 * noise3(tx.P, 0.5, 8) + 0.03 * noise3(tx.P, 0.12, 18)
    rough = np.where(face > 0.5, 0.54 + 0.05 * noise3(tx.P, 0.6, 12) + 0.04 * noise3(tx.P, 0.14, 19) + 0.05 * furrow, rough)
    rough = rough * (1 - nail) + 0.33 * nail
    rough = rough * (1 - wet) + 0.09 * wet
    out = np.dstack([n[..., 0] * 0.5 + 0.5, n[..., 1] * 0.5 + 0.5, tx.image(rough, 0.5)])
    out = atlas.fill((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), tx.ids)
    Image.fromarray(out).save(MAPS / "detail.png")
    print("detail.png written")


def makehuman_uv(tx):
    """Texture coordinate on the MakeHuman skin for every texel. Independent of the skin, so it is cached."""
    cache = MAPS / "mh_uv.npy"
    if cache.exists():
        return np.load(cache)
    z = np.load(BUILD / "wraps/makehuman.npz")
    pos = np.zeros_like(tx.rest)
    pos[z["idx"]] = z["posed"]
    f = tx.m.faces
    P = tx.interp(pos)
    fn = vertex_normals(pos, f)
    N = tx.interp(fn)
    d, k = cKDTree(z["target_v"]).query(P, k=6, workers=3)
    facing = (z["target_n"][k] * N[:, None]).sum(-1)
    uv = z["target_uv"][k]
    # Blend only candidates from the same texture island as the best one.
    best = np.argmin(d + (facing < 0.2) * 1.0, 1)
    anchor = np.take_along_axis(uv, best[:, None, None].repeat(2, 2), 1)
    w = np.exp(-(d / 0.12) ** 2) * (np.linalg.norm(uv - anchor, axis=2) < 0.01) + 1e-12
    out = ((uv * w[..., None]).sum(1) / w.sum(1, keepdims=True)).astype(np.float32)
    np.save(cache, out)
    return out


def sample(img, uv):
    h, w = img.shape[:2]
    x = (uv[:, 0] * w - 0.5).astype(np.float32)
    y = ((1 - uv[:, 1]) * h - 0.5).astype(np.float32)
    out = np.empty((len(uv), img.shape[2]), np.float32)
    # cv2.remap needs maps below 32768 per side.
    for s in range(0, len(uv), 30000 * 256):
        a, b = x[s:s + 30000 * 256], y[s:s + 30000 * 256]
        pad = -len(a) % 256
        r = cv2.remap(img, np.pad(a, (0, pad)).reshape(-1, 256), np.pad(b, (0, pad)).reshape(-1, 256), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        out[s:s + len(a)] = r.reshape(-1, img.shape[2])[: len(a)]
    return out


def load_linear(path):
    return srgb_to_linear(np.asarray(Image.open(path).convert("RGB"), np.float32) / 255).astype(np.float32)


def strokes(tx, mask, density, length_mm, width, seed, direction, jitter=0.35):
    """Short hairs painted as antialiased lines. mask: per-texel probability. direction: per-texel 3D vector. Returns coverage."""
    rng = np.random.default_rng(seed)
    f, v = tx.m.faces, tx.rest
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1) / 2
    count = np.bincount(tx.t, minlength=len(f))
    p = mask * (area / np.maximum(count, 1))[tx.t] * density
    pick = np.where(rng.random(len(p)) < p)[0]
    e1, e2 = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    d1, d2 = tx.px[:, 1] - tx.px[:, 0], tx.px[:, 2] - tx.px[:, 0]
    E = np.stack([e1, e2], 2)[tx.t[pick]]
    ab = np.einsum("nij,nj->ni", np.linalg.pinv(E), direction[pick] + rng.normal(0, jitter, (len(pick), 3)))
    step = (d1[tx.t[pick]] * ab[:, :1] + d2[tx.t[pick]] * ab[:, 1:]) * (length_mm / 10) * rng.uniform(0.6, 1.2, (len(pick), 1))
    a = np.stack([tx.xx[pick], tx.yy[pick]], 1).astype(float)
    img = np.zeros((atlas.H, atlas.W), np.uint8)
    lines = np.round(np.stack([a, a + step * 0.55 + rng.normal(0, 0.5, a.shape), a + step], 1) * 16).astype(np.int32)
    ok = np.linalg.norm(step, axis=1) < 160
    for ln in lines[ok]:
        cv2.polylines(img, [ln], False, 255, width, cv2.LINE_AA, 4)
    return img[tx.yy, tx.xx] / 255.0


def tone(tx, spec):
    src = load_linear(MH / spec["skin"])
    rgb = sample(src, makehuman_uv(tx))
    hand, face = tx.reg["hand"], tx.reg["head"]
    k_hand = smooth(0.4, 0.8, hand)[:, None]
    # On hands the source resolves about 1 mm and its nails and creases do not line up with ours: keep the broad colour.
    soft = tx.blur(rgb, 16)
    rgb = rgb * (1 - k_hand) + soft * k_hand
    arm = smooth(0.5, 0.9, 1 - face)[:, None] * (1 - k_hand)
    rgb = rgb * (1 - 0.6 * arm) + tx.blur(rgb, 6) * 0.6 * arm
    rgb = rgb * np.array(spec.get("gain", [1, 1, 1]))
    lum = rgb.mean(1, keepdims=True)
    dark = smooth(0.35, 0.08, lum)
    # In footage of runners the hands are redder and darker than the forearms, most of all at the fingers and knuckles.
    flush = (0.55 * smooth(0.15, 0.95, hand) + 0.45 * smooth(0.1, 0.9, finger_weight(tx)))[:, None]
    rgb = rgb * (1 - flush * np.array([0.05, 0.16, 0.16]) * (1 - 0.6 * dark))

    _, height = tx.hand_maps()
    nail, along = tx.nails()
    palm = palmar(tx)
    fine, broad = height - tx.blur(height, 9), height - tx.blur(height, 40)
    crease = np.clip(-fine * 7, 0, 1) * 0.6 + np.clip(-broad * 1.2, 0, 1) * 0.4
    crease = (crease * (1 - nail))[:, None]
    ridge = (np.clip(broad * 1.4, 0, 1) * (1 - nail))[:, None]
    red = np.array([0.80, 0.50, 0.44]) * (1 - dark) + np.array([0.62, 0.5, 0.45]) * dark
    rgb = rgb * (1 - 0.75 * crease * (1 - red))
    rgb = rgb * (1 + ridge * np.array([0.05, -0.05, -0.07]) * (1 - dark))
    # Blood under the skin: slow blotches in redness, faster ones in value.
    blood = (0.6 * noise3(tx.P, 0.75, 21) + 0.4 * noise3(tx.P, 0.28, 22))[:, None]
    rgb = rgb * (1 + blood * np.array([0.02, -0.07, -0.06]) * (1 - 0.5 * dark) * (0.6 + 0.8 * palm[:, None]))
    rgb = rgb * (1 + 0.035 * noise3(tx.P, 0.09, 23)[:, None] + 0.02 * noise3(tx.P, 0.04, 24)[:, None])
    # Veins on the back of the hand and the forearm: iso-lines of a slow noise.
    v = noise3(tx.P, 2.3, 31) + 0.35 * noise3(tx.P, 0.9, 32)
    trunk = 1 - smooth(0.02, 0.3, finger_weight(tx))
    vein = smooth(0.07, 0.0, np.abs(v)) * (1 - palm) * (1 - face) * trunk * spec.get("veins", 0.6)
    vein = tx.blur(vein, 5)[:, None]
    rgb = rgb * (1 - vein * np.array([0.12, 0.04, 0.01]) * (1 - 0.5 * dark))
    d1, d2 = cells(tx.P, 0.085, 3)
    furrow = (1 - smooth(0.0, 0.03, d2 - d1))[:, None]
    rgb = rgb * (1 - 0.05 * furrow)
    freckle = smooth(0.03, 0.012, cells(tx.P, 0.42, 41)[0]) * (noise3(tx.P, 1.6, 42) > 0.1)
    rgb = rgb * (1 - spec.get("freckles", 0.15) * freckle[:, None] * np.array([0.35, 0.5, 0.6]) * (1 - palm[:, None]))

    base = soft * np.array(spec.get("gain", [1, 1, 1]))
    plate = base * np.array([1.12, 0.98, 0.96]) * (1 - dark) + (base * 0.6 + np.array([0.30, 0.17, 0.13]) * 0.6) * dark
    plate = plate * (1 + 0.03 * noise3(tx.P, 0.12, 51)[:, None])
    lunula = smooth(0.2, 0.08, along)[:, None]
    edge = smooth(0.86, 0.93, along)[:, None]
    plate = plate * (1 - 0.35 * lunula) + np.array([0.62, 0.50, 0.45]) * 0.35 * lunula
    plate = plate * (1 - 0.7 * edge) + np.array([0.60, 0.53, 0.46]) * 0.7 * edge
    rgb = rgb * (1 - nail[:, None]) + plate * nail[:, None]
    rim = tx.blur(nail, 3) * (1 - nail)
    rgb = rgb * (1 - 0.45 * rim[:, None] * np.array([0.5, 0.8, 0.85]))

    # The photographs behind the sources are more colourful than skin is. Bring the median to a measured kind of tone: the two
    # skin patches of the common colour chart are (.54, .305, .223) and (.171, .084, .058).
    # Face, arms and hands separately, because the sources disagree with themselves; hands are a little darker and redder.
    want, share, gain = np.array(spec["tone"]), {"hand": hand, "face": face * (1 - hand), "arm": (1 - face) * (1 - hand)}, 0
    for part, w in share.items():
        gain = gain + w[:, None] * want * ([0.94, 0.86, 0.86] if part == "hand" else 1) / np.median(rgb[w > 0.9], 0)
    rgb = rgb * gain / sum(share.values())[:, None]

    if spec.get("arm_hair", 0):
        along_arm = np.where(tx.P[:, :1] > 0, 1, -1) * np.array([[0.75, 0, 0]]) + np.array([[0, -0.6, 0.35]])
        mask = (1 - palm) * smooth(0.0, 0.5, tx.reg["forearm"] + 0.35 * hand * (nail < 0.01)) * (1 - face)
        mask = mask * np.clip(0.7 + 0.8 * noise3(tx.P, 2.0, 61), 0, 1)
        hair = strokes(tx, mask, 30 * spec["arm_hair"], 9, 1, 62, along_arm.astype(float), 0.22)
        c = np.array(spec["hair_colour"])
        # A hair is about 0.05 mm wide and a texel 0.15 to 0.25 mm, so a stroke only tints the texels it crosses.
        hair = (hair * np.where(tx.kind == list(atlas.BLOCKS).index("arms"), 0.11, 0.2))[:, None]
        rgb = rgb * (1 - hair) + c * hair
    if face.max() > 0.5:
        rgb = paint_face(tx, rgb, spec)
    out = atlas.fill((linear_to_srgb(tx.image(rgb)) * 255 + 0.5).astype(np.uint8), tx.ids)
    Image.fromarray(out).save(MAPS / f"{spec['id']}_albedo.png")
    k = tx.kind == list(atlas.BLOCKS).index("hands")
    print(spec["id"], "mean hand albedo (linear)", rgb[k].mean(0).round(3))


# Face landmark loops around the eye openings, in matching order.
EYES = {
    "right": [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    "left": [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],
}


def eye_texels(tx):
    """For both eyes: texel rows near the eye, distance inside the lid opening (cm, negative outside), offset from the iris."""
    from wrap import face_vertices
    fi, _ = face_vertices(tx.m)
    lm = tx.rest[fi]
    # The body is symmetric and the detector is not: average each eye with the mirror image of the other, and look straight
    # ahead from the eye joints.
    with torch.no_grad():
        T = tx.m.skeleton(torch.zeros(204, dtype=torch.float64))[0].numpy()
    loops = {k: lm[v] for k, v in EYES.items()}
    mean = (loops["left"] + loops["right"] * FLIP) / 2
    for side, joint in (("left", "l_eye"), ("right", "r_eye")):
        ring, c = (mean if side == "left" else mean * FLIP), T[tx.m.index[joint]]
        near = np.where((np.linalg.norm(tx.P - ring.mean(0), axis=1) < 2.6) & (tx.reg["head"] > 0.5))[0]
        poly = (ring[:, :2] * 1000).astype(np.float32).reshape(-1, 1, 2)
        q = tx.P[near, :2] * 1000
        inside = np.array([cv2.pointPolygonTest(poly, (float(x), float(y)), True) for x, y in q]) / 1000
        yield near, inside, tx.P[near, :2] - c[:2], ring


def paint_lids(tx, rgb, spec):
    """A thin red edge and the dark feet of the lashes. The eye itself is geometry, see face.py."""
    for near, inside, off, ring in eye_texels(tx):
        # The source has make-up and shade baked in around the eye: bring it back towards the skin beside it.
        beside = np.median(rgb[near[(inside < -0.7) & (inside > -1.3)]], 0)
        close = (0.85 * smooth(-0.75, -0.2, inside))[:, None]
        rgb[near] = rgb[near] * (1 - close) + beside * [0.96, 0.90, 0.90] * close
        lid = np.exp(-((inside + 0.03) / 0.04) ** 2)[:, None]
        rgb[near] = rgb[near] * (1 - 0.22 * lid * np.array([0.1, 0.55, 0.5]))
        above = smooth(-0.15, 0.2, off[:, 1])
        lash = np.exp(-((inside + 0.02) / 0.03) ** 2) * (0.25 + 0.75 * above)
        rgb[near] = rgb[near] * (1 - 0.5 * spec.get("lashes", 0.75) * lash[:, None])
    return rgb


def paint_face(tx, rgb, spec):
    """Brows and stubble, placed by the face landmarks detected on MHR itself."""
    from wrap import face_vertices
    fi, _ = face_vertices(tx.m)
    lm = tx.rest[fi]
    c = np.array(spec["hair_colour"])
    face = tx.reg["head"]
    for upper, lower, sg in (((70, 63, 105, 66, 107), (46, 53, 52, 65, 55), None), ((336, 296, 334, 293, 300), (285, 295, 282, 283, 276), None)):
        top, low = lm[list(upper)], lm[list(lower)]
        mid = np.concatenate([np.linspace(a, b, 12) for a, b in zip((top[:-1] + low[:-1]) / 2, (top[1:] + low[1:]) / 2)])
        width = np.concatenate([np.linspace(a, b, 12) for a, b in zip(np.linalg.norm(top - low, axis=1)[:-1], np.linalg.norm(top - low, axis=1)[1:])])
        near = np.where(np.linalg.norm(tx.P - mid.mean(0), axis=1) < 4)[0]
        d, k = cKDTree(mid).query(tx.P[near])
        mask = np.zeros(len(tx.t))
        mask[near] = smooth(0.46, 0.12, d / width[k]) * face[near]
        flow = np.zeros((len(tx.t), 3))
        flow[near] = np.sign(tx.P[near, :1]) * np.array([[1.0, 0, 0]]) + np.array([[0, 0.45, -0.2]])
        hair = strokes(tx, mask, 190 * spec.get("brows", 1.0), 5.0, 1, 71, flow, 0.3)
        under = 0.22 * tx.blur(mask, 6)[:, None]
        rgb = rgb * (1 - under) + (rgb * 0.25 + c * 0.75) * under
        rgb = rgb * (1 - 0.72 * hair[:, None]) + c * 0.72 * hair[:, None]
    rgb = paint_lids(tx, rgb, spec)
    if spec.get("stubble", 0):
        nose, chin, mouth = lm[1], lm[152], lm[13]
        y, x, zc = tx.P[:, 1], np.abs(tx.P[:, 0]), tx.P[:, 2]
        jaw = smooth(nose[1] - 1.2, nose[1] - 2.6, y - 0.32 * x) * smooth(chin[1] - 5.5, chin[1] - 2.0, y) * smooth(-3.5, 0.5, zc - 0.2)
        lips = np.linalg.norm((tx.P - mouth) * [0.42, 1.0, 0.6], axis=1)
        mask = jaw * smooth(0.95, 1.25, lips) * face
        shade = mask * spec["stubble"]
        rgb = rgb * (1 - 0.30 * shade[:, None]) + c * 0.30 * shade[:, None]
        hair = strokes(tx, mask, 260 * spec["stubble"], 1.7, 1, 81, np.tile([0.0, -1.0, 0.2], (len(tx.t), 1)), 0.5)
        rgb = rgb * (1 - 0.55 * hair[:, None]) + c * 0.55 * hair[:, None]
    return rgb


def main():
    tx = Texels()
    if sys.argv[1] == "detail":
        detail(tx)
        return
    cast = tomllib.loads((Path(__file__).parent / "cast.toml").read_text())
    for name in sys.argv[2:]:
        tone(tx, {"id": name, **cast["skin"][cast["character"][name]["skin"]]} if name in cast["character"] else {"id": name, **cast["skin"][name]})


if __name__ == "__main__":
    main()
