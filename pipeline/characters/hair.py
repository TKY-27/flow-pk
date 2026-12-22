"""Hair grown on the scalp by code: ribbons of strands that follow a comb direction, over a scalp that darkens towards the parting.

uv run --project pipeline python -I pipeline/characters/hair.py strands OUT.png     the one texture all styles share

Runtime space: metres, Y up, the face looks along -Z.
"""
import sys

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates, median_filter

UP = np.array([0.0, 1.0, 0.0])
# Columns of the strand texture: dense, medium, loose, single hairs.
COLUMNS = 4

# length (m), lift (how steeply hair leaves the scalp), ribbons, comb: see `grow`; high: how far above the detected edge of the
# face the hairline sits, degrees; temples: how far it recedes there; fade: how short the sides are, 0 to 1.
STYLES = {
    "ponytail": dict(comb="tied", tie=(172, 14), ribbons=950, tail=0.24, wisps=170, high=0, temples=2),
    "bun": dict(comb="tied", tie=(176, 10), ribbons=950, bun=0.031, wisps=150, high=0, temples=2),
    "crop": dict(comb="forward", length=0.036, lift=0.34, ribbons=1900, wisps=60, high=1, temples=5, fade=0.55),
    "textured": dict(comb="side", length=0.055, lift=0.42, ribbons=1900, wisps=80, high=0, temples=3, fade=0.35),
    "short": dict(comb="side", length=0.045, lift=0.24, ribbons=1700, wisps=60, high=3, temples=8, fade=0.3),
    "receding": dict(comb="back", length=0.034, lift=0.20, ribbons=1300, wisps=40, high=13, temples=20, fade=0.45),
    "buzz": dict(comb="forward", length=0.010, lift=0.5, ribbons=1500, wisps=0, high=3, temples=8, fade=0.3),
    "bob": dict(comb="fall", length=0.21, lift=0.10, ribbons=1150, wisps=140, high=0, temples=1),
}


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


