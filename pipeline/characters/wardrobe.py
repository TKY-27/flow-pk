"""Garments: cut them from their sources, and carry them from the body they were made for onto any cast body.

A donor is an MHR body posed and shaped like the mannequin inside a source. A garment vertex takes its skin weights from
the donor surface next to it, is unposed with them, and then moves with the difference between donor and cast body.

uv run --project pipeline --with torch python -I pipeline/characters/wardrobe.py kit      fits the donor of the clothing kit
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import torch
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig  # noqa: E402
from fit import Subset, regions, robust, vertex_normals  # noqa: E402
from gltf_in import load_parts  # noqa: E402
from mhr import ROOT, Mhr, qmul, qrot  # noqa: E402

BUILD = ROOT / "build/characters"
VENDOR = ROOT / "vendor-eval/objaverse"
KIT_CM = 2.05  # centimetres per unit of the clothing kit

# Kit garments: loose parts by a point inside their sheet cell. x centre, sheet row (y range), vertical shift to the body row.
KIT = {
    "suit": (-36.05, (0, 80), 0.0), "combat_shirt": (-97.6, (46, 80), 0.0), "cargo": (-97.2, (0, 55), 0.0),
    "field_jacket": (-80.65, (127.5, 165), -87.2), "tee": (-27.8, (130, 168), -87.4), "tank": (15.8, (130, 168), -87.4),
    "slim": (64.45, (2, 53.5), 0.0), "jeans": (93.1, (3, 52), 0.0), "coverall": (22.8, (2, 81), 0.0),
}


@dataclass
class Raw:
    """A garment in its donor's space: centimetres, Y up, facing +Z."""
    v: np.ndarray
    f: np.ndarray
    uv: np.ndarray | None = None


def weld(v, f, digits=4):
    w, inv = np.unique(np.round(v, digits), axis=0, return_inverse=True)
    f = inv.reshape(-1)[f]
    return w, f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]


def components(n, f):
    g = sp.coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (n, n))
    return connected_components(g, directed=False)[1][f[:, 0]]


def compact(v, f):
    used, inv = np.unique(f, return_inverse=True)
    return v[used], inv.reshape(-1, 3)


def kit_sheet():
    cache = BUILD / "wraps/kit_sheet.npz"
    if cache.exists():
        z = np.load(cache)
        return z["v"], z["f"], z["lab"]
    v, f, _ = load_parts(VENDOR / "ckit/model.glb")
    v, f = weld(v, f)
    lab = components(len(v), f)
    np.savez(cache, v=v, f=f, lab=lab)
    return v, f, lab


def kit(name):
    v, f, lab = kit_sheet()
    cx, (y0, y1), dy = KIT[name]
    n = lab.max() + 1
    c = v[f].mean(1)
    mid = np.stack([np.bincount(lab, c[:, k], n) / np.maximum(np.bincount(lab, minlength=n), 1) for k in range(3)], 1)
    ok = (np.abs(mid[:, 0] - cx) < (30 if y1 - y0 < 45 and y0 > 45 else 13)) & (mid[:, 1] > y0) & (mid[:, 1] < y1)
    v, f = compact(v, f[ok[lab]])
    # Sheet neighbours can share a row: keep what lies within this garment's own half width.
    return Raw((v - [cx, 0, 0] + [0, dy, 0]) * KIT_CM, f)


def settle(raw, donor, vertical):
    """Slide a garment on its sheet until it hangs on the donor: height only for those from other rows, depth for all."""
    q0 = raw.v[(np.abs(raw.v[:, 0]) < 40)][::9]
    n = vertex_normals(raw.v, raw.f)[(np.abs(raw.v[:, 0]) < 40)][::9]

    def cost(dy, dz):
        d, k = donor.tree.query(q0 + [0, dy, dz], workers=2)
        sd = ((q0 + [0, dy, dz] - donor.posed[k]) * donor.n[k]).sum(1)
        # Cloth whose outside faces against the skin beside it has gone through the body: the worst case, not an exempt one.
        through = (n * donor.n[k]).sum(1) < -0.3
        return np.mean(np.where(through, 60, np.where(sd < 0.4, 5 * np.minimum(0.4 - sd, 4) ** 2, np.minimum(sd - 0.4, 6))))

    best, span, step = (0.0, 0.0), (9.0 if vertical else 0.0, 12.0), 2.0
    while step > 0.2:
        ys = np.arange(-span[0], span[0] + 1e-6, step) if vertical else [0.0]
        best = min(((best[0] + y, best[1] + z) for y in ys for z in np.arange(-span[1], span[1] + 1e-6, step)), key=lambda t: cost(*t))
        span, step = (step, step), step / 3
    raw.v = raw.v + [0, *best]
    return raw, best


