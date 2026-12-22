"""Ground surfaces: carriageways, pavements, kerbs, lanes. Polygons come from the plan; heights come from the terrain."""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import box
from shapely.ops import unary_union

from geo import shapes as g
from geo.mesh import MAT, Builder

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
    # Granite kerbs follow the carriageway and dip with the street.
    kerb = g.chamfer([(-0.2, -0.3), (0, -0.3), (0, KERB), (-0.2, KERB)], 0.015)
    edge = roads.boundary.intersection(area.buffer(-0.05)).difference(shared.buffer(0.05))
    for line in shapely.get_parts(shapely.line_merge(edge) if edge.geom_type != "LineString" else edge):
        pts = np.asarray(shapely.segmentize(line, 12).coords)
        if len(pts) < 2:
            continue
        mid = pts[:2].mean(0)
        d = pts[1] - pts[0]
        right = mid + np.array([d[1], -d[0]]) / np.linalg.norm(d) * 0.1
        if not roads.covers(shapely.Point(right)):  # the road lies on the right of travel
            pts = pts[::-1]
        g.sweep(b, kerb, np.column_stack([pts, ground(pts[:, 0], pts[:, 1])]), MAT["granite_kerb"])
    return b
