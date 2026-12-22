"""Invariants of the mesh kernel. Run from pipeline/: uv run python -m pytest geo"""
import struct

import numpy as np
import pytest
from shapely.geometry import Polygon

from geo import check
from geo import shapes as g
from geo.export import PAGE, chart_uv, keep_places, pack_charts, reach, runtime, write_chunk
from geo.mesh import MAT, Builder
from geo.weather import Rays

WHITE, STEEL = MAT["render_white"], MAT["galvanised"]
HOLES = [(1.0, 0.9, 2.2, 2.4, 0.2), (3.4, 0.0, 4.4, 2.2, 0.12), (5.0, 0.9, 6.2, 2.4, 0.2)]


def build(f):
    b = Builder("t")
    f(b)
    return b


SHAPES = {
    "box": lambda b: g.box(b, 0, 0, 0, 2, 1, 0.6, WHITE, 0.02),
    "thin beam": lambda b: g.beam(b, (0, 0, 0), (2, 1, 0.5), 0.1, 0.05, STEEL),
    "wall": lambda b: g.wall(b, (0, 0), (7, 0), 0, 3, WHITE, HOLES),
    "slab": lambda b: g.slab(b, Polygon([(0, 0), (6, 0), (6, 2), (3, 2), (3, 5), (0, 5)], [[(1, 1), (1, 2), (2, 2), (2, 1)]]), 0, 0.3, WHITE),
    "coping": lambda b: g.sweep(b, g.chamfer([(-0.2, 0), (0.05, 0), (0.05, 0.06), (-0.2, 0.09)], 0.008), [(0, 0, 1), (4, 0, 1), (4, 3, 1), (0, 3, 1)], WHITE, closed=True),
    "pipe": lambda b: g.tube(b, [(0, 0, 0), (0, 0, 2), (1.5, 0, 2), (1.5, 1.5, 2)], 0.1, STEEL, bend=0.2),
    "tank": lambda b: g.lathe(b, [(0, 0), (0.6, 0), (0.6, 1.2), (0.55, 1.25), (0, 1.35)], WHITE),
    "stairs": lambda b: g.stairs(b, 9, 0.17, 0.28, 1.2, WHITE),
    "frame": lambda b: g.ring_frame(b, (0, 0, 0), (1, 0, 0), 1.2, 1.5, [(0, -0.06), (0, 0), (0.09, 0), (0.09, -0.04)], WHITE, col=True),
    "duct": lambda b: g.duct(b, [(0, 0, 0.5), (3, 0, 0.5), (3, 2, 0.5)], 0.6, 0.4, foot=0),
}
CLOSED = ("box", "thin beam", "slab", "coping", "pipe", "tank")


@pytest.mark.parametrize("name", SHAPES)
def test_normals_agree_with_winding_and_have_unit_length(name):
    b = build(SHAPES[name])
    assert b.lods[0].parts
    for layer in (l for l in b.lods if l.parts):
        F, P, N = layer.arrays()[:3]
        face = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        assert (np.einsum("ij,ij->i", face, N[F].sum(1)) >= -1e-9).all()
        assert np.allclose(np.linalg.norm(N, axis=1), 1, atol=1e-3)


@pytest.mark.parametrize("name", CLOSED)
def test_solids_are_watertight_and_face_outward(name):
    b = build(SHAPES[name])
    F, P = b.lods[0].arrays()[:2]
    assert check.open_edges(P, F) == 0
    p = P[F].astype(float)
    assert np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() > 0


@pytest.mark.parametrize("name", SHAPES)
def test_texture_scale_is_metric(name):
    hi, lo, area, _ = check.uv_stretch(build(SHAPES[name]))
    good = (hi < 1.12) & (lo > 0.88)
    # Bends stretch on the outside and squeeze on the inside, as the sheet metal does.
    assert area[good].sum() / area.sum() > (0.8 if name == "pipe" else 0.97)


