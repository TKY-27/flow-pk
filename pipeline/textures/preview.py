"""Fast CPU look at a material while the GPU is busy: same cameras and sun as rig.py, no path tracing.

    uv run python -m textures.preview render_white gravel_roof [--views near mid] [--size 520] [--scans]

Shades the way the game will: mip-mapped maps, parallax through the height field, marched sun shadow, sky times
occlusion, one bounce off pale ground. Use sheet.py for evidence.
"""
import argparse
import json
import math
import tomllib

import cv2
import numpy as np
from numba import njit, prange, set_num_threads

from .core import OUT
from .fetch_scans import OUT as SCAN_DIR, SCANS
from .sheet import FLOORS, PHOTOS, ROOT, VIEWS, compose, rows

WALL = {"near": ((0.12, 1.55, 0.4), (0.02, 1.52, 0), 62), "mid": ((0.3, 1.6, 1.5), (0.0, 1.5, 0), 62),
        "graze": ((-1.2, 1.6, 0.34), (0.9, 1.45, 0), 70), "far": ((1.0, 1.7, 8), (0, 4.6, 0), 74)}
FLOOR = {"near": ((0, -0.18, 0.4), (0, 0.03, 0), 62), "mid": ((0, -0.7, 1.5), (0, 0.15, 0), 62),
         "graze": ((0, -2.0, 1.65), (0, 1.6, 0), 75), "far": ((0, -4.5, 6.6), (0, 0, 0), 74)}


def pyramid(a):
    """Box mips packed end to end, with the offset of each level."""
    levels = [a]
    while levels[-1].shape[0] > 1:
        b = levels[-1]
        levels.append((b[0::2, 0::2] + b[1::2, 0::2] + b[0::2, 1::2] + b[1::2, 1::2]) / 4)
    offs = np.cumsum([0] + [v.shape[0] ** 2 for v in levels[:-1]])
    return np.concatenate([v.reshape(-1, a.shape[2]) for v in levels]).astype(np.float32), offs.astype(np.int64)


@njit(fastmath=True, cache=True)
def tap(buf, offs, n0, u, v, lod, ch):
    """Trilinear sample; u, v in repeats, v up."""
    lod = min(max(lod, 0.0), len(offs) - 1.001)
    acc = 0.0
    for q in range(2):
        l = int(lod) + q
        w = (lod - int(lod)) if q else 1 - (lod - int(lod))
        n = max(n0 >> l, 1)
        x, y = u * n - 0.5, (1 - v) * n - 0.5
        i, j = int(np.floor(y)), int(np.floor(x))
        fy, fx = y - i, x - j
        o = offs[l]
        a = buf[o + (i % n) * n + j % n, ch] * (1 - fx) + buf[o + (i % n) * n + (j + 1) % n, ch] * fx
        b = buf[o + ((i + 1) % n) * n + j % n, ch] * (1 - fx) + buf[o + ((i + 1) % n) * n + (j + 1) % n, ch] * fx
        acc += w * (a * (1 - fy) + b * fy)
    return acc


