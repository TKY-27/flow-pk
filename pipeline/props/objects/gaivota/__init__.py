"""The rescue helicopter. `shape` holds proportions, `hull` the outside, `cabin` the inside, `rotor` what turns, `livery` the paint."""
from __future__ import annotations

from ...kit import mesh
from ...kit.mesh import Model
from . import cabin, hull, livery, rotor, shape


def points():
    """Where bodies touch her, in runtime axes (x right, y up, z aft)."""
    x, r = shape.SKID_X, shape.SKID_R
    p = dict(floor_min=[-.70, shape.FLOOR, -shape.DOOR_Y[1]], floor_max=[.70, shape.FLOOR, .95], door_min=[0, *shape.DOOR_Z[:1], -shape.DOOR_Y[1]], door_max=[0, shape.DOOR_Z[1], -shape.DOOR_Y[0]])
    for sg, s in ((1, "r"), (-1, "l")):
        edge = float(cabin.wall_x([.3], [shape.FLOOR + .015], 0)[0])
        p |= {f"skid_front_{s}": [sg * x, 2 * r, -1.30], f"skid_rear_{s}": [sg * x, 2 * r, 1.45], f"step_{s}": [sg * 1.0, .237, -.06], f"sill_{s}": [sg * edge, .677, -.30],
              f"sill_front_{s}": [sg * edge, .677, -1.0], f"sill_rear_{s}": [sg * edge, .677, .42], f"rail_{s}": [sg * float(cabin.wall_x([.25], [1.875])[0] - .055), 1.865, -.25]}
    return p


def gaivota():
    m = Model("gaivota")
    mesh.coarse[0] = 2.6
    hull.build(m)
    livery.stamps(m)
    m.paints = livery.paints()
    m.atlases = dict(gaivota=dict(res=4096, reach=.6, edge_scale=2.5, rays=6, pad=4), gaivota_in=dict(res=4096, reach=1.1, edge_scale=2.0, rays=8, pad=4))
    m.errors = (.002, .007, .025)
    cabin.build(m)
    rotor.build(m)
    m.extras = dict(lod=[14, 45, 140], points=points())
    return m
