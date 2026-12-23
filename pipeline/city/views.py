"""Viewpoints a body could occupy, chosen by a seeded generator rather than by the author."""
from __future__ import annotations

import numpy as np
import shapely

from geo.check import collision_arrays, sample
from geo.mesh import GLASS, MAT, Builder
from geo.weather import Rays

from .plan import ground

EYE = 1.62


def random_views(chunks: list[Builder], count: int, seed: int, region, roof_share=0.65, favour=None) -> list[dict]:
    """Eye positions on walkable surfaces with head room and at least 2.5 m of view. Pipeline axes, degrees, yaw 0 = east.
    Places outside `favour` are taken half as often."""
    rng = np.random.default_rng(seed)
    tri, up, owner = [], [], []
    for k, b in enumerate(chunks):
        c = collision_arrays(b)
        if c is None:
            continue
        P, F, S = c
        tri.append(P[F])
        up.append(~np.isin(S, [*GLASS, MAT["ceiling_tile"]]))  # nor on top of a hung ceiling
        owner.append(np.full(len(F), k))
    T = np.concatenate(tri).astype(float)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rays = Rays(T)
    x0, y0, x1, y1 = region
    c = T.mean(1)
    walk = (np.abs(n[:, 2]) > 0.9) & np.concatenate(up) & (c[:, 0] > x0) & (c[:, 0] < x1) & (c[:, 1] > y0) & (c[:, 1] < y1)
    # Pick a chunk first, then a point on it. By area alone, the nine floors of Obra 17 would win every draw.
    by = {k: T[walk & (np.concatenate(owner) == k)].reshape(-1, 3) for k in np.unique(np.concatenate(owner)[walk])}
    out = []
    while len(out) < count:
        V = by[rng.choice(list(by))]
        X, _ = sample(V, np.arange(len(V)).reshape(-1, 3), 1, rng)
        p = X[0]
        street = p[2] < ground(p[0], p[1]) + 2.5
        if street == (rng.random() < roof_share) or not (x0 < p[0] < x1 and y0 < p[1] < y1):
            continue
        if favour is not None and rng.random() < 0.5 and not favour.contains(shapely.Point(p[:2])):
            continue
        # Stand on it: open sky or 2 m of head room, and level ground within a foot's length.
        if rays.distance((p + (0, 0, 0.05))[None], np.array([[0, 0, 1.0]]), 2.0)[0] < 1.95:
            continue
        ring = p + np.array([[0.25, 0, 1.0], [-0.25, 0, 1.0], [0, 0.25, 1.0], [0, -0.25, 1.0]])
        if np.abs(rays.distance(ring, np.tile([0, 0, -1.0], (4, 1)), 3.0) - 1.0).max() > 0.06:
            continue
        eye = p + (0, 0, EYE)
        # A sealed volume, such as a stair head, shows walls in every direction.
        a = np.linspace(0, 2 * np.pi, 13)[:-1]
        around = np.concatenate([np.column_stack([np.cos(a) * c, np.sin(a) * c, 0 * a + s]) for c, s in ((1, 0), (0.8, 0.6))])
        if (rays.distance(np.tile(eye, (24, 1)), around, 12.0) > 11.9).sum() < 2:
            continue
        for _ in range(8):
            yaw, pitch = rng.uniform(0, 360), rng.normal(-6, 9)
            fan = np.radians(yaw + np.array([-30, -15, 0, 15, 30]))
            dirs = np.column_stack([np.cos(fan), np.sin(fan), 0 * fan])
            t = rays.distance(np.tile(eye, (5, 1)), dirs, 60.0)
            if t.min() > 1.2 and np.median(t) > 2.5:
                out.append(dict(name=f"r{seed}_{len(out):02d}", eye=eye.round(3).tolist(), yaw=round(float(yaw), 2), pitch=round(float(pitch), 2)))
                break
    return out


def look(name, eye, at, fov=84.0) -> dict:
    """Named view from an eye point toward a target."""
    d = np.subtract(at, eye)
    return dict(name=name, eye=list(map(float, eye)), yaw=float(np.degrees(np.arctan2(d[1], d[0]))), pitch=float(np.degrees(np.arctan2(d[2], np.hypot(d[0], d[1])))), fov=fov)


def for_runtime(v: dict) -> dict:
    """The same view for tools/shot.mjs --file."""
    x, y, z = v["eye"]
    return dict(name=v["name"], pos=[x, z, -y], yaw=float(np.radians(v["yaw"] - 90)), pitch=float(np.radians(v["pitch"])))
