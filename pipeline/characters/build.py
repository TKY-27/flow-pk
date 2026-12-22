"""Build cast members into src/character/assets.

uv run --project pipeline --with torch python -I pipeline/characters/build.py ID [ID ...]
"""
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas  # noqa: E402
import glb  # noqa: E402
import rig  # noqa: E402
import wardrobe  # noqa: E402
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
        self.cm = v
        self.cn = vertex_normals(v, m.faces)
        self.v = rig.to_runtime(v) * self.grow
        ground = self.ground = self.v[:, 1].min()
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


def ambient(v, n, solid_v, solid_f, rays=48, reach=0.35):
    """Openness of each point to its surroundings, 0..1: the soft contact shade in folds, collars and cuffs."""
    import trimesh
    hit = trimesh.ray.ray_pyembree.RayMeshIntersector(trimesh.Trimesh(solid_v, solid_f, process=False))
    rng = np.random.default_rng(0)
    d = rng.normal(size=(rays, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    open_ = np.zeros(len(v))
    for k in d:
        r = n + k * 0.98
        r /= np.linalg.norm(r, axis=1, keepdims=True)
        loc, idx, _ = hit.intersects_location(v + n * 1.5e-3, r, multiple_hits=False)
        near = np.ones(len(v))
        near[idx] = np.clip(np.linalg.norm(loc - v[idx], axis=1) / reach, 0, 1) ** 0.7
        open_ += near
    return open_ / rays


def ridges(v, n, reach=0.012):
    """0.25 on flat cloth, towards 1 on the crests of folds and seams, 0 in valleys."""
    d, k = cKDTree(v).query(v, k=40, distance_upper_bound=reach, workers=3)
    ok = np.isfinite(d)
    k = np.where(ok, k, 0)
    h = (((v[k] - v[:, None]) * n[:, None]).sum(-1) * ok).sum(1) / np.maximum(ok.sum(1), 1)
    return np.clip(0.25 - h / 0.0011, 0, 1)


def grow_mask(mask, f, rings):
    for _ in range(rings):
        t = mask[f].any(1)
        mask = mask.copy()
        mask[f[t]] = True
    return mask


def covered_by(b, pieces):
    """Body vertices that have cloth within 9 cm straight above them."""
    import trimesh
    off = np.cumsum([0] + [len(v) for v, _ in pieces])
    tm = trimesh.Trimesh(np.concatenate([v for v, _ in pieces]), np.concatenate([f + o for (_, f), o in zip(pieces, off)]), process=False)
    loc, ray, _ = tm.ray.intersects_location(b.v - b.n * 0.004, b.n, multiple_hits=False)
    out = np.zeros(len(b.v), bool)
    out[ray[np.linalg.norm(loc - b.v[ray], axis=1) < 0.09]] = True
    return out


def shoes(b, spec, lift):
    """Both shoes on the cast body's feet, in runtime metres, with weights from the foot underneath."""
    foot = b.reg["foot"] > 0.5
    out = []
    for side in (1, -1):
        at = b.cm[foot & (b.cm[:, 0] * side > 0)]
        heel, toe = at[np.argmin(at[:, 2])], at[np.argmax(at[:, 2])]
        way = (toe - heel) * [1, 0, 1]
        length = np.linalg.norm(way)
        way /= length
        raw = wardrobe.shoe(spec["shoes"])
        v = raw.v * (length * 1.085 / np.ptp(raw.v[:, 2]))
        f = raw.f
        if side < 0:
            v, f = v * [-1, 1, 1], f[:, ::-1]
        x = np.cross([0, 1, 0], way)
        mid = (heel + toe) / 2 * [1, 0, 1]
        v = v @ np.stack([x, [0, 1, 0], way]) + mid + [0, at[:, 1].min() - lift, 0]
        d, k = cKDTree(b.cm).query(v, k=24, workers=3)
        w = np.exp(-(d / 2.5) ** 2)[..., None] * b.w[k]
        w = w.sum(1)
        # Shoes bend at the ball of the foot and nowhere else.
        name = "left" if side > 0 else "right"
        keep = [rig.INDEX[name + "Foot"], rig.INDEX[name + "Toes"]]
        only = np.zeros_like(w)
        only[:, keep] = w[:, keep]
        out.append((v, f, raw.uv, only / only.sum(1, keepdims=True)))
    return out


def garments(b, spec):
    """Dress the body from the inside out. Returns [(piece, v cm, f, weights)]."""
    done, skin = [], wardrobe.Skin(b.cm, b.cn)
    for depth, piece in enumerate(spec.get("wear", [])):
        donor = wardrobe.Donor(piece.get("donor", "kit"))
        raw = wardrobe.kit(piece["cut"])
        if "shift" in piece:
            raw.v, moved = raw.v + [0, *piece["shift"]], piece["shift"]
        else:
            raw, moved = wardrobe.settle(raw, donor, wardrobe.KIT[piece["cut"]][2] != 0)
        v, w = donor.dress(raw, b.cm)
        if piece.get("cinch"):
            v = wardrobe.cinch(v, raw.f, skin, piece["cinch"])
        v, lift = wardrobe.clear(v, skin, piece.get("gap", 0.35 + 0.55 * depth))
        print(f"  {piece['cut']}: {len(raw.f)} triangles, settled by {np.round(moved, 1)}, largest lift {lift:.1f} cm")
        for k, (inner, vi, fi, wi) in enumerate(done):
            vi = wardrobe.press((vi, fi), v, skin)
            done[k] = (inner, vi, wardrobe.tuck((vi, fi), (v, raw.f), 2.5), wi)
        done.append((piece, v, raw.f, w))
    return done


def build(name):
    spec = CAST["character"][name]
    b = Body(spec)
    lift = 2.4 if spec.get("shoes") else 0.0  # sole thickness, cm

    def place(cm):
        return rig.to_runtime(cm + [0, lift, 0]) * b.grow - [0, b.ground, 0]

    b.v = b.v + [0, lift * 0.01 * b.grow, 0]
    b.joints[1:, 1] += lift * 0.01 * b.grow
    worn = garments(b, spec)
    feet = shoes(b, spec, lift) if spec.get("shoes") else []
    pieces = [(place(v), f) for _, v, f, _ in worn] + [(place(v), f) for v, f, _, _ in feet]

    covered = covered_by(b, pieces)
    region = lambda *k: b.w[:, [i for i, n in enumerate(rig.NAMES) if any(q in n for q in k)]].sum(1)  # noqa: E731
    shin = region("Foot", "Toes") + region("Calf") > 0.5
    # Inside the shoe there is nothing to see, and a bare foot is wider than a last.
    sock = shin & (b.v[:, 1] > (lift + 5.5) * 0.01 * b.grow) if feet else shin
    shoe_line = shin & ~sock
    bare = grow_mask(~covered & ~shin, b.m.faces, 3) & ~shoe_line
    face = b.reg["head"] > 0.35
    skin, head = b.skin(bare & ~face), b.skin(grow_mask(face, b.m.faces, 1) & bare, "head")

    solid_v = np.concatenate([b.v] + [v for v, _ in pieces])
    off = np.cumsum([len(b.v)] + [len(v) for v, _ in pieces])
    solid_f = np.concatenate([b.m.faces] + [f + o for (_, f), o in zip(pieces, off)])
    for q in (skin, head):
        q.c[:, 1] = ambient(q.v, q.n, solid_v, solid_f)

    lod0 = [glb.simplify(skin, 46000), glb.simplify(head, 16000)]
    budget = spec.get("triangles", {})
    cloth = []
    for i, ((piece, cm, f, w), (v, _)) in enumerate(zip(worn, pieces)):
        n = vertex_normals(v, f)
        c = np.stack([ambient(v, n, solid_v, solid_f), np.full(len(v), i / 15), ridges(v, n), np.ones(len(v))], 1)
        g = glb.Mesh("cloth", "cloth", v, n, f, np.zeros((len(v), 2)), w, None, c)
        cloth.append(glb.simplify(g, budget.get(piece["cut"], 14000)))
    if (visible_sock := grow_mask(sock & ~covered, b.m.faces, 4) & (sock | shoe_line) & (b.v[:, 1] > (lift + 4) * 0.01 * b.grow)).any():
        keep = b.m.faces[visible_sock[b.m.faces].all(1)]
        v = b.v + b.n * 0.0025
        c = np.tile([0.8, len(worn) / 15, 0, 1.0], (len(v), 1))
        cloth.append(glb.Mesh("cloth", "cloth", v, b.n, keep, np.zeros((len(v), 2)), b.w, None, c).take(keep))
    if cloth:
        lod0.append(glb.merge(cloth))
    if feet:
        parts = []
        for (cm, f, uv, w), (v, _) in zip(feet, pieces[len(worn):]):
            n = vertex_normals(v, f)
            c = np.stack([ambient(v, n, solid_v, solid_f), np.ones(len(v)), np.ones(len(v)), np.ones(len(v))], 1)
            parts.append(glb.simplify(glb.Mesh("shoes", "shoes", v, n, f, np.stack([uv[:, 0], uv[:, 1]], 1), w, None, c), 5000, 1.5))
        lod0.append(glb.merge(parts))

    lods = [lod0]
    for share in (0.30, 0.085, 0.022):
        lods.append([glb.simplify(q, max(60, int(len(q.f) * share))) for q in lod0])
    textures = {"skin": f"skin-{spec['skin']}.ktx2"} | ({"shoes": f"{spec['shoes']}-{spec['shoe_colour']}.ktx2"} if feet else {})
    cloths = [dict(kind=p["cloth"], colour=p["colour"]) for p, *_ in worn] + [dict(kind="knit", colour=spec.get("sock", [0.05, 0.05, 0.055]))]
    size = glb.write(OUT / f"{name}.glb", b.joints, lods, dict(height=float(b.v[:, 1].max()), textures=textures, cloths=cloths))
    print(f"{name}: {size / 1e6:.2f} MB, height {b.v[:, 1].max():.2f} m, triangles per LOD", [sum(len(q.f) for q in lod) for lod in lods],
          {q.name: len(q.f) for q in lod0})


def main():
    m = Mhr(1, dtype=torch.float64)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "skeleton.json").write_text(json.dumps(dict(joints=rig.NAMES, parents=rig.PARENT, rolls=rig.ROLLS, axes=rig.axes(m)), indent=1))
    for name in sys.argv[1:]:
        build(name)


if __name__ == "__main__":
    main()
