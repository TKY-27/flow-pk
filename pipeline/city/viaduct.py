"""Linha 2: a slim precast viaduct. Third-rail metro, so no overhead wires. Raised walkways double as evacuation path."""
from __future__ import annotations

import numpy as np
import shapely

from geo import shapes as g
from geo.mesh import MAT, Builder

from .plan import LINHA, ground
from .traverse import structures

P, RAW, GALV, WHITE = MAT["precast_white"], MAT["concrete_raw"], MAT["galvanised"], MAT["steel_painted_white"]


def build_viaduct(name: str, x0: float, x1: float, seed=1755) -> Builder:
    b = Builder(name, seed, "infra")
    b.dropped = name != "linha2_slice"
    y, half, top, under, span = (LINHA[k] for k in ("y", "half", "top", "under", "span"))
    deck = top - 0.85
    # Segment boundaries sit over the piers, with a 40 mm movement joint that shows as a dark line.
    first = LINHA["x0"] + span * np.ceil((x0 - LINHA["x0"]) / span)
    cuts = [x0, *np.arange(first, x1 - 0.5, span), x1]
    girder = g.chamfer([(-1.5, under - y * 0), (1.5, under), (2.3, deck - 0.42), (half - 0.12, deck - 0.24), (half - 0.12, deck), (-half + 0.12, deck),
                        (-half + 0.12, deck - 0.24), (-2.3, deck - 0.42)], 0.02)
    fascia = g.chamfer([(half - 0.10, deck - 0.52), (half + 0.05, deck - 0.52), (half + 0.05, top + 0.10), (half - 0.10, top + 0.10)], 0.015)
    walk = g.chamfer([(half - 1.15, deck), (half - 0.10, deck), (half - 0.10, top), (half - 1.15, top)], 0.012)
    trough = g.chamfer([(half - 1.55, deck), (half - 1.19, deck), (half - 1.19, deck + 0.3), (half - 1.55, deck + 0.3)], 0.01)
    mirror = lambda p: np.asarray(p)[::-1] * (-1, 1)
    for a, c in zip(cuts[:-1], cuts[1:]):
        a, c = a + (0.02 if a > x0 else 0), c - (0.02 if c < x1 else 0)
        path = [(a, y, 0), (c, y, 0)]
        with b.element():
            g.sweep(b, girder, path, P)
        n = max(1, round((c - a) / 6.5))
        for i in range(n):  # fascia and walkway come in 6.5 m precast lengths
            s0, s1 = a + (c - a) * i / n + 0.006, a + (c - a) * (i + 1) / n - 0.006
            seg = [(s0, y, 0), (s1, y, 0)]
            for prof in (fascia, mirror(fascia)):
                g.sweep(b, prof, seg, P)
            for prof in (walk, mirror(walk)):
                g.sweep(b, prof, seg, MAT["concrete_screed"])
            for prof in (trough, mirror(trough)):
                g.sweep(b, prof, seg, RAW, lods=(0, 1))
    for sg in (-1, 1):
        yt = y + sg * 1.75
        for a, c in zip(cuts[:-1], cuts[1:]):
            g.box(b, a + 0.05, yt - 1.15, deck, c - 0.05, yt + 1.15, deck + 0.22, RAW, 0.012, "b")
        for dy in (-0.76, 0.76):
            rail = g.chamfer([(-0.065, 0), (0.065, 0), (0.035, 0.14), (0.035, 0.17), (-0.035, 0.17), (-0.035, 0.14)], 0.006)
            g.sweep(b, rail, [(x0, yt + dy, deck + 0.24), (x1, yt + dy, deck + 0.24)], MAT["rust"], flat=0.01, chart=False)
            # Wheels keep the head bright.
            g.sweep(b, [(0.028, 0.1705), (0.028, 0.1715), (-0.028, 0.1715), (-0.028, 0.1705)], [(x0, yt + dy, deck + 0.24), (x1, yt + dy, deck + 0.24)], MAT["aluminium_brushed"], flat=0.0001, chart=False, col=False, lods=(0, 1))
            n = int((x1 - x0) / 0.75)
            xs = x0 + (np.arange(n) + 0.5) * (x1 - x0) / n
            g.boxes(b, np.column_stack([xs, np.full(n, yt + dy), np.full(n, deck + 0.235)]), (0.09, 0.17, 0.016), GALV, 0, "b", lods=(0,), col=False, chart=False)
        # Third rail under its white cover board, on the walkway side.
        y3 = yt + sg * 1.32
        g.sweep(b, [(-0.05, 0), (0.05, 0), (0.05, 0.1), (-0.05, 0.1)], [(x0, y3, deck + 0.42), (x1, y3, deck + 0.42)], MAT["aluminium_brushed"], chart=False, lods=(0, 1))
        g.sweep(b, g.chamfer([(-0.11, 0.13), (0.11, 0.13), (0.11, 0.17), (-0.11, 0.17)], 0.008), [(x0, y3, deck + 0.42), (x1, y3, deck + 0.42)], MAT["plastic_white"], flat=0.01, chart=False, lods=(0, 1))
        xs = np.arange(x0 + 1.2, x1, 2.6)
        g.boxes(b, np.column_stack([xs, np.full(len(xs), y3 + sg * 0.09), np.full(len(xs), deck + 0.3)]), (0.05, 0.03, 0.3), GALV, 0, "tb", lods=(0,), col=False, chart=False)
        yr = y + sg * (half - 0.03)
        with b.element():
            # Open where people get on and off: along the platforms, and at the gate of every evacuation stair.
            gates = [n.poly.bounds for n in structures() if n.id in ("V2", "V4") or n.id[0] == "E" and sg * (n.poly.centroid.y - y) > 0]
            rail = shapely.LineString([(x0 + 0.1, 0), (x1 - 0.1, 0)]).difference(shapely.unary_union([shapely.box(q[0] + 0.1, -1, q[2] - 0.1, 1) for q in gates]))
            for part in shapely.get_parts(rail):
                g.railing(b, [(x, yr, top + 0.10) for x, _ in part.coords], 1.0, "flat", WHITE, spacing=1.625, plates=False)
    for x in cuts[1:-1]:
        zg = float(ground(x, y))
        with b.element():
            # Pier: an oval shaft that opens into a cradle for the girder, standing on a granite plinth.
            for z0, z1, w0, w1, d0, d1 in ((zg - 0.4, zg + 0.45, 1.05, 1.05, 0.8, 0.8), (zg + 0.45, under - 1.9, 0.85, 0.8, 0.62, 0.58), (under - 1.9, under - 0.12, 0.8, 1.75, 0.58, 0.95)):
                k = 28
                an = np.linspace(0, 2 * np.pi, k + 1)
                ca, sa = np.sign(np.cos(an)) * np.abs(np.cos(an)) ** 0.7, np.sign(np.sin(an)) * np.abs(np.sin(an)) ** 0.7
                steps = np.linspace(0, 1, 8 if w1 > 1 and z0 > zg + 1 else 2)
                ease = steps**2 * (3 - 2 * steps) if len(steps) > 2 else steps
                W, D, Z = w0 + (w1 - w0) * ease, d0 + (d1 - d0) * ease, z0 + (z1 - z0) * steps
                pts = np.stack([x + D[:, None] * sa, y + W[:, None] * ca, np.repeat(Z[:, None], k + 1, 1)], -1)
                du, dv = np.gradient(pts, axis=1), np.gradient(pts, axis=0)
                du[:, 0] = du[:, -1] = pts[:, 1] - pts[:, -2]
                nrm = g.unit(np.cross(dv, du))
                out = pts - (x, y, 0)
                nrm *= np.sign((nrm[..., :2] * out[..., :2]).sum(-1, keepdims=True))
                arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts[0], axis=0), axis=1))])
                T = np.stack(np.broadcast_arrays(arc[None], Z[:, None]), -1)
                i, j = np.meshgrid(np.arange(len(steps) - 1), np.arange(k), indexing="ij")
                q = (i * (k + 1) + j).ravel()
                F = np.concatenate([np.stack([q, q + 1, q + k + 2], 1), np.stack([q, q + k + 2, q + k + 1], 1)])
                m = MAT["granite_kerb"] if z0 < zg else P
                b.put(pts, nrm.reshape(-1, 3), T, F, m, (0, 1, 2), b.chart(arc[-1], z1 - z0), (T - (0, z0)))
                b.hit(pts, F, m)
                top_ring = pts[-1][:-1]
                cap = [(0, a, a + 1) for a in range(1, k - 1)]
                b.put(top_ring, (0, 0, 1), top_ring[:, :2], cap, m)
                b.hit(top_ring, cap, m)
            for dy in (-1.1, 1.1):  # bearings
                g.box(b, x - 0.25, y + dy - 0.25, under - 0.12, x + 0.25, y + dy + 0.25, under, MAT["rubber_floor"], 0.004, "tb", lods=(0, 1))
        for sg in (-1, 1):  # deck drain into a downpipe on the pier
            g.tube(b, [(x + 0.5, y + sg * 2.1, deck - 0.45), (x + 0.5, y + sg * 1.2, under - 0.9), (x + 0.2, y + sg * 0.86, under - 2.4), (x + 0.2, y + sg * 0.86, zg + 0.2)], 0.055, GALV, bend=0.2) if sg > 0 else None
    return b
