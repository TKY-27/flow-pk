"""Every flight of stairs in the city can be walked: floor under the body all the way and on to the landing."""
import numpy as np
import pytest

from city import build, routes
from geo import shapes as g
from geo.export import collision_arrays
from geo.mesh import MAT, Builder
from geo.weather import Rays

STEEL = MAT["galvanised"]


def rays(chunks):
    c = [collision_arrays(b) for b in chunks if b.col.parts and b.kind != "backdrop"]
    return Rays(np.concatenate([P[F.astype(np.int64)] for P, F, _ in c]))


@pytest.mark.parametrize("late, hole", [(0.0, 0.0), (0.28, 0.28)])
def test_a_landing_that_begins_a_tread_late_is_a_hole(late, hole):
    b = Builder("x")
    g.box(b, -2, -1, -0.2, 0, 2, 0, STEEL)
    g.stairs(b, 8, 0.18, 0.28, 1.0, STEEL)
    g.box(b, 7 * 0.28 + late, -1, 1.24, 4, 2, 1.44, STEEL)
    found, step = routes.gaps(rays([b]), *b.flights[0])
    assert found == pytest.approx(hole, abs=0.03) and step < 0.25


def test_every_flight_of_the_city_reaches_its_landing():
    chunks, *_ = build.assemble()
    r = rays(chunks)
    flights = [(b.name, *f) for b in chunks for f in b.flights]
    assert len(flights) > 300
    bad = [(name, np.round(foot, 1).tolist(), np.round(head, 1).tolist(), *np.round(routes.gaps(r, foot, head, *rest), 2)) for name, foot, head, *rest in flights]
    assert not [f for f in bad if f[3] > 0.05 or f[4] > 0.25]
