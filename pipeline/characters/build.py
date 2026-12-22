"""Build cast members into src/character/assets.

uv run --project pipeline --with torch python -I pipeline/characters/build.py ID [ID ...]
"""
import hashlib
import inspect
import json
import pickle
import sys
import tomllib
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas  # noqa: E402
import face as features  # noqa: E402
import glb  # noqa: E402
import hair as strands  # noqa: E402
import rig  # noqa: E402
import wardrobe  # noqa: E402
from fit import regions, vertex_normals  # noqa: E402
from hand_bake import rest_hands  # noqa: E402
from mhr import ROOT, Mhr  # noqa: E402
from wrap import face_vertices  # noqa: E402

# MHR's 72 expression vectors, named by what they were measured to move, combined into the shapes the game needs.
FACE = {
    "blinkLeft": {12: 1.0}, "blinkRight": {13: 1.0}, "eyesWide": {68: 1.0, 69: 1.0}, "squint": {4: 0.7, 5: 0.7, 60: 0.4, 61: 0.4},
    "browUp": {22: 0.7, 23: 0.7, 66: 0.7, 67: 0.7}, "browDown": {0: 1.0, 1: 1.0}, "jawOpen": {24: 1.0}, "smile": {10: 0.8, 11: 0.8},
    "lipsClose": {9: 1.0}, "lipsForward": {51: 0.0, 47: -1.0},
}

OUT = ROOT / "src/character/assets"
BUILD = ROOT / "build/characters"
# Seen through their own eyes, so their clothes come within an arm's length of the camera.
RUNNERS = ("ines", "noor", "tomas", "kenji")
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
        if "face" in spec:  # MHR identity weights 20 to 39 shape the head
            shape[20:40] = torch.tensor(np.random.default_rng(spec["face"]).normal(0, 1.7, 20)) * spec.get("face_amount", 0.6)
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
        with torch.no_grad():
            T = m.skeleton(p)[0].numpy()
        self.rest_joints = np.array([m.skeleton(torch.zeros(204, dtype=torch.float64))[0].numpy()[m.index[src]] if src else [0, 0, 0] for _, _, src in rig.TABLE])
        self.head_scale = self.grow * 2 ** spec.get("scales", {}).get("head", 0.0)
        self.lash = spec.get("lash", 1.0)
        self.joints_cm = np.array([T[m.index[src]] if src else [0, 0, 0] for _, _, src in rig.TABLE])
        self.n = vertex_normals(self.v, m.faces)
        self.w = rig.fold_weights(m, m.si.numpy(), m.sw.numpy())
        self.reg = regions(m)
        self.px, self.block = atlas.to_pixels(m.uv, m.uv_faces)

    def expression(self, name):
        """Offsets of all body vertices under a face shape, runtime metres."""
        S = self.m.shapes[45:].numpy()
        return rig.to_runtime(sum(S[k] * w for k, w in FACE[name].items())) * self.grow

    def skin(self, keep_vertex, name="skin", cut=()):
        """The exposed skin as a render mesh. `keep_vertex`: which body vertices are not covered by clothes."""
        m = self.m
        use = (self.block >= 0) & keep_vertex[m.faces].all(1)
        use[list(cut)] = False
        use = np.where(use)[0]
        f, px = m.faces[use], self.px[use]
        T, sign = atlas.tangents(self.v, f, px, self.n)
        corner = np.concatenate([f.reshape(-1, 1), np.round(px.reshape(-1, 2) * 8)], 1).astype(np.int64)
        _, first, inv = np.unique(corner, axis=0, return_index=True, return_inverse=True)
        at = f.reshape(-1)[first]
        t = np.concatenate([T.reshape(-1, 3)[first], np.repeat(sign, 3)[first][:, None]], 1)
        uv = px.reshape(-1, 2)[first] / [atlas.W, atlas.H]
        c = np.stack([self.touch()[at], np.ones(len(at)), np.ones(len(at)), np.ones(len(at))], 1)
        shapes = self.face_shapes(at) if name == "head" else {}
        return glb.Mesh(name, "skin", self.v[at], self.n[at], inv.reshape(-1, 3), uv, self.w[at], t, c, shapes)

    def face_shapes(self, mesh_at):
        """Offsets in runtime metres for the vertices `mesh_at` of the body."""
        S = self.m.shapes[45:].numpy()
        out = {}
        for name, mix in FACE.items():
            d = sum(S[k][mesh_at] * w for k, w in mix.items())
            out[name] = rig.to_runtime(d) * self.grow
        return out

    def touch(self):
        """Where hands meet the world: 1 on the palm, 0 on the knuckles, 0.5 elsewhere."""
        out = np.full(len(self.v), 0.5)
        hand = self.reg["hand"]
        for side in ("left", "right"):
            w, i, p, thumb = (self.joints[rig.INDEX[side + q]] for q in ("Hand", "Index1", "Pinky1", "Thumb3"))
            up = np.cross(i - w, p - w)
            up /= np.linalg.norm(up)
            if np.dot(thumb - (i + p + w) / 3, up) < 0:  # the thumb lies towards the palm
                up = -up
            mine = hand * ((self.v[:, 0] * np.sign(w[0])) > 0)
            inside = (self.n * up).sum(1)
            out += 0.5 * mine * np.clip(inside * 1.6, 0, 1)
            ends = [self.joints[rig.INDEX[f"{side}{f}{k}"]] for f in ("Index", "Middle", "Ring", "Pinky") for k in (1, 2)]
            d = np.min([np.linalg.norm(self.v - e, axis=1) for e in ends], 0)
            out -= 0.5 * mine * np.clip(-inside * 2, 0, 1) * np.exp(-(d / 0.0155) ** 4)
        return out.clip(0, 1)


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