@njit(parallel=True, fastmath=True, cache=True)
def trace(width, height, ss, eye, basis, focal, sun, maps, offs, n0, tile, relief, det, doffs, dn, dtile, dk, wall):
    """maps channels: r g b, nx ny, ao rough metal, h. Relief in metres; zero disables parallax."""
    img = np.zeros((height, width, 3), np.float32)
    sun_e = np.array([1.42, 1.28, 1.10])
    sky_e = np.array([0.155, 0.195, 0.270])
    bounce = np.array([0.33, 0.30, 0.265]) if wall else np.zeros(3)
    for yy in prange(height):
        for xx in range(width):
            for s in range(ss * ss):
                px = ((xx + (s % ss + 0.5) / ss) / width - 0.5) * 2 * focal
                py = -((yy + (s // ss + 0.5) / ss) / height - 0.5) * 2 * focal * height / width
                d = basis[0] * px + basis[1] * py + basis[2]
                d = d / np.sqrt((d * d).sum())
                if d[2] > -1e-4:
                    t = min(max(d[1] * 2.5, 0.0), 1.0) if not wall else 0.5
                    img[yy, xx] += np.array([0.42 - 0.27 * t, 0.55 - 0.27 * t, 0.72 - 0.16 * t])
                    continue
                t = (relief * 0.5 - eye[2]) / d[2]
                u, v = eye[0] + d[0] * t, eye[1] + d[1] * t
                foot = t * 2 * focal / width / ss
                lod = np.log2(max(foot * n0 / tile, 1e-6)) + 0.5 * np.log2(1 / max(-d[2], 0.06))
                z = 0.0
                lit = 1.0
                if relief > 0:
                    steps = 40
                    k = 1.0
                    du, dv = d[0] / -d[2] * relief, d[1] / -d[2] * relief
                    for q in range(steps):
                        k2 = 1 - (q + 1) / steps
                        if tap(maps, offs, n0, (u + du * (1 - k2)) / tile, (v + dv * (1 - k2)) / tile, lod, 8) >= k2:
                            a, b = k, k2
                            for _ in range(5):
                                m = (a + b) / 2
                                if tap(maps, offs, n0, (u + du * (1 - m)) / tile, (v + dv * (1 - m)) / tile, lod, 8) >= m:
                                    b = m
                                else:
                                    a = m
                            k = b
                            break
                        k = k2
                    u, v, z = u + du * (1 - k), v + dv * (1 - k), k
                    run = (1 - z) * relief / sun[2]
                    for q in range(24):
                        f = ((q + 0.5) / 24) ** 1.5
                        zz = z + (1 - z) * f
                        hh = tap(maps, offs, n0, (u + sun[0] * run * f) / tile, (v + sun[1] * run * f) / tile, lod, 8)
                        lit = min(lit, 1 - min(max((hh - zz) * relief / (0.0004 + run * f * 0.03), 0.0), 1.0))
                a, b = u / tile, v / tile
                nx, ny = tap(maps, offs, n0, a, b, lod, 3), tap(maps, offs, n0, a, b, lod, 4)
                ao, rough = tap(maps, offs, n0, a, b, lod, 5), tap(maps, offs, n0, a, b, lod, 6)
                metal = tap(maps, offs, n0, a, b, lod, 7)
                gain = 1.0
                if dk > 0:
                    dl = np.log2(max(foot * dn / dtile, 1e-6)) + 0.5 * np.log2(1 / max(-d[2], 0.06))
                    a, b = u / dtile + 0.37, v / dtile + 0.61
                    nx += tap(det, doffs, dn, a, b, dl, 0) * dk
                    ny += tap(det, doffs, dn, a, b, dl, 1) * dk
                    gain = tap(det, doffs, dn, a, b, dl, 2)
                    rough += tap(det, doffs, dn, a, b, dl, 3)
                nz = np.sqrt(max(1 - nx * nx - ny * ny, 0.05))
                q = 1 / np.sqrt(nx * nx + ny * ny + nz * nz)
                nx, ny, nz = nx * q, ny * q, nz * q
                ndl = max(nx * sun[0] + ny * sun[1] + nz * sun[2], 0.0)
                vx, vy, vz = -d[0], -d[1], -d[2]
                hx, hy, hz = vx + sun[0], vy + sun[1], vz + sun[2]
                q = 1 / np.sqrt(hx * hx + hy * hy + hz * hz)
                ndh = max((nx * hx + ny * hy + nz * hz) * q, 0.0)
                vdh = max((vx * hx + vy * hy + vz * hz) * q, 0.0)
                ndv = max(nx * vx + ny * vy + nz * vz, 1e-3)
                al = min(max(rough, 0.04), 1.0) ** 2
                g = al * al / (np.pi * (ndh * ndh * (al * al - 1) + 1) ** 2)
                vis = 0.5 / (ndl * np.sqrt(ndv * ndv * (1 - al * al) + al * al) + ndv * np.sqrt(ndl * ndl * (1 - al * al) + al * al) + 1e-5)
                fr = (1 - vdh) ** 5
                up = (0.5 + 0.5 * ny) if wall else (0.5 + 0.5 * nz)
                env = 0.35 * (1 - al) + 0.65
                for c in range(3):
                    base = tap(maps, offs, n0, u / tile, v / tile, lod, c) * gain
                    f0 = 0.04 * (1 - metal) + base * metal
                    sp = g * vis * (f0 + (1 - f0) * fr) * np.pi
                    amb = (sky_e[c] * up * (1.3 if wall else 1.0) + bounce[c] * (1 - up)) * ao
                    fe = f0 + (max(1 - al, f0) - f0) * (1 - ndv) ** 5
                    img[yy, xx, c] += (base * (1 - metal) * (sun_e[c] * ndl * lit + amb) + sp * sun_e[c] * ndl * lit + fe * amb * env * 1.6)
    return img / (ss * ss)


def agx(c, contrast=1.08, saturation=1.15):
    into = np.array([[0.8424790622, 0.0784335999, 0.0792237451], [0.0423282422, 0.8784686364, 0.0791661274], [0.0423756549, 0.0784336, 0.8791429737]])
    out = np.array([[1.196879005, -0.0980208811, -0.099029744], [-0.0528968517, 1.1519031299, -0.0989611768], [-0.0529716355, -0.0980434501, 1.1510736726]])
    x = np.clip((np.log2(np.maximum(c @ into.T, 1e-10)) + 12.47393) / 16.5, 0, 1)
    x = 15.5 * x ** 6 - 40.14 * x ** 5 + 31.96 * x ** 4 - 6.868 * x ** 3 + 0.4298 * x ** 2 + 0.1191 * x - 0.00232
    x = np.maximum(x, 0) ** contrast
    y = (x @ np.array([0.2126, 0.7152, 0.0722]))[..., None]
    return np.clip((y + (x - y) * saturation) @ out.T, 0, 1)


def load(path, linear=False):
    a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise FileNotFoundError(path)
    a = a.astype(np.float32) / (65535 if a.dtype == np.uint16 else 255)
    if a.ndim == 3:
        a = a[..., [2, 1, 0, 3][:a.shape[2]]]
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype(np.float32) if linear else a


def shade(material, wall, views, size, ss=3):
    maps, offs = pyramid(material["maps"])
    n = material["maps"].shape[0]
    if material.get("detail") is not None:
        d = material["detail"].copy()
        d[..., :2] = d[..., :2] * 2 - 1
        d[..., 2] *= 2
        d[..., 3] -= 0.5
        det, doffs = pyramid(d)
        dn, dtile, dk = d.shape[0], material["detail_tile"], material["detail_strength"]
    else:
        det, doffs, dn, dtile, dk = np.zeros((1, 4), np.float32), np.zeros(1, np.int64), 1, 1.0, 0.0
    cfg = tomllib.loads((ROOT / "pipeline/world.toml").read_text())["sun"]
    el, az = math.radians(cfg["elevation_deg"]), math.radians(-52 if wall else -35)
    # surface frame: x right, y up the wall or away along the floor, z out of the surface
    side, away = math.sin(az) * math.cos(el), math.cos(az) * math.cos(el)
    sun = np.array([side, math.sin(el), away] if wall else [side, -away, math.sin(el)])
    out = {}
    for v in views:
        eye, target, hfov = (WALL if wall else FLOOR)[v]
        f = np.subtract(target, eye)
        f = f / np.linalg.norm(f)
        r = np.cross(f, (0, 1, 0) if wall else (0, 0, 1))
        r /= np.linalg.norm(r)
        basis = np.stack([r, np.cross(r, f), f])
        img = trace(size, size * 3 // 4, ss, np.array(eye, float), basis, math.tan(math.radians(hfov / 2)), sun, maps, offs, n,
                    material["tile"], material["relief"], det, doffs, dn, dtile, dk, wall)
        out[v] = (agx(img) * 255 + 0.5).astype(np.uint8)
    return out


def ours(name, parallax=None):
    folder = OUT / name
    row = rows().get(name.split("@")[0], {})
    meta = json.loads((folder / "meta.json").read_text())
    nrm = load(folder / "normal.png")[..., :2] * 2 - 1
    maps = np.concatenate([load(folder / "albedo.png", True)[..., :3], nrm, load(folder / "orm.png"), load(folder / "height.png")[..., None]], -1)
    use = row.get("relief") == "parallax" if parallax is None else parallax
    m = {"maps": maps, "tile": meta["tile_m"], "relief": (meta["height_max_mm"] - meta["height_min_mm"]) / 1000 if use else 0.0}
    if row.get("detail"):
        p = OUT / "detail" / f"{row['detail']}.png"
        m |= {"detail": load(p), "detail_tile": json.loads(p.with_suffix(".json").read_text())["tile_m"], "detail_strength": row.get("detail_strength", 1.0)}
    return m


def scanned(name):
    folder = SCAN_DIR / name
    rough = load(folder / "rough.jpg")
    rough = rough if rough.ndim == 2 else rough[..., 0]
    a = load(folder / "diff.jpg", True)
    z = np.zeros((*a.shape[:2], 1), np.float32)
    maps = np.concatenate([a, load(folder / "nor_gl.jpg")[..., :2] * 2 - 1, z + 1, rough[..., None], z, z], -1)
    return {"maps": maps, "tile": json.loads((folder / "meta.json").read_text())["tile_m"], "relief": 0.0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--views", nargs="+", default=VIEWS, choices=VIEWS)
    ap.add_argument("--size", type=int, default=520)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--scans", action="store_true", help="add photoscans of the nearest real surface")
    ap.add_argument("--photos", type=int, default=0, help="add up to this many photographs")
    ap.add_argument("--out", default="_preview")
    args = ap.parse_args()
    set_num_threads(6)
    frames = OUT / "_sheets/preview"
    frames.mkdir(parents=True, exist_ok=True)
    tiles = []

    def add(label, material, wall, views):
        for v, img in shade(material, wall, views, args.size).items():
            path = frames / f"{label}_{v}.png"
            cv2.imwrite(str(path), img[..., ::-1])
            tiles.append((f"{label} {v}", path))

    for n in args.names:
        wall = n.split("@")[0] not in FLOORS
        add(n, ours(n), wall, args.views)
        for s in SCANS.get(n, []) if args.scans else []:
            add(f"photoscan {s}", scanned(s), wall, [v for v in args.views if v in ("near", "mid")])
        for p in PHOTOS.get(n, [])[:args.photos]:
            tiles.append((f"photo {p}", SCAN_DIR.parents[1] / f"visual/materials/{p}.jpg"))
    print(compose(args.out, tiles, (args.size, args.size * 3 // 4), args.cols))
