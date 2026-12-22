"""Ground surfaces: carriageways, pavements, kerbs, lanes. Polygons come from the plan; heights come from the terrain."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import box
from shapely.ops import unary_union

from geo import shapes as g
from geo.mesh import MAT, Builder

from . import fabric
from .plan import Building, ground

KERB = 0.12
#: Carriageways inside and around the slice: name -> (x0, y0, x1, y1). Everything else between buildings is paved.
ROADS = {
    "Avenida da Linha, south": (0, 329.6, 1000, 335.8),
    "Avenida da Linha, north": (0, 344.2, 1000, 350.4),
    "Rua dos Cordoeiros": (374.6, 70, 382.6, 329.6),
    "Rua do Sal": (0, 187.0, 1000, 194.6),
    "Rua do Telégrafo": (0, 450.0, 1000, 458.4),
    "Rua do Mirante": (0, 562.4, 1000, 571.4),
    "Rua do Cais": (0, 62.0, 1000, 75.0),
    "Rua da Alfândega": (193.0, 75.0, 201.0, 329.6),
    "Rua da Alfândega, north": (193.0, 350.4, 201.0, 692.0),
    "Rua dos Cordoeiros, north": (375.0, 450.0, 383.0, 692.0),
    "Rua do Estaleiro, north": (551.2, 350.4, 558.8, 692.0),
    "Avenida do Hospital": (745.4, 75.0, 756.6, 692.0),
    "Rua da Estação": (933.0, 75.0, 941.0, 692.0),
    "Rua da Cordoaria": (474, 264.0, 551.5, 268.0),
    "Rua do Estaleiro": (551.5, 75, 558.5, 329.6),
}
#: Lanes laid in one level from wall to wall, without a kerb.
SHARED = {
    "Travessa das Cordas": (424, 198, 427.5, 326),
    "Beco da Roupa": (386, 262, 468, 266),
    "Travessa do Tanoeiro": (468, 198, 473, 326),
}


def roads() -> list[tuple[str, shapely.Polygon]]:
    """Every carriageway of the district: the slice's own rectangles inside the frozen window, bent ribbons outside it."""
    out = [(n, box(*r).intersection(fabric.FROZEN) if not n.startswith("Avenida da Linha") else box(*r)) for n, r in ROADS.items()]
    return [(n, g) for n, g in out if g.area > 0] + [(n, g.difference(fabric.FROZEN)) for n, g in fabric.carriageways()]


def build_ground(name: str, region, buildings: list[Building], seed=1755, without=None, cell=6) -> Builder:
    b = Builder(name, seed, "ground")
    area = box(*region)
    if without is not None:
        area = area.difference(box(*without))
    plots = unary_union([x.poly for x in buildings] or [shapely.Polygon()])
    roads = unary_union([box(*r) for r in ROADS.values()]).intersection(area).difference(plots)
    shared = unary_union([box(*r) for r in SHARED.values()]).intersection(area).difference(plots).difference(roads)
    paved = area.difference(plots).difference(roads).difference(shared)
    with b.texels(0.6):
        for part in shapely.get_parts(roads):
            g.floor(b, part, MAT["asphalt"], lambda x, y: ground(x, y), cell=cell, band=0.5)
        for part in shapely.get_parts(paved):
            g.floor(b, part, MAT["calcada"], lambda x, y: ground(x, y) + KERB, cell=cell, band=0.4)
        for part in shapely.get_parts(shared):
            g.floor(b, part, MAT["calcada"], lambda x, y: ground(x, y) + KERB * 0.5, cell=4, band=0.4)
    # Every change of level has a stone edge that goes 0.3 m into the ground: a full kerb against paving, a flush one where
    # a lane laid in one level meets the road or a strip of paving. Without it a low eye looks in under the higher floor.
    inside = area.buffer(-0.05)
    walls = plots.boundary.buffer(0.05)
    kerbs(b, roads, roads.boundary.intersection(inside).difference(shared.buffer(0.05)), KERB)
    kerbs(b, roads, roads.boundary.intersection(shared.boundary.buffer(0.02)).intersection(inside).difference(walls), KERB * 0.5, 0.12)
    kerbs(b, shared, shared.boundary.intersection(paved.boundary.buffer(0.02)).intersection(inside).difference(walls), KERB, 0.12)
    return b