def play(b, i, worn, feet, carried_cm):
    """What the cloth solver needs per vertex of garment `i`, packed into texture coordinates that cloth has no other use for:
    the direction away from the body, the room between the cloth and what lies under it (m), and how free it is to move."""
    piece, v, f, _ = worn[i]
    v = np.asarray(v)
    h, n, _ = wardrobe.Skin(b.cm, b.cn).above(v)
    gap = np.clip(h, 0, 8)
    under = [(q, g) for _, q, g, _ in worn[:i]] + [(q, g) for q, g, *_ in feet]
    for q, g in under:
        skin = wardrobe.Skin(q, vertex_normals(q, g))
        d = skin.tree.query(v, workers=3)[0]
        hq, nq, _ = skin.above(v)
        on = (d < 5) & ((nq * n).sum(1) > 0.2)
        gap = np.where(on, np.minimum(gap, np.clip(hq, 0, 8)), gap)
    free = np.zeros(len(v)) if piece["cut"] in ("gloves", "balaclava") else np.ones(len(v))
    if free.any():
        import trimesh
        # Trousers stay put under the loosest jacket; gear only holds what it touches.
        for q, g, near in [(q, g, 9.0) for _, q, g, _ in worn[i + 1:]] + [(q, g, 3.0) for q, g in carried_cm]:
            loc, ray, _ = trimesh.Trimesh(q, g, process=False).ray.intersects_location(v - n * 0.3, n, multiple_hits=False)
            free[ray[np.linalg.norm(loc - v[ray], axis=1) < near]] = 0
        A = wardrobe.neighbours(len(v), f)
        pinned = free == 0
        for _ in range(14):  # held cloth lets go gradually
            free = np.where(pinned, 0, 0.5 * free + 0.5 * (A @ free))
            gap = 0.6 * gap + 0.4 * (A @ gap)
    m = rig.to_runtime(n)
    m /= np.abs(m).sum(1, keepdims=True)
    fold = np.where(m[:, 1:2] < 0, (1 - np.abs(m[:, [2, 0]])) * np.where(m[:, [0, 2]] < 0, -1, 1), m[:, [0, 2]])
    octa = np.round((fold * 0.5 + 0.5) * 255)
    low = np.round(np.stack([gap * 0.01 * b.grow / 0.08, free], 1).clip(0, 1) * 255)
    return (octa * 256 + low) / 65535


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
        raw, hard = wardrobe.kit_boot() if spec["shoes"] == "kit_boot" else (wardrobe.layout(wardrobe.shoe(spec["shoes"])), None)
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
        out.append((v, f, raw.uv if hard is None else hard, only / only.sum(1, keepdims=True)))
    return out


