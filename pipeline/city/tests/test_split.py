"""A big chunk is cut in parts that together are the same surface, at every level."""
import numpy as np
import pytest

from city import build
from geo import shapes as g
from geo.mesh import MAT, Builder


def area(b, lod):
    a = b.lods[lod].arrays()
    p = a[1][a[0]].astype(float)
    return np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2


@pytest.fixture
def big(monkeypatch):
    monkeypatch.setattr(build, "BIGGEST", 120)
    b = Builder("house")
    for i in range(9):
        g.box(b, i * 3.0, 0, 0, i * 3.0 + 2.9, 4.0, 3.0, MAT["render_white"], 0.02)
        b.prop("yagi", i * 3.0 + 1, 2, 3)
        b.fact("doors", "roof", pos=(i * 3.0, 0.0, 0.0), toward=(0, 1, 0))
    b.pack()
    return b


def test_parts_are_small_and_lose_nothing(big):
    parts = build.split(big)
    assert len(parts) > 2 and len({p.name for p in parts}) == len(parts)
    assert all(p.tris(0) <= 120 for p in parts)
    for lod in range(3):
        assert sum(area(p, lod) for p in parts if p.lods[lod].parts) == pytest.approx(area(big, lod), rel=1e-5)
    assert sum(len(p.instances) for p in parts) == 9 and sum(len(p.facts) for p in parts) == 9
    assert sum(len(q[0]) for p in parts for q in p.col.parts) == sum(len(q[0]) for q in big.col.parts)


def test_a_cut_stays_on_its_side(big):
    spans = sorted((x.min(), x.max()) for x in (p.finest().arrays()[1][:, 0] for p in build.split(big)))
    assert all(b[0] >= a[1] - 1e-4 for a, b in zip(spans, spans[1:]))


def test_charts_are_renumbered(big):
    for p in build.split(big):
        for layer in p.lods:
            if layer.parts:
                assert layer.arrays()[5].max() < len(p.charts)
