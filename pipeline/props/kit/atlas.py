"""Packs the charts of a model into one square image and paints it.

Every texel knows where it sits on the object: position, true normal, occlusion, and how exposed its edge is. Paint
functions work on those, so dirt gathers where dirt gathers and paint wears where hands go.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from numba import njit, prange
from PIL import Image
from scipy import ndimage

from geo.weather import Rays

from . import sdf
from .mesh import Model, cross2, unit


# --- packing ------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _place(w, h, res):
    """Puts rectangles into a square, each where it leaves the shortest rest (MaxRects). Returns corners, or -1 for what did not fit."""
    n = len(w)
    out = np.full((n, 3), -1, np.int64)
    free = np.zeros((4 * n + 64, 4), np.int64)
    free[0, 2] = free[0, 3] = res
    m = 1
    for k in range(n):
        best, at, turn = 1 << 60, -1, 0
        for f in range(m):
            fw, fh = free[f, 2], free[f, 3]
            for r in range(2):
                a, b = (w[k], h[k]) if r == 0 else (h[k], w[k])
                if a <= fw and b <= fh:
                    score = min(fw - a, fh - b) * 65536 + max(fw - a, fh - b)
                    if score < best:
                        best, at, turn = score, f, r
        if at < 0:
            return out
        x, y = free[at, 0], free[at, 1]
        a, b = (w[k], h[k]) if turn == 0 else (h[k], w[k])
        out[k, 0], out[k, 1], out[k, 2] = x, y, turn
        q = m
        f = 0
        while f < q:
            fx, fy, fw, fh = free[f, 0], free[f, 1], free[f, 2], free[f, 3]
            if x >= fx + fw or x + a <= fx or y >= fy + fh or y + b <= fy:
                f += 1
                continue
            # Up to four strips of the free rectangle survive around the new one.
            for px, py, pw, ph in ((fx, fy, x - fx, fh), (x + a, fy, fx + fw - x - a, fh), (fx, fy, fw, y - fy), (fx, y + b, fw, fy + fh - y - b)):
                if pw > 2 and ph > 2 and m < len(free):
                    free[m, 0], free[m, 1], free[m, 2], free[m, 3] = px, py, pw, ph
                    m += 1
            q -= 1
            free[f] = free[q]
            m -= 1
            free[q] = free[m]
        # Drop rectangles inside others. Only the new ones, from q on, can have made any redundant.
        f = q
        while f < m:
            inside = False
            for g in range(m):
                if g != f and free[f, 0] >= free[g, 0] and free[f, 1] >= free[g, 1] and free[f, 0] + free[f, 2] <= free[g, 0] + free[g, 2] and free[f, 1] + free[f, 3] <= free[g, 1] + free[g, 3]:
                    inside = True
                    break
            if inside:
                m -= 1
                free[f] = free[m]
            else:
                f += 1
    return out


def _boxed(q):
    """Turns points so that their smallest box lies along the axes, long side first."""
    (_, _), (w, h), deg = cv2.minAreaRect((q - q[0]).astype(np.float32) * 1000)
    a = np.radians(deg if w >= h else deg + 90)
    q = q @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return q - q.min(0)


def _split(UV, F, large, longest, depth=0):
    """Halves a chart that fills little of its box, such as a frame round a window, until its pieces do."""
    v, inv = np.unique(F, return_inverse=True)
    q = _boxed(UV[v])
    f = inv.reshape(F.shape)
    box = np.prod(q.max(0))
    t = q[f]
    fill = 0.5 * np.abs(cross2(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum() / max(box, 1e-12)
    long = q[:, 0].max() > longest  # one endless strip, a rope for instance, would set the scale for all
    if (long or (fill < 0.55 and box > large and depth < 4)) and len(F) > 8:
        x = t[:, :, 0].mean(1)
        left = x < np.median(x)
        if left.any() and not left.all():
            return _split(UV, F[left], large, longest, depth + 1) + _split(UV, F[~left], large, longest, depth + 1)
    return [(v, f, q)]


def pack(parts, res, pad=4):
    """Per part: which old vertex each new one is, faces, texture coordinates in texels. And texels per metre at density 1."""
    charts, owner, area = [], [], 0.0
    for p in parts:
        t = p.UV[p.F] * p.density
        area += 0.5 * np.abs(cross2(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum()
    for i, p in enumerate(parts):
        lab = _charts(p.F, len(p.UV))
        for c in np.unique(lab):
            pieces = _split(p.UV * p.density, p.F[lab == c], area * 0.0015, 0.6 * np.sqrt(area))
            charts += pieces
            owner += [i] * len(pieces)
    size = np.array([q.max(0) for _, _, q in charts])
    order = np.lexsort((-size[:, 1], -size.max(1)))
    lo, hi, best = 0.0, res / np.sqrt(max((size[:, 0] * size[:, 1]).sum(), 1e-12)), None
    for _ in range(9):
        t = (lo + hi) / 2
        box = np.ceil(size[order] * t).astype(np.int64) + 1 + pad
        at = _place(box[:, 0], box[:, 1], res)
        if (at[:, 0] >= 0).all():
            lo, best = t, at
        else:
            hi = t
    if best is None:
        raise ValueError("The charts do not fit")
    out = [([], [], [], 0) for _ in parts]
    for k, (x, y, turn) in zip(order, best):
        v, f, q = charts[k]
        q = q * lo
        if turn:
            q = np.column_stack([size[k][1] * lo - q[:, 1], q[:, 0]])
        V, F, U, n = out[owner[k]]
        V.append(v); F.append(f + n); U.append(q + [x + pad / 2 + .5, y + pad / 2 + .5])
        out[owner[k]] = V, F, U, n + len(v)
    return [(np.concatenate(V), np.concatenate(F), np.concatenate(U)) for V, F, U, _ in out], lo


@njit(cache=True)
def _raster(uv, F, res, tri, bary):
    for t in range(len(F)):
        x0, y0 = uv[F[t, 0]]
        x1, y1 = uv[F[t, 1]]
        x2, y2 = uv[F[t, 2]]
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) < 1e-12:
            continue
        for y in range(max(int(np.floor(min(y0, y1, y2) - 0.5)), 0), min(int(np.ceil(max(y0, y1, y2) + 0.5)), res)):
            for x in range(max(int(np.floor(min(x0, x1, x2) - 0.5)), 0), min(int(np.ceil(max(x0, x1, x2) + 0.5)), res)):
                px, py = x + 0.5, y + 0.5
                b1 = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / det
                b2 = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / det
                b0 = 1 - b1 - b2
                m = min(b0, b1, b2)
                if m >= -1e-6 or (tri[y, x] < 0 and m > -0.02):
                    tri[y, x] = t
                    bary[y, x, 0], bary[y, x, 1] = b1, b2


@njit(cache=True)
def _overlap(uv, F, res):
    """Texel centres that lie well inside more than one triangle."""
    seen, twice = np.zeros((res, res), np.uint8), 0
    for t in range(len(F)):
        x0, y0 = uv[F[t, 0]]
        x1, y1 = uv[F[t, 1]]
        x2, y2 = uv[F[t, 2]]
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) < 1e-9:
            continue
        for y in range(max(int(min(y0, y1, y2)), 0), min(int(max(y0, y1, y2)) + 1, res)):
            for x in range(max(int(min(x0, x1, x2)), 0), min(int(max(x0, x1, x2)) + 1, res)):
                b1 = ((x + 0.5 - x0) * (y2 - y0) - (x2 - x0) * (y + 0.5 - y0)) / det
                b2 = ((x1 - x0) * (y + 0.5 - y0) - (x + 0.5 - x0) * (y1 - y0)) / det
                if min(b1, b2, 1 - b1 - b2) > 1e-3:
                    twice += seen[y, x]
                    seen[y, x] = 1
    return twice


@njit(parallel=True, cache=True, fastmath=True)
def _soften(a, chart, k):
    h, w = a.shape
    out = np.empty_like(a)
    for y in prange(h):
        for x in range(w):
            c = chart[y, x]
            if c < 0:
                out[y, x] = 1
                continue
            s, n = 0.0, 0.0
            for j in range(max(y - k, 0), min(y + k + 1, h)):
                for i in range(max(x - k, 0), min(x + k + 1, w)):
                    if chart[j, i] == c:
                        g = 1.0 / (1.0 + 0.3 * ((i - x) ** 2 + (j - y) ** 2))
                        s += a[j, i] * g
                        n += g
            out[y, x] = s / n
    return out


def occlusion(P, N, rays, reach, lift, count=8, seed=3, chunk=400_000):
    """Cosine-weighted share of the hemisphere that is open within `reach` metres. Distant blockers count less.

    `lift` is how far rays start above the surface: too little, and flats hit themselves and turn black."""
    rng = np.random.default_rng(seed)
    out = np.zeros(len(P), np.float32)
    for s in range(0, len(P), chunk):
        p, n = P[s:s + chunk], N[s:s + chunk]
        m = len(p)
        a = np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])
        t = unit(np.cross(a, n))
        b = np.cross(n, t)
        turn = rng.random(m)
        for k in range(count):
            u, phi = (k + rng.random(m)) / count, 2 * np.pi * (turn + k * 0.618034)
            r = np.sqrt(u)
            d = t * (r * np.cos(phi))[:, None] + b * (r * np.sin(phi))[:, None] + n * np.sqrt(1 - u)[:, None]
            hit = rays.distance(p + n * lift, d, reach)
            out[s:s + chunk] += np.where(hit >= reach, 1.0, (hit / reach) ** 1.0 * 0.5)
    return out / count


# --- texels -------------------------------------------------------------------------------------------------------

@dataclass
class Texels:
    """A subset of texels handed to a paint function. Lengths are millimetres."""
    p: np.ndarray       # position in the part's own frame
    w: np.ndarray       # position in the model
    n: np.ndarray       # normal in the model
    ln: np.ndarray      # normal in the part's own frame
    ao: np.ndarray
    edge: np.ndarray    # 1 on exposed convex edges, -1 in inner corners
    size: float         # mm per texel
    seed: int
    part: str = ""

    def noise(self, scale, octaves=4, seed=0, stretch=None):
        """Smooth random field, -1 to 1. `stretch` divides the coordinates, for grain."""
        from textures.core import solid_noise
        q = (self.p / np.asarray(stretch, float) if stretch is not None else self.p).astype(np.float32) + 1000.0
        return solid_noise(q[:, 0:1], q[:, 1:2], q[:, 2:3], float(scale), octaves, self.seed + seed)[:, 0]

    def sub(self, k):
        return Texels(self.p[k], self.w[k], self.n[k], self.ln[k], self.ao[k], self.edge[k], self.size, self.seed, self.part)


class Stamp:
    """An image laid on the object from one direction: labels, stencils, scratches, screws.

    colour: (h, w, 3) linear or None. alpha: (h, w). height in mm, rough and metal are optional images or numbers.
    The picture stands with its up axis along `up` and faces `normal`. Sizes in mm, row 0 at the top.
    """

    def __init__(self, at, normal, up, size, alpha, colour=None, height=None, rough=None, metal=None, depth=6.0, node=None, facing=0.35, parts=None, wear=0.0):
        self.at, self.n = np.asarray(at, float), unit(normal)
        self.r = unit(np.cross(up, self.n))
        self.u = np.cross(self.n, self.r)
        self.size, self.depth, self.facing, self.node, self.parts, self.wear = size, depth, facing, node, parts, wear
        self.alpha, self.colour, self.height, self.rough, self.metal = alpha, colour, height, rough, metal

    def sample(self, t: Texels):
        d = t.w - self.at
        x, y, z = d @ self.r / self.size[0] + 0.5, 0.5 - d @ self.u / self.size[1], d @ self.n
        k = np.nonzero((x > 0) & (x < 1) & (y > 0) & (y < 1) & (np.abs(z) < self.depth) & (t.n @ self.n > self.facing))[0]
        if not len(k):
            return k, None
        h, w = self.alpha.shape
        c = np.array([y[k] * h - 0.5, x[k] * w - 0.5])
        # Filter the picture to the size of a texel, or fine print turns to grit.
        scale = max(t.size / (self.size[0] / w), 1.0)
        pre = (lambda a: ndimage.gaussian_filter(np.asarray(a, np.float32), 0.42 * scale)) if scale > 1.2 else (lambda a: np.asarray(a, np.float32))
        get = lambda a: ndimage.map_coordinates(pre(a), c, order=1, mode="nearest") if isinstance(a, np.ndarray) else a
        al = get(self.alpha)
        out = dict(alpha=al)
        if self.colour is not None:
            col = np.asarray(self.colour, np.float32)
            out["colour"] = np.stack([get(col[..., i] * self.alpha) / np.maximum(al, 1e-3) for i in range(3)], 1) if col.ndim == 3 else np.broadcast_to(col, (len(k), 3))
        for name in ("height", "rough", "metal"):
            v = getattr(self, name)
            if v is not None:
                out[name] = get(v)
        return k, out


# --- the bake -----------------------------------------------------------------------------------------------------

def tangent_frames(V, N, UV, F):
    """Per-triangle derivatives that the shader rebuilds from screen space. See src/props/material.ts."""
    e1, e2 = V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
    d1, d2 = UV[F[:, 1]] - UV[F[:, 0]], UV[F[:, 2]] - UV[F[:, 0]]
    return e1, e2, d1, d2


def frame_at(n, e1, e2, d1, d2):
    s = np.sign((n * np.cross(e1, e2)).sum(1))[:, None]
    a, b = np.cross(e2, n) * s, np.cross(n, e1) * s
    T, B = a * d1[:, :1] + b * d2[:, :1], a * d1[:, 1:] + b * d2[:, 1:]
    k = 1 / np.sqrt(np.maximum(np.maximum((T * T).sum(1), (B * B).sum(1)), 1e-30))[:, None]
    return T * k, B * k


def bake(model: Model, parts, res, paints, out: Path, name, reach=0.05, occluders=None, seed=1, edge_scale=0.7, rays=8, quality=(72, 78), debug=False, pad=4, paint=True):
    """Packs, paints and writes `<name>.color.avif` and `<name>.surface.avif`. Fills in final vertices and texture coordinates.
    Without `paint` it stops there: packing gives the same result every time, so existing images still fit."""
    packed, tpm = pack(parts, res, pad)
    size = 1000 / tpm
    V, N, UV, F, E, L, LN, owner = [], [], [], [], [], [], [], []
    k = 0
    for i, (p, (vm, f, uv)) in enumerate(zip(parts, packed)):
        p.final = dict(V=p.V[vm], N=unit(p.N[vm]), uv=uv / res, F=f)
        V.append(p.V[vm]); N.append(unit(p.N[vm])); UV.append(uv); F.append(f + k)
        E.append(p.edge[vm] if p.edge is not None else np.zeros(len(vm)))
        L.append((p.local if p.local is not None else p.V)[vm]); LN.append(N[-1] @ p.R)
        owner.append(np.full(len(f), i))
        k += len(vm)
    if not paint:
        return
    V, N, UV, F, E, L, LN, owner = map(np.concatenate, (V, N, UV, F, E, L, LN, owner))
    tri = np.full((res, res), -1, np.int32)
    bary = np.zeros((res, res, 2), np.float32)
    _raster(UV, F, res, tri, bary)
    yy, xx = np.nonzero(tri >= 0)
    t = tri[yy, xx]
    b = np.clip(bary[yy, xx], 0, 1).astype(float)
    b = np.column_stack([1 - b.sum(1), b])
    at = lambda A: np.einsum("ij,ij...->i...", b, A[F[t]])
    P, Ng, Ed, Lp, Ln = at(V), unit(at(N)), at(E), at(L), unit(at(LN))
    who = owner[t]
    true, curv = Ng.copy(), Ed.copy()
    order = np.argsort(who, kind="stable")
    bounds = np.searchsorted(who[order], np.arange(len(parts) + 1))
    span = [order[bounds[i]:bounds[i + 1]] for i in range(len(parts))]
    for p, j in zip(parts, span):
        if p.shape is None or not len(j):
            continue
        q = ((P[j] - p.t) @ p.R * 1000).astype(np.float32)
        q = sdf.project(p.shape, q, 2)
        g = sdf.gradient(p.shape, q, max(0.02, 0.25 * size))
        true[j] = g @ p.R.T
        c = sdf.curvature(p.shape, q, max(edge_scale, 1.2 * size))
        curv[j] = np.clip(c, -1.5, 1.5)
    solids = [(o.V + o.pose)[o.F] for o in (occluders if occluders is not None else parts) if o.solid]
    ao_px = np.ones((res, res), np.float32)
    chart = np.full((res, res), -1, np.int32)
    chart[yy, xx] = _charts(F, len(V))[t]
    ao_px[yy, xx] = occlusion(P + np.array([p.pose for p in parts], float)[who], true, Rays(np.concatenate(solids)), reach, max(size * 3e-4, 3e-5), rays)
    ao = _soften(ao_px, chart, 3)[yy, xx]
    n = len(P)
    col, rough, metal, height = np.zeros((n, 3), np.float32), np.full(n, 0.5, np.float32), np.zeros(n, np.float32), np.zeros(n, np.float32)
    texels = lambda j, p, s: Texels(Lp[j] * 1000, P[j] * 1000, true[j], (true[j] @ p.R) if p.shape is not None else Ln[j], ao[j], curv[j], size / p.density, s, p.name)
    nodes = {id(p): nd.name for nd in model.nodes.values() for p in nd.parts}
    for i, (p, j) in enumerate(zip(parts, span)):
        if not len(j):
            continue
        tx = texels(j, p, seed * 1000 + i)
        r = paints[p.mat.split("#")[0]](tx)
        for s in model.stamps:
            if (s.node and s.node != nodes.get(id(p))) or (s.parts and p.name not in s.parts):
                continue
            q, m = s.sample(tx)
            if m is None:
                continue
            a = m["alpha"]
            if s.wear:
                rub = tx.sub(q)
                a = a * np.clip(1.15 - s.wear * np.clip(rub.noise(3.0, 5, 77) + 0.6 * rub.noise(22, 3, 78), 0, 1) * 1.6, 0, 1)
            if "colour" in m:
                r["color"][q] += (m["colour"] - r["color"][q]) * a[:, None]
            if "rough" in m:
                r["rough"][q] += (m["rough"] - r["rough"][q]) * a
            if "metal" in m:
                r["metal"][q] += (m["metal"] - r["metal"][q]) * a
            if "height" in m:
                r["height"][q] += m["height"]
        col[j], rough[j], metal[j], height[j] = r["color"], r["rough"], r["metal"], r["height"]
        if "ao" in r:
            ao[j] = r["ao"]

    # Fine relief becomes slope in texture space; larger shape comes from the exact normal.
    H = np.zeros((res, res), np.float32)
    H[yy, xx] = height
    valid = tri >= 0
    near = ndimage.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    H = H[tuple(near)]
    gx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * size)
    gy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / (2 * size)
    dens = np.array([p.density for p in parts])[who]
    e1, e2, d1, d2 = (x[t] for x in tangent_frames(V, N, UV / res, F))
    T, B = frame_at(Ng, e1, e2, d1, d2)
    m = unit(true - T * (gx[yy, xx] * dens)[:, None] - B * (gy[yy, xx] * dens)[:, None])
    M = np.stack([T, B, Ng], -1)
    det = np.linalg.det(M)
    M[np.abs(det) < 1e-4] = np.eye(3)
    ts = unit(np.linalg.solve(M, m[..., None])[..., 0])
    low = ts[:, 2] < 0.15
    ts[low, 2] = 0.15
    ts = unit(ts)

    ao = np.clip(ao, 0, 1)
    rgba = np.zeros((res, res, 4), np.uint8)
    surf = np.zeros((res, res, 3), np.uint8)
    dither = np.random.default_rng(5).random((n, 1)) - 0.5
    rgba[yy, xx, :3] = np.clip(np.sqrt(np.clip(col, 0, 1)) * 255 + 0.5 + dither, 0, 255)
    rgba[yy, xx, 3] = np.clip(np.where(metal > 0.5, 1 - 0.47 * ao, 0.47 * ao) * 255 + 0.5, 0, 255)
    surf[yy, xx, :2] = np.clip((ts[:, :2] * 0.5 + 0.5) * 255 + 0.5 + (np.random.default_rng(6).random((n, 2)) - 0.5) * 0.9, 0, 255)
    surf[yy, xx, 2] = np.clip(rough * 255 + 0.5, 0, 255)
    rgba, surf = rgba[tuple(near)], surf[tuple(near)]
    out.mkdir(parents=True, exist_ok=True)
    for image, kind, q in ((rgba, "color", quality[0]), (surf, "surface", quality[1])):
        tmp = out / f".{name}.{kind}.avif"
        Image.fromarray(image).save(tmp, quality=q, speed=4, subsampling="4:4:4")
        tmp.replace(out / f"{name}.{kind}.avif")  # whoever has the game open never reads half a file
    if debug:
        d = Path(__file__).resolve().parents[3] / "build/hero/maps"
        d.mkdir(parents=True, exist_ok=True)
        s = max(1, res // 2048)
        Image.fromarray(rgba[::s, ::s, :3]).save(d / f"{name}.color.png")
        Image.fromarray(surf[::s, ::s]).save(d / f"{name}.surface.png")
        A = np.ones((res, res)); A[yy, xx] = ao
        Image.fromarray((A[::s, ::s] * 255).astype(np.uint8)).save(d / f"{name}.ao.png")
    twice = _overlap(UV, F, res)
    if twice > 0.002 * n:
        print(f"  WARNING {name}: {twice} texels are claimed by two faces", flush=True)
    kb = sum((out / f"{name}.{x}.avif").stat().st_size for x in ("color", "surface")) / 1e6
    print(f"  {name}: {len(parts)} parts, {res} px, {size:.2f} mm per texel, {100 * n / res ** 2:.0f} % used, {kb:.2f} MB", flush=True)


def _charts(F, n):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([F[:, :2], F[:, 1:]])
    lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), False)[1]
    return lab[F[:, 0]].astype(np.int32)