def hair(b, spec, head):
    """The hairstyle on every level of detail. Also darkens the scalp of `head` where hair grows."""
    s = strands.Scalp(b.v, b.m.faces, b.v[face_vertices(b.m)[0]])
    style = strands.STYLES[spec["hair"]]
    cover = strands.smooth(1.0, 9.0, s.inside(head.v, style)) * (np.abs(head.v[:, 0] - s.c[0]) < 0.092 * b.grow / 0.95)
    head.c[:, 2] = np.minimum(head.c[:, 2], 1 - style.get("scalp", 0.86) * cover)
    groups = strands.grow(s, style, np.random.default_rng(11))
    levels = []
    for keep in (1.0, 0.17, 0.05, 0.02):
        v, n, f, uv, c = strands.ribbons(groups, keep, np.random.default_rng(12))
        w = np.zeros((len(v), len(rig.NAMES)))
        w[:, rig.INDEX["head"]] = 1
        levels.append(glb.Mesh("hair", "hair", v, n, f, uv, w, None, c))
    return levels


# Where rigid gear sits: joint it follows, offset from that joint (cm: x to the wearer's left, y up, z forward), size, yaw.
MOUNT = {
    "helmet": ("head", (0.0, 9.4, 2.0), 0.80, 0), "headset": ("head", (0.0, 7.6, 1.6), 0.62, 0), "carrier": ("spine3", (0.0, 8.5, 0.8), 0.76, 0),
    "belt": ("hips", (0.0, 5.0, 1.0), 0.78, 0), "radio": ("chest", (9.0, 1.0, 13.5), 0.5, 0), "holster": ("rightThigh", (-10.5, -9.0, 2.0), 0.85, 90),
    "kneepad": (None, (0.0, -0.5, 1.5), 0.70, 0), "pouch": ("hips", (-15.5, 2.0, 4.0), 0.6, -60),
}


def mounted(b, spec):
    """Rigid gear on the body: [(v cm, f, hard flag, joint)]."""
    out = []
    skin = wardrobe.Skin(b.cm, b.cn)
    joints = b.joints_cm
    for item in spec.get("gear", []):
        name = item if isinstance(item, str) else item["item"]
        extra = {} if isinstance(item, str) else item
        at, offset, size, yaw = MOUNT[name]
        size *= extra.get("size", 1.0)
        v, f, hard = wardrobe.gear(name)
        a = np.radians(yaw)
        v = (v * size) @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
        for joint in ([at] if at else ["leftCalf", "rightCalf"]):
            p = v + joints[rig.INDEX[joint]] + offset + extra.get("shift", [0, 0, 0])
            if name in ("carrier", "belt"):  # soft enough to follow the torso
                p, _ = wardrobe.clear(p, skin, 2.6 if name == "carrier" else 2.2, rounds=3)
            out.append((p, f, hard, joint, name))
    return out


def balaclava(b):
    """A knitted hood over the head and neck, open around the eyes, made from the body surface itself."""
    from wrap import face_vertices
    m = b.m
    lm = b.cm[face_vertices(m)[0]]
    brow, nose = lm[[70, 105, 107, 336, 334, 300]].mean(0), lm[[196, 197, 419]].mean(0)
    mid, half = (brow + nose) / 2, abs(brow[1] - nose[1]) / 2 + 1.0
    q = b.cm - mid
    across = np.abs(q[:, 0]) / 6.3
    window = (across ** 4 + np.abs(q[:, 1] / half) ** 4 < 1) & (b.cm[:, 2] > mid[2] - 6)
    ears = b.reg["head"] > 0.02
    base = b.cm[:, 1].max()
    zone = (ears | (b.w[:, rig.INDEX["neck"]] > 0.03)) & (b.cm[:, 1] > base - 38) & ~window
    f = m.faces[zone[m.faces].all(1)]
    v = b.cm + b.cn * 0.4
    A = wardrobe.neighbours(len(v), m.faces)
    s = v.copy()
    # Cloth is stretched over the face: relax it, but never let it sink below the skin. That bridges lips, nostrils and ears.
    n = b.cn
    for _ in range(60):  # directions from the broad shape of the head, not from inside a lip
        n = 0.5 * n + 0.5 * (A @ n)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    for _ in range(260):
        s = 0.4 * s + 0.6 * (A @ s)
        s = s + n * np.maximum(0.25 - ((s - b.cm) * n).sum(1), 0)[:, None]
    folds = 0.12 * np.sin(b.cm[:, 1] * 2.6 + 1.7 * np.sin(b.cm[:, 0] * 0.55) + 0.8 * b.cm[:, 2] * 0.4) * (b.cm[:, 1] < mid[1] - 9)
    return s + b.cn * folds[:, None], f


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
        raw = wardrobe.unline(raw, donor, piece.get("lining", 2.2), level=piece.get("overlap", 0.5))
        v, w = donor.dress(raw, b.cm)
        if piece.get("cinch"):
            v = wardrobe.cinch(v, raw.f, skin, piece["cinch"])
        v, lift = wardrobe.clear(v, skin, piece.get("gap", 0.35 + 0.55 * depth))
        shell, hidden = wardrobe.outer(v, wardrobe.trim(v, raw.f, raw.v), skin, level=piece.get("overlap", 0.5))
        v, shell, holes = wardrobe.patch(v, shell)
        if len(v) > len(w):  # patches take their weights from the cloth around them
            w = np.concatenate([w, w[cKDTree(v[: len(w)]).query(v[len(w):], k=6)[1]].mean(1)])
        used, inv = np.unique(shell, return_inverse=True)
        v, w, raw.f = v[used], w[used], inv.reshape(-1, 3)
        v = wardrobe.even(v, raw.f)
        print(f"  {piece['cut']}: {len(raw.f)} triangles, settled by {np.round(moved, 1)}, largest lift {lift:.1f} cm, {hidden:.1%} hidden inside, {holes} holes closed")
        for k, (inner, vi, fi, wi) in enumerate(done):
            vi = wardrobe.press((vi, fi), v, skin)
            done[k] = (inner, vi, wardrobe.tuck((vi, fi), (v, raw.f), 2.5), wi)
        done.append((piece, v, raw.f, w))
    return done