class Scalp:
    """The head as a distance per direction from a point between the ears, with the ears taken off."""

    def __init__(self, v, f, face):
        """`face`: the 468 landmarks on this head."""
        import trimesh
        self.c = (face[234] + face[454]) / 2 + [0, 0.012, 0.022]
        self.n = 180
        az, el = np.meshgrid(np.linspace(-np.pi, np.pi, 2 * self.n, endpoint=False), np.linspace(-np.pi / 2, np.pi / 2, self.n), indexing="ij")
        d = self.direction(az, el).reshape(-1, 3)
        hit = trimesh.ray.ray_pyembree.RayMeshIntersector(trimesh.Trimesh(v, f, process=False))
        loc, ray, _ = hit.intersects_location(np.tile(self.c, (len(d), 1)), d, multiple_hits=False)
        r = np.full(len(d), np.nan)
        r[ray] = np.linalg.norm(loc - self.c, axis=1)
        r = r.reshape(2 * self.n, self.n)
        r[np.isnan(r)] = np.nanmedian(r)
        side = np.abs(np.abs(az) - np.pi / 2) < 0.62  # ears stand off the sides
        smooth = median_filter(np.concatenate([r[-20:], r, r[:20]]), (41, 31), mode="nearest")[20:-20]
        r = np.where(side & (np.abs(el) < 0.75), np.minimum(r, smooth), r)
        self.r = gaussian_filter(r, (2.5, 2.5), mode=("wrap", "nearest"))
        self.line(face)

    @staticmethod
    def direction(az, el):
        """Azimuth 0 is straight ahead, positive to -X; elevation up."""
        return np.stack([-np.sin(az) * np.cos(el), np.sin(el), -np.cos(az) * np.cos(el)], -1)

    def angles(self, p):
        d = unit(p - self.c)
        return np.arctan2(-d[..., 0], -d[..., 2]), np.arcsin(np.clip(d[..., 1], -1, 1))

    def radius(self, az, el):
        az, el = np.atleast_1d(az), np.atleast_1d(el)
        return map_coordinates(self.r, [((az + np.pi) / (2 * np.pi) * 2 * self.n) % (2 * self.n), (el + np.pi / 2) / np.pi * (self.n - 1)], order=1, mode="nearest")

    def surface(self, p):
        """Nearest place on the scalp along the ray from the middle, its normal, and the height of p above it."""
        az, el = self.angles(p)
        r = self.radius(az, el)
        e = 0.03
        at = lambda a, b: self.c + self.direction(a, b) * self.radius(a, b)[..., None]  # noqa: E731
        n = unit(np.cross(at(az, el + e) - at(az, el - e), at(az + e, el) - at(az - e, el)))
        q = self.c + self.direction(az, el) * r[..., None]
        n = np.where((n * (q - self.c)).sum(-1, keepdims=True) < 0, -n, n)
        return q, n, np.linalg.norm(p - self.c, axis=-1) - r

    def line(self, face):
        """The hairline as elevation over azimuth, from the outline of the face: over the brow, down the temple, around the ear, to the nape."""
        el = lambda k: np.degrees((self.angles(face[k[0]])[1] + self.angles(face[k[1]])[1]) / 2)  # noqa: E731
        az = lambda k: np.degrees((abs(self.angles(face[k[0]])[0]) + abs(self.angles(face[k[1]])[0])) / 2)  # noqa: E731
        ear = az((234, 454))
        self.points = [(0, el((10, 10)) + 1.0), (az((109, 338)), el((109, 338)) + 1.5), (az((103, 332)), el((103, 332)) + 2.0), (az((54, 284)), el((54, 284)) + 2.0),
                       (min(az((21, 251)) + 2, ear - 6), el((21, 251)) + 1.0), (min(az((127, 356)), ear - 3), el((127, 356))), (ear - 1, -14.0), (ear + 5, -8.0), (ear + 11, 16.0), (ear + 24, 18.0),
                       (ear + 34, 4.0), (ear + 42, -22.0), (152, -37.0), (180, -40.0)]

    def inside(self, p, spec):
        """Degrees above the hairline."""
        x, y = np.array(self.points).T
        keep = np.concatenate([[True], np.diff(np.maximum.accumulate(x)) > 0.3])
        y = y + spec.get("high", 0) * np.exp(-(x / 45) ** 2) + spec.get("temples", 0) * np.exp(-((x - 42) / 13) ** 2)
        if spec["comb"] == "tied":  # combed back past the ear, not across it
            y = np.where(np.abs(x - 72) < 7, np.maximum(y, 9.0), y)
        curve = PchipInterpolator(x[keep], y[keep])
        az, el = self.angles(p)
        wander = 1.1 * np.sin(np.degrees(az) * 0.37 + 1) + 0.8 * np.sin(np.degrees(az) * 0.91)
        return np.degrees(el) - curve(np.clip(np.abs(np.degrees(az)), 0, 180)) - wander


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def grow(s, spec, rng):
    """Paths of ribbons: (count, points, 3), the surface normals along them, width, texture column and freedom to move."""
    # Roots, evenly spread over the scalp by rejection from random directions.
    def roots(count, low, high):
        out = []
        while sum(map(len, out)) < count:
            d = unit(rng.normal(size=(4000, 3)))
            p = s.c + d * s.radius(*s.angles(s.c + d))[:, None]
            q = s.inside(p, spec)
            area = (np.linalg.norm(p - s.c, axis=1) / 0.11) ** 2
            out.append(p[(q > low) & (q < high) & (rng.uniform(size=len(p)) < area)])
        return np.concatenate(out)[:count]

    comb = spec["comb"]
    n = 11 if comb in ("tied", "fall") else 6
    count = spec["ribbons"]
    edge = int(count * (0.34 if spec["comb"] == "tied" else 0.24))  # the line itself needs more and finer hair than the crown
    p = np.concatenate([roots(count - edge, 2.0, 200), roots(edge, -0.8, 6.0)])
    fine = np.arange(count) >= count - edge
    deep = rng.uniform(0, 1, count)  # layers: 0 lies on the scalp, 1 on top
    q, normal, _ = s.surface(p)
    az, el = s.angles(p)
    paths, normals = [q + normal * 0.0008], [normal]
    freedom = np.zeros((count, n))
    if comb == "tied":
        tie = s.c + s.direction(np.radians(spec["tie"][0]), np.radians(spec["tie"][1])) * (s.radius(np.radians(spec["tie"][0]), np.radians(spec["tie"][1])) + 0.007)
        for k in range(1, n):
            here = paths[-1]
            left = tie - here
            t = k / (n - 1)
            step = here + left * (1 / (n - k)) ** 0.92
            sway = np.cross(normals[-1], unit(left)) * (rng.normal(0, 0.0006, count) * np.sin(np.pi * t))[:, None]
            g, m, _ = s.surface(step + sway)
            gather = smooth(0.7, 1.0, t)
            h = 0.0010 + 0.0034 * deep * np.sin(np.pi * min(t * 1.4, 1) * 0.5) + 0.010 * gather
            on = g + m * np.asarray(h).reshape(-1, 1)
            paths.append(on * (1 - gather) + step * gather)
            normals.append(m)
        width = np.where(fine, 0.0036, 0.0062)
        column = np.where(fine, rng.integers(1, 4, count), np.where(s.inside(p, spec) < 9, rng.integers(1, 3, count), rng.integers(0, 2, count)))
    else:
        length = np.full(count, spec["length"]) * rng.uniform(0.7, 1.12, count)
        sides = smooth(38, 12, np.degrees(el)) * smooth(35, 70, np.abs(np.degrees(az)))
        length *= 1 - spec.get("fade", 0) * sides
        length *= np.where(fine & (np.abs(az) < 1.0), 0.75, 1.0)
        part = np.radians(-24.0)
        for k in range(1, n):
            here, m = paths[-1], normals[-1]
            t = k / (n - 1)
            down = -UP + m * m[:, 1:2]
            ahead = np.array([0, 0, -1.0]) + m * m[:, 2:3]
            across = np.where((az < part)[:, None], np.array([1.0, 0, 0]), np.array([-1.0, 0, 0]))
            across = across - m * (across * m).sum(1, keepdims=True)
            top = smooth(35, 62, np.degrees(el))[:, None]
            if comb == "forward":
                way = ahead * (0.35 + 0.65 * top) + down * (1.0 - 0.8 * top)
            elif comb == "side":
                way = (across * 1.0 + ahead * 0.45) * top + (down * 0.9 + ahead * 0.35) * (1 - top)
            elif comb == "back":
                way = -ahead * (0.5 + 0.5 * top) + down * (1.0 - 0.8 * top)
            else:  # fall: from the parting over the head and straight down
                way = across * top * 1.0 + down * (1.15 - 0.75 * top) - ahead * 0.10 * top
            if k == 1:
                turn = rng.normal(0, 0.30 if comb != "fall" else 0.06, count)[:, None]
                curl = rng.normal(0, 0.9, count)[:, None]
            way = unit(way) + np.cross(m, unit(way)) * (turn + 0.25 * curl * (t - 0.4))
            step = here + unit(way) * (length / (n - 1))[:, None]
            g, m2, h = s.surface(step)
            if comb == "fall":
                want = 0.0015 + 0.010 * deep * np.minimum(t * 2.5, 1)
                out = g + m2 * want[:, None]
                # Past the widest point of the head it hangs free, and turns in at the ends.
                hang = (m[:, 1] < -0.02) | (step[:, 1] < s.c[1] - 0.015)
                fall = here + (np.array([0, -1.0, 0]) + m * [0.10, 0, 0.10] * (0.6 - t)) * (length / (n - 1))[:, None]
                out = np.where(hang[:, None], fall, out)
                m2 = np.where(hang[:, None], unit(m * [1, 0.3, 1]), m2)
                freedom[:, k] = np.where(hang, np.minimum(freedom[:, k - 1] + 0.16, 1), 0)
            else:
                lift = spec["lift"] * length * (0.35 + 0.65 * deep) * np.sin(np.pi * 0.62 * t) * (1 - 0.35 * sides)
                out = g + m2 * (0.0010 + lift)[:, None]
            paths.append(out)
            normals.append(m2)
        width = np.where(fine, 0.0030, 0.0052) * (1.0 if comb != "fall" else 1.35)
        column = np.where(fine, rng.integers(1, 4, count), rng.integers(0, 3, count))
        if comb != "fall":
            column = np.maximum(column, 1)
    groups = [(np.stack(paths, 1), np.stack(normals, 1), width, column, freedom, 0.35 + 0.65 * deep)]

    if spec.get("wisps"):  # short new hairs along the line, which no comb holds
        c = spec["wisps"]
        p, m, _ = s.surface(roots(c, -1.6, 2.2))
        size = rng.uniform(0.010, 0.026, c)
        way = unit(rng.normal(0, 0.5, (c, 3)) + unit(p - s.c) * [1, 0.6, 0.4] + np.array([0, 0.35, 0.25]))
        way = unit(way - m * ((way * m).sum(1) - 0.32)[:, None])
        q = [p + m * 0.0005]
        for _ in range(1, 6):
            q.append(q[-1] + way * (size / 5)[:, None])
            way = unit(way + np.array([0, -0.16, 0]) + rng.normal(0, 0.10, (c, 3)))
        groups.append((np.stack(q, 1), np.repeat(m[:, None], 6, 1), np.full(c, 0.0030), np.full(c, 3), np.zeros((c, 6)), np.full(c, 0.9)))

    if spec.get("tail"):
        c, k = 210, 15
        t = np.linspace(0, 1, k)
        a, r = rng.uniform(0, 2 * np.pi, c), np.sqrt(rng.uniform(0, 1, c))
        length = spec["tail"] * rng.uniform(0.72, 1.05, c)
        out = np.array([0, 0.25, 1.0])
        spine = tie + np.stack([np.zeros(k), 0.018 * np.sin(np.pi * np.minimum(t * 4, 1)) - (t * 1.0) ** 1.12, 0.001 + 0.030 * np.sin(np.pi * 0.5 * np.minimum(t * 3.2, 1)) - 0.020 * t], 1) * [1, 1, 1]
        fat = 0.0080 + 0.0165 * np.sin(np.pi * np.clip(t * 0.82 + 0.10, 0, 1)) ** 0.8
        q = np.zeros((c, k, 3))
        for i in range(c):
            y = tie[1] + (spine[:, 1] - tie[1]) * length[i]
            ring = np.stack([np.cos(a[i] + 0.8 * t) * r[i] * fat * 1.05, np.zeros(k), np.sin(a[i] + 0.8 * t) * r[i] * fat], 1)
            q[i] = np.stack([spine[:, 0], y, spine[:, 2]], 1) + ring
        m = unit(q - spine[None] * [1, 0, 1] - q * [0, 1, 0] + out * 0.002)
        groups.append((q, m, np.full(c, 0.0078), rng.integers(0, 3, c), np.tile(smooth(0.04, 1, t) ** 0.8, (c, 1)), 0.25 + 0.75 * r))
        groups.append(band(tie + [0, 0.002, 0.005], np.array([0, 0.45, 1.0]), 0.0098, rng))

    if spec.get("bun"):
        c, k, radius = 210, 12, spec["bun"]
        mid = tie + unit(tie - s.c) * radius * 0.72
        axis = unit(tie - s.c)
        x = unit(np.cross(axis, UP))
        y = np.cross(axis, x)
        a = rng.uniform(0, 2 * np.pi, c)
        lat = rng.uniform(-0.55, 1.25, c)
        q, m = np.zeros((c, k, 3)), np.zeros((c, k, 3))
        for j, t in enumerate(np.linspace(0, 1, k)):
            angle, up = a + 1.9 * t, lat + 0.34 * np.sin(3 * a + 2 * np.pi * t * 0.5)
            d = np.cos(up)[:, None] * (np.cos(angle)[:, None] * x + np.sin(angle)[:, None] * y) + np.sin(up)[:, None] * axis
            swell = 1 + 0.10 * np.sin(up * 7 + a) + rng.normal(0, 0.012, c)
            q[:, j] = mid + d * (radius * swell)[:, None]
            m[:, j] = d
        groups.append((q, m, np.full(c, 0.0070), rng.integers(0, 2, c), np.zeros((c, k)), np.full(c, 0.85)))
    return groups