@pytest.mark.parametrize("name", [s for s in SHAPES if s not in ("thin beam", "frame")])
def test_lightmap_charts_do_not_overlap(name):
    twice, once, _ = check.chart_overlap(build(SHAPES[name]), texels=40)
    assert once > 0 and twice == 0


@pytest.mark.parametrize("name", SHAPES)
def test_collision_stays_within_3cm_of_the_picture(name):
    gap = check.collision_gap(build(SHAPES[name]), 4000)
    assert (gap < 0.03).mean() > 0.995


def test_wall_openings_are_open_and_have_reveals():
    b = build(SHAPES["wall"])
    F, P = b.lods[0].arrays()[:2]
    r = Rays(P[F])
    o = np.array([[1.6, -1, 1.6], [2.8, -1, 1.6], [1.6, 0.1, 1.6]])
    d = np.array([[0, 1, 0], [0, 1, 0], [-1, 0, 0]], float)
    t = r.distance(o, d, 9)
    assert t[0] == 9 and t[1] == pytest.approx(1, abs=1e-3) and t[2] == pytest.approx(0.6, abs=1e-3)


def test_wall_faces_right_of_travel():
    F, P, N = build(lambda b: g.wall(b, (0, 0), (4, 0), 0, 3, WHITE)).lods[0].arrays()[:3]
    assert np.allclose(N, (0, -1, 0))


@pytest.mark.parametrize("name", ["box", "wall", "slab", "tank"])
def test_lods_keep_the_silhouette(name):
    b = build(SHAPES[name])
    axes = [0, 2] if name == "wall" else [0, 1, 2]  # reveals recede behind the wall plane and are gone at LOD2
    boxes = [(l.arrays()[1].min(0)[axes], l.arrays()[1].max(0)[axes]) for l in b.lods if l.parts]
    assert len(boxes) == 3
    for lo, hi in boxes[1:]:
        assert np.allclose(lo, boxes[0][0], atol=0.045) and np.allclose(hi, boxes[0][1], atol=0.045)


@pytest.mark.parametrize("depth", [0.101, 0.13, 0.26])
def test_thin_faces_cover_texel_centres(depth):
    """A sill or slab edge under two texels deep must still own light. Texel centres may not lie on its border."""
    b = build(lambda b: g.quad(b, [(0, 0, 1), (1.3, 0, 1), (1.3, depth, 1), (0, depth, 1)], WHITE))
    place, _ = pack_charts(b.charts)
    a = b.lods[0].arrays()
    uv = chart_uv(a[5], a[4].astype(float), place, np.zeros(2)) * 2048
    lo, hi = uv.min(0), uv.max(0)
    for axis in (0, 1):
        centres = np.arange(np.floor(lo[axis]), np.ceil(hi[axis])) + 0.5
        inside = (centres > lo[axis] + 0.01) & (centres < hi[axis] - 0.01)
        assert inside.any(), (axis, lo, hi)


def test_lods_share_lightmap_charts():
    b = build(SHAPES["wall"])
    place, _ = pack_charts(b.charts)
    seen = []
    for layer in b.lods[:2]:
        _, P, N, _, L, C = layer.arrays()[:6]
        uv = chart_uv(C, L, place, np.zeros(2))
        front = np.abs(N[:, 1] + 1) < 1e-6
        k = front & (np.linalg.norm(P - (7, 0, 3), axis=1) < 1e-4)
        seen.append(uv[k][0])
    assert np.allclose(seen[0], seen[1])


def test_stairs_have_even_risers_a_body_can_climb():
    b = build(SHAPES["stairs"])
    c = check.collision_arrays(b)
    r = Rays(c[0][c[1].astype(int)])
    x = np.arange(0.14, 8 * 0.28, 0.28)
    z = 5 - r.distance(np.column_stack([x, 0 * x + 0.6, 0 * x + 5]), np.tile([0, 0, -1.0], (len(x), 1)), 9)
    assert np.allclose(np.diff(z), 0.17, atol=1e-3) and z[0] == pytest.approx(0.17, abs=1e-3)


