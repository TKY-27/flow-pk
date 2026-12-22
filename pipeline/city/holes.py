"""No eye inside the block may see below the street. From pipeline/: uv run python -m city.holes [x0,y0,x1,y1]

Rays start where a body can stand and look down in every direction. One that passes under the street inside the block and
gets 4 m down without meeting the front of a surface has found a hole: the player would see the sea there. Cellars and
sunken floors are fine, because they have one. The build fails when there is a hole.
"""
from __future__ import annotations

import sys

import numpy as np
from shapely.geometry import Point, box

from geo.export import collision_arrays
from geo.mesh import MAT
from geo.weather import Rays, instance_matrix

from . import build, plan

EYES, LOOKS, DEEP, VOID = 2600, 420, 0.35, 4.0


def picture(chunks, lib) -> np.ndarray:
    """Triangles the eye cannot see through, at the finest level."""
    out = []
    for b in chunks:
        a = b.finest().arrays()
        if a:
            out.append(a[1][a[0][a[7][a[0][:, 0]] != MAT["glass_clear"]]])
        for i in b.instances:
            q = lib[i["prop"]].lods[0].arrays()
            if q:
                R, t = instance_matrix(i)
                out.append((q[1][q[0]] @ R.T + t).astype(np.float32))
    return np.concatenate(out)


