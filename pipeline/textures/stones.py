"""Stones as rounded convex polyhedra: dropped into a pile, or set in a matrix.

A stone is the intersection of half-spaces with an ellipsoid. Soft intersection rounds the arrises, so one shape
model covers crushed rock and river gravel. Dropped stones slide to a local pocket and rest on what is below them.
"""
import numpy as np
from numba import njit


def rotations(rng, count, tilt_deg):
    """Random yaw with the short axis within a normal-distributed tilt of vertical."""
    yaw = rng.uniform(0, 2 * np.pi, count)
    lean = rng.uniform(0, 2 * np.pi, count)
    t = np.radians(np.abs(rng.normal(0, tilt_deg, count)))
    cy, sy = np.cos(yaw), np.sin(yaw)
    z = np.zeros(count)
    o = z + 1
    spin = np.stack([np.stack([cy, -sy, z], -1), np.stack([sy, cy, z], -1), np.stack([z, z, o], -1)], 1)
    k = np.stack([np.cos(lean), np.sin(lean), z], -1)
    skew = np.stack([np.stack([z, -k[:, 2], k[:, 1]], -1), np.stack([k[:, 2], z, -k[:, 0]], -1),
                     np.stack([-k[:, 1], k[:, 0], z], -1)], 1)
    c, s = np.cos(t)[:, None, None], np.sin(t)[:, None, None]
    tip = np.eye(3) * c + skew * s + np.einsum("ni,nj->nij", k, k) * (1 - c)
    return np.einsum("nij,njk->nik", tip, spin)


def shapes(rng, radius, faces=13, flat=(0.45, 0.85), long=(1.0, 1.45), cut=(0.62, 0.95), tilt=12.0):
    """Half-spaces and ellipsoids for stones of the given mean radii (mm), rotated into the world frame."""
    count = len(radius)
    c = rng.uniform(*flat, count)
    a = rng.uniform(*long, count)
    b = 1 / np.sqrt(a)
    axes = np.stack([a * radius, b * radius, c * radius], -1)
    n = rng.normal(size=(count, faces, 3))
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    support = np.linalg.norm(n * axes[:, None], axis=-1)
    d = support * rng.uniform(*cut, (count, faces))
    r = rotations(rng, count, tilt)
    n = np.einsum("nij,nkj->nki", r, n)
    q = np.einsum("nij,nj,nkj->nik", r, 1 / axes ** 2, r)
    return (n.astype(np.float32), d.astype(np.float32), q.astype(np.float32), r.astype(np.float32),
            axes.max(-1).astype(np.float32))


@njit(fastmath=True, cache=True)
def _smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(fastmath=True, cache=True)
def _surface(n, d, q, x, y, k):
    """Top and bottom of one stone above (x, y). top < bot means outside."""
    b = q[0, 2] * x + q[1, 2] * y
    c = q[0, 0] * x * x + 2 * q[0, 1] * x * y + q[1, 1] * y * y - 1
    disc = b * b - q[2, 2] * c
    if disc <= 0:
        return -1.0, 1.0
    s = np.sqrt(disc)
    top, bot = (-b + s) / q[2, 2], (-b - s) / q[2, 2]
    for i in range(n.shape[0]):
        nz = n[i, 2]
        e = d[i] - n[i, 0] * x - n[i, 1] * y
        if nz > 0.05:
            top = _smin(top, e / nz, k / max(nz, 0.3))
        elif nz < -0.05:
            bot = -_smin(-bot, -e / nz, k / max(-nz, 0.3))
        elif e < 0:
            return -1.0, 1.0
    return top, bot


