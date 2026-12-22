"""Measure the runner's moves through the slice on the built collision mesh. From pipeline/: uv run python -m city.routes

A height profile is sampled along each move. It gives the real gap, the real step and what stands in the way.
"""
from __future__ import annotations

import sys

import numpy as np

from geo.export import collision_arrays
from geo.weather import Rays

from . import build, traverse

#: name, take-off (x, y, height hint), landing (x, y, height hint). Hints pick the surface when several lie above each other.
MOVES = [
    ("wash terrace over the party wall", (408.3, 316.5, 29), (411.6, 316.5, 30)),
    ("bedroom terrace over the lane", (422.6, 309.5, 27), (430.0, 309.5, 27)),
    ("service terrace up to Q14.5 roof", (432.6, 309.0, 24.5), (435.4, 309.0, 27.5)),
    ("cafe roof to evacuation stair 7", (462.5, 324.6, 20), (462.5, 331.0, 24)),
    ("stair 7 out to the deck", (462.5, 334.9, 17.5), (462.5, 336.2, 17.5)),
    ("cafe roof to the office escape stair", (466.6, 309.0, 20), (471.8, 311.4, 20.6)),
    ("staff terrace through the open door", (487.6, 300.9, 24), (491.0, 300.9, 24)),
    ("missing panel to the hoist platform", (501.9, 272.0, 24), (501.9, 265.4, 24)),
    ("hoist platform to the slab", (501.9, 263.4, 24), (501.9, 260.0, 24.5)),
    ("attic terrace to the health centre", (465.4, 267.3, 20.4), (465.4, 260.2, 18.4)),
    ("health centre to the site cabins", (466.4, 246.0, 18.4), (472.0, 246.0, 15)),
    ("Q14.7 to the point block", (440.0, 267.4, 25), (437.0, 260.4, 25)),
    ("housing roof to the old house", (393.0, 241.0, 20.4), (393.0, 236.8, 19.5)),
    ("cooperative roof to its bridge", (411.5, 199.2, 23.4), (411.5, 196.0, 19.8)),
    ("cooperative bridge to the workshops", (411.5, 186.0, 19.8), (411.5, 183.2, 22.8)),
    ("cooperative roof to the housing", (416.5, 236.6, 23.4), (416.5, 241.6, 20.4)),
]


def profile(rays: Rays, a, c, n=160):
    t = np.linspace(0, 1, n)
    xy = np.asarray(a[:2]) + (np.subtract(c[:2], a[:2])) * t[:, None]
    top = np.linspace(a[2], c[2], n) + 1.6
    o = np.column_stack([xy, top])
    return t, top - rays.distance(o, np.tile([0, 0, -1.0], (n, 1)), 60.0)


def measure(rays: Rays, a, c) -> dict:
    t, h = profile(rays, a, c)
    L = float(np.hypot(*np.subtract(c[:2], a[:2])))
    z0, z1 = float(np.median(h[:6])), float(np.median(h[-6:]))
    low = h < min(z0, z1) - 0.6
    gap, best = 0, 0
    for v in low:
        gap = gap + 1 if v else 0
        best = max(best, gap)
    gap = best * L / (len(t) - 1)
    idx = np.nonzero(low)[0]
    before = h[: idx[0]] if len(idx) else h[: len(h) // 2]
    after = h[idx[-1] + 1:] if len(idx) else h[len(h) // 2:]
    edge0, edge1 = float(before.max()), float(after.max())
    # Feet leave from the near coping and have to clear the far one.
    move = traverse.move(gap, edge1 - edge0 if gap > 0.7 else z1 - z0)
    # A body needs 0.5 m of free width at chest height on the way.
    d = np.subtract(c[:2], a[:2]) / L
    side = np.array([-d[1], d[0]])
    chest = max(edge0, edge1) + 1.1
    o = np.array([[*(np.asarray(a[:2]) + side * s), chest] for s in (-0.22, 0.0, 0.22)])
    free = float(rays.distance(o, np.tile([*d, 0.0], (3, 1)), L).min())
    return dict(gap=gap, z0=z0, z1=z1, rise0=edge0 - z0, rise1=edge1 - z1, dz=z1 - z0, move=move[0] if move else None, free=free >= L - 0.05, blocked_at=free)


def main():
    chunks, *_ = build.assemble(dev=True)
    T = []
    for b in chunks:
        if b.col.parts and b.kind != "backdrop":
            c = collision_arrays(b)
            T.append(c[0][c[1].astype(np.int64)])
    rays = Rays(np.concatenate(T))
    bad = 0
    print(f"{'move':42}{'gap':>6}{'step':>7}{'edge out':>10}{'edge in':>9}  verb")
    for name, a, c in MOVES:
        m = measure(rays, a, c)
        ok = m["move"] is not None and m["free"]
        bad += not ok
        note = "" if m["free"] else f"  blocked after {m['blocked_at']:.1f} m"
        print(f"{name:42}{m['gap']:6.1f}{m['dz']:+7.2f}{m['rise0']:10.2f}{m['rise1']:9.2f}  {m['move'] or 'IMPOSSIBLE'}{note}")
    print(f"{len(MOVES) - bad} of {len(MOVES)} moves are possible as built")
    return bad


if __name__ == "__main__":
    sys.exit(main() > 0)