def band(at, axis, radius, rng):
    """The tie itself, wound from a few ribbons."""
    axis = unit(axis)
    x = unit(np.cross(axis, [1, 0, 0.1]))
    y = np.cross(axis, x)
    a = np.linspace(0, 2 * np.pi, 13)
    rows = [at + axis * o + (np.cos(a)[:, None] * x + np.sin(a)[:, None] * y) * radius for o in (-0.003, 0, 0.003)]
    q = np.stack(rows)
    m = np.tile((np.cos(a)[:, None] * x + np.sin(a)[:, None] * y)[None], (3, 1, 1))
    return q, m, np.full(3, 0.0042), np.zeros(3, int), np.zeros((3, 13)), np.full(3, 0.12)


def ribbons(groups, keep=1.0, rng=None):
    """Triangles from paths. `keep` below 1 thins the ribbons and widens the rest, for the coarser levels."""
    V, N, F, UV, C, base = [], [], [], [], [], 0
    for q, m, width, column, free, light in groups:
        if keep < 1:
            pick = np.sort(rng.permutation(len(q))[: max(3, int(len(q) * keep))])
            step = 2 if keep > 0.2 else 3
            at = np.unique(np.r_[np.arange(0, q.shape[1], step), q.shape[1] - 1])
            q, m, free = q[pick][:, at], m[pick][:, at], free[pick][:, at]
            width, column, light = width[pick] * min(keep ** -0.62, 5), np.minimum(column[pick], 1), light[pick]
        c, k, _ = q.shape
        t = np.linspace(0, 1, k)
        way = unit(np.gradient(q, axis=1))
        side = unit(np.cross(way, m))
        up = unit(np.cross(side, way))
        w = (width[:, None] * (1 - 0.35 * t[None] ** 2))[..., None] / 2
        v = np.stack([q - side * w, q + side * w], 2)  # count, points, 2, 3
        n = np.stack([unit(up - side * 0.45), unit(up + side * 0.45)], 2)
        u0 = column[:, None] / COLUMNS
        flip = (np.arange(c) % 2)[:, None]
        left, right = u0 + (0.03 + 0.94 * flip) / COLUMNS, u0 + (0.97 - 0.94 * flip) / COLUMNS
        uv = np.stack([np.stack([np.broadcast_to(left, (c, k)), np.broadcast_to(t, (c, k))], -1), np.stack([np.broadcast_to(right, (c, k)), np.broadcast_to(t, (c, k))], -1)], 2)
        shade = np.broadcast_to((light[:, None] * (0.55 + 0.45 * smooth(0, 0.3, t))[None])[..., None], (c, k, 2))
        tone = np.broadcast_to((np.arange(c) * 0.618 % 1)[:, None, None], (c, k, 2))
        col = np.stack([shade, tone, np.broadcast_to(free[..., None], (c, k, 2)), np.ones((c, k, 2))], -1)
        i = (np.arange(c)[:, None] * k + np.arange(k - 1)[None]).ravel() * 2 + base
        F += [np.stack([i, i + 1, i + 2], 1), np.stack([i + 1, i + 3, i + 2], 1)]
        for into, a in ((V, v), (N, n), (UV, uv), (C, col)):
            into.append(a.reshape(c * k * 2, -1))
        base += c * k * 2
    return tuple(np.concatenate(x) for x in (V, N, F, UV, C))