@njit(fastmath=True, cache=True)
def lay(h, ident, local, shape, x, y, first_id, px, k, sink, level, slide, apart):
    """Place stones in order. level < -1e8 means drop onto the pile, otherwise the centre goes at that height."""
    n, d, q, r, reach = shape
    size = h.shape[0]
    top = np.empty((2, 2), np.float32)
    bot = top
    for s in range(len(x)):
        w = int(np.ceil(reach[s] / px)) + 1
        m = 2 * w + 1
        if top.shape[0] < m:
            top = np.empty((m, m), np.float32)
            bot = np.empty((m, m), np.float32)
        for i in range(m):
            for j in range(m):
                top[i, j], bot[i, j] = _surface(n[s], d[s], q[s], (j - w) * px, (w - i) * px, k * reach[s])
        cx, cy = int(x[s] / px), int(y[s] / px)
        if level[s] > -1e8:
            z = level[s]
            if apart >= 0:
                clash = False
                g = int(apart / px + 0.5)
                for i in range(m):
                    for j in range(m):
                        if top[i, j] > bot[i, j] and (ident[(cy + i - w) % size, (cx + j - w) % size] >= 0
                                                      or ident[(cy + i - w + g) % size, (cx + j - w) % size] >= 0
                                                      or ident[(cy + i - w - g) % size, (cx + j - w) % size] >= 0
                                                      or ident[(cy + i - w) % size, (cx + j - w + g) % size] >= 0
                                                      or ident[(cy + i - w) % size, (cx + j - w - g) % size] >= 0):
                            clash = True
                            break
                    if clash:
                        break
                if clash:
                    continue
        else:
            stride = max(1, m // 14)
            z = -1e9
            for i in range(0, m, stride):
                for j in range(0, m, stride):
                    if top[i, j] > bot[i, j]:
                        z = max(z, h[(cy + i - w) % size, (cx + j - w) % size] - bot[i, j])
            step = max(1, int(w * slide))
            tries = 0
            while step >= 1 and tries < 40:
                tries += 1
                best, by, bx = z, 0, 0
                for a in range(8):
                    dy = (-1, -1, -1, 0, 0, 1, 1, 1)[a] * step
                    dx = (-1, 0, 1, -1, 1, -1, 0, 1)[a] * step
                    t = -1e9
                    for i in range(0, m, stride):
                        for j in range(0, m, stride):
                            if top[i, j] > bot[i, j]:
                                t = max(t, h[(cy + dy + i - w) % size, (cx + dx + j - w) % size] - bot[i, j])
                                if t >= best:
                                    break
                        if t >= best:
                            break
                    if t < best - 1e-3:
                        best, by, bx = t, dy, dx
                if by == 0 and bx == 0:
                    step //= 2
                else:
                    cy, cx, z = cy + by, cx + bx, best
            z -= sink * reach[s]
        for i in range(m):
            for j in range(m):
                if top[i, j] > bot[i, j]:
                    v, u = (cy + i - w) % size, (cx + j - w) % size
                    if z + top[i, j] > h[v, u]:
                        h[v, u] = z + top[i, j]
                        ident[v, u] = first_id + s
                        p, o, t = (j - w) * px, (w - i) * px, top[i, j]
                        for c in range(3):
                            local[v, u, c] = r[s, 0, c] * p + r[s, 1, c] * o + r[s, 2, c] * t


class Pile:
    """Accumulates stones on a tile and remembers, per texel, which stone is on top and where on it we are."""

    def __init__(self, tile, base=0.0):
        self.tile = tile
        self.h = np.full((tile.n, tile.n), base, np.float32)
        self.id = np.full((tile.n, tile.n), -1, np.int32)
        self.local = np.zeros((tile.n, tile.n, 3), np.float32)
        self.radius = np.empty(0, np.float32)

    def lay(self, key, radius, soft=0.25, sink=0.02, level=None, slide=0.5, apart=-1.0, **shape):
        """level: centre height instead of dropping. apart: skip stones closer than this many mm to an earlier one."""
        rng = self.tile.rng(key)
        radius = np.asarray(radius, np.float32)
        x, y = rng.uniform(0, self.tile.size, (2, len(radius)))
        drop = np.full(len(radius), -1e9) if level is None else np.broadcast_to(level, len(radius)).astype(np.float64)
        lay(self.h, self.id, self.local, shapes(rng, radius, **shape), x, y,
            len(self.radius), self.tile.px, soft, sink, drop, slide, apart)
        self.radius = np.concatenate([self.radius, radius])
        return self

    def pick(self, values, empty=0.0):
        """Spread one value (or row) per stone over the texels that show it."""
        values = np.asarray(values, np.float32)
        out = values[np.maximum(self.id, 0)]
        out[self.id < 0] = empty
        return out
