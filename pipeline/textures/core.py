"""Tileable fields in physical units, and the writer that turns them into texture sets.

Lengths are millimetres. Arrays are [row, col], row 0 is the top of the image, +x is right and +y is up.
Every field wraps on both axes. Heights are real, so normals and occlusion need no strength knobs.
"""
import json
import pathlib
import zlib

import cv2
import numpy as np
import scipy.fft
from numba import njit, prange

OUT = pathlib.Path(__file__).resolve().parents[2] / "build/textures"
FFT_WORKERS = 3  # part of the seed: the split between workers changes the last bits, and so the pixels


# ---------------------------------------------------------------- small helpers

def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """Lerp. Colours are (3,) or (rows, cols, 3); a weight per texel or per stone is spread over their channels."""
    if np.ndim(t) and (np.ndim(a) in (1, 3) or np.ndim(b) in (1, 3)):
        t = np.asarray(t, np.float32)[..., None]
    return a + (b - a) * t


def rgb(hex_srgb):
    """Linear Rec.709 triple from an sRGB hex string."""
    v = np.array([int(hex_srgb[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(np.float32)


def to_srgb8(lin):
    lin = np.clip(lin, 0, 1)
    s = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    # dither: without it a near-uniform white breaks into pink and green contours, one 8-bit step apart
    noise = np.random.default_rng(8).random(s.shape, np.float32) if s.ndim == 3 else 0.5
    return np.minimum(s * 255 + noise, 255).astype(np.uint8)


def luma(c):
    return c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722


def unit(a):
    return (a - a.mean()) / (a.std() + 1e-12)


def rank(a):
    """Uniform 0..1 distribution with the same ordering, so a threshold equals a coverage."""
    hist, edges = np.histogram(a, 4096)
    return np.interp(a, edges[1:], np.cumsum(hist) / a.size).astype(np.float32)


# ---------------------------------------------------------------- numba kernels

@njit(parallel=True, fastmath=True, cache=True)
def _sample(a, r, c):
    n, m = a.shape
    out = np.empty(r.shape, np.float32)
    for i in prange(r.shape[0]):
        for j in range(r.shape[1]):
            y, x = r[i, j], c[i, j]
            y0, x0 = int(np.floor(y)), int(np.floor(x))
            fy, fx = y - y0, x - x0
            y0 %= n
            x0 %= m
            y1, x1 = (y0 + 1) % n, (x0 + 1) % m
            out[i, j] = ((a[y0, x0] * (1 - fx) + a[y0, x1] * fx) * (1 - fy)
                         + (a[y1, x0] * (1 - fx) + a[y1, x1] * fx) * fy)
    return out


@njit(parallel=True, fastmath=True, cache=True)
def _occlusion(h, px, reach, dirs, steps):
    """Cosine-weighted sky visibility of a height field, by horizon search in `dirs` directions."""
    n, m = h.shape
    out = np.empty((n, m), np.float32)
    ca = np.cos(np.arange(dirs) * 2 * np.pi / dirs)
    sa = np.sin(np.arange(dirs) * 2 * np.pi / dirs)
    dist = np.empty(steps)
    for k in range(steps):
        dist[k] = max(1.0, (reach / px) ** ((k + 1) / steps))
    for i in prange(n):
        for j in range(m):
            acc = 0.0
            for d in range(dirs):
                best = 0.0
                for k in range(steps):
                    y = (i + int(round(sa[d] * dist[k]))) % n
                    x = (j + int(round(ca[d] * dist[k]))) % m
                    t = (h[y, x] - h[i, j]) / (dist[k] * px)
                    if t > best:
                        best = t
                acc += 1.0 / (1.0 + best * best)
            out[i, j] = acc / dirs
    return out


@njit(parallel=True, fastmath=True, cache=True)
def _worley(n, m, cells_y, cells_x, jx, jy, stretch):
    """F1, F2 distance in cell units and the id of the nearest point."""
    f1 = np.empty((n, m), np.float32)
    f2 = np.empty((n, m), np.float32)
    who = np.empty((n, m), np.int32)
    for i in prange(n):
        for j in range(m):
            y, x = (i + 0.5) / n * cells_y, (j + 0.5) / m * cells_x
            cy, cx = int(y), int(x)
            a = b = 1e9
            w = 0
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    gy, gx = (cy + dy) % cells_y, (cx + dx) % cells_x
                    py = cy + dy + jy[gy, gx] - y
                    qx = (cx + dx + jx[gy, gx] - x) * stretch
                    d = py * py + qx * qx
                    if d < a:
                        b, a, w = a, d, gy * cells_x + gx
                    elif d < b:
                        b = d
            f1[i, j], f2[i, j], who[i, j] = np.sqrt(a), np.sqrt(b), w
    return f1, f2, who


@njit(fastmath=True, cache=True)
def _hash3(x, y, z, s):
    h = (x * 374761393 + y * 668265263 + z * 2147483647 + s * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 2246822519) & 0xFFFFFFFF
    return ((h ^ (h >> 13)) & 0xFFFFFF) / 16777215.0


@njit(parallel=True, fastmath=True, cache=True)
def solid_noise(x, y, z, scale, octaves, seed):
    """3D value noise in [-1, 1], evaluated at arbitrary points. For stones, where each has its own block of rock."""
    out = np.empty(x.shape, np.float32)
    for i in prange(x.shape[0]):
        for j in range(x.shape[1]):
            acc, amp, f, norm = 0.0, 1.0, 1.0 / scale, 0.0
            for o in range(octaves):
                a, b, c = x[i, j] * f, y[i, j] * f, z[i, j] * f
                ia, ib, ic = int(np.floor(a)), int(np.floor(b)), int(np.floor(c))
                a, b, c = a - ia, b - ib, c - ic
                a, b, c = a * a * (3 - 2 * a), b * b * (3 - 2 * b), c * c * (3 - 2 * c)
                v = 0.0
                for p in range(8):
                    pa, pb, pc = p & 1, (p >> 1) & 1, p >> 2
                    w = (a if pa else 1 - a) * (b if pb else 1 - b) * (c if pc else 1 - c)
                    v += w * _hash3(ia + pa, ib + pb, ic + pc, seed + o)
                acc += amp * (v * 2 - 1)
                norm += amp
                amp *= 0.55
                f *= 2.03
            out[i, j] = acc / norm
    return out


# ---------------------------------------------------------------- the tile

class Tile:
    """An n x n periodic domain `size` millimetres across."""

    def __init__(self, n, size, seed):
        self.n, self.size, self.seed, self.px = n, size, seed, size / n

    def rng(self, key):
        return np.random.default_rng([self.seed, zlib.crc32(key.encode())])

    def zeros(self):
        return np.zeros((self.n, self.n), np.float32)

    def grid(self):
        """x and y in mm at texel centres, y up from the bottom edge."""
        a = (np.arange(self.n, dtype=np.float32) + 0.5) * self.px
        return np.broadcast_to(a, (self.n, self.n)), np.broadcast_to(self.size - a[:, None], (self.n, self.n))

    def noise(self, key, lo, hi, beta=2.0, stretch=1.0, angle=0.0):
        """Unit-variance Gaussian field with wavelengths lo..hi mm and power falling as k^-beta.

        stretch > 1 elongates features along `angle` degrees from +x.
        """
        n = self.n
        ky = -scipy.fft.fftfreq(n, self.px)[:, None].astype(np.float32)
        kx = scipy.fft.rfftfreq(n, self.px)[None, :].astype(np.float32)
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        along, across = kx * c + ky * s, -kx * s + ky * c
        k = np.sqrt((along * stretch) ** 2 + across ** 2)
        k[0, 0] = 1
        lo = max(lo, 2 * self.px)
        amp = k ** (-beta / 2) * smooth(0.6 / hi, 1.0 / hi, k) * (1 - smooth(1 / lo, 1.35 / lo, k))
        amp[0, 0] = 0
        white = self.rng(key).standard_normal((n, n), np.float32)
        return unit(scipy.fft.irfft2(scipy.fft.rfft2(white, workers=FFT_WORKERS) * amp, (n, n), workers=FFT_WORKERS)).astype(np.float32)

    def blur(self, a, sigma, sigma_y=None):
        """Periodic Gaussian blur; sigma in mm."""
        if a.ndim == 3:
            return np.stack([self.blur(a[..., i], sigma, sigma_y) for i in range(a.shape[2])], -1)
        sx, sy = sigma / self.px, (sigma if sigma_y is None else sigma_y) / self.px
        if max(sx, sy) < 6:
            r = int(np.ceil(max(sx, sy) * 3.5)) + 1
            p = np.pad(a.astype(np.float32), r, mode="wrap")
            return cv2.GaussianBlur(p, (0, 0), max(sx, 1e-3), sigmaY=max(sy, 1e-3))[r:-r, r:-r]
        ky = scipy.fft.fftfreq(self.n)[:, None]
        kx = scipy.fft.rfftfreq(self.n)[None, :]
        g = np.exp(-2 * np.pi ** 2 * ((kx * sx) ** 2 + (ky * sy) ** 2)).astype(np.float32)
        return scipy.fft.irfft2(scipy.fft.rfft2(a.astype(np.float32), workers=FFT_WORKERS) * g, a.shape, workers=FFT_WORKERS).astype(np.float32)

    def warp(self, a, dx, dy):
        """Sample `a` displaced by (dx, dy) mm. An integer map keeps its values (nearest sample)."""
        r, c = np.meshgrid(np.arange(self.n), np.arange(self.n), indexing="ij")
        r, c = r - dy / self.px, c + dx / self.px
        if a.dtype.kind in "iu":
            return a[np.round(r).astype(int) % self.n, np.round(c).astype(int) % self.n]
        if a.ndim == 3:
            return np.stack([_sample(a[..., i].astype(np.float32), r, c) for i in range(a.shape[2])], -1)
        return _sample(a.astype(np.float32), r, c)

    def worley(self, key, cell, jitter=0.9, stretch=1.0):
        """Cellular field with mean spacing `cell` mm. Returns F1 and F2 in mm, and ids."""
        cy = max(3, round(self.size / cell))
        cx = max(3, round(self.size / cell / stretch))
        rng = self.rng(key)
        j = rng.uniform(0.5 - jitter / 2, 0.5 + jitter / 2, (2, cy, cx))
        f1, f2, who = _worley(self.n, self.n, cy, cx, j[0], j[1], cy / cx)
        unit_mm = self.size / cy
        return f1 * unit_mm, f2 * unit_mm, who

    def slope(self, h):
        """dh/dx and dh/dy with y up."""
        return ((np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * self.px),
                (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / (2 * self.px))

    def occlusion(self, h, reach=60.0, dirs=10, steps=9):
        return _occlusion(h.astype(np.float32), self.px, reach, dirs, steps)

    def cavity(self, h, sigma):
        """Positive in hollows, negative on ridges, mm relative to the surroundings."""
        return self.blur(h, sigma) - h


# ---------------------------------------------------------------- output

def _halve(a):
    return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) * 0.25


def normals(tile, h):
    sx, sy = tile.slope(h)
    inv = 1 / np.sqrt(1 + sx * sx + sy * sy)
    return np.stack([-sx * inv, -sy * inv, inv], -1)


def png(path, a):
    path.parent.mkdir(parents=True, exist_ok=True)
    if a.ndim == 3:
        a = a[..., [2, 1, 0, 3][:a.shape[2]]]
    # the packer and Blender read while builds run, so a file must never be seen half written
    part = path.with_name(f".{path.stem}.part.png")
    if not cv2.imwrite(str(part), a, [cv2.IMWRITE_PNG_COMPRESSION, 3]):
        raise OSError(f"cannot write {path}")
    part.replace(path)


#: Drawn with the grain along x. The export contract wants it along v, the length of a member, so the writers turn them.
GRAIN = {"timber_oak", "timber_deck", "plywood_form", "aluminium_brushed", "wood_grain", "brushed"}


def _upright(a):
    return a if a is None or np.ndim(a) < 2 else np.swapaxes(a, 0, 1)


def write(name, tile, albedo, height, rough, metal=0.0, reach=60.0, out=OUT, res=None, ao=None, extra=None):
    """Write one texture set. Fields may be supersampled; `res` is the shipped resolution.

    Normal detail lost in downsampling is returned to roughness, so distant surfaces do not turn shiny.
    """
    height = np.asarray(height, np.float32)
    if name.partition("@")[0] in GRAIN:
        albedo, height, rough, metal, ao = (_upright(a) for a in (albedo, height, rough, metal, ao))
    shape = height.shape
    albedo = np.broadcast_to(np.asarray(albedo, np.float32), (*shape, 3))
    rough = np.broadcast_to(np.asarray(rough, np.float32), shape)
    metal = np.broadcast_to(np.asarray(metal, np.float32), shape)
    if ao is None:
        ao = tile.occlusion(height, reach)
    nrm = normals(tile, height)
    while res and nrm.shape[0] > res:
        albedo, height, rough, metal, ao, nrm = (_halve(v) for v in (albedo, height, rough, metal, ao, nrm))
    length = np.linalg.norm(nrm, axis=-1)
    alpha2 = np.clip(rough, 0.03, 1) ** 4 + np.clip((1 - length) / length, 0, 0.5) * 2
    rough = np.clip(alpha2, 0, 1) ** 0.25
    nrm = nrm / length[..., None]
    lo, hi = float(height.min()), float(height.max())
    folder = out / name
    png(folder / "albedo.png", to_srgb8(albedo))
    png(folder / "normal.png", ((nrm * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8))
    png(folder / "orm.png", (np.clip(np.stack([ao, rough, metal], -1), 0, 1) * 255 + 0.5).astype(np.uint8))
    png(folder / "height.png", ((height - lo) / max(hi - lo, 1e-6) * 65535 + 0.5).astype(np.uint16))
    y = luma(albedo)
    meta = {
        "tile_m": tile.size / 1000,
        "res": height.shape[0],
        "height_min_mm": round(lo, 4),
        "height_max_mm": round(hi, 4),
        "height_mean_mm": round(float(height.mean()), 4),
        "albedo_mean": [round(float(v), 4) for v in albedo.reshape(-1, 3).mean(0)],
        "albedo_p1_p99": [round(float(v), 4) for v in np.percentile(y, [1, 99])],
        "roughness_mean": round(float(rough.mean()), 4),
        "roughness_p1_p99": [round(float(v), 4) for v in np.percentile(rough, [1, 99])],
        **(extra or {}),
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def write_detail(name, tile, height, albedo_gain, rough_offset, out=OUT, res=1024):
    """Pack a close-range layer in one RGBA image.

    RG tangent normal xy, B albedo gain / 2, A roughness offset + 0.5. All four average to neutral, so mips fade it out.
    """
    if name in GRAIN:
        height, albedo_gain, rough_offset = (_upright(a) for a in (height, albedo_gain, rough_offset))
    nrm = normals(tile, np.asarray(height, np.float32))
    gain = np.broadcast_to(np.asarray(albedo_gain, np.float32), height.shape)
    offset = np.broadcast_to(np.asarray(rough_offset, np.float32), height.shape)
    while nrm.shape[0] > res:
        nrm, gain, offset = _halve(nrm), _halve(gain), _halve(offset)
    gain = gain / gain.mean()
    offset = offset - offset.mean()
    img = np.stack([nrm[..., 0] * 0.5 + 0.5, nrm[..., 1] * 0.5 + 0.5, gain * 0.5, offset + 0.5], -1)
    png(out / "detail" / f"{name}.png", (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))
    meta = {"tile_m": tile.size / 1000, "res": nrm.shape[0], "slope_rms": round(float(np.sqrt((nrm[..., :2] ** 2).sum(-1).mean())), 4)}
    (out / "detail" / f"{name}.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta
