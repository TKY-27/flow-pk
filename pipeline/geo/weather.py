"""Vertex masks from ray casts against the real geometry: occlusion, splash zones, drip paths, sheltered soffits."""
from __future__ import annotations

import numpy as np
from embreex import rtcore_scene as rtcs
from embreex.mesh_construction import TriangleMesh

from .mesh import GLASS, Builder, rotz

FAR = 1e30


class Rays:
    def __init__(self, tri: np.ndarray) -> None:
        self.scene = rtcs.EmbreeScene()
        self.tri = np.asarray(tri, np.float32)
        TriangleMesh(self.scene, self.tri)

    def distance(self, o, d, far):
        """Distance along unit directions, or `far` where nothing is hit."""
        o, d = np.ascontiguousarray(o, np.float32), np.ascontiguousarray(d, np.float32)
        t = self.scene.run(o, d, np.full(len(o), far, np.float32), query="DISTANCE")
        return np.minimum(np.where(t < 0, far, t), far)

    def first(self, o, d):
        """Triangle index of the nearest hit, or -1."""
        return self.scene.run(np.ascontiguousarray(o, np.float32), np.ascontiguousarray(d, np.float32), query="INTERSECT")


def instance_matrix(i: dict) -> tuple[np.ndarray, np.ndarray]:
    """Rotation-scale and translation of a prop instance in pipeline space: scale, pitch about X, roll about Y, yaw about Z."""
    px, ry = np.radians(i["tilt"])
    cx, sx, cy, sy = np.cos(px), np.sin(px), np.cos(ry), np.sin(ry)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    rr = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    return rotz(i["yaw"]) @ rr @ rx * i["scale"], np.array(i["pos"])


def triangles(b: Builder, lod: int = 0, glass: bool = False) -> np.ndarray:
    if not any(l.parts for l in b.lods):
        return np.zeros((0, 3, 3), np.float32)
    a = (b.lods[lod] if b.lods[lod].parts else b.finest()).arrays()
    F, P, M = a[0], a[1], a[7]
    if not glass:
        F = F[~np.isin(M[F[:, 0]], list(GLASS))]
    return P[F]


def occluders(chunks: list[Builder], props: dict[str, Builder] | None = None) -> np.ndarray:
    parts = [triangles(b) for b in chunks]
    for b in chunks:
        for i in b.instances:
            if props and i["prop"] in props:
                R, t = instance_matrix(i)
                parts.append((triangles(props[i["prop"]], 1) @ R.T + t).astype(np.float32))
    return np.concatenate(parts)


def _hemisphere(k: int, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    i = np.arange(k) + 0.5
    r, a = np.sqrt(i / k), np.pi * (1 + 5**0.5) * i + rng.random() * 6
    return np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(1 - i / k)], 1)


def masks(P, N, F, rays: Rays, soil: float, k: int = 24, reach: float = 2.5, stains=(), indoor=False) -> np.ndarray:
    """(dirt, occlusion) per vertex.

    Runs under sills, copings and slabs are decals with an address (`city.marks`). Spread over a wall's few vertices they
    smeared into one even band per storey. Here stays what is broad: corners, the splash at the foot, floors. No rain indoors.
    """
    n = len(P)
    cen = P[F].mean(1)
    acc, cnt = np.zeros((n, 3)), np.zeros(n)
    for j in range(3):
        np.add.at(acc, F[:, j], cen)
        np.add.at(cnt, F[:, j], 1)
    # Sample well inside the face, so one buried corner, or the sill beside it, does not darken a whole panel.
    to = acc / np.maximum(cnt, 1)[:, None] - P
    ln = np.linalg.norm(to, axis=1, keepdims=True)
    S = P + to * np.minimum(0.25, 0.35 / np.maximum(ln, 1e-6)) + N * 0.012
    t1 = np.cross(N, np.where(np.abs(N[:, 2:]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]]))
    t1 /= np.maximum(np.linalg.norm(t1, axis=1, keepdims=True), 1e-9)
    t2 = np.cross(N, t1)
    occ, shut = np.zeros(n), np.zeros(n)
    for h in _hemisphere(k):
        t = rays.distance(S, h[0] * t1 + h[1] * t2 + h[2] * N, reach)
        occ += (1 - t / reach) ** 1.5
        shut += t < 0.12
    ao = 1 - occ / k
    # A corner buried under a moulding or below the pavement is never seen, but its darkness would bleed into the wall that
    # is. It takes the mean of the visible corners it shares a triangle with.
    hidden = shut > 0.6 * k
    for _ in range(4):
        if not hidden.any():
            break
        total, count = np.zeros(n), np.zeros(n)
        for i, j in ((0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)):
            seen = ~hidden[F[:, j]]
            np.add.at(total, F[seen, i], ao[F[seen, j]])
            np.add.at(count, F[seen, i], 1)
        found = hidden & (count > 0)
        ao[found] = total[found] / count[found]
        hidden &= ~found

    down = np.tile([0, 0, -1.0], (n, 1))
    vertical = np.abs(N[:, 2]) < 0.5
    dirt = np.clip((1 - ao) * 0.75, 0, 0.7)
    V = np.nonzero(vertical)[0]
    if len(V):
        # Rain splashes up from a floor or a pavement, not from a sill: the surface below must reach 0.4 m out from the wall.
        ground = np.maximum(rays.distance(P[V] + N[V] * 0.05 + [0, 0, 0.01], down[V], 0.7), rays.distance(P[V] + N[V] * 0.4 + [0, 0, 0.01], down[V], 0.7))
        splash = 0.0 if indoor else 0.55 * np.clip(1 - ground / 0.7, 0, 1) ** 1.6
        dirt[V] = np.clip(dirt[V] * (0.05 if indoor else 0.3) + splash, 0, 1)
    flat = N[:, 2] > 0.5
    dirt[flat] = np.clip((0.04 if indoor else 0.12) + dirt[flat] * (0.4 if indoor else 1.3), 0, 1)
    for x, y, r, s in stains:
        d = np.hypot(P[:, 0] - x, P[:, 1] - y) / r
        ring = np.exp(-((d - 0.85) ** 2) / 0.03) * 0.5 + np.clip(1 - d, 0, 1) ** 0.7 * 0.6
        dirt += np.where(flat & (d < 1.4), s * ring, 0)
    return np.stack([np.clip(dirt * soil, 0, 1), np.clip(ao, 0, 1)], 1)