def kerbs(b: Builder, low, edge, top, width=0.2):
    """Granite kerbs along `edge` with their face toward the area `low`. They dip with the street."""
    kerb = g.chamfer([(-width, -0.3), (0, -0.3), (0, top), (-width, top)], 0.015)
    if edge.is_empty:
        return
    for line in shapely.get_parts(shapely.line_merge(edge) if edge.geom_type != "LineString" else edge):
        pts = np.asarray(shapely.segmentize(line, 12).coords)
        if len(pts) < 2 or line.length < 0.1:
            continue
        mid = pts[:2].mean(0)
        d = pts[1] - pts[0]
        right = mid + np.array([d[1], -d[0]]) / np.linalg.norm(d) * 0.1
        if not low.covers(shapely.Point(right)):  # the lower side lies on the right of travel
            pts = pts[::-1]
        g.sweep(b, kerb, np.column_stack([pts, ground(pts[:, 0], pts[:, 1])]), MAT["granite_kerb"])


GROUND_TILE = 160.0


def ground_tiles() -> dict[str, tuple[float, float, float, float]]:
    """One chunk of ground per 160 m, so that a change under one block does not light the whole town again."""
    return {f"ground_{i}{j}": (i * GROUND_TILE, j * GROUND_TILE, min((i + 1) * GROUND_TILE, 1000.0), min((j + 1) * GROUND_TILE, 700.0)) for i in range(7) for j in range(5)}


def build_town_ground(name: str, buildings: list[Building], yards, without) -> Builder:
    """One tile of the ground outside the slice: bent carriageways with kerbs, lanes laid from wall to wall, squares, yards."""
    tile = box(*ground_tiles()[name])
    b = Builder(name, 1755, "ground")
    b.far = True
    area = box(0, 0, 1000, 700).difference(box(*without))
    plots = unary_union([x.poly for x in buildings])
    courts = unary_union([x.court for x in buildings if x.court] or [shapely.Polygon()])
    open_ = area.difference(plots).union(courts)
    asphalt = unary_union([p for p in shapely.get_parts(unary_union([p for _, p in roads()]).intersection(open_)) if p.geom_type == "Polygon"])
    narrow = unary_union([fabric._ribbon(p, w) for p, w in fabric.LANES.values()]).difference(asphalt)
    squares = unary_union(list(fabric.SQUARES.values())).difference(asphalt)
    green = unary_union([y for i, y in enumerate(yards) if i % 3 == 0] or [shapely.Polygon()]).intersection(open_).buffer(-0.5)
    paved = open_.difference(asphalt).difference(green)
    lift = {MAT["asphalt"]: 0.0, MAT["calcada"]: KERB, MAT["soil"]: KERB + 0.05}
    for shape, mat in ((asphalt, MAT["asphalt"]), (paved.difference(unary_union([narrow, squares])), MAT["calcada"]), (narrow.intersection(paved), MAT["calcada"]), (squares.intersection(paved), MAT["calcada"]), (green, MAT["soil"])):
        for part in shapely.get_parts(shape.intersection(tile)):
            if part.geom_type == "Polygon" and part.area > 0.05:
                g.floor(b, part, mat, lambda x, y, d=lift[mat]: ground(x, y) + d, cell=30, band=0)
    kerb = [(-0.2, -0.2), (0, -0.2), (0, KERB), (-0.2, KERB)]
    for line in shapely.get_parts(shapely.line_merge(asphalt.boundary.intersection(area.buffer(-0.05)).intersection(tile))):
        pts = np.asarray(shapely.simplify(line, 0.05).coords)
        if len(pts) < 2 or line.length < 1:
            continue
        d = pts[1] - pts[0]
        right = pts[:2].mean(0) + np.array([d[1], -d[0]]) / np.linalg.norm(d) * 0.1
        if not asphalt.covers(shapely.Point(right)):
            pts = pts[::-1]
        g.sweep(b, kerb, np.column_stack([pts, ground(pts[:, 0], pts[:, 1])]), MAT["granite_kerb"], chart=False)
    return b
