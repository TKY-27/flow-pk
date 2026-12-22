"""Everything beyond the slice: the rest of the district, the districts around it, harbour, sea, hills and mountains.

Detail falls with distance. The land is one height function `height`, so houses, roads and rock agree with each other.
"""
from __future__ import annotations

import hashlib
import inspect
from functools import lru_cache

import numba as nb
import numpy as np
import shapely
from scipy.ndimage import gaussian_filter, map_coordinates

from geo import shapes as g
from geo.mesh import MAT, PIPELINE, Builder, material

from . import kit
from .kit import CLAY, DARK, DECK, ENAMEL, GALV, GLASS, LEAF, PLASTIC, PRECAST, RAW, RENDER, STONE, WARM, WHITE
from .plan import ground

WATER = material("water", "glass_facade")
ASPHALT, CALCADA, SOIL, ROCK = MAT["asphalt"], MAT["calcada"], MAT["soil"], MAT["concrete_raw"]

#: Erosion map: south-west corner, cell size, cells per side.
ORIGIN, CELL, N = np.array([-10500.0, -3500.0]), 45.0, 470


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fbm(shape, seed, octaves, lacunarity=2.0, base=4):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape)
    amp = 1.0
    yy, xx = np.mgrid[0:1:shape[0] * 1j, 0:1:shape[1] * 1j]
    f = base
    for _ in range(octaves):
        grid = rng.normal(size=(int(f) + 3, int(f) + 3))
        out += amp * map_coordinates(grid, [yy * f + 1, xx * f + 1], order=3, mode="nearest")
        amp *= 0.5
        f *= lacunarity
    return out


