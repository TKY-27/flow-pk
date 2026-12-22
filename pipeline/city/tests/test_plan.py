"""The master plan holds together: plots, heights, and enough humanly possible lines. Run: uv run python -m pytest city"""
from pathlib import Path

import numpy as np
import pytest
from shapely import wkt
from shapely.geometry import Point
from shapely.ops import unary_union

from city import fabric, plan, streets, traverse

BUILDINGS = plan.load()
NODES = traverse.nodes()
EDGES = traverse.edges(NODES)


def test_plots_do_not_overlap_each_other_or_the_carriageways():
    by = {b.id: b for b in BUILDINGS}
    for a in BUILDINGS:
        for n in a.neighbours:
            assert a.poly.intersection(by[n].poly).area < 0.2, (a.id, n)
        for name, road in streets.roads():
            assert a.poly.intersection(road).area < 0.05, (a.id, name)


def test_every_plot_is_one_solid_outline_worth_building_on():
    for b in BUILDINGS:
        assert b.poly.geom_type == "Polygon" and b.poly.is_valid and b.poly.area > 40, b.id
        for poly, z, what in b.regions():
            assert poly.geom_type == "Polygon" and poly.area > 12, (b.id, what)
        assert b.address and b.use and b.floors >= 1 and 1700 < b.year <= 2026, b.id


def test_every_stair_core_stands_inside_its_building():
    for b in BUILDINGS:
        assert b.poly.buffer(0.5).contains(Point(b.core)), b.id


def test_plots_inside_the_finished_slice_window_have_not_moved():
    """The slice, its ground and its baked light were built against these outlines."""
    window = unary_union([b.poly for b in BUILDINGS]).intersection(fabric.FROZEN)
    assert window.symmetric_difference(wkt.loads((Path(__file__).parent / "frozen_plots.wkt").read_text())).area < 0.01


def test_the_quarter_is_not_a_grid():
    """Most house fronts outside the slice leave the compass directions, and plots have the grain of the slice."""
    town = [b for b in BUILDINGS if not plan.in_slice(b) and b.id not in fabric.ANCHORS]
    turned = 0
    for b in town:
        c = np.asarray(b.poly.exterior.coords)
        d = np.diff(c, axis=0)
        L = np.hypot(*d.T)
        a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
        turned += L[np.minimum(a, 90 - a) > 1.0].sum() / L.sum() > 0.5
    assert turned / len(town) > 0.6
    assert 250 < np.median([b.poly.area for b in town]) < 650


def test_parts_lie_on_their_plot_below_the_main_roof_and_apart():
    for b in BUILDINGS:
        for i, p in enumerate(b.parts):
            assert p.poly.within(b.poly.buffer(1e-3)) and 0 < p.k < b.floors, b.id
            assert all(p.poly.intersection(q.poly).area < 0.05 for q in b.parts[i + 1:]), b.id


def test_bridges_span_open_air():
    """A bridge may touch the two houses it joins and nothing else."""
    for s in traverse.structures():
        if s.id[0] not in "AB":
            continue
        hit = [b.id for b in BUILDINGS if b.poly.intersection(s.poly).area > 2.0 and s.hi < b.top + 2.5]
        assert not hit, (s.id, s.name, hit)
        assert max(s.poly.bounds[2] - s.poly.bounds[0], s.poly.bounds[3] - s.poly.bounds[1]) < 45, s.id


@pytest.mark.parametrize("gap,dz,verb", [(5.2, 0, "arm jump"), (4.5, 0, "jump"), (6.5, 0, None), (0, 3.4, "climb"), (0, 3.8, None), (0, -3.3, "drop"), (0, -6.5, None), (4, 2.5, None)])
def test_moves_stay_within_a_strong_human(gap, dz, verb):
    m = traverse.move(gap, dz)
    assert (m[0] if m else None) == verb


@pytest.mark.parametrize("start,goal", [(a, b) for a, b, _ in traverse.LEGS])
def test_three_independent_rooftop_lines_on_every_leg(start, goal):
    assert traverse.independent_lines(NODES, EDGES, start, goal)[0] >= 3
    off_deck = {a.id for a in NODES if a.id.startswith("V1")}
    assert traverse.independent_lines(NODES, EDGES, start, goal, off_deck)[0] >= 2