def strands(path, width=1024, height=1024, seed=1):
    """R: how light a strand is, G: its height in the lock, B: cover. Four columns, from a full lock to single hairs."""
    rng = np.random.default_rng(seed)
    w = width // COLUMNS
    ss = 2
    image = np.zeros((height * ss, width * ss, 3), np.float32)
    for col, (count, thick, reach) in enumerate(((150, 3.2, 0.10), (74, 2.6, 0.22), (32, 2.2, 0.35), (9, 1.9, 0.45))):
        layer = np.zeros((height * ss, w * ss, 3), np.float32)
        y = np.linspace(0, 1, 40)
        for k in range(count):
            x0 = rng.beta(1.6, 1.6)
            first = rng.uniform(0, 0.10) + (0.10 * rng.uniform() if col else 0)  # hairs of a lock leave the skin one by one
            wave = 0.020 * rng.normal() * np.sin(y * rng.uniform(2, 7) + rng.uniform(0, 6)) + 0.05 * rng.normal() * y ** 2
            x = np.clip(x0 + wave + (0.5 - x0) * 0.12 * y, 0.03, 0.97)
            end = 1 - reach * rng.beta(1.2, 1.6)
            pts = np.stack([x * w * ss, (first + y * (end - first)) * height * ss], 1)
            value = (rng.uniform(0.30, 1.0), k / count, 1.0)
            for a in range(len(pts) - 1):
                taper = 1 - 0.65 * max(0, y[a] - 0.55) / 0.45
                cv2.line(layer, tuple((pts[a] * 8).astype(int).tolist()), tuple((pts[a + 1] * 8).astype(int).tolist()), value, max(1, round(thick * ss * 0.5 * taper)), cv2.LINE_AA, 3)
        image[:, col * w * ss:(col + 1) * w * ss] = layer
    small = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
    alpha = small[..., 2]
    # Colour bleeds outwards, so that mips do not darken the edges.
    colour, weight = small[..., :2].copy(), alpha.copy()
    for sigma in (2, 6, 20):
        blur = cv2.GaussianBlur(colour, (0, 0), sigma) / np.maximum(cv2.GaussianBlur(weight, (0, 0), sigma), 1e-3)[..., None]
        colour = np.where(alpha[..., None] > 0.02, small[..., :2] / np.maximum(alpha, 0.02)[..., None], blur)
        weight = np.maximum(weight, 0.02)
        colour = colour * 1.0
    out = np.concatenate([np.clip(colour, 0, 1), alpha[..., None]], -1)
    cv2.imwrite(path, (out[..., ::-1] * 255 + 0.5).astype(np.uint8))


if __name__ == "__main__":
    assert sys.argv[1] == "strands"
    strands(sys.argv[2])