LEVELS = ((0.20, 0.4, 0.24), (0.065, 0.12, 0.08), (0.017, 0.03, 0.02))  # share kept of skin, of moving clothes, of gear


def dress(b, name, spec, place, lift):
    """Clothes, gear and shoes on all levels of detail, and what they hide. The slow part of a build, see `dressed`."""
    worn = garments(b, spec)
    feet = shoes(b, spec, lift) if spec.get("shoes") else []
    if spec.get("balaclava"):
        v, f = balaclava(b)
        worn.append(({"cut": "balaclava", "cloth": "knit", "colour": spec["balaclava"]}, v, f, b.w))
    kit = mounted(b, spec)
    if kit:
        skin_ = wardrobe.Skin(b.cm, b.cn)
        for v, f, _, _, item in kit:
            if item in ("carrier", "belt"):
                worn = [(q, wardrobe.press((x, g), v, skin_, room=0.9, fade=1.5), g, w) for q, x, g, w in worn]
    if spec.get("gloves"):
        on = b.reg["hand"] > 0.45
        worn.append(({"cut": "gloves", "cloth": "leather", "colour": spec["gloves"]}, b.cm + b.cn * 0.13, b.m.faces[on[b.m.faces].all(1)], b.w))
    textured = spec.get("shoes") != "kit_boot"
    pieces = [(place(v), f) for _, v, f, _ in worn] + [(place(v), f) for v, f, _, _ in feet]
    carried = [(place(v), f) for v, f, *_ in kit]

    covered = covered_by(b, pieces)
    region = lambda *k: b.w[:, [i for i, n in enumerate(rig.NAMES) if any(q in n for q in k)]].sum(1)  # noqa: E731
    shin = region("Foot", "Toes") + region("Calf") > 0.5
    # Inside the shoe there is nothing to see, and a bare foot is wider than a last.
    sock = shin & (b.v[:, 1] > (lift + 5.5) * 0.01 * b.grow) if feet else shin
    shoe_line = shin & ~sock
    bare = grow_mask(~covered & ~shin, b.m.faces, 9) & ~shoe_line
    solid_v = np.concatenate([b.v] + [v for v, _ in pieces + carried])
    off = np.cumsum([len(b.v)] + [len(v) for v, _ in pieces + carried])
    solid_f = np.concatenate([b.m.faces] + [f + o for (_, f), o in zip(pieces + carried, off)])
    budget = spec.get("triangles", {})
    cloth = []
    for i, ((piece, cm, f, w), (v, _)) in enumerate(zip(worn, pieces)):
        n = vertex_normals(v, f)
        # Layers underneath press against this one and must not shade its outside.
        above = [(b.v, b.m.faces)] + pieces[i:] + carried
        at = np.cumsum([0] + [len(q) for q, _ in above])
        c = np.stack([ambient(v, n, np.concatenate([q for q, _ in above]), np.concatenate([g + o for (_, g), o in zip(above, at)])),
                      np.full(len(v), i / 15), ridges(v, n), np.ones(len(v))], 1)
        g = glb.Mesh("cloth", "cloth", v, n, f, play(b, i, worn, feet, [(q, h) for q, h, *_ in kit]), w, None, c)
        cloth.append(glb.simplify(g, budget.get(piece["cut"], 9000 if piece["cut"] in ("gloves", "balaclava") else 12000 if name in RUNNERS else 7000)))
    if (visible_sock := grow_mask(sock & ~covered, b.m.faces, 4) & (sock | shoe_line) & (b.v[:, 1] > (lift + 4) * 0.01 * b.grow)).any():
        keep = b.m.faces[visible_sock[b.m.faces].all(1)]
        v = b.v + b.n * 0.0025
        c = np.tile([0.8, len(worn) / 15, 0, 1.0], (len(v), 1))
        cloth.append(glb.Mesh("cloth", "cloth", v, b.n, keep, np.zeros((len(v), 2)), b.w, None, c).take(keep))
    for (cm, f, hard, joint, item), (v, _) in zip(kit, carried):
        v, f, n, src = wardrobe.crease(v, f)
        hard = hard[src]
        soft = len(worn) + 1
        c = np.stack([ambient(v, n, solid_v, solid_f, rays=24), (soft + hard) / 15, ridges(v, n), np.ones(len(v))], 1)
        w = np.zeros((len(v), len(rig.NAMES)))
        w[:, rig.INDEX[joint]] = 1
        if joint == "spine3":  # the carrier hangs from the shoulders and gives a little at the waist
            t = np.clip((v[:, 1] - b.joints[rig.INDEX["spine3"]][1]) / 0.16, 0, 1)
            w[:, rig.INDEX["spine3"]], w[:, rig.INDEX["chest"]] = 1 - t, t
        cloth.append(glb.simplify(glb.Mesh("cloth", "cloth", v, n, f, np.zeros((len(v), 2)), w, None, c), {"helmet": 11000, "carrier": 9000}.get(item, 3000)))
    if feet and not textured:
        for (cm, f, hard, w), (v, _) in zip(feet, pieces[len(worn):]):
            v, f, n, src = wardrobe.crease(v, f)
            hard, w = hard[src], w[src]
            c = np.stack([ambient(v, n, solid_v, solid_f, rays=24), np.full(len(v), (len(worn) + 3) / 15), ridges(v, n), np.ones(len(v))], 1)
            cloth.append(glb.simplify(glb.Mesh("cloth", "cloth", v, n, f, np.zeros((len(v), 2)), w, None, c), 5000))
    clothes = [glb.merge(cloth)] if cloth else []
    shod = []
    if feet and textured:
        parts = []
        for (cm, f, uv, w), (v, _) in zip(feet, pieces[len(worn):]):
            n = vertex_normals(v, wardrobe.weld_map(v)[f])[wardrobe.weld_map(v)]
            c = np.stack([ambient(v, n, solid_v, solid_f), np.ones(len(v)), np.ones(len(v)), np.ones(len(v))], 1)
            parts.append(glb.simplify(glb.Mesh("shoes", "shoes", v, n, f, uv, w, None, c), 5000, 0.3))
        shod = [glb.merge(parts)]
    for share, soft, gear in LEVELS if cloth else ():
        # Clothes that move need enough vertices to fold, so they are thinned less, piece by piece. Gear falls apart before that.
        keep = lambda k: share if name in RUNNERS else soft if k < len(worn) and worn[k][0]["cut"] in wardrobe.KIT else gear  # noqa: E731, B023
        clothes.append(glb.merge([glb.simplify(q, max(60, int(len(q.f) * keep(k)))) for k, q in enumerate(cloth)]))
    return dict(pieces=[q for q, *_ in worn], clothes=clothes, shoes=shod, bare=bare, solid=(solid_v, solid_f))


