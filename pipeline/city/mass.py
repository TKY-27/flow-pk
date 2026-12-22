"""Generic building from its plan record. Used for the district beyond the slice and as a stand-in until a building is authored."""
from __future__ import annotations

import numpy as np

from geo import shapes as g
from geo.mesh import MAT, Builder

from .plan import Building

PARAPET = 1.0


def sides(rect):
    x0, y0, x1, y1 = rect
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]


def blocked(p, q, r: Building, everyone: dict[str, Building]) -> float:
    """Height up to which a side is covered by a building that touches it."""
    m = (np.add(p, q)) / 2
    d = np.subtract(q, p) / np.linalg.norm(np.subtract(q, p))
    out = m + np.array([d[1], -d[0]]) * 0.5
    z = 0.0
    for n in r.neighbours:
        o = everyone[n]
        x0, y0, x1, y1 = o.rect
        if x0 - 0.1 <= out[0] <= x1 + 0.1 and y0 - 0.1 <= out[1] <= y1 + 0.1:
            z = max(z, o.top + 1.2)
    return z


def massing(r: Building, everyone: dict[str, Building]) -> Builder:
    b = Builder(r.slug)
    m = MAT[r.wall]
    office = any(w in r.use for w in ("office", "health", "hospital", "bank only"))
    with b.element():
        for p, q in sides(r.rect):
            run = float(np.linalg.norm(np.subtract(q, p)))
            limit = blocked(p, q, r, everyone)
            holes = []
            bay = 3.6 if office else 3.1
            n = max(1, int(run / bay))
            for k in range(r.floors):
                z = r.level(k)
                h = r.level(k + 1) - z
                if z + 0.5 < limit or h < 2.4 or "construction" in r.use:
                    continue
                w, sill, head = (bay - 0.7, 0.8, h - 0.5) if office else (1.2, 0.95, 2.45)
                if k == 0:
                    w, sill, head = min(bay - 0.8, 2.2), 0.5, h - 1.0
                for i in range(n):
                    c = run * (i + 0.5) / n
                    holes.append((c - w / 2, z + sill, c + w / 2, z + min(head, h - 0.35), 0.18))
            g.wall(b, p, q, r.low, r.top + PARAPET, m, holes, pane=MAT["glass_facade"])
            d = np.array([*np.subtract(q, p), 0]) / run
            nrm = np.array([d[1], -d[0], 0])
            if holes:
                H = np.array(holes)
                o = np.array([*p, 0]) + H[:, :1] * d + H[:, 1:2] * (0, 0, 1) - H[:, 4:] * nrm
                w, h = H[:, 2] - H[:, 0], H[:, 3] - H[:, 1]
                g.ring_frame(b, o + 0.06 * nrm, d, w, h, [(0, -0.06), (0, 0), (0.06, 0), (0.06, -0.05)], MAT["steel_painted_dark"])
                g.panes(b, o + 0.015 * nrm, d, w, h, MAT["glass_facade"])
        x0, y0, x1, y1 = r.rect
        t = 0.22
        ring = [(x0 + t, y0 + t), (x1 - t, y0 + t), (x1 - t, y1 - t), (x0 + t, y1 - t)]
        for p, q in zip(ring, ring[1:] + ring[:1]):
            g.wall(b, q, p, r.top, r.top + PARAPET, m, streaks=False)
        cop = g.chamfer([(-t - 0.04, 0), (0.05, 0), (0.05, 0.05), (-t - 0.04, 0.08)], 0.008)
        g.sweep(b, cop, [(x, y, r.top + PARAPET) for x, y in r.poly.exterior.coords[:-1][::-1]][::-1] if r.poly.exterior.is_ccw else [(x, y, r.top + PARAPET) for x, y in r.poly.exterior.coords[:-1][::-1]],
                MAT["precast_white"], closed=True)
    roof = {"gravel": "gravel_roof", "terrace": "paver_roof", "deck": "timber_deck", "plant": "membrane_white", "acoteia": "calcada"}.get(r.roof, "bitumen_mineral")
    g.floor(b, r.poly.buffer(-t, join_style="mitre"), MAT[roof], r.top)
    # Stair head over the core.
    cx, cy = r.core
    w, d_, h = 3.0, 4.4, 2.6
    cx, cy = np.clip(cx, x0 + w / 2 + t, x1 - w / 2 - t), np.clip(cy, y0 + d_ / 2 + t, y1 - d_ / 2 - t)
    g.box(b, cx - w / 2, cy - d_ / 2, r.top, cx + w / 2, cy + d_ / 2, r.top + h, m, 0.015, "b")
    g.box(b, cx - w / 2 - 0.15, cy - d_ / 2 - 0.15, r.top + h, cx + w / 2 + 0.15, cy + d_ / 2 + 0.15, r.top + h + 0.14, MAT["precast_white"], 0.012, "")
    return b
