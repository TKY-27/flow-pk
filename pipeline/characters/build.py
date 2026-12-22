"""Build cast members into src/character/assets.

uv run --project pipeline --with torch python -I pipeline/characters/build.py ID [ID ...]
"""
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas  # noqa: E402
import glb  # noqa: E402
import rig  # noqa: E402
from fit import regions, vertex_normals  # noqa: E402
from hand_bake import rest_hands  # noqa: E402
from mhr import ROOT, Mhr  # noqa: E402

OUT = ROOT / "src/character/assets"
CAST = tomllib.loads((Path(__file__).parent / "cast.toml").read_text())


class Body:
    """An MHR body in rest pose with sculpted hands, on the runtime skeleton."""

    def __init__(self, spec):
        m = self.m = Mhr(0, dtype=torch.float64)
        p = torch.zeros(204, dtype=torch.float64)
        for k, v in spec.get("scales", {}).items():
            p[m.params.index("scale_" + k)] = v
        shape = torch.zeros(45, dtype=torch.float64)
        for k, v in spec.get("shape", {}).items():
            shape[int(k)] = v
        with torch.no_grad():
            v, _ = m(p, shape)
        v = v.numpy()
        hand_scale = 2 ** spec.get("scales", {}).get("l_hands", 0.0)
        v = v + rest_hands(m)[0] * hand_scale * spec.get("hand_detail", 1.0)
        self.grow = spec.get("height", 1.76) / (np.ptp(v[:, 1]) / 100)
        self.v = rig.to_runtime(v) * self.grow
        ground = self.v[:, 1].min()
        self.v[:, 1] -= ground
        self.joints = rig.joint_positions(m, p) * self.grow
        self.joints[1:, 1] -= ground
        self.n = vertex_normals(self.v, m.faces)
        self.w = rig.fold_weights(m, m.si.numpy(), m.sw.numpy())
        self.reg = regions(m)
        self.px, self.block = atlas.to_pixels(m.uv, m.uv_faces)

    def skin(self, keep_vertex, name="skin"):
        """The exposed skin as a render mesh. `keep_vertex`: which body vertices are not covered by clothes."""
        m = self.m
        use = np.where((self.block >= 0) & keep_vertex[m.faces].all(1))[0]
        f, px = m.faces[use], self.px[use]
        T, sign = atlas.tangents(self.v, f, px, self.n)
        corner = np.concatenate([f.reshape(-1, 1), np.round(px.reshape(-1, 2) * 8)], 1).astype(np.int64)
        _, first, inv = np.unique(corner, axis=0, return_index=True, return_inverse=True)
        at = f.reshape(-1)[first]
        t = np.concatenate([T.reshape(-1, 3)[first], np.repeat(sign, 3)[first][:, None]], 1)
        uv = px.reshape(-1, 2)[first] / [atlas.W, atlas.H]
        c = np.stack([self.thin()[at], np.ones(len(at)), np.ones(len(at)), np.ones(len(at))], 1)
        return glb.Mesh(name, "skin", self.v[at], self.n[at], inv.reshape(-1, 3), uv, self.w[at], t, c)

    def thin(self):
        """How much light can cross here: 1 at finger webs, ears and nostrils, 0 on thick flesh. From the distance to the far side."""
        if not hasattr(self, "_thin"):
            import trimesh
            tm = trimesh.Trimesh(self.v, self.m.faces, process=False)
            o = self.v - self.n * 2e-4
            hit, ray, _ = tm.ray.intersects_location(o, -self.n, multiple_hits=False)
            d = np.full(len(self.v), 0.2)
            d[ray] = np.linalg.norm(hit - o[ray], axis=1)
            self._thin = np.exp(-d / 0.011)
        return self._thin


def build(name):
    spec = CAST["character"][name]
    b = Body(spec)
    arm = b.w[:, [i for i, n in enumerate(rig.NAMES) if any(k in n for k in ("Forearm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky", "UpperArm"))]].sum(1)
    skin = b.skin(arm > 0.5)
    print(name, "skin", len(skin.f), "triangles", len(skin.v), "vertices")
    lods = [[skin]] + [[glb.simplify(skin, n)] for n in (9000, 2500, 600)]
    size = glb.write(OUT / f"{name}.glb", b.joints, lods, dict(height=spec.get("height", 1.76), textures={"skin": f"skin-{spec['skin']}.ktx2"}))
    print(f"  {size / 1e6:.2f} MB, LODs", [sum(len(q.f) for q in lod) for lod in lods])


def main():
    m = Mhr(1, dtype=torch.float64)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "skeleton.json").write_text(json.dumps(dict(joints=rig.NAMES, parents=rig.PARENT, rolls=rig.ROLLS, axes=rig.axes(m)), indent=1))
    for name in sys.argv[1:]:
        build(name)


if __name__ == "__main__":
    main()