def shoe(name, length=29.0):
    """A shoe for the left foot: centimetres, sole on y = 0, toe towards +Z, medial side at -X. With texture coordinates."""
    cache = BUILD / f"wraps/shoe_{name}.npz"
    if cache.exists():
        z = np.load(cache)
        return Raw(z["v"], z["f"], z["uv"])
    v, f, uv = load_parts(VENDOR / name / "model.glb")
    c = v.mean(0)
    L, S, W = np.linalg.svd((v - c)[::9], full_matrices=False)[2]
    q = (v - c) @ np.stack([W, S, L]).T
    ext = np.quantile(q[:, 1], [0.002, 0.998])
    # The sole is the side with far more surface close to its extreme.
    if (q[:, 1] < ext[0] + 0.12 * np.ptp(ext)).sum() < (q[:, 1] > ext[1] - 0.12 * np.ptp(ext)).sum():
        q[:, 1] *= -1
    if np.quantile(q[q[:, 2] > 0, 1], 0.98) > np.quantile(q[q[:, 2] < 0, 1], 0.98):
        q[:, 2] *= -1  # the collar is at the heel
    if np.linalg.det(np.linalg.lstsq(v - c, q, rcond=None)[0]) < 0:
        q[:, 0] *= -1  # rotations only: mirroring is decided next
    q *= length / np.ptp(q[:, 2])
    # "Down" is the mean direction the outsole faces: a few rounds of averaging the normals near the current guess.
    e = np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]])
    if (e * (q[f].mean(1) - q.mean(0))).sum() < 0:
        e = -e
    unit = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12)
    down = np.array([0.0, -1.0, 0.0])
    for limit in (0.6, 0.6, 0.7, 0.8, 0.85, 0.9, 0.9, 0.9):
        down = e[unit @ down > limit].sum(0)
        down /= np.linalg.norm(down)
    up = -down
    along = np.array([0, 0, 1.0]) - up * up[2]
    along /= np.linalg.norm(along)
    q = q @ np.stack([np.cross(up, along), up, along]).T
    q *= length / np.ptp(q[:, 2])
    q -= [0, np.quantile(q[:, 1], 0.003), (q[:, 2].min() + q[:, 2].max()) / 2]
    front = q[:, 2] > q[:, 2].max() - 1.5
    middle = np.abs(q[:, 2]) < 6
    tip = q[front, 0].mean() - (q[middle, 0].min() + q[middle, 0].max()) / 2
    if tip > 0:
        q[:, 0] *= -1
        f = f[:, ::-1]
    q[:, 0] -= (q[middle, 0].min() + q[middle, 0].max()) / 2
    np.savez(cache, v=q, f=f, uv=uv)
    print(f"shoe {name}: size {np.ptp(q, 0).round(1)} tip offset {tip:.2f} cm, levelled by {np.degrees(np.arccos(up[1])):.0f} deg")
    return Raw(q, f, uv)


def subdivide(v, f, target):
    while len(v) < target:
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
        u, inv = np.unique(e, axis=0, return_inverse=True)
        a, b, c = inv.reshape(3, -1) + len(v)
        v = np.concatenate([v, v[u].mean(1)])
        f = np.concatenate([np.stack(t, 1) for t in ((f[:, 0], a, c), (a, f[:, 1], b), (c, b, f[:, 2]), (a, b, c))])
    return v, f


