"""What stands on a line can be passed by the body in src/sim: vaults of 0.4 to 1.42 m, up to 2.3 m deep, or 1.32 m of room to duck."""
import numpy as np
import pytest

from city import flow
from geo.export import collision_arrays
from geo.mesh import Builder
from geo.weather import Rays


@pytest.mark.parametrize("make", {*flow.HOMES, *flow.WORK, flow.works_barrier, flow.cabinet, flow.buttress})
def test_the_plain_way_suits_the_body(make):
    b = Builder("t")
    make(b, 3.0, 3.0, True, np.random.default_rng(1))
    P, F, _ = collision_arrays(b)
    rays = Rays(P[F.astype(np.int64)])
    x = np.arange(-3, 3, 0.05)
    o = np.column_stack([x, 0 * x + 0.35, 0 * x])
    up = rays.distance(o + (0, 0, 0.02), np.tile([0, 0, 1.0], (len(x), 1)), 5.0)
    top = 4.0 - rays.distance(o + (0, 0, 4.0), np.tile([0, 0, -1.0], (len(x), 1)), 9.0)
    solid = top > 0.05
    assert solid.any()
    duck = up[solid].min() > 1.32
    vault = 0.4 < top[solid].max() <= 1.42 and np.ptp(x[solid]) <= 2.3
    assert duck or vault, (up[solid].min(), top[solid].max(), np.ptp(x[solid]))


@pytest.mark.parametrize("length, start, stop, met", [(80.0, True, True, []), (80.0, False, False, []), (50.0, True, True, [20.0]), (12.0, True, True, []), (31.0, False, True, [])])
def test_no_stretch_is_long(length, start, stop, met):
    new = flow._gaps(length, start, stop, met)
    assert all(flow.ROOM <= s <= length - flow.ROOM for s in new)
    marks = sorted([0.0, *new, *met, length])
    assert max(np.diff(marks)) <= flow.LIMIT