@nb.njit(cache=True)
def _erode(z, up, sea, cell, steps, k, dt):
    """Stream-power erosion after Braun and Willett: rivers cut in proportion to the water that reaches them."""
    n, m = z.shape
    size = n * m
    rec = np.empty(size, np.int64)
    dist = np.empty(size)
    area = np.empty(size)
    for _ in range(steps):
        for i in range(n):
            for j in range(m):
                p = i * m + j
                rec[p] = p
                dist[p] = 1.0
                if sea[i, j] or i == 0 or j == 0 or i == n - 1 or j == m - 1:
                    continue
                best = 0.0
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        if di or dj:
                            d = cell * (1.4142 if di and dj else 1.0)
                            s = (z[i, j] - z[i + di, j + dj]) / d
                            if s > best:
                                best = s
                                rec[p] = (i + di) * m + j + dj
                                dist[p] = d
        order = np.argsort(z.ravel())
        area[:] = cell * cell
        for q in order[::-1]:
            if rec[q] != q:
                area[rec[q]] += area[q]
        for q in order:
            i, j = q // m, q % m
            if sea[i, j]:
                continue
            z[i, j] += up[i, j] * dt
            if rec[q] != q:
                r = rec[q]
                f = k * dt * np.sqrt(area[q]) / dist[q]
                z[i, j] = (z[i, j] + f * z[r // m, r % m]) / (1 + f)
    return z


def coast(x):
    """Shoreline: quay in front of the city, a beach to the east, headlands on both sides."""
    x = np.asarray(x, float)
    west = -260 * smooth(-300, -1500, x) + 900 * smooth(-1700, -4200, x) - 1500 * smooth(-4300, -5200, x) + 1900 * smooth(-5600, -9000, x)
    east = -140 * smooth(1000, 1250, x) + 420 * smooth(1300, 2700, x) - 1150 * smooth(3000, 4300, x) + 1500 * smooth(5200, 8800, x)
    return west + east + np.where((x > -300) & (x < 1000), 0, 26 * np.sin(x / 170.0) + 14 * np.sin(x / 61.0)) * (smooth(-300, -700, x) + smooth(1000, 1500, x))


@lru_cache(maxsize=1)
def _relief():
    key = hashlib.sha1((inspect.getsource(_erode.py_func) + inspect.getsource(_relief_raw) + inspect.getsource(coast)).encode()).hexdigest()[:12]
    f = PIPELINE.parent / f"build/city/relief-{key}.npy"
    if f.exists():
        return np.load(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    z = _relief_raw()
    np.save(f, z)
    return z


def _relief_raw():
    y, x = np.mgrid[0:N, 0:N] * CELL
    x, y = x + ORIGIN[0], y + ORIGIN[1]
    inland = y - coast(x)
    sea = inland < 0
    n = fbm((N, N), 41, 6)
    # Uplift: a coastal range to the north-east, lower hills to the west, almost none under the city.
    belt = smooth(2600, 8200, inland) * (0.5 + 0.7 * smooth(-3000, 6500, x)) + 0.22 * smooth(700, 3400, inland) * smooth(2600, 5200, x) + 0.24 * smooth(500, 2600, inland) * smooth(-2600, -5200, x) + 0.05 * smooth(1300, 2600, inland)
    belt *= np.clip(0.9 + 0.35 * gaussian_filter(n, 9), 0.25, 1.7)
    z = np.where(sea, -12.0, 4 + 0.012 * np.clip(inland, 0, None) + 9 * np.clip(n, -1, 2))
    # Old, soft mountains: strong rivers against slow uplift, then hillside creep rounds the ridges.
    z = _erode(z, belt * 0.24, sea, CELL, 130, 0.0062, 9.0)
    soft = gaussian_filter(z, 1.6)
    return np.where(sea, z, 0.35 * z + 0.65 * soft)


def height(x, y):
    """Terrain in metres above the sea for the whole map. Inside the district it is the street level of the plan."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    at = np.array([np.ravel((y - ORIGIN[1]) / CELL), np.ravel((x - ORIGIN[0]) / CELL)])
    r = map_coordinates(_relief(), at, order=1, mode="nearest").reshape(x.shape)
    inland = y - coast(x)
    town = np.interp(y, [-400, 0, 70, 180, 340, 560, 700], [2.6, 2.6, 2.6, 5.2, 8.4, 13.0, 18.0])
    # The escarpment: a steep face right behind the district, broken by two valleys.
    crest = 74 + 26 * np.sin(x / 390.0 + 0.8) + 12 * np.sin(x / 143.0)
    valley = 1 - 0.75 * np.exp(-(((x + 60) / 210) ** 2)) - 0.45 * np.exp(-(((x - 1080) / 190) ** 2))
    scarp = 18 + crest * valley * (0.62 * smooth(700, 860, y) + 0.38 * smooth(860, 1240, y)) + 0.03 * np.clip(y - 1240, 0, 1600)
    near = np.where(y < 700, town, scarp)
    side = smooth(-1500, -500, x) * (1 - smooth(1500, 2600, x))  # how much the city's own ground rules here
    side *= 1 - smooth(1500, 2900, y)
    flat = 3.2 + 0.018 * np.clip(inland, 0, 900)
    far = np.maximum(r, flat)
    z = near * side + far * (1 - side)
    return np.where(inland < 0, np.minimum(-3.0, inland * 0.05), z)


def axis(lo, hi, near_lo, near_hi, step, grow, marks):
    """Grid lines: even near the district, growing outward, always through the marks."""
    v = list(np.arange(near_lo, near_hi + 1, step))
    s, a = step, near_hi
    while a < hi:
        s = min(s * grow, 210)
        a += s
        v.append(min(a, hi))
    s, a = step, near_lo
    while a > lo:
        s = min(s * grow, 210)
        a -= s
        v.append(max(a, lo))
    v = np.array(sorted(v))
    keep = np.min(np.abs(v[:, None] - np.array(marks)[None]), 1) > step * 0.45
    return np.unique(np.concatenate([v[keep], marks]))


def terrain() -> Builder:
    b = Builder("bd_land", kind="backdrop")
    X = axis(-10000, 10500, -1500, 2600, 34, 1.09, [-45.0, 0.0, 1000.0, 1014.0, 1056.0, 1070.0])
    Y = axis(-3000, 17000, -400, 1500, 34, 1.09, [0.0, 700.0, 704.0])
    XX, YY = np.meshgrid(X, Y)
    Z = height(XX, YY)
    Z[(XX >= 1014) & (XX <= 1056) & (YY >= 0) & (YY <= 1400)] = -1.0 + 0.012 * YY[(XX >= 1014) & (XX <= 1056) & (YY >= 0) & (YY <= 1400)]  # motorway cutting
    P = np.stack([XX, YY, Z], -1)
    h = 12.0
    gx = (height(XX + h, YY) - height(XX - h, YY)) / (2 * h)
    gy = (height(XX, YY + h) - height(XX, YY - h)) / (2 * h)
    Nn = g.unit(np.stack([-gx, -gy, np.ones_like(gx)], -1))
    m, n = Z.shape
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n - 1), indexing="ij")
    cx, cy = (X[j] + X[j + 1]) / 2, (Y[i] + Y[i + 1]) / 2
    zc = Z[i, j]
    hole = ((cx > 0) & (cx < 1000) & (cy > 0) & (cy < 700)) | ((cx > -45) & (cx < 0) & (cy > 0) & (cy < 700)) | (np.max([Z[i, j], Z[i + 1, j], Z[i, j + 1], Z[i + 1, j + 1]], 0) < -0.5) & (cy < 0)
    slope = np.hypot(gx, gy)[i, j]
    mottle = fbm(Z.shape, 77, 5, base=14)[i, j]
    urban = (cy < 1500) & (cx > -1500) & (cx < 2300) & (zc < 95)
    mat = np.where(urban, np.where(mottle > 0.35, CALCADA, ASPHALT), np.where(slope + 0.12 * mottle > 0.62, ROCK, np.where(mottle > -0.75, LEAF, SOIL)))
    k = (i * n + j)
    for q in np.unique(mat):
        s = (mat == q) & ~hole
        a = k[s]
        F = np.concatenate([np.stack([a, a + 1, a + n + 1], 1), np.stack([a, a + n + 1, a + n], 1)])
        used, inv = np.unique(F, return_inverse=True)
        pts = P.reshape(-1, 3)[used]
        b.put(pts, Nn.reshape(-1, 3)[used], pts[:, :2], inv.reshape(-1, 3), int(q), (0, 1, 2), el=0.5)
        near = np.abs(pts[inv.reshape(-1, 3)].mean(1)[:, :2] - (500, 350)).max(1) < 900
        if near.any():
            b.hit(pts, inv.reshape(-1, 3)[near], int(q))
    return b


def sea() -> Builder:
    """Water as its own chunk, so the renderer can give it its own shader."""
    b = Builder("bd_sea", kind="water")
    v = np.array([-14000, -9000, -5000, -2500, -1200, -500, 0, 500, 1000, 1700, 3000, 5500, 9000, 14000.0])
    w = np.array([-16000, -9000, -5000, -2500, -1200, -600, -300, 0, 700, 1500.0])
    X, Y = np.meshgrid(v, w)
    P = np.stack([X, Y, 0 * X], -1).reshape(-1, 3)
    n = len(v)
    i, j = np.meshgrid(np.arange(len(w) - 1), np.arange(n - 1), indexing="ij")
    k = (i * n + j).ravel()
    keep = ~((v[j].ravel() >= 0) & (v[j].ravel() < 1000) & (w[i].ravel() >= 0))
    k = k[keep]
    b.put(P, (0, 0, 1), P[:, :2], np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)]), WATER, (0, 1, 2), el=0.0)
    return b


# --- the districts around ---------------------------------------------------------------------------------------------------------
def houses(b: Builder, C, W, D, H, A, detail, rng, mat=None, pitched=None):
    """Many houses at once: centres on the terrain, sizes, heights, headings. detail 2 has windows and parapets, 0 is a box."""
    n = len(C)
    if n == 0:
        return
    ca, sa = np.cos(A), np.sin(A)
    z = height(C[:, 0], C[:, 1])
    drop = 0.9 + 0.5 * np.maximum(W, D) * 0.25
    R = np.stack([np.stack([ca, -sa, 0 * ca], 1), np.stack([sa, ca, 0 * ca], 1), np.tile([0, 0, 1.0], (n, 1))], 1)
    el = rng.random(n)
    mats = np.where(rng.random(n) < 0.62, RENDER, WARM) if mat is None else np.full(n, mat)
    pitched = np.zeros(n, bool) if pitched is None else pitched
    for m in np.unique(mats):
        s = mats == m
        c = np.column_stack([C[s], z[s] + (H[s] - drop[s]) / 2])
        hs = np.column_stack([W[s] / 2, D[s] / 2, (H[s] + drop[s]) / 2])
        g.boxes(b, c, hs, int(m), 0, "b" if not detail else "bt", R=R[s], lods=(0, 1, 2), col=False, chart=False, el=el[s])
    if detail:
        f = ~pitched
        g.boxes(b, np.column_stack([C[f], z[f] + H[f] - 0.55]), np.column_stack([W[f] / 2 - 0.25, D[f] / 2 - 0.25, np.full(f.sum(), 0.02)]), kit.SCREED, 0, "blrfk", R=R[f], lods=(0, 1, 2), col=False, chart=False)
        t = 0.12  # parapet inner faces keep the roof from reading as a lid
        for sx, sy, hx, hy in ((0, 1, 1, 0), (0, -1, 1, 0), (1, 0, 0, 1), (-1, 0, 0, 1)):
            o = np.column_stack([sx * (W / 2 - t) * 1.0, sy * (D / 2 - t), 0 * W])
            p = np.einsum("nij,nj->ni", R, o)
            g.boxes(b, np.column_stack([C + p[:, :2], z + H - 0.28])[f], np.column_stack([np.where(hx, W / 2, t), np.where(hy, D / 2, t), np.full(n, 0.28)])[f], RENDER, 0, "b", R=R[f], lods=(0, 1), col=False, chart=False, el=el[f])
        # Stair heads, tanks and aerial stubs: the ragged top that makes a far town look inhabited.
        q = np.nonzero(f & (rng.random(n) < 0.75))[0]
        o = np.einsum("nij,nj->ni", R[q], np.column_stack([(rng.random(len(q)) - 0.5) * W[q] * 0.5, (rng.random(len(q)) - 0.5) * D[q] * 0.5, 0 * q]))
        g.boxes(b, np.column_stack([C[q] + o[:, :2], z[q] + H[q] + 0.7]), np.column_stack([rng.uniform(1.1, 1.9, len(q)), rng.uniform(1.4, 2.4, len(q)), rng.uniform(1.0, 1.5, len(q))]), RENDER, 0, "b", R=R[q], lods=(0, 1, 2), col=False, chart=False)
        q = np.nonzero(f & (rng.random(n) < 0.5))[0]
        o = np.einsum("nij,nj->ni", R[q], np.column_stack([(rng.random(len(q)) - 0.5) * W[q] * 0.7, (rng.random(len(q)) - 0.5) * D[q] * 0.7, 0 * q]))
        g.boxes(b, np.column_stack([C[q] + o[:, :2], z[q] + H[q] + 0.2]), np.column_stack([np.full(len(q), 0.5), np.full(len(q), 0.5), rng.uniform(0.6, 1.1, len(q))]), RAW, 0, "b", R=R[q], lods=(0, 1), col=False, chart=False)
    q = np.nonzero(pitched)[0]
    for i in q:  # old houses keep a tiled roof, bleached to grey-brown
        with b.at(C[i, 0], C[i, 1], z[i] + H[i], np.degrees(A[i])):
            w, d, r = W[i] / 2 + 0.3, D[i] / 2 + 0.3, D[i] * 0.2
            for P in ([(-w, -d, 0), (w, -d, 0), (w - d * 0.6, 0, r), (-w + d * 0.6, 0, r)], [(w, d, 0), (-w, d, 0), (-w + d * 0.6, 0, r), (w - d * 0.6, 0, r)]):
                g.quad(b, P, CLAY, (0, 1, 2), col=False, chart=False, el=float(el[i]))
            for s in (-1, 1):
                T = np.array([(s * w, -s * d, 0), (s * w, s * d, 0), (s * (w - d * 0.6), 0, r)])
                b.put(T, g.unit(np.cross(T[1] - T[0], T[2] - T[0])), T[:, 1:], [(0, 1, 2)], CLAY, (0, 1, 2), el=float(el[i]))
    if detail > 1:
        O, Wd, Hd, Dr, E = [], [], [], [], []
        fl = np.maximum(1, (H / 3.05).astype(int))
        for i in range(n):
            for side, (ln, off) in enumerate(((W[i], D[i]), (D[i], W[i]), (W[i], D[i]), (D[i], W[i]))):
                a = A[i] + side * np.pi / 2
                if side == 2 and rng.random() < 0.5:
                    continue
                d = np.array([np.cos(a), np.sin(a), 0])
                nn = np.array([d[1], -d[0], 0])
                k = max(1, int((ln - 1.2) / (2.9 + el[i])))
                s = -ln / 2 + (np.arange(k) + 0.5) * ln / k
                zz = z[i] + 0.9 + np.arange(fl[i]) * H[i] / (fl[i] + 0.15)
                S, Zz = (q.ravel() for q in np.meshgrid(s, zz))
                on = rng.random(len(S)) < 0.93
                O.append(np.array([*C[i], 0]) + (off / 2 + 0.03) * nn + (S[on, None] - 0.5) * d + Zz[on, None] * (0, 0, 1))
                Wd.append(np.full(on.sum(), 1.0 + 0.25 * (el[i] > 0.6)))
                Hd.append(np.full(on.sum(), 1.35 + 0.6 * (el[i] < 0.3)))
                Dr.append(np.tile(d, (on.sum(), 1)))
        O, Wd, Hd, Dr = (np.concatenate(v) for v in (O, Wd, Hd, Dr))
        P = np.stack([O, O + Wd[:, None] * Dr, O + Wd[:, None] * Dr + Hd[:, None] * (0, 0, 1.0), O + Hd[:, None] * (0, 0, 1.0)], 1)
        nn = np.stack([Dr[:, 1], -Dr[:, 0], 0 * Dr[:, 0]], 1)
        F = (np.array([[0, 1, 2], [0, 2, 3]])[None] + 4 * np.arange(len(O))[:, None, None]).reshape(-1, 3)
        T = np.tile([(0, 0.9), (1, 0.9), (1, 2.2), (0, 2.2)], (len(O), 1))
        b.put(P, np.repeat(nn, 4, 0), T, F, GLASS, (0, 1), cuv=np.full((4 * len(O), 2), 0.21), wear=0.39, el=np.repeat(rng.random(len(O)), 4))


def lay_out(x0, x1, y0, y1, pitch, heading, rng, keep, gap=0.12):
    """Plots in rows along streets that follow a heading field; every fifth row is a street, every ninth plot a crossing."""
    out = []
    for r, v in enumerate(np.arange(y0, y1, pitch * 1.02)):
        if r % 3 == 2:
            continue
        c = 0
        u = x0 + rng.random() * pitch
        while u < x1:
            w = pitch * rng.uniform(0.7, 1.5)
            c += 1
            if c % 8 == 7:
                u += pitch * 0.8
                continue
            x, y = u + w / 2, v + rng.normal() * 0.6
            a = heading(x, y)
            if keep(x, y):
                out.append((x, y, w * (1 - gap * (rng.random() < 0.3)), pitch * rng.uniform(0.8, 0.98), a))
            u += w
    return np.array(out)


def contour_heading(x, y):
    """Houses on a slope stand along the contour line."""
    h = 14.0
    gx = float(height(x + h, y) - height(x - h, y))
    gy = float(height(x, y + h) - height(x, y - h))
    return 0.0 if np.hypot(gx, gy) < 1.2 else float(np.clip(np.arctan2(-gx, gy), -0.6, 0.6))


def escarpment() -> Builder:
    """Terraced white housing on the face north of the district, with retaining walls, stairs and the mast on the ridge."""
    b = Builder("bd_escarpment", kind="backdrop")
    rng = np.random.default_rng(700)
    p = lay_out(-420, 1500, 716, 1330, 13.0, contour_heading, rng, lambda x, y: height(x, y) > 19 and not (1005 < x < 1066) and rng.random() < 0.93)
    near = p[:, 1] < 960
    for sel, det in ((near, 2), (~near, 1)):
        q = p[sel]
        H = rng.choice([4.2, 6.6, 7.2, 9.6, 10.2, 12.8], len(q), p=[.14, .27, .24, .2, .1, .05]) + rng.normal(size=len(q)) * 0.25
        houses(b, q[:, :2], q[:, 2], q[:, 3], H, q[:, 4], det, rng, pitched=rng.random(len(q)) < 0.13)
    # Retaining wall at the foot, with buttresses and weep pipes: the edge of the playable map.
    x = np.linspace(-0.0, 1000.0, 41)
    top = height(x, np.full(41, 709.0)) + 6.5
    for a, c, za, zc in zip(x[:-1], x[1:], top[:-1], top[1:]):
        P = [(a, 700.0, 17.4), (c, 700.0, 17.4), (c, 703.5, zc), (a, 703.5, za)]
        g.quad(b, P, STONE if int(a / 125) % 3 else RAW, el=0.4)
        g.box(b, a - 0.5, 698.9, 17.4, a + 0.5, 702.6, (za + 17.4) / 2, STONE, 0.02, "b")
        g.box(b, a, 703.3, zc - 0.1, c, 703.9, max(za, zc) + 0.95, RENDER, 0.012, "b")
        g.quad(b, [(a, 703.5, za), (c, 703.5, zc), (c, 712.0, zc), (a, 712.0, za)], CALCADA, chart=False)
    # Radio mast, 86 m, guyed, on the crest.
    mx, my = 640.0, 1236.0
    z = float(height(mx, my))
    with b.element():
        for k in range(3):
            a0, a1 = k * 2.094, (k + 1) * 2.094
            p0, p1 = (np.array([mx + 0.9 * np.cos(a), my + 0.9 * np.sin(a)]) for a in (a0, a1))
            g.beam(b, (*p0, z), (*p0, z + 86), 0.16, 0.16, WHITE, 0, chart=False, lods=(0, 1, 2), col=False)
            for i, h in enumerate(np.arange(0, 84, 2.2)):
                s, e = (p0, p1) if i % 2 else (p1, p0)
                g.beam(b, (*s, z + h), (*e, z + h + 2.2), 0.08, 0.08, WHITE if int(h / 12) % 2 else kit.COLOUR, 0, chart=False, lods=(0, 1), col=False)
            for h, d in ((40, 26), (80, 44)):
                g.beam(b, (mx, my, z + h), (mx + d * np.cos(a0), my + d * np.sin(a0), float(height(mx + d * np.cos(a0), my + d * np.sin(a0)))), 0.05, 0.05, GALV, 0, chart=False, lods=(0, 1), col=False)
        g.box(b, mx - 6, my + 4, z - 1, mx + 5, my + 10, z + 3.6, RENDER, 0.02, "b", col=False)
    return b


def quarters() -> list[Builder]:
    """City beyond the canal and beyond the rail yard, and the suburbs that thin out on the hills."""
    out = []
    grid = lambda x, y: 0.04 * np.sin(x / 260) + 0.03 * np.cos(y / 210)
    for name, seed, (x0, x1, y0, y1), pitch, det in (("bd_west", 11, (-560, -58, 14, 690), 17.0, 2), ("bd_west_far", 12, (-1650, -570, 10, 1250), 22.0, 1), ("bd_east", 13, (1300, 1720, 20, 900), 19.0, 1), ("bd_east_far", 14, (1730, 3000, -60, 1300), 25.0, 1)):
        b = Builder(name, kind="backdrop")
        rng = np.random.default_rng(seed)
        p = lay_out(x0, x1, y0, y1, pitch, grid, rng, lambda x, y: y - coast(x) > 22 and height(x, y) < 130 and rng.random() < 0.95)
        H = np.clip(rng.gamma(9, 1.55, len(p)) + 2, 6, 34) if det == 2 else np.clip(rng.gamma(6, 2.0, len(p)) + 2, 5, 40)
        if det == 1:  # a few slabs of the sixties stand clear of the rest
            t = rng.random(len(p)) < 0.02
            H[t] = rng.uniform(34, 58, t.sum())
        houses(b, p[:, :2], p[:, 2], p[:, 3], H, p[:, 4], det, rng, pitched=rng.random(len(p)) < 0.12)
        out.append(b)
    b = Builder("bd_suburbs", kind="backdrop")
    rng = np.random.default_rng(15)
    n = 5200
    c = np.column_stack([rng.normal(500, 3300, n), rng.uniform(-900, 6200, n)])
    r = map_coordinates(fbm((200, 200), 55, 5, base=7), [(c[:, 1] + 1000) / 7300 * 199, (c[:, 0] + 9500) / 20000 * 199], mode="nearest")
    z = height(c[:, 0], c[:, 1])
    ok = (c[:, 1] - coast(c[:, 0]) > 30) & (r > 0.05 + c[:, 1] / 9000) & (z < 330) & ~((c[:, 0] > -1650) & (c[:, 0] < 3000) & (c[:, 1] < 1330))
    c = c[ok]
    k = len(c)
    houses(b, c, rng.uniform(9, 22, k), rng.uniform(8, 14, k), np.clip(rng.gamma(5, 1.7, k), 3.5, 26), rng.uniform(0, np.pi, k), 0, rng)
    out.append(b)
    return out


def harbour() -> Builder:
    """Canal walls with their two bridges, and the marina. What a runner reaches is in `mole_harbour`."""
    b = Builder("bd_harbour", kind="backdrop")
    zq = 2.6
    rng = np.random.default_rng(9)
    for s, xw in ((1, -45.0), (-1, 0.0)):  # canal embankments
        for y in np.arange(0, 700, 25.0):
            t = float(ground(0, y))
            t2 = float(ground(0, y + 25))
            w = 0.8 * s
            P = [(xw, y, -3), (xw, y + 25, -3), (xw, y + 25, t2), (xw, y, t)]
            g.quad(b, P if s > 0 else P[::-1], STONE, el=0.3)
            g.beam(b, (xw - w / 2, y, t + 0.15), (xw - w / 2, y + 25, t2 + 0.15), 0.8, 0.45, STONE, 0.02)
            g.railing(b, [(xw - w * 0.5, y, t + 0.37), (xw - w * 0.5, y + 25, t2 + 0.37)], 0.9, "bars", DARK, plates=False, spacing=2.5)
    for y in (108.0, 451.0):  # two bridges, closed by police
        t = float(ground(0, y))
        with b.element():
            g.box(b, -46, y - 6, t - 0.9, 1, y + 6, t + 0.02, PRECAST, 0.03)
            for q in (-30.0, -15.0):
                g.box(b, q - 0.7, y - 5.4, -4, q + 0.7, y + 5.4, t - 0.9, STONE, 0.05, "tb")
            for q in (y - 5.9, y + 5.9):
                g.railing(b, [(-45, q, t), (0, q, t)], 1.05, "balusters", DARK, plates=False)
    # Marina: pontoons with yachts, masts bare for the winter.
    for i, x in enumerate(np.arange(90.0, 290.0, 34.0)):
        g.box(b, x - 1.1, -74, 0.15, x + 1.1, -2, 0.62, DECK, 0.02, "b", lods=(0, 1, 2))
        for y in np.arange(-70, -6, 6.2):
            for s in (-1, 1):
                if rng.random() < 0.82:
                    yacht(b, x + s * 6.4, y, float(rng.uniform(6.5, 11.5)), 0 if s < 0 else 180, rng)
    return b


def mole_harbour() -> Builder:
    """Where the run ends: quay, sheds' canopies, terminal gangway, crane, ferry, moorings, mole and pilot station."""
    from .span import open_deck, tilt
    from .traverse import structures

    b = Builder("mole_harbour", kind="infra")
    zq = 2.6
    rng = np.random.default_rng(9)
    for x in np.arange(0, 1000, 20.0):  # quay wall in 20 m lengths: granite face, coping, fenders, bollards
        with b.element():
            g.box(b, x + 0.01, -0.9, -4, x + 19.99, 0.0, zq - 0.28, STONE, 0.02, "tbk")
            g.box(b, x + 0.01, -1.0, zq - 0.28, x + 19.99, 0.45, zq + 0.02, STONE, 0.025, "b")
        g.box(b, x + 4.8, -1.25, 0.1, x + 5.2, -0.9, zq - 0.3, DARK, 0.03, "k", chart=False)
        g.lathe(b, [(0.28, 0), (0.24, 0.05), (0.17, 0.2), (0.17, 0.34), (0.27, 0.42), (0.27, 0.5), (0.1, 0.56), (0, 0.56)], DARK, x=x + 10, y=0.1, z=zq + 0.02)
    # Mole: rubble core seen as armour blocks outside, a road inside, a wave wall between.
    x0, x1, y0, y1 = 630.0, 650.0, -240.0, 2.0
    with b.element():
        g.box(b, x0, y0, -5, x1, y1, 3.0, STONE, 0.05, "b")
        g.box(b, x0 + 0.2, y0 + 11.9, 3.0, x0 + 3.4, y1 - 6, 5.6, PRECAST, 0.06, "b")  # it ends at the stair of the pilot station
        g.box(b, x0 - 0.6, y0 + 12, 5.0, x0 + 0.2, y1 - 6, 5.75, PRECAST, 0.05)
    n = 230
    c = np.column_stack([rng.uniform(x0 - 9.5, x0 - 0.5, n), rng.uniform(y0 - 6, y1 - 12, n), np.zeros(n)])
    c[:, 2] = np.interp(c[:, 0], [x0 - 9.5, x0], [-0.6, 3.0])
    a = rng.uniform(0, 2 * np.pi, (n, 3))
    R = np.stack([np.stack([np.cos(a[:, 0]), -np.sin(a[:, 0]), 0 * a[:, 0]], 1), np.stack([np.sin(a[:, 0]) * np.cos(a[:, 1]), np.cos(a[:, 0]) * np.cos(a[:, 1]), -np.sin(a[:, 1])], 1), np.stack([np.sin(a[:, 0]) * np.sin(a[:, 1]), np.cos(a[:, 0]) * np.sin(a[:, 1]), np.cos(a[:, 1])], 1)], 1)
    g.boxes(b, c, (1.1, 1.0, 0.95), RAW, 0.08, "", R=R, lods=(0, 1, 2), chart=False)
    for y in np.arange(y0 + 12, y1 - 10, 24):
        b.prop("streetlamp", x1 - 1.2, y, 3.0, yaw=90)
        g.lathe(b, [(0.28, 0), (0.17, 0.2), (0.17, 0.34), (0.27, 0.42), (0.1, 0.56), (0, 0.56)], DARK, x=x1 - 0.6, y=y + 9, z=3.0)
    # Pilot station: a white shaft with an outside stair and a glazed watch room under the landing roof.
    from .q14 import escape_stair, grate
    px, py = 640.0, -231.0
    fs = kit.ring_faces(b, kit.box(px - 4, py - 4, px + 4, py + 4), 3.0, 20.0, RENDER)
    for f in fs:
        for z in (4.2, 8.0, 11.8, 15.6):
            f.opening(f.len * 0.32, z, 1.0, 1.6, "fix", 0.2, frame=DARK)
        f.close()
    with b.element():
        g.slab(b, kit.box(px - 6, py - 6, px + 6, py + 6), 19.8, 20.1, PRECAST)
        g.slab(b, kit.box(px - 6.5, py - 6.5, px + 6.5, py + 6.5), 23.5, 24.0, kit.SCREED, side=PRECAST)
    for f in kit.ring_faces(b, kit.box(px - 5.2, py - 5.2, px + 5.2, py + 5.2), 20.1, 23.5, DARK):
        for i in range(6):
            f.opening((i + 0.5) * f.len / 6, 20.8, f.len / 6 - 0.16, 2.4, "fix", 0.06, sill=False, frame=DARK)
        f.close()
    escape_stair(b, px - 9.0, py - 3.0, px - 6.6, py + 3.0, 3.0, [8.2, 12.2, 16.2, 20.1, 24.0], ways=((5.6, "n"), (20.1, "e"), (24.0, "e")))
    # Round the corner a caged ladder, for the day the stair is blocked: up to a landing half-way, then on to the roof.
    lx, half = px + 2.0, 13.5
    for y, lo, hi in ((py + 9.36, 3.0, half), (py + 6.66, half, 24.0)):
        with b.at(lx, y, 0, 180):
            g.ladder(b, lo, hi, cage=True)
    grate(b, lx - 1.5, py + 6.74, lx + 1.5, py + 9.2, half)
    with b.element():
        for y, z in ((py + 9.16, 3.0), (py + 6.44, half)):  # sheet behind the lowest rungs: nobody walks past the ladder
            g.box(b, lx - 1.5, y - 0.02, z, lx + 1.5, y + 0.02, z + 2.2, GALV, 0.004, "")
        for x in (lx - 1.5, lx + 1.5):
            g.box(b, x - 0.06, py + 9.14, 2.9, x + 0.06, py + 9.26, half + 1.05, GALV, 0.004, "b")
            g.box(b, x - 0.06, py + 6.62, 2.9, x + 0.06, py + 6.74, 23.4, GALV, 0.004, "b")
            g.railing(b, [(x, py + 6.74, half), (x, py + 9.2, half), (lx + (0.45 if x > lx else -0.45), py + 9.2, half)], 1.05, "bars", GALV, plates=False)
            for z in (6.5, 10.0, half - 0.1, 17.0):
                g.beam(b, (x, py + 4.0, z), (x, py + 6.7, z), 0.08, 0.1, GALV, 0.003)
    for way in ([(px - 6.4, py + 6.4, 24.0), (lx - 0.6, py + 6.4, 24.0)], [(lx + 0.6, py + 6.4, 24.0), (px + 6.4, py + 6.4, 24.0), (px + 6.4, py - 6.4, 24.0), (px - 6.4, py - 6.4, 24.0)]):
        g.railing(b, way, 0.5, "bars", WHITE, plates=False)
    with b.shape_only():  # `ship.mole_ferry` shows her and the crane
        ferry(b, 580.0, -8.4)
    rows = {n.id: n for n in structures()}
    for i in ("Q1", "Q2"):  # canopies over the rail tracks between the sheds
        n = rows[i]
        xa, ya, xb, yb = n.poly.bounds
        with b.element():
            g.slab(b, kit.box(xa, ya, xb, yb), n.hi - 0.14, n.hi, kit.MEMBRANE, side=ENAMEL, under=GALV, cell=2.0)
            for y in np.arange(ya + 2, yb, 5.5):
                g.beam(b, (xa, y, n.hi - 0.32), (xb, y, n.hi - 0.32), 0.12, 0.34, WHITE, 0.0)
                for x in (xa + 0.4, xb - 0.4):
                    g.tube(b, [(x, y, zq - 0.2), (x, y, n.hi - 0.45)], 0.1, WHITE)
    n = rows["Q3"]  # terminal gangway, down to the wave wall
    xa, ya, xb, yb = n.poly.bounds
    L = yb - ya
    with b.at((xa + xb) / 2 - 3.0, ya, 0, 90), b.at(0, 0, n.lo, R=tilt((n.hi - n.lo) / L)):
        open_deck(b, float(np.hypot(L, n.hi - n.lo)), 3.0, "bars")
    with b.shape_only():
        portal_crane(b, rows["Q7"], zq)
    n = rows["Q8"]  # pilot boat's brow: a long ramp from the shed's gallery to a pontoon by the mole
    xa, ya, xb, yb = n.poly.bounds
    run = np.array([xb - 3.0 - (xa + 2.0), -(yb - ya - 3.0)])
    L = float(np.hypot(*run))
    with b.at(xa + 2.0, yb - 1.0, 0, float(np.degrees(np.arctan2(run[1], run[0])))), b.at(0, 0, n.hi, R=tilt((n.lo - n.hi) / L)):
        open_deck(b, float(np.hypot(L, n.hi - n.lo)), 2.4, "bars")
    with b.element():  # granite steps up to the wave wall
        with b.at(630.2, 4.0, zq, -90):
            g.stairs(b, 17, (5.6 - zq) / 17, 8.0 / 16, 3.2, STONE)
    n = rows["Q10"]  # club restaurant: glass front to the water, awnings in, chairs stacked
    base = kit.box(*n.poly.bounds)
    for f in kit.ring_faces(b, base, zq - 0.6, n.hi + 0.35, RENDER, 0.2):
        f.floors = [zq, n.hi]
        k = max(2, int(f.len / 4.6))
        for q in range(k):
            f.opening((q + 0.5) * f.len / k, zq + 0.12, 3.6, 3.1, "shop", 0.2, sill=False, frame=DARK)
            if f.side == "s":
                f.awning((q + 0.5) * f.len / k - 1.7, (q + 0.5) * f.len / k + 1.7, zq + 3.6, 1.4)
        f.close(arris=0)
    g.slab(b, base.buffer(-0.02), n.hi - 0.25, n.hi, kit.MEMBRANE, cell=2.5)
    inner = base.buffer(-0.2, join_style="mitre")
    for f in kit.ring_faces(b, inner, n.hi, n.hi + 0.35, RENDER, 0.2, inward=True):
        f.close(arris=0)
    kit.coping(b, base.difference(inner), n.hi + 0.35, "precast")
    for x, y, name in ((714.0, 24.0, "ahu"), (724.0, 40.0, "ac_twin"), (727.0, 40.0, "ac_twin"), (711.0, 46.0, "roof_fan"), (730.0, 22.0, "vent_pipe")):
        b.prop(name, x, y, n.hi)
    n = rows["Q11"]  # club moorings
    xa, ya, xb, yb = n.poly.bounds
    for x in np.arange(xa + 6, xb - 4, 15.0):
        g.box(b, x - 1.0, ya, 0.2, x + 1.0, -0.6, 0.66, DECK, 0.02, "b", lods=(0, 1, 2))
        for y in (ya + 4.0,):
            for s in (-1, 1):
                if rng.random() < 0.8:
                    yacht(b, x + s * 5.4, y, float(rng.uniform(7.0, 10.5)), 0 if s < 0 else 180, rng)
    g.box(b, xa, -2.2, 0.2, xb, -0.95, 0.66, DECK, 0.02, "b", lods=(0, 1, 2))
    for x in np.arange(xa + 6.0, xb - 2, 13.0):  # fish boxes on their way from the boats up to the restaurant, along the planned line
        y = max(0.75, yb - (xb - x) * (yb + 8.0) / (xb - xa) - 0.7)
        for k in range(int(rng.integers(2, 4))):
            with b.element(0.04 if k % 2 else 0.31):
                high = int(rng.integers(4, 7)) * 0.17
                g.box(b, x - 0.4, y + k * 0.72, zq, x + 0.4, y + 0.65 + k * 0.72, zq + high, (PLASTIC, kit.COLOUR)[k % 2], 0.02, "b")
    for i, x in enumerate(np.arange(xa + 13.5, xb - 4, 14.0)):  # dock boxes of the club, one across the pontoon every two berths
        with b.element():
            g.box(b, x - 0.32, -2.1, 0.66, x + 0.32, -1.05, 1.32, WHITE, 0.02, "b")
            g.box(b, x - 0.35, -2.13, 1.32, x + 0.35, -1.02, 1.38, ENAMEL if i % 2 else GALV, 0.012)
    return b


def portal_crane(b, n, zq):
    """The shape of the quay crane, laid up with its jib raised: portal on four legs over the rails, machinery house, cabin, ladder.
    `ship.crane` shows it."""
    x0, y0, x1, y1 = n.poly.bounds
    y0 = max(y0, 1.2)
    top = n.hi
    with b.element():
        for x in (x0 + 0.8, x1 - 0.8):
            for y in (y0 + 0.8, y1 - 0.8):
                g.box(b, x - 0.45, y - 0.45, zq, x + 0.45, y + 0.45, top - 1.4, kit.COLOUR, 0.03, "b")
                g.box(b, x - 0.9, y - 0.5, zq, x + 0.9, y + 0.5, zq + 0.8, DARK, 0.03, "b")
            g.beam(b, (x, y0 + 0.8, (zq + top) / 2), (x, y1 - 0.8, (zq + top) / 2), 0.4, 0.6, kit.COLOUR, 0.02)
        g.slab(b, kit.box(x0, y0, x1, y1), top - 1.4, top, GALV, side=kit.COLOUR, cell=3.0)
    way = [(x0 + 0.2, y0 + 0.2, top), (x0 + 0.2, y1 - 0.2, top), (x1 - 0.2, y1 - 0.2, top), (x1 - 0.2, y0 + 0.2, top)]  # open to the water: the ferry lies below
    g.railing(b, way, 1.05, "bars", GALV, plates=False)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    with b.element():
        g.box(b, cx - 2.6, cy - 2.0, top + 0.5, cx + 2.6, cy + 5.0, top + 4.6, kit.COLOUR, 0.05)
        g.lathe(b, [(1.7, 0), (1.7, 0.5)], DARK, x=cx, y=cy, z=top)
        g.box(b, cx + 2.6, cy - 3.4, top + 1.6, cx + 4.4, cy - 1.0, top + 4.0, GLASS, 0, "", chart=False)
        tip = np.array([cx, cy - 26.0, top + 27.0])
        for s in (-1.3, 1.3):
            a = np.array([cx + s, cy - 2.0, top + 2.0])
            for up in (0.0, 1.5):
                g.beam(b, a + (0, 0, up), tip + (0, 0, up * 0.2), 0.2, 0.2, kit.COLOUR, 0)
            for k in range(14):
                t0, t1 = k / 14, (k + 1) / 14
                p, q = a + (tip - a) * t0, a + (tip - a) * t1
                g.beam(b, p + (0, 0, 1.5 * (1 - t0) if k % 2 else 0), q + (0, 0, 0 if k % 2 else 1.5 * (1 - t1)), 0.09, 0.09, kit.COLOUR, 0, lods=(0, 1), chart=False)
        g.beam(b, (cx, cy + 3.0, top + 4.6), (cx, cy + 1.0, top + 13.0), 0.35, 0.35, kit.COLOUR, 0)
        g.tube(b, [(cx, cy + 1.0, top + 13.0), tip], 0.03, DARK, lods=(0, 1, 2))
        g.tube(b, [tip, tip - (0, 0, 22.0)], 0.03, DARK, lods=(0, 1, 2))
    with b.at(x0 + 1.6, y1 - 0.1, 0, 0):
        g.ladder(b, zq, top, cage=True)


def hull(b, L, W, D, mat, z=0.0, touch=False, ship=False):
    """Boat hull from sheer line to keel, bow toward +X. `touch`: a body can meet its sides. `ship`: full amidships and aft."""
    u = np.linspace(0, 1, 15)
    w = W / 2 * np.sin(np.pi * np.clip(0.18 + u * 0.82, 0, 1)) ** 0.7
    if ship:
        w = W / 2 * np.where(u < 0.68, np.minimum(1.0, 0.93 + u), np.sqrt(np.clip(1 - ((u - 0.68) / 0.32) ** 2, 0, 1)))
    w[-1] = 0.02
    sheer = D * (0.78 + 0.22 * u**2)
    x = (u - 0.5) * L
    for s in (1, -1):
        rows = [np.stack([x * (0.96 - 0.05 * k), s * w * (1 - 0.32 * k), z + sheer * (1 - k) - 0.35 * k], -1) for k in (0, 0.5, 1.0)]
        for a, c in zip(rows[:-1], rows[1:]):
            P = np.stack([a, c])
            n = len(u)
            k = np.arange(n - 1)
            F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
            N = g.unit(np.stack([0.5 * (u - 0.4) * np.ones(n), np.full(n, s * 1.0), np.full(n, -0.15)], -1))
            b.put(P, np.concatenate([N, N]), P[..., [0, 2]], F, mat, (0, 1, 2))
            if touch:
                b.hit(P, F, mat)
    deck = np.concatenate([np.column_stack([x, w * 0.97, z + sheer - 0.05]), np.column_stack([x, -w * 0.97, z + sheer - 0.05])])
    n = len(u)
    k = np.arange(n - 1)
    F = np.concatenate([np.stack([k, k + 1, k + n + 1], 1), np.stack([k, k + n + 1, k + n], 1)])
    b.put(deck, (0, 0, 1), deck[:, :2], F, DECK if L < 20 else kit.SCREED, (0, 1, 2))
    b.hit(deck, F, DECK)
    return x, w, sheer


def yacht(b, x, y, L, yaw, rng):
    with b.at(x, y, 0.0, yaw), b.element():
        hull(b, L, L * 0.31, L * 0.13, ENAMEL)
        z = L * 0.12
        g.box(b, -L * 0.18, -L * 0.075, z, L * 0.2, L * 0.075, z + 0.5, ENAMEL, 0.06, "b", lods=(0, 1), chart=False)
        g.tube(b, [(L * 0.08, 0, z), (L * 0.08, 0, z + L * 1.22)], 0.05, WHITE, lods=(0, 1, 2), col=False, sides=6)
        g.tube(b, [(L * 0.08, 0, z + 1.1), (-L * 0.34, 0, z + 1.05)], 0.04, WHITE, lods=(0, 1), col=False, sides=6)
        g.box(b, -L * 0.33, -0.1, z + 1.08, L * 0.05, 0.1, z + 1.3, kit.FABRIC, 0.05, lods=(0, 1), chart=False, el=float(rng.random()))
        for e in (L * 0.48, -L * 0.48):
            g.tube(b, [(L * 0.08, 0, z + L * 1.2), (e, 0, z)], 0.006, GALV, lods=(0,), col=False, sides=3)


def ferry(b, x, y):
    """São Brandão, 78 m, laid up for the winter: the way from the crane to the mole.

    Off the crane on to the wheelhouse roof, along the boat deck between lifeboats, lanterns, funnel casing, vents and raft
    canisters, down two decks to the car deck, past the winch and over the stern ramp on to the wave wall. Every deck also
    has its stair. In her own frame the bow points to +X.
    """
    from .flow import lantern

    main, prom, boat, roof = 5.2, 8.05, 10.9, 13.7
    rng = np.random.default_rng(1912)
    with b.at(x, y, 0.0, 180):
        with b.element(), b.shape_only():
            xs, ws, _ = hull(b, 78.0, 13.0, 5.5, ENAMEL, ship=True)
            outline = shapely.Polygon([*zip(xs, ws * 0.97), *zip(xs[::-1], -ws[::-1] * 0.97)])
            g.slab(b, outline, main - 0.2, main, kit.COLOUR, side=WHITE, cell=5)  # painted steel: it rings
        # Deckhouses, each smaller than the one below, so that every deck has its walk.
        for z, top, xa, xb, w, over in ((main, prom, -14.0, 31.0, 4.4, (-18.0, 31.6, 6.2)), (prom, boat, -7.0, 31.0, 3.6, (-10.0, 31.6, 6.0)), (boat, roof, 22.0, 31.0, 5.0, (21.4, 31.8, 5.4))):
            for f in kit.ring_faces(b, kit.box(xa, -w, xb, w), z, top - 0.14, ENAMEL):
                n = max(2, int(f.len / 1.7))
                for i in range(n):
                    if top == roof:
                        f.opening((i + 0.5) * f.len / n, z + 1.05, f.len / n - 0.14, 1.2, "fix", 0.06, sill=False, frame=DARK)
                    elif i % 7 != 3:
                        f.opening((i + 0.5) * f.len / n, z + 1.0, 0.95, 1.0, "fix", 0.06, sill=False, frame=DARK)
                    else:
                        f.opening((i + 0.5) * f.len / n, z + 0.12, 0.85, 1.95, "door", 0.08, sill=False, frame=WHITE)
                f.close(arris=0)
            with b.element(), b.shape_only():
                g.slab(b, kit.box(over[0], -over[2], over[1], over[2]), top - 0.14, top, kit.COLOUR, side=WHITE, cell=4)
        # Rails: open aft, where the way goes down, and at the stairs.
        for z, xa, xb, w in ((main, -36.0, 13.0, 6.1), (prom, -17.9, 31.4, 6.1), (boat, -9.9, 21.4, 5.9)):
            for s in (-1, 1):
                g.railing(b, [(xa, s * w, z), (xb, s * w, z)], 1.05, "bars", WHITE, plates=False, spacing=1.9)
        for xa, z in ((-10.0, prom), (-18.0, main)):  # stairs along the port side, landing on the deck's edge
            with b.at(xa - 14 * 0.26, 4.7, z):
                g.stairs(b, 15, 2.85 / 15, 0.26, 1.0, GALV)
            g.railing(b, [(xa - 14 * 0.26, 4.66, z), (xa, 4.66, z + 2.85)], 0.95, "bars", WHITE, plates=False)
        for w in (-1, 1):
            for xc in (15.0, 4.0):
                lifeboat(b, xc, w * 4.95, boat, w)
        with b.at(17.6, 0, boat):
            lantern(b, 2.0, 2.0, False, rng)
        # Funnel casing: a climb in the middle of the deck, or a run past it under the boats.
        with b.element():
            g.box(b, 5.6, -2.1, boat, 11.4, 2.1, boat + 2.3, ENAMEL, 0.05, "b")
            g.box(b, 5.4, -2.3, boat + 2.3, 11.6, 2.3, boat + 2.42, WHITE, 0.02)
            for s in (-1, 1):
                for i in range(7):
                    g.box(b, 6.4, s * 2.1 - (0.05 if s < 0 else 0), boat + 0.7 + i * 0.16, 9.6, s * 2.1 + (0.05 if s > 0 else 0), boat + 0.76 + i * 0.16, DARK, 0, lods=(0, 1), chart=False)
        g.sweep(b, [(-1.0, 0), (1.0, 0), (0.86, 4.4), (-0.86, 4.4)], [(10.4, 0, boat + 2.4), (7.4, 0, boat + 2.4)], kit.COLOUR, el=0.15)
        g.box(b, 7.3, -1.02, boat + 5.3, 10.5, 1.02, boat + 6.0, WHITE, 0.0, "")
        for xv, yv, turn in ((2.6, -1.7, 20), (2.6, 1.7, -35), (-2.2, 0.0, 180), (19.6, -3.4, 10)):  # cowl vents
            with b.at(xv, yv, boat, turn), b.element():
                g.lathe(b, [(0.44, 0.0), (0.4, 0.12), (0.33, 0.2), (0.33, 1.15)], WHITE, sides=16)
                g.tube(b, [(0, 0, 1.0), (0, 0, 1.55), (0.42, 0, 1.72)], 0.34, WHITE, bend=0.3)
        for k in range(5):  # raft canisters on their cradle, across the deck
            yc = -2.8 + k * 1.4
            g.tube(b, [(-0.2, yc - 0.56, boat + 0.62), (-0.2, yc + 0.56, boat + 0.62)], 0.33, PLASTIC)
            for s in (-0.38, 0.38):
                g.box(b, -0.5, yc + s - 0.04, boat, 0.1, yc + s + 0.04, boat + 0.36, GALV, 0, "b", lods=(0, 1), chart=False)
        for yb in (-3.2, -0.6, 2.0):  # deck benches, back to back
            for s in (0, 180):
                b.prop("bench", -5.4 + (0.32 if s else -0.32), yb, boat, yaw=90 + s)
        for yb in (-3.0, 3.0):
            b.prop("bench", -13.0, yb - 1.0, prom, yaw=90)
        with b.element():  # life-jacket lockers across the promenade deck
            g.box(b, -15.6, -4.4, prom, -14.9, 3.4, prom + 0.86, ENAMEL, 0.015, "b")
        with b.element():  # mooring winch, drums across, and the hawser it holds
            g.box(b, -28.6, -2.6, main, -27.0, 2.6, main + 0.22, DARK, 0.02, "b")
            g.tube(b, [(-27.8, -2.3, main + 0.72), (-27.8, 2.3, main + 0.72)], 0.17, GALV)
            for yc in (-1.6, 0.0, 1.6):
                for s in (-0.5, 0.5):
                    with b.at(-27.8, yc + s, main + 0.72, R=np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])):
                        g.lathe(b, [(0, -0.03), (0.5, -0.03), (0.5, 0.03), (0, 0.03)], GALV, sides=18, flat=0.02)
                g.tube(b, [(-27.8, yc - 0.44, main + 0.72), (-27.8, yc + 0.44, main + 0.72)], 0.3, kit.BARK)
        for xc, yc in ((-34.0, -4.8), (-34.0, 4.8), (-30.0, -5.2), (-30.0, 5.2)):
            for s in (-0.35, 0.35):
                g.lathe(b, [(0.2, 0), (0.17, 0.1), (0.17, 0.55), (0.23, 0.62), (0.23, 0.7), (0, 0.7)], DARK, x=xc + s, y=yc, z=main)
        b.prop("car_van_b", -24.0, 3.6, main, yaw=4)
        # Stern gate: portal, and the ramp let down on the wave wall.
        with b.element():
            for s in (-1, 1):
                g.box(b, -38.9, s * 5.9 - 0.3, main, -38.1, s * 5.9 + 0.3, main + 4.6, WHITE, 0.03, "b")
            g.box(b, -38.9, -6.2, main + 4.4, -38.1, 6.2, main + 5.0, WHITE, 0.03)
            g.beam(b, (-38.9, 0, main - 0.12), (-50.4, 0, 5.62), 7.4, 0.22, GALV, 0.0)
            for q in np.arange(-3.3, 3.4, 0.6):
                g.beam(b, (-39.2, q, main + 0.015), (-50.2, q, 5.75), 0.05, 0.03, GALV, 0, lods=(0, 1), chart=False)
        for s in (-1, 1):
            g.tube(b, [(-38.5, s * 5.6, main + 4.5), (-49.0, s * 3.5, 5.8)], 0.03, DARK, lods=(0, 1, 2))
        # Mast behind the wheelhouse.
        g.tube(b, [(21.0, 0, boat), (20.6, 0, boat + 9.0)], 0.13, WHITE)
        g.tube(b, [(20.8, -2.0, boat + 6.0), (20.8, 2.0, boat + 6.0)], 0.05, WHITE)
        b.prop("hatch_round", 27.0, 2.6, roof, yaw=60)
        b.prop("vent_pipe", 25.0, -3.0, roof)


def lifeboat(b, x, y, deck, side):
    """Boat of 7 m under its cover on two davits, keel 1.4 m over the deck: room to duck through, or a step up to somewhere."""
    z = deck + 1.4
    with b.at(x, y, z), b.element(), b.shape_only():
        hull(b, 7.0, 2.3, 1.45, kit.COLOUR, touch=True)
        P = [(-3.2, -0.86, 1.28), (3.0, -0.7, 1.4), (3.0, 0.7, 1.4), (-3.2, 0.86, 1.28)]
        ridge = [(-3.0, 0, 1.62), (2.8, 0, 1.72)]
        g.quad(b, [P[0], P[1], ridge[1], ridge[0]], kit.FABRIC, chart=False, el=0.05)
        g.quad(b, [P[3], ridge[0], ridge[1], P[2]], kit.FABRIC, chart=False, el=0.05)
    for s in (-2.6, 2.6):
        foot = y - side * 1.75
        g.tube(b, [(x + s, foot, deck), (x + s, foot, deck + 3.1), (x + s, y - side * 0.1, deck + 3.75)], 0.09, WHITE, bend=0.5)
        g.tube(b, [(x + s, y - side * 0.1, deck + 3.7), (x + s, y - side * 0.1, z + 1.5)], 0.02, DARK, lods=(0, 1), col=False)


def railway() -> Builder:
    """Motorway in its cutting, rail yard and sheds: the eastern edge."""
    b = Builder("bd_rail", kind="backdrop")
    rng = np.random.default_rng(31)
    zc = lambda y: -1.0 + 0.012 * y
    for x0, x1 in ((1018.0, 1034.0), (1037.0, 1053.0)):
        for y in np.arange(0, 1200, 60.0):
            g.quad(b, [(x0, y, zc(y) + 0.03), (x1, y, zc(y) + 0.03), (x1, y + 60, zc(y + 60) + 0.03), (x0, y + 60, zc(y + 60) + 0.03)], ASPHALT, chart=False, el=0.2)
        for q in (x0 + 3.9, x0 + 7.7, x0 + 11.5):
            for y in np.arange(0, 1200, 12.0):
                g.quad(b, [(q, y, zc(y) + 0.05), (q + 0.15, y, zc(y) + 0.05), (q + 0.15, y + 4, zc(y + 4) + 0.05), (q, y + 4, zc(y + 4) + 0.05)], ENAMEL, (0, 1), chart=False, col=False)
    for s, x in ((1, 1000.6), (-1, 1069.4)):
        for y in np.arange(0, 700, 35.0):
            t = float(ground(0, y))
            g.railing(b, [(x, y, t), (x, y + 35, float(ground(0, y + 35)))], 1.4, "bars", GALV, plates=False, spacing=2.5)
    for i, x in enumerate(np.arange(1090.0, 1230.0, 9.4)):  # yard tracks and wagons
        z = float(height(1160, 300)) + 0.1
        for r in (-0.76, 0.76):
            g.beam(b, (x + r, -40, z), (x + r, 900, z), 0.07, 0.16, kit.RUST, 0, chart=False, lods=(0, 1))
        y = rng.uniform(0, 120)
        while y < 820:
            if rng.random() < 0.55:
                with b.element():
                    m = (kit.COLOUR, kit.RUST, ENAMEL, kit.COLOUR)[int(rng.integers(4))]
                    g.box(b, x - 1.4, y, z + 1.0, x + 1.4, y + 13.4, z + rng.choice([2.2, 3.9, 3.9]), m, 0.04, lods=(0, 1, 2), chart=False)
                    for q in (2.2, 11.2):
                        g.box(b, x - 1.1, y + q - 1.2, z + 0.1, x + 1.1, y + q + 1.2, z + 1.0, DARK, 0.02, "tb", lods=(0, 1), chart=False)
            y += 14.6
    for i, (x, y, w, d, h) in enumerate(((1262, 90, 30, 110, 10), (1262, 230, 30, 90, 12), (1262, 350, 30, 130, 9), (1262, 520, 30, 90, 11), (1262, 640, 30, 120, 10))):
        z = float(height(x, y))
        with b.element():
            g.box(b, x - w / 2, y, z - 1, x + w / 2, y + d, z + h, ENAMEL if i % 2 else RENDER, 0.05, "b", lods=(0, 1, 2))
            for q in np.arange(y + 3, y + d - 6, 9.0):  # sawtooth
                g.quad(b, [(x - w / 2, q, z + h), (x + w / 2, q, z + h), (x + w / 2, q + 6, z + h + 2.6), (x - w / 2, q + 6, z + h + 2.6)], GALV, chart=False)
                g.quad(b, [(x + w / 2, q + 6.05, z + h), (x - w / 2, q + 6.05, z + h), (x - w / 2, q + 6.02, z + h + 2.6), (x + w / 2, q + 6.02, z + h + 2.6)], GLASS, chart=False)
    return b


QUARTERS = ("bd_west", "bd_west_far", "bd_east", "bd_east_far", "bd_suburbs")
CHUNKS = {"bd_land": terrain, "bd_sea": sea, "bd_escarpment": escarpment, "bd_harbour": harbour, "mole_harbour": mole_harbour, "bd_rail": railway}