def fit_suit(raw, name, height_cm=None):
    """Fit MHR to a skin-tight suit without head, hands or feet, by two-way surface distance."""
    m = Mhr(1)
    tv, tf = subdivide(raw.v, raw.f, 30000)
    tn = vertex_normals(tv, tf)
    tree = cKDTree(tv)
    reg = regions(m)
    inside = (reg["head"] < 0.05) & (reg["hand"] < 0.05) & (reg["foot"] < 0.05)
    base = m.base.numpy()
    p = torch.zeros(204, requires_grad=True)
    s = torch.zeros(45, requires_grad=True)
    with torch.no_grad():
        p[1] = (np.quantile(tv[:, 1], 0.5) - np.quantile(base[inside, 1], 0.5)) / 10
        p[2] = (tv[:, 2].mean() - base[inside, 2].mean()) / 10
    names = m.params[:204]
    lock = torch.tensor(["flexible" in n or any(k in n for k in ("thumb", "index", "middle", "ring", "pinky", "eye", "hands", "head", "neck", "wrist", "foot", "ball", "ankle")) for n in names])
    rng = np.random.default_rng(0)
    pool = np.where(inside)[0]
    ends = tv[:, 1].min(), np.abs(tv[:, 0]).max()
    for iters, lr, reach in ((200, 0.03, 30.0), (250, 0.015, 8.0)):
        opt = torch.optim.Adam([{"params": [p], "lr": lr}, {"params": [s], "lr": lr * 2}])
        for _ in range(iters):
            opt.zero_grad()
            idx = rng.choice(pool, 3000, replace=False)
            sub = Subset(m, torch.tensor(idx))
            x = sub.skin(sub.rest(s), m.skeleton(p))
            q = x.detach().numpy()
            dist, near = tree.query(q, workers=2)
            use = torch.tensor(((q[:, 1] > ends[0] + 1) & (np.abs(q[:, 0]) < ends[1] - 1)).astype(np.float32))
            a = (use * robust(((x - torch.tensor(tv[near], dtype=torch.float32)) * torch.tensor(tn[near], dtype=torch.float32)).sum(-1), reach)).mean()
            pick = rng.choice(len(tv), 2500, replace=False)
            d2, back = cKDTree(q).query(tv[pick], workers=2)
            b = robust((x[torch.tensor(back)] - torch.tensor(tv[pick], dtype=torch.float32)).norm(dim=-1), reach).mean()
            reg_loss = 0.004 * (p[6:136] ** 2).sum() + 0.05 * (p[136:147] ** 2).sum() + 3 * (p[lock] ** 2).sum() + 0.02 * (s ** 2).sum()
            (a + 0.5 * b + reg_loss).backward()
            opt.step()
        print(f"  surface {a.item():.3f} coverage {b.item():.3f}")
    m0 = Mhr(0, dtype=torch.float64)
    with torch.no_grad():
        pp, ss = p.detach().double(), s.detach().double()
        x = m0.skin(m0.rest(ss), m0.skeleton(pp)).numpy()
    near = tree.query(x)[1]
    sd = ((x - tv[near]) * tn[near]).sum(1)
    r0 = regions(m0)
    ok = (r0["head"] < 0.05) & (r0["hand"] < 0.05) & (r0["foot"] < 0.05) & (x[:, 1] > ends[0] + 2) & (np.abs(x[:, 0]) < ends[1] - 2)
    print(f"{name}: suit distance median {np.median(np.abs(sd[ok])):.2f} cm, 95% {np.quantile(np.abs(sd[ok]), .95):.2f} cm")
    np.savez(BUILD / "wraps" / f"donor_{name}.npz", p=pp.numpy(), s=ss.numpy())


