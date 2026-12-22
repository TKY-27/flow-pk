"""Which changes make a chunk need new light."""
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))
from bake import plan  # as a package: bake.py in that folder needs Blender

WALL = [[0, 0, 0], [4, 0, 0], [0, 3, 0]]
PIPE = [[1, 1, 0.1], [1.03, 1, 0.1], [1, 2, 0.1]]


def test_bounds_are_in_the_axes_of_world_json(monkeypatch):
    monkeypatch.setattr(plan, "read_glb", lambda path: dict(index=np.array([[0, 1, 2]]), position=np.array([[5, 100, 7], [6, 100, 7], [5, 101, 8]], "f4"),
                                                            uv1=np.zeros((3, 2), "f4"), mat=np.zeros(3, int), color=np.zeros((3, 4), "f4")))
    m = plan.Mesh("x", plan.table())
    assert m.lo.tolist() == [[5, 7, -101]] and m.hi.tolist() == [[6, 8, -100]]


def key(monkeypatch, triangles, turn=0):
    p = np.array(triangles, "f4").reshape(-1, 3)
    index = np.roll(np.arange(len(p)).reshape(-1, 3), turn, 1)
    uv1 = np.zeros((len(p), 2), "f4")
    uv1[:3] = [[0.1, 0.1], [0.2, 0.1], [0.1, 0.2]]  # only the wall has a chart
    mesh = dict(index=index, position=p, uv1=uv1, mat=np.zeros(len(p), int), color=np.zeros((len(p), 4), "f4"))
    monkeypatch.setattr(plan, "read_glb", lambda path: mesh)
    m = plan.Mesh("x", plan.table())
    return m.within(np.full(3, -9.0), np.full(3, 9.0)), m.charts


def test_light_is_kept_when_only_the_first_corner_or_a_pipe_changes(monkeypatch):
    wall = key(monkeypatch, [WALL])
    assert key(monkeypatch, [WALL], turn=1) == wall
    assert key(monkeypatch, [WALL, PIPE]) == wall


def test_light_is_lost_when_a_wall_or_a_beam_changes(monkeypatch):
    wall = key(monkeypatch, [WALL])
    assert key(monkeypatch, [[[0, 0, 0], [4, 0, 0], [0, 3.01, 0]]]) != wall
    assert key(monkeypatch, [WALL, [[1, 1, 0.1], [1.2, 1, 0.1], [1, 2, 0.1]]]) != wall
