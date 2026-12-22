"""Places the introduction films (docs/story/script.md, shots 2 and 3), built into the houses that stand there.

A scene gets its house before the generic front does, so its openings win. It returns what has to happen once the walls stand.
"""
from __future__ import annotations

import numpy as np
from shapely.geometry import LineString, Point

from geo import shapes as g
from geo.mesh import MAT

from . import kit
from .house import House
from .kit import ALU, DARK, STONE, UP

RUBBER, BOARD, TERRAZZO = MAT["rubber_floor"], MAT["plasterboard"], MAT["terrazzo"]


def _front(h: House, at) -> kit.Face:
    """The street wall nearest to a point."""
    return min((f for f in h.faces if f.street and f.len > 4), key=lambda f: Point(at).distance(_line(f)))


def _line(f):
    return LineString([f.p[:2], f.q[:2]])


def amoras(h: House):
    """No. 14, Travessa das Amoras: a stair door on a small square, one step, a mat, a bell panel. The door opens on its chain."""
    b, f = h.b, _front(h, (654.0, 499.4))
    s, z = f.len * 0.5, f.base + 0.27
    if not f.opening(s, z, 0.95, 2.12, "void", 0.3, sill=False):
        raise ValueError("no room for the door of Amoras 14")
    s = (f.holes[-1][0] + f.holes[-1][2]) / 2

    def after():
        kit.back_room(b, f, s, 1.7, 4.4, z, 2.6, wall=BOARD, floor=TERRAZZO, things=(("meter_box", -0.84, 2.0, 90),))
        with b.element():
            f.block(s - 0.8, s + 0.8, f.base - 0.1, z, 0.0, 0.36, STONE, 0.012, "kb")
            for a, c, lo, hi in ((s - 0.66, s - 0.475, z, z + 2.3), (s + 0.475, s + 0.66, z, z + 2.3), (s - 0.66, s + 0.66, z + 2.12, z + 2.32)):
                f.block(a, c, lo, hi, 0.0, 0.03, STONE, 0.006, "k")
        f.block(s - 0.32, s + 0.32, z, z + 0.012, 0.04, 0.33, RUBBER, 0.002, "b", chart=False, col=False)
        f.block(s + 0.78, s + 0.9, z + 1.18, z + 1.52, 0, 0.018, ALU, 0.003, "k", lods=(0, 1), chart=False)  # bell panel, two by five
        k = np.arange(10)
        f.blocks(s + 0.8 + (k % 2) * 0.045, s + 0.82 + (k % 2) * 0.045, z + 1.22 + (k // 2) * 0.042, z + 1.238 + (k // 2) * 0.042, 0.018, 0.022, DARK, 0, "k", lods=(0,), chart=False, col=False)
        f.prop("lamp_bulkhead", s, z + 2.5)
        b.decal("number_14", f.pt(s - 0.86, z + 1.9, 0.004), f.n, UP, (0.14, 0.12))
        b.decal("street_rua_das_amoras", f.pt(s - 3.4, z + 2.7, 0.004), f.n, UP, (0.62, 0.36))
        b.decal("paper_notice", f.pt(s + 0.84, z + 0.98, 0.004), f.n, UP, (0.21, 0.297))
        hinge = f.pt(s - 0.475, z, -0.24)
        b.fact("doors", "street", pos=f.pt(s, z, 0.0), toward=f.n, hinge=hinge, prop="door_street", width=0.95, height=2.1)
        b.fact("places", "amoras_door", pos=f.pt(s, z, 0.0), toward=f.n)
        for i, name in enumerate(("pot_geranium", "bike")):
            f.prop(name, s - 2.2 - i * 2.0, f.base + 0.08, 0.35 if i else 0.25)

    return after


def cisterna(h: House):
    """Largo da Cisterna: a cafe under two awnings, four tables, a parasol. One table has a phone, and nobody to call."""
    b, f = h.b, _front(h, (604.0, 209.0))
    z = f.base + 0.1
    mid = f.len * 0.5
    spots = []
    for a in (-3.4, 0.0, 3.4):
        if f.opening(mid + a, z + (0.02 if a == 0 else 0.55), 2.3, 2.7 if a == 0 else 2.15, "shop", 0.22, sill=a != 0, frame=DARK):
            spots.append(mid + a)
    if len(spots) < 2:
        raise ValueError("no room for the cafe front")

    def after():
        for a, c in ((mid - 4.8, mid - 0.15), (mid + 0.15, mid + 4.8)):
            f.awning(a, c, z + 3.15, 1.7, 0.6, tone=0.02)
        b.decal("shop_tasca_do_sal", f.pt(mid, z + 3.5, 0.02), f.n, UP, (2.4, 0.42))
        b.decal("street_largo_da_cisterna", f.pt(mid + 6.0, z + 2.9, 0.004), f.n, UP, (0.62, 0.36))
        rng = np.random.default_rng(2)
        first = None
        for i, (s, out) in enumerate(((mid - 3.0, 1.9), (mid + 1.2, 2.3), (mid + 4.0, 1.8), (mid - 0.6, 4.6))):
            f.prop("table_round", s, z, out)
            first = first or (s, out)
            for a in np.array([0.5, 2.7, 4.6]) + rng.normal() * 0.4:
                p = f.pt(s + 0.72 * np.cos(a), z, out + 0.72 * np.sin(a))
                b.prop("chair_wood", *p, yaw=float(np.degrees(a) + np.degrees(np.arctan2(f.d[1], f.d[0])) + 90 + rng.normal() * 14))
        f.prop("parasol_open", mid - 0.6, z, 5.4)
        f.prop("a_board", mid + 5.6, z, 1.2, yaw=20)
        for s in (mid - 5.4, mid + 5.4):
            f.prop("pot_lemon", s, z, 0.6)
        b.fact("places", "cisterna_table", pos=f.pt(first[0], z + 0.74, first[1]), toward=f.n)

    return after


FRONTS = {"Q24.2d": amoras, "Q17.2b": cisterna}


def roofs(h: House):
    """Viewpoints on roofs, once those stand."""
    if h.r.id == "Q17.4a":  # the garage opposite the cafe, nine metres over the square
        p = min((f for f in h.faces if f.street), key=lambda f: Point(606.0, 209.0).distance(_line(f)))
        s = p.len / 2
        h.b.fact("places", "cisterna_high", pos=p.pt(s, h.r.top, -0.5), toward=p.n)