class Donor:
    """The body inside a garment source: posed surface, runtime weights and the inverse of its pose."""

    def __init__(self, name):
        z = np.load(BUILD / "wraps" / f"donor_{name}.npz")
        m = Mhr(0, dtype=torch.float64)
        p, s = torch.tensor(z["p"], dtype=torch.float64), torch.tensor(z["s"], dtype=torch.float64)
        with torch.no_grad():
            skel = m.skeleton(p)
            self.posed = m.skin(m.rest(s), skel).numpy()
            # The same body with the pose removed but its proportions kept.
            q = p.clone()
            q[:136] = 0
            self.rest = m.skin(m.rest(s), m.skeleton(q)).numpy()
            T, Q, S = skel
            T0, Q0, S0 = m.skeleton(q)
            # posed joint frame -> rest joint frame
            inv = Q * Q.new_tensor([-1, -1, -1, 1])
            rel = qmul(Q0, inv)
            ratio = S0 / S
            eye = torch.eye(3, dtype=T.dtype)
            R = torch.stack([qrot(rel, eye[k].expand(len(rel), 3)) for k in range(3)], -1) * ratio[:, None, None]
            t = T0 - (R @ T[..., None])[..., 0]
        self.R, self.t = R.numpy(), t.numpy()
        W = np.zeros((len(m.base), len(m.joints)))
        np.put_along_axis(W, m.si.numpy(), m.sw.numpy(), 1)
        self.W, self.faces = W, m.faces
        self.n = vertex_normals(self.posed, m.faces)
        self.tree = cKDTree(self.posed)
        self.runtime_w = rig.fold_weights(m, m.si.numpy(), m.sw.numpy())

    def bind(self, raw, spread=2.2):
        """Sparse matrix (garment vertices x donor vertices): a smooth local average of the donor surface."""
        n = vertex_normals(raw.v, raw.f)
        d, k = self.tree.query(raw.v, k=48, workers=3)
        face = (self.n[k] * n[:, None]).sum(-1)
        w = np.exp(-((d - d[:, :1]) / spread) ** 2) * np.clip(face + 0.25, 0.02, 1) ** 2
        w /= w.sum(1, keepdims=True)
        B = sp.csr_matrix((w.ravel(), (np.repeat(np.arange(len(raw.v)), k.shape[1]), k.ravel())), (len(raw.v), len(self.posed)))
        # Relax over the garment itself, so weights stay continuous where two body parts come close.
        e = np.unique(np.sort(np.concatenate([raw.f[:, [0, 1]], raw.f[:, [1, 2]], raw.f[:, [2, 0]]]), 1), axis=0)
        A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (len(raw.v),) * 2).tocsr()
        A = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
        return B, A

    def dress(self, raw, body_v, smooth=12):
        """Garment vertices on the cast body in rest pose (centimetres) and their runtime weights."""
        B, A = self.bind(raw)
        W, D, Wr = B @ self.W, B @ (body_v - self.rest), B @ self.runtime_w
        for _ in range(smooth):
            W, D, Wr = 0.5 * W + 0.5 * (A @ W), 0.5 * D + 0.5 * (A @ D), 0.5 * Wr + 0.5 * (A @ Wr)
        M = np.einsum("nj,jab->nab", W, self.R)
        t = W @ self.t
        rest = np.einsum("nab,nb->na", M, raw.v) + t
        return rest + D, Wr / Wr.sum(1, keepdims=True)


def unline(raw, donor, depth=1.8):
    """Drop what the garment itself hides from outside at close range: linings, hem allowances, the backs of pockets."""
    import trimesh
    c = raw.v[raw.f].mean(1)
    out = donor.n[donor.tree.query(c, k=8, workers=3)[1]].mean(1)
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    fn = np.cross(raw.v[raw.f[:, 1]] - raw.v[raw.f[:, 0]], raw.v[raw.f[:, 2]] - raw.v[raw.f[:, 0]])
    if np.median((fn * out).sum(1)) < 0:  # wound inside out
        raw.f = raw.f[:, ::-1]
    tm = trimesh.Trimesh(raw.v, raw.f, process=False)
    loc, ray, _ = tm.ray.intersects_location(c + out * 0.03, out, multiple_hits=False)
    hidden = np.zeros(len(c))
    hidden[ray[np.linalg.norm(loc - c[ray], axis=1) < depth]] = 1
    # Decide by neighbourhood, so a crease does not punch single holes.
    d, k = cKDTree(c).query(c, k=10, workers=3)
    raw.v, raw.f = compact(raw.v, raw.f[~((hidden > 0) & (hidden[k].mean(1) > 0.12))])
    return raw