def test_pipes_and_rails_export_rods():
    b = build(lambda b: g.railing(b, [(0, 0, 0), (3, 0, 0)]))
    top = [r for r in b.rods if abs(r[0][2] - 1.05) < 1e-6 and abs(r[1][2] - 1.05) < 1e-6]
    assert len(top) == 1 and np.linalg.norm(np.subtract(top[0][1], top[0][0])) == pytest.approx(3)


def test_export_round_trip(tmp_path):
    from bake.meshkit import read_glb

    b = build(SHAPES["wall"])
    F, P = b.lods[0].arrays()[:2]
    for d in ("chunks", "collision"):
        (tmp_path / d).mkdir()
    r = write_chunk(tmp_path, "chunks", b, 1.0, pack_charts(b.charts)[0], np.zeros(2), Rays(P[F]))
    m = read_glb(tmp_path / "chunks/t.lod0.glb")
    assert r["lods"][0]["tris"] == len(m["index"]) and len(r["lods"]) == 3
    assert np.allclose(m["position"].min(0), P.min(0), atol=1e-3) and np.allclose(m["position"].max(0), P.max(0), atol=1e-3)
    assert set(np.unique(m["mat"])) == {WHITE} and (m["uv1"][:, 0] > 0).all()
    raw = (tmp_path / "collision/t.bin").read_bytes()
    magic, ver, nv, nt = struct.unpack_from("<4sIII", raw)
    assert (magic, ver) == (b"FCOL", 1) and len(raw) == 16 + nv * 12 + nt * 13
    v = np.frombuffer(raw, "<f4", nv * 3, 16).reshape(-1, 3)
    assert np.allclose(v.min(0), runtime(P[None]).reshape(-1, 3).min(0), atol=1e-3)
    assert raw[-1] == WHITE


def test_a_chunk_of_unchanged_size_keeps_its_place_on_the_page():
    before = dict(chunks=[dict(id="a", lightmap="lm1", lightmapRect=[30, 40, 100, 80]), dict(id="b", lightmap="lm0", lightmapRect=[0, 0, 60, 60])])
    where, pages = keep_places(["new", "b", "a"], [(PAGE, PAGE), (61, 60), (100, 80)], [True] * 3, before)
    assert where[2].tolist() == [1, 30, 40]
    assert 1 not in where[:2, 0] and where[0, 0] != where[1, 0]  # changed and new ones never land on somebody's light
    assert pages == where[:, 0].max() + 1


def test_the_finest_level_holds_thirty_metres_past_the_corner_of_a_long_roof():
    lo, hi = (0, 0, 0), (120, 20, 50)
    assert 45 + reach(lo, hi) == pytest.approx(np.hypot(60, 25) + 30)
    assert reach((0, 0, 0), (10, 5, 10)) == 0


def test_a_thing_can_be_split_into_what_is_met_and_what_is_seen():
    def build(b):
        g.box(b, 0, 0, 0, 1, 2, 1, MAT["enamel_white"])
        g.tube(b, [(0, 0, 1), (0, 2, 1)], 0.02, MAT["galvanised"])
        b.prop("crate", 1, 1)
        return b

    whole, met, seen = build(Builder("x")), Builder("x"), Builder("x")
    with met.shape_only():
        build(met)
    with seen.look_only():
        build(seen)
    assert [p[1].tolist() for p in met.col.parts] == [p[1].tolist() for p in whole.col.parts] and met.rods == whole.rods
    assert met.instances == whole.instances  # down to the random number that picks a variant
    assert not any(l.parts for l in met.lods) and not met.charts
    assert not seen.col.parts and not seen.rods and not seen.instances and seen.tris() == whole.tris()
    assert "put" not in vars(met) and "hit" not in vars(seen)