def stands(chunks, region, count, rng, seen: Rays, facing) -> np.ndarray:
    """Eyes over level collision with head room, half of them in the streets."""
    T = np.concatenate([(c := collision_arrays(b))[0][c[1].astype(np.int64)] for b in chunks if b.col.parts]).astype(float)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(n, axis=1)
    c = T.mean(1)
    x0, y0, x1, y1 = region
    ok = (np.abs(n[:, 2]) > 0.9 * np.maximum(area, 1e-9)) & (c[:, 0] > x0) & (c[:, 0] < x1) & (c[:, 1] > y0) & (c[:, 1] < y1)
    low = c[:, 2] < plan.ground(c[:, 0], c[:, 1]) + 1.0
    rays, out = Rays(T), []
    for some in (ok & low, ok & ~low):
        k = rng.choice(np.nonzero(some)[0], count * 2, p=area[some] / area[some].sum())
        u, v = rng.random((2, len(k), 1))
        flip = u + v > 1
        u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
        p = T[k, 0] + u * (T[k, 1] - T[k, 0]) + v * (T[k, 2] - T[k, 0])
        free = rays.distance(p + (0, 0, 0.05), np.tile([0, 0, 1.0], (len(p), 1)), 2.0) > 1.75
        out.append(p[free][: count // 2])
    P = np.concatenate(out)
    P = P + np.column_stack([np.zeros((len(P), 2)), rng.choice([1.62, 1.62, 0.8], len(P))])
    # Nobody's head is inside a wall: there, most first hits are the backs of surfaces.
    a = np.arange(12) * np.pi / 6
    D = np.tile(np.column_stack([np.cos(a), np.sin(a), 0 * a]), (len(P), 1))
    O = np.repeat(P, 12, 0)
    k = seen.first(O, D).astype(np.int64)
    back = ((k >= 0) & ((facing[k] * D).sum(1) > 0) & (seen.distance(O, D, 60.0) < 59)).reshape(-1, 12).sum(1)
    room = seen.distance(O, D, 60.0).reshape(-1, 12).min(1)
    return P[(back < 3) & (room > 0.2)]


def find(chunks, lib, region, seed=1):
    """(eye, point) for every ray that gets below the street inside the region."""
    rng = np.random.default_rng(seed)
    T = picture(chunks, lib)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    rays = Rays(T)
    E = np.repeat(stands(chunks, region, EYES, rng, rays, n), LOOKS, 0)
    a, s = rng.uniform(0, 2 * np.pi, len(E)), rng.uniform(0.03, 1.0, len(E)) ** 1.5
    D = np.column_stack([np.cos(a) * np.sqrt(1 - s * s), np.sin(a) * np.sqrt(1 - s * s), -s])
    far = (E[:, 2] - plan.ground(E[:, 0], E[:, 1]) + DEEP) / s
    for _ in range(3):
        at = E + D * far[:, None]
        far = (E[:, 2] - plan.ground(at[:, 0], at[:, 1]) + DEEP) / s
    x0, y0, x1, y1 = region
    keep = (at[:, 0] > x0) & (at[:, 0] < x1) & (at[:, 1] > y0) & (at[:, 1] < y1) & (far > 0)
    E, D, far, at = E[keep], D[keep], (far + (VOID - DEEP) / s)[keep], at[keep]
    start, live = np.zeros(len(E)), np.arange(len(E))
    for _ in range(8):  # the renderer draws fronts only, so a ray goes on through backs
        o = E[live] + D[live] * start[live, None]
        prim, t = rays.first(o, D[live]).astype(np.int64), rays.distance(o, D[live], 500.0)
        hit = prim >= 0
        front = np.zeros(len(live), bool)
        front[hit] = (n[prim[hit]] * D[live[hit]]).sum(1) < 0
        reached = start[live] + np.where(hit, t, np.inf) >= far[live]
        start[live] = np.where(reached, np.inf, start[live] + t + 1e-3)
        live = live[~reached & ~front]
        if not len(live):
            break
    out = np.isinf(start)
    return E[out], at[out], len(E)


def main() -> int:
    region = tuple(map(float, sys.argv[1].split(","))) if len(sys.argv) > 1 else build.GROUND_SLICE
    x0, y0, x1, y1 = region
    town = plan.load()
    block = box(x0 - 45, y0 - 45, x1 + 45, y1 + 45)
    away = {r.chunk for r in town} - {r.chunk for r in town if r.poly.intersects(block)}
    names = [n for n in build.recipes({r.id: r for r in town}) if n not in away and not n.startswith("bd_")]
    chunks, lib, *_ = build.assemble(set(names))
    near = []
    for b in chunks:
        a = b.finest().arrays()
        if a and b.kind not in ("backdrop", "water") and a[1][:, 0].max() > x0 - 40 and a[1][:, 0].min() < x1 + 40 and a[1][:, 1].max() > y0 - 40 and a[1][:, 1].min() < y1 + 40:
            near.append(b)
    E, at, n = find(near, lib, region)
    print(f"{len(E)} of {n} looks go below the street")
    spots: dict = {}
    for e, p in zip(E, at):
        here = Point(p[:2])
        r = min(town, key=lambda r: (r.poly.distance(here), r.id)) if (int(p[0]), int(p[1])) not in spots else None
        spots.setdefault((int(p[0]), int(p[1])), [r, 0, e, p])[1] += 1
    by: dict = {}
    for r, n, e, p in spots.values():
        by.setdefault(r.id, []).append((n, round(r.poly.exterior.distance(Point(p[:2])) * (-1 if r.poly.contains(Point(p[:2])) else 1), 1), e, p))
    for i, rows in sorted(by.items(), key=lambda k: -sum(x[0] for x in k[1])):
        rows.sort(key=lambda x: -x[0])
        print(f"{i}: {sum(x[0] for x in rows)} looks at {len(rows)} spots")
        for n, away, e, p in rows[:4]:
            d = p - e
            print(f"    {n:4} at x {p[0]:.1f}, y {p[1]:.1f} ({away:+} m from its wall): node tools/shot.mjs --scene city --cam {e[0]:.2f},{e[2]:.2f},{-e[1]:.2f},{np.arctan2(-d[0], d[1]):.3f},{np.arctan2(d[2], np.hypot(d[0], d[1])):.3f}")
    # One grazing ray on an exact seam is no hole. Two that agree on a square metre are, and so are many.
    return sum(v[1] for v in spots.values() if v[1] > 1) + (len(E) if len(E) > n / 1e5 else 0)


if __name__ == "__main__":
    sys.exit(main() > 0)
