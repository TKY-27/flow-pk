"""The master plan holds together: plots, heights, and enough humanly possible lines. Run: uv run python -m pytest city"""
import pytest
from shapely.geometry import box

from city import plan, streets, traverse

BUILDINGS = plan.load()
NODES = traverse.nodes()
EDGES = traverse.edges(NODES)


def test_plots_do_not_overlap_each_other_or_the_carriageways():
    for i, a in enumerate(BUILDINGS):
        for b in BUILDINGS[i + 1:]:
            assert a.poly.intersection(b.poly).area < 0.01, (a.id, b.id)
        for name, r in streets.ROADS.items():
            assert a.poly.intersection(box(*r)).area < 0.01, (a.id, name)


def test_every_stair_core_stands_inside_its_building():
    for b in BUILDINGS:
        x0, y0, x1, y1 = b.rect
        assert x0 <= b.core[0] <= x1 and y0 <= b.core[1] <= y1, b.id


def test_parts_lie_on_their_plot_below_the_main_roof_and_apart():
    for b in BUILDINGS:
        for i, p in enumerate(b.parts):
            assert p.poly.within(b.poly.buffer(1e-6)) and 0 < p.k < b.floors, b.id
            assert all(p.poly.intersection(q.poly).area < 0.01 for q in b.parts[i + 1:]), b.id


@pytest.mark.parametrize("gap,dz,verb", [(5.2, 0, "arm jump"), (4.5, 0, "jump"), (6.5, 0, None), (0, 3.4, "climb"), (0, 3.8, None), (0, -3.3, "drop"), (0, -6.5, None), (4, 2.5, None)])
def test_moves_stay_within_a_strong_human(gap, dz, verb):
    m = traverse.move(gap, dz)
    assert (m[0] if m else None) == verb


@pytest.mark.parametrize("start,goal", [(a, b) for a, b, _ in traverse.LEGS])
def test_three_independent_rooftop_lines_on_every_leg(start, goal):
    assert traverse.independent_lines(NODES, EDGES, start, goal)[0] >= 3
    off_deck = {a.id for a in NODES if a.id.startswith("V1")}
    assert traverse.independent_lines(NODES, EDGES, start, goal, off_deck)[0] >= 2