def dressed(b, name, spec, place, lift):
    """`dress`, remembered on disk until its inputs or its code change."""
    own = "".join(inspect.getsource(q) for q in (dress, garments, play, ambient, ridges, covered_by, shoes, mounted, balaclava, Body.__init__))
    code = own + Path(wardrobe.__file__).read_text() + Path(glb.__file__).read_text() + json.dumps([{k: v for k, v in spec.items() if k not in ("face", "face_amount", "hair", "hair_tint", "skin", "lash")}, name, MOUNT], default=str)
    file = BUILD / "wraps/dressed" / f"{name}-{hashlib.sha1(code.encode()).hexdigest()[:12]}.pickle"
    if file.exists():
        return pickle.loads(file.read_bytes())
    out = dress(b, name, spec, place, lift)
    file.parent.mkdir(parents=True, exist_ok=True)
    for stale in file.parent.glob(f"{name}-*.pickle"):
        stale.unlink()
    file.write_bytes(pickle.dumps(out))
    return out


def build(name):
    spec = CAST["character"][name]
    spec = {k: v for k, v in (CAST["character"][spec["like"]] | spec if "like" in spec else spec).items() if v is not False}
    b = Body(spec)
    lift = 2.4 if spec.get("shoes") else 0.0  # sole thickness, cm

    def place(cm):
        return rig.to_runtime(cm + [0, lift, 0]) * b.grow - [0, b.ground, 0]

    b.v = b.v + [0, lift * 0.01 * b.grow, 0]
    b.joints[1:, 1] += lift * 0.01 * b.grow
    d = dressed(b, name, spec, place, lift)
    bare, (solid_v, solid_f) = d["bare"], d["solid"]
    face = b.reg["head"] > 0.35
    lens, lips = features.lens_faces(b), features.mouth_faces(b)
    skin, head = b.skin(bare & ~face), b.skin(grow_mask(face, b.m.faces, 1) & bare, "head", np.concatenate([*lens.values(), lips]))

    for q in (skin, head):
        q.c[:, 1] = ambient(q.v, q.n, solid_v, solid_f)
    head, centres, lashes = features.open_eyes(head, b, {side: features.loop_of(b.m.faces[t]) for side, t in lens.items()})
    # A balaclava covers the mouth, so there is nothing to open and nothing to see behind it.
    head, lip = (head, None) if spec.get("balaclava") else features.open_mouth(head, b, features.loop_of(b.m.faces[lips]))
    for side, c in centres.items():  # eyes turn about their own middle
        b.joints[rig.INDEX[side]] = c
    lids = features.lid_lines(b, lens, centres)

    locks = hair(b, spec, head) if spec.get("hair") else []
    head = features.sew(glb.simplify(head, 17000), lashes)
    fixed = [glb.simplify(skin, 34000 if name in RUNNERS else 14000), head, glb.simplify(features.parts(b, centres, lip), 7000)] + d["shoes"]
    lods = [fixed + d["clothes"][:1] + locks[:1]]
    for k, (share, _, _) in enumerate(LEVELS):
        share *= 1 if name in RUNNERS else 0.8  # gear and moving clothes need their triangles more than bare skin does
        lods.append([glb.simplify(q, max(60, int(len(q.f) * (0.13 if q.name == "headparts" else share)))) for q in fixed if q.name != "headparts" or k == 0] + d["clothes"][k + 1:k + 2] + locks[k + 1:k + 2])
    textures = {"skin": f"skin-{spec['skin']}.ktx2"} | ({"shoes": f"{spec['shoes']}-{spec['shoe_colour']}.ktx2"} if d["shoes"] else {})
    if spec.get("hair"):
        textures["hair"] = "hair-strands.avif"
    cloths = [dict(kind=p["cloth"], colour=p["colour"]) for p in d["pieces"]] + [dict(kind="knit", colour=spec.get("sock", [0.05, 0.05, 0.055]))]
    # Fixed palette slots after the garments: sock, gear cloth, straps and plastic, boot leather.
    cloths += [dict(kind="nylon", colour=spec.get("gear_colour", [0.02] * 3)), dict(kind="plastic", colour=spec.get("strap_colour", [0.01] * 3)),
               dict(kind="leather", colour=spec.get("boot_colour", [0.012, 0.012, 0.013]))]
    size = glb.write(OUT / f"{name}.glb", b.joints, lods, dict(height=float(b.v[:, 1].max()), textures=textures, cloths=cloths, lids=lids, hair=spec.get("hair_tint", CAST["skin"][spec["skin"]]["hair_colour"]), iris=CAST["skin"][spec["skin"]].get("eyes", [0.10, 0.055, 0.025])))
    print(f"{name}: {size / 1e6:.2f} MB, height {b.v[:, 1].max():.2f} m, triangles per LOD", [sum(len(q.f) for q in lod) for lod in lods],
          {q.name: len(q.f) for q in lods[0]})


def main():
    m = Mhr(1, dtype=torch.float64)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "skeleton.json").write_text(json.dumps(dict(joints=rig.NAMES, parents=rig.PARENT, rolls=rig.ROLLS, axes=rig.axes(m)), indent=1))
    for name in sys.argv[1:]:
        build(name)


if __name__ == "__main__":
    main()