class Skin:
    """Distances above a smooth body surface."""

    def __init__(self, v, n):
        self.v, self.n, self.tree = v, n, cKDTree(v)

    def above(self, q, k=6):
        """Height of points over the body, the direction that height is measured in, and the foot points."""
        d, i = self.tree.query(q, k=k, workers=3)
        w = 1 / (d + 0.3)
        w /= w.sum(1, keepdims=True)
        n = (self.n[i] * w[..., None]).sum(1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        h = (((q[:, None] - self.v[i]) * self.n[i]).sum(-1) * w).sum(1)
        return h, n, q - n * h[:, None]


def cinch(v, f, skin, spec):
    """Draw a waistband in: cloth within `band` cm of the garment's top edge comes to `gap` cm of the body, fading below."""
    top = np.quantile(v[:, 1], 0.995)
    t = np.clip((v[:, 1] - (top - spec["band"] * 2.5)) / (spec["band"] * 1.5), 0, 1)
    t = t * t * (3 - 2 * t)
    h, n, _ = skin.above(v)
    A, move = neighbours(len(v), f), n * (np.maximum(h - spec["gap"], 0) * t)[:, None]
    for _ in range(30):  # keep the folds: move the local mean, not every point
        move = 0.5 * move + 0.5 * (A @ move)
    return v - move


def press(inner, outer, skin, room=0.45, fade=4.0):
    """Flatten an inner garment under an outer one, as a shirt does to the trousers below it. Fades out past the hem."""
    (vi, fi), vo = inner, outer
    ho, _, foot_o = skin.above(vo)
    hi, n, foot_i = skin.above(vi)
    d, k = cKDTree(foot_o).query(foot_i, k=14, workers=3)
    allowed = np.maximum(np.quantile(ho[k], 0.2, axis=1) - room, 0.25)
    t = np.clip(1 - (d[:, 0] - 0.6) / fade, 0, 1)
    move = (np.maximum(hi - allowed, 0) * t * t * (3 - 2 * t))[:, None] * n
    A = neighbours(len(vi), fi)
    for _ in range(3):
        move = 0.6 * move + 0.4 * (A @ move)
    return vi - move


def neighbours(n, f):
    """Row-normalised adjacency: `A @ x` averages each vertex over its neighbours."""
    e = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0)
    A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr()
    return sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def rim(f):
    """Vertices on open edges: hems, cuffs, collars."""
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    u, c = np.unique(e, axis=0, return_counts=True)
    return np.unique(u[c == 1])


def tuck(inner, outer, margin):
    """Triangles of an inner garment worth keeping: drops what an outer one hides more than `margin` cm inside its hem."""
    import trimesh
    (vi, fi), (vo, fo) = inner, outer
    n = vertex_normals(vi, fi)
    hem = cKDTree(vo[rim(fo)])
    tm = trimesh.Trimesh(vo, fo, process=False)
    hidden = np.zeros(len(vi), bool)
    loc, ray, _ = tm.ray.intersects_location(vi - n * 1.0, n, multiple_hits=False)
    ok = np.linalg.norm(loc - vi[ray], axis=1) < 8
    hidden[ray[ok]] = hem.query(loc[ok])[0] > margin
    # A fold can point its normal anywhere, so follow the majority around each vertex.
    A, h = neighbours(len(vi), fi), hidden.astype(float)
    for _ in range(12):
        h = 0.5 * h + 0.5 * (A @ h)
    return fi[~(h > 0.5)[fi].all(1)]


def clear(v, skin, gap, rounds=4):
    """Lift cloth to at least `gap` cm off the body. Layers that touch move together, so they never collapse into one."""
    most = 0.0
    for _ in range(rounds):
        h, n, _ = skin.above(v)
        need = np.where((h < gap) & (h > -7), gap - h, 0)
        d, k = cKDTree(v).query(v, k=24, distance_upper_bound=1.0, workers=3)
        ok = np.isfinite(d)
        lift = (np.where(ok, need[np.where(ok, k, 0)], 0) * np.where(ok, 1 - d ** 2, 0)).max(1)
        v = v + n * lift[:, None]
        most = max(most, float(lift.max()))
    return v, most


if __name__ == "__main__":
    if sys.argv[1] == "kit":
        fit_suit(kit("suit"), "kit")
