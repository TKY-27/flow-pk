"""Repairs on a terrace sit on its slabs, however the paving was turned."""
import numpy as np
import shapely

from city import marks
from geo import shapes as g
from geo.mesh import MAT, Builder


def test_replaced_slabs_lie_on_the_grid():
    b = Builder("terrace")
    area = shapely.Polygon([(10, 5), (30, 9), (27, 24), (7, 20)])
    g.floor(b, area, MAT["paver_roof"], 20.0, cell=2.0)
    turn, offset = marks.slab_grid(b, area, 20.0)
    assert np.allclose(turn @ turn.T, np.eye(2), atol=1e-3)
    marks.old_slabs(b, area, 20.0, 1.0)
    new = [d for d in b.decals if d["name"].startswith("patch_membrane")]
    assert len(new) > 2
    for d in new:
        assert area.contains(shapely.Point(d["pos"][:2]))
        assert np.allclose((turn @ d["pos"][:2] + offset) % marks.SLAB, marks.SLAB / 2, atol=2e-3)
