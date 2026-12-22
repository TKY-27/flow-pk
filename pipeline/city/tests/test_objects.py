"""Contracts of the authored props: what the renderer, the simulation and the city rely on."""
import json

import numpy as np
import pytest

from city import objects
from city.objects import cards, core, sheets
from geo.mesh import MAT

LIB = objects.library()


def test_painted_pages_match_the_layout_in_code():
    """Adding a picture moves its neighbours. Paint again: uv run python -m city.objects.sheets, then pack."""
    assert json.loads(sheets.LOCK.read_text()) == {n: sheets.digest(n) for n in sheets.SHEETS}


@pytest.mark.parametrize("name", LIB)
def test_levels(name):
    b = LIB[name]
    tris = [b.tris(k) for k in range(len(b.lods))]
    assert tris[0] > 0 and all(a >= c for a, c in zip(tris, tris[1:])), tris
    assert all(a < c for a, c in zip(b.distances, b.distances[1:])) and b.distances[0] == 0
    assert tris[0] <= 75_000


@pytest.mark.parametrize("name", LIB)
def test_every_picture_and_card_exists(name):
    b = LIB[name]
    for c in b.cards or []:
        assert c["name"] in cards.CARDS
    for layer in b.lods:
        for F, P, N, T, *_, M in layer.parts:
            assert np.isfinite(P).all() and np.isfinite(N).all() and np.isfinite(T).all()
            page = np.isin(M, [MAT[n] for n in sheets.SHEETS])
            assert T[page].min(initial=0) >= -1e-3 and T[page].max(initial=0) <= core.SHEET + 1e-3


@pytest.mark.parametrize("name, size", [("car_small", (3.8, 1.9, 1.7)), ("car_van", (4.9, 2.4, 2.3)), ("scooter", (1.9, .8, 1.3)), ("bike", (1.8, .7, 1.1)), ("ac_small", (.9, .4, .6)), ("bench", (1.9, .5, .5)),
                                        ("tank_round", (1.9, 1.6, 1.7)), ("chair_wood", (.45, .55, .95)), ("cloth_shirt", (.65, .2, 1.2))])
def test_honest_scale(name, size):
    P = np.concatenate([p[1] for p in LIB[name].lods[0].parts])
    assert (np.ptp(P, axis=0) < np.array(size) * 1.12).all() and (np.ptp(P, axis=0) > np.array(size) * .6).all(), np.ptp(P, axis=0)


@pytest.mark.parametrize("name", [n for n in LIB if n.startswith(("car_", "lorry", "scooter", "motorbike", "bike", "bench", "tank", "ac_", "chair", "table"))])
def test_a_body_can_touch_it(name):
    """Collision covers the length and height of what is seen. Mirrors and foliage give way."""
    b = LIB[name]
    C, P = np.concatenate([p[1] for p in b.col.parts]), np.concatenate([p[1] for p in b.lods[0].parts])
    reach = P.max(0) - P.min(0)
    assert (C.max(0) - C.min(0) > reach * (.5, .5, .6)).all(), (C.max(0) - C.min(0), reach)
    assert C.max(0)[2] <= P.max(0)[2] + .03


def test_variants_exist_and_keep_the_first_name():
    for name, options in objects.VARIANTS.items():
        assert name in options and all(o in LIB for o in options)
    assert {objects.pick("car_small", r) for r in np.linspace(0, 1, 400)} == set(objects.VARIANTS["car_small"])


def test_cut_splits_without_a_gap():
    k = core.box((-1, -1, -1), (1, 1, 1))
    area = lambda q: np.linalg.norm(np.cross(q.V[q.F[:, 1]] - q.V[q.F[:, 0]], q.V[q.F[:, 2]] - q.V[q.F[:, 0]]), axis=1).sum() / 2
    a, b = core.cut(k, k.V @ np.array([.3, .5, .8]) - .2)
    assert np.isclose(area(a) + area(b), area(k)) and area(a) > 1 and area(b) > 1


@pytest.mark.parametrize("name", ["solar_heater", "solar_heater_b", "ac_small", "ac_twin", "pv_panel", "chiller"])
def test_no_level_hides_its_own_picture(name):
    """A box that stands in for the frame must not cover the picture on it: seen from outside, the picture comes first."""
    from geo.weather import Rays
    for layer in LIB[name].lods:
        F, P, N, T, *_, M = layer.arrays()
        clear = M[F[:, 0]] == MAT["glass_clear"]
        F = F[~clear]
        a = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 2
        big = np.nonzero((M[F[:, 0]] == MAT["sheet_kit"]) & (a > .06))[0]
        c, n = P[F[big]].mean(1), N[F[big]].mean(1)
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        seen = Rays(P[F]).first(c + n * .08, -n)
        assert (M[F[seen, 0]] == MAT["sheet_kit"]).mean() > .8, name


@pytest.mark.parametrize("name", LIB)
def test_last_level_is_cheap(name):
    """Hundreds of copies stand in view at this level. A cluster holds 128 triangles."""
    b = LIB[name]
    if len(b.lods) == 4:
        assert b.tris(3) <= (470 if name.startswith(("car_", "lorry")) else 180)
