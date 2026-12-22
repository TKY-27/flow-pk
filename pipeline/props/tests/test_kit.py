"""The parts of the props kit whose failure is hard to see: meshing, charts, packing and the tangent frame shared with the shader."""
import numpy as np
import pytest

from props.kit import atlas, sdf
from props.kit.mesh import cross2, solid, unit


@pytest.fixture(scope="module")
def part():
    shape = sdf.cut(sdf.box((0, 0, 0), (60, 40, 20), 2), sdf.cyl((10, 0, -30), (10, 0, 30), 8, .3), r=.6)
    return solid(shape, (-31, -21, -11), (31, 21, 11), "x", h=.8, error=.08)


def test_solid_stays_on_its_shape_and_is_closed(part):
    c = part.V[part.F].mean(1) * 1000
    assert np.abs(sdf.evaluate(part.shape, c)).max() < .4
    # Charts split vertices, so weld by place before counting edges.
    _, w = np.unique(np.round(part.V * 1e7).astype(np.int64), axis=0, return_inverse=True)
    F = w.ravel()[part.F]
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    _, n = np.unique(e, axis=0, return_counts=True)
    assert (n == 2).mean() > .999
    volume = np.einsum("ij,ij->i", part.V[part.F[:, 0]], np.cross(part.V[part.F[:, 1]], part.V[part.F[:, 2]])).sum() / 6 * 1e9
    assert volume == pytest.approx(60 * 40 * 20 - np.pi * 64 * 20, rel=.02)


def test_charts_keep_scale_and_do_not_overlap(part):
    t, u = part.V[part.F], part.UV[part.F]
    real = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    flat = np.abs(cross2(u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]))
    assert flat.sum() / real.sum() == pytest.approx(1, abs=.12)
    [(vm, F, uv)], tpm = atlas.pack([part], 512)
    assert uv.min() >= 0 and uv.max() <= 512
    assert atlas._overlap(uv, F, 512) < 60


def test_tangent_frame_returns_the_normal_it_was_given(part):
    rng = np.random.default_rng(0)
    N = unit(part.N)
    e = atlas.tangent_frames(part.V, N, part.UV, part.F)
    n = unit(N[part.F].mean(1))
    T, B = atlas.frame_at(n, *e)
    want = unit(n + rng.normal(0, .25, n.shape))
    M = np.stack([T, B, n], -1)
    ok = np.abs(np.linalg.det(M)) > .05
    ts = unit(np.linalg.solve(M[ok], want[ok][..., None])[..., 0])
    back = unit(T[ok] * ts[:, :1] + B[ok] * ts[:, 1:2] + n[ok] * np.sqrt(np.clip(1 - (ts[:, :2] ** 2).sum(1), 0, 1))[:, None])
    assert (back * want[ok]).sum(1).min() > .999


def test_a_shape_outside_its_box_is_refused():
    with pytest.raises(ValueError):
        sdf.surface(lambda p: p[:, 2], (-5, -5, -5), (5, 5, 5), 1.0)


def test_shortened_mesh_stays_closed_and_keeps_its_volume():
    shape = sdf.box((0, 0, 0), (400, 40, 20), 2)
    p = solid(shape, (-201, -21, -11), (201, 21, 11), "x", h=2, error=.2, span=.05)
    e = np.concatenate([p.F[:, [0, 1]], p.F[:, [1, 2]], p.F[:, [2, 0]]])
    assert np.linalg.norm(p.V[e[:, 0]] - p.V[e[:, 1]], axis=1).max() <= .0501
    volume = np.einsum("ij,ij->i", p.V[p.F[:, 0]], np.cross(p.V[p.F[:, 1]], p.V[p.F[:, 2]])).sum() / 6 * 1e9
    assert volume == pytest.approx(400 * 40 * 20, rel=.01)
