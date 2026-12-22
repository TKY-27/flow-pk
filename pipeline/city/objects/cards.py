"""Alpha-tested cards: netting drawn thread by thread, and sprigs rendered from modelled leaves.

    uv run python -m city.objects.cards [name ...]      writes build/textures/foliage/<name>/

A card is a flat quad in a prop: `Thing.card`. The renderer draws it on both sides, lets light through, and sways it
unless its anchor is "panel".
"""
from __future__ import annotations

import json
import sys

import numba
import numpy as np
from PIL import Image

from props.kit.mesh import unit

#: name -> (width, height in metres, painter returning rgb, alpha, normal, rough). Registered beside the props that use them.
CARDS: dict[str, tuple] = {}


def save(name, size, rgb, alpha, normal, rough, thin=None, anchor="bottom"):
    from textures.core import OUT, to_srgb8
    out = OUT / "foliage" / name
    out.mkdir(parents=True, exist_ok=True)
    a = np.clip(alpha, 0, 1)
    Image.fromarray(np.dstack([to_srgb8(rgb), (a * 255 + .5).astype("u1")])).save(out / "albedo.png")
    Image.fromarray(((np.clip(normal, -1, 1) * .5 + .5) * 255 + .5).astype("u1")).save(out / "normal.png")
    t = np.ones_like(a) if thin is None else thin
    Image.fromarray((np.clip(np.dstack([t, rough, np.zeros_like(a)]), 0, 1) * 255 + .5).astype("u1")).save(out / "orm.png")
    (out / "meta.json").write_text(json.dumps(dict(name=name, size_m=[round(float(q), 4) for q in size], anchor=anchor, surface="foliage")))


@numba.njit(cache=True)
def _raster(P, N, C, F, w, h):
    """Orthographic picture along -z: nearest triangle per pixel. P in pixels, larger z is nearer."""
    depth = np.full((h, w), -1e9, np.float32)
    col, nrm = np.zeros((h, w, C.shape[1]), np.float32), np.zeros((h, w, 3), np.float32)
    for t in range(len(F)):
        a, b, c = P[F[t, 0]], P[F[t, 1]], P[F[t, 2]]
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-9:
            continue
        x0, x1 = max(0, int(min(a[0], b[0], c[0]))), min(w - 1, int(max(a[0], b[0], c[0])) + 1)
        y0, y1 = max(0, int(min(a[1], b[1], c[1]))), min(h - 1, int(max(a[1], b[1], c[1])) + 1)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px, py = x + .5 - a[0], y + .5 - a[1]
                u = (px * (c[1] - a[1]) - (c[0] - a[0]) * py) / det
                v = ((b[0] - a[0]) * py - px * (b[1] - a[1])) / det
                if u < 0 or v < 0 or u + v > 1:
                    continue
                z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                if z > depth[y, x]:
                    depth[y, x] = z
                    for k in range(C.shape[1]):
                        col[y, x, k] = C[F[t, 0], k] * (1 - u - v) + C[F[t, 1], k] * u + C[F[t, 2], k] * v
                    for k in range(3):
                        nrm[y, x, k] = N[F[t, 0], k] * (1 - u - v) + N[F[t, 1], k] * u + N[F[t, 2], k] * v
    return depth, col, nrm


def picture(V, N, C, F, size, px, over=4):
    """Orthographic card of a model lying in the XY plane, seen from +Z, stem at the origin and growing along +Y.

    `C` carries linear rgb, roughness and thinness per vertex. Returns rgb, alpha, normal, rough, thin with row 0 at the top.
    """
    from geo.weather import Rays, _hemisphere
    w, h = int(size[0] * px) * over, int(size[1] * px) * over
    k = px * over
    P = np.stack([(V[:, 0] + size[0] / 2) * k, h - V[:, 1] * k, V[:, 2] * k], 1)
    depth, col, nrm = _raster(P.astype(np.float32), N.astype(np.float32), C.astype(np.float32), F.astype(np.int64), w, h)
    on = depth > -1e8
    nrm = unit(nrm)
    nrm *= np.where(nrm[..., 2:] < 0, -1, 1)
    # Leaves shade each other inside the sprig: a few rays per second pixel towards the open side.
    ys, xs = np.nonzero(on[::over, ::over])
    ys, xs = ys * over, xs * over
    O = np.stack([(xs + .5) / k - size[0] / 2, (h - ys - .5) / k, depth[ys, xs] / k], 1) + nrm[ys, xs] * .0012
    rays = Rays(V[F].astype(np.float32))
    occ = np.zeros(len(O))
    for d in _hemisphere(20, 3):
        t = rays.distance(O, np.tile(d, (len(O), 1)), .09)
        occ += np.clip(1 - t / .09, 0, 1) ** .8 / 20
    shade = np.ones((h // over, w // over))
    shade[ys // over, xs // over] = 1 - .72 * occ
    a = on.astype(np.float32)
    shrink = lambda q: q.reshape(h // over, over, w // over, over, -1).mean((1, 3))
    alpha = shrink(a)[..., 0]
    safe = np.maximum(alpha, 1e-3)[..., None]
    rgbx = _bleed(shrink(col * a[..., None]) / safe, alpha)
    n = _bleed(shrink(nrm * a[..., None]) / safe, alpha)
    return rgbx[..., :3] * shade[..., None], alpha, unit(n + (0, 0, 1e-4)), rgbx[..., 3], rgbx[..., 4]


def _bleed(q, alpha):
    """Colours run out over the edge, so mips of the card never pick up a dark rim."""
    from scipy import ndimage
    i = ndimage.distance_transform_edt(alpha < .25, return_distances=False, return_indices=True)
    return q[tuple(i)]


def card(name, w, h):
    def keep(f):
        CARDS[name] = (w, h, f)
        return f
    return keep


if __name__ == "__main__":
    import city.objects  # noqa: F401
    from city.objects import cards as me
    for n in sys.argv[1:] or me.CARDS:
        for q, (_, _, f) in me.CARDS.items():
            if q.startswith(n):
                f(q)
                print(q)
