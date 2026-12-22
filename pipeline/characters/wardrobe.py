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
from gltf_in import Glb, load_parts  # noqa: E402
from mhr import ROOT, Mhr, qmul, qrot  # noqa: E402

BUILD = ROOT / "build/characters"
VENDOR = ROOT / "vendor-eval/objaverse"
KIT_CM = 2.05  # centimetres per unit of the clothing kit

# Kit garments: loose parts by a point inside their sheet cell. x centre, sheet row (y range), vertical shift to the body row.
KIT = {
    "suit": (-36.05, (0, 80), 0.0), "combat_shirt": (-97.6, (46, 80), 0.0), "cargo": (-97.2, (0, 55), 0.0),
    "field_jacket": (-80.65, (127.5, 165), -87.2), "tee": (-27.8, (130, 168), -87.4), "tank": (15.8, (130, 168), -87.4), "sweater": (68.0, (130, 170), -89.5),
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


def weld_map(v, digits=4):
    """Index of the first vertex at the same place, for normals that ignore texture seams."""
    _, first, inv = np.unique(np.round(v, digits), axis=0, return_index=True, return_inverse=True)
    return first[inv.reshape(-1)]


def crease(v, f, angle=48.0):
    """Rigid gear as few shared vertices: welded by place, split again only along edges sharper than `angle` degrees.
    Returns v, f, n and the source index of every vertex. Unshared vertices would stop simplification, which then tears."""
    place = weld_map(v)
    g = place[f]
    ok = (g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 2] != g[:, 0])
    f, g = f[ok], g[ok]
    fn = np.cross(v[g[:, 1]] - v[g[:, 0]], v[g[:, 2]] - v[g[:, 0]])
    unit = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    n = len(f)
    edge = np.sort(np.concatenate([g[:, [0, 1]], g[:, [1, 2]], g[:, [2, 0]]]), 1)
    owner = np.tile(np.arange(n), 3)
    order = np.lexsort((edge[:, 1], edge[:, 0]))
    same = (edge[order][1:] == edge[order][:-1]).all(1)
    a, b = owner[order][:-1][same], owner[order][1:][same]
    smooth = (unit[a] * unit[b]).sum(1) > np.cos(np.radians(angle))
    a, b, e = a[smooth], b[smooth], edge[order][1:][same][smooth]
    # Corners belong together when a chain of smooth edges around their point joins their triangles.
    key = g.ravel() * n + np.repeat(np.arange(n), 3)
    sort = np.argsort(key)
    at = lambda tri, vert: sort[np.searchsorted(key[sort], vert * n + tri)]  # noqa: E731
    i = np.concatenate([at(a, e[:, 0]), at(a, e[:, 1])])
    j = np.concatenate([at(b, e[:, 0]), at(b, e[:, 1])])
    group = connected_components(sp.coo_matrix((np.ones(len(i)), (i, j)), (3 * n, 3 * n)), directed=False)[1]
    _, first, inv = np.unique(group, return_index=True, return_inverse=True)
    normal = np.zeros((len(first), 3))
    np.add.at(normal, inv.reshape(-1), np.repeat(fn, 3, 0))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    src = g.ravel()[first]
    return v[src], inv.reshape(-1, 3), normal, src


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
    if len(v) < 12000:
        # A coarse piece: refine and round it, or its facets show and it cannot follow the body.
        v, f = subdivide(v, f, 12000)
        A = neighbours(len(v), f)
        for k in (0.5, -0.52) * 6:
            v = v + k * (A @ v - v)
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


CAPSULE = dict(y=4.2, half=7.5, reach=16.0)  # core segment of the shoe layout, cm


def capsule_uv(v):
    """Texture layout for a shoe: angle around its length across, arc from heel to toe down. One seam, along the sole."""
    c = CAPSULE
    x, y, z = v[:, 0], v[:, 1] - c["y"], v[:, 2]
    beyond = z - np.clip(z, -c["half"], c["half"])
    r = np.hypot(x, y)
    arc = np.clip(z, -c["half"], c["half"]) + np.arctan2(beyond, np.maximum(r, 1e-6)) * 5.0
    span = c["half"] + 2.5 * np.pi
    return np.stack([np.arctan2(x, y) / (2 * np.pi) + 0.5, arc / (2 * span) + 0.5], 1)


def shoe_texture(name, image, size=1024):
    """Rebake a scanned shoe's colour onto the capsule layout by looking at it from outside."""
    import trimesh
    raw = shoe(name)
    c, span = CAPSULE, CAPSULE["half"] + 2.5 * np.pi
    g = (np.arange(size) + 0.5) / size
    a, arc = np.meshgrid(((g - PAD) / (1 - 2 * PAD) - 0.5) * 2 * np.pi, (g - 0.5) * 2 * span)
    core = np.clip(arc, -c["half"], c["half"])
    polar = (arc - core) / 5.0
    d = np.stack([np.sin(a) * np.cos(polar), np.cos(a) * np.cos(polar), np.sin(polar)], -1).reshape(-1, 3)
    o = np.stack([np.zeros(size * size), np.full(size * size, c["y"]), core.ravel()], 1) + d * c["reach"]
    mesh = trimesh.Trimesh(raw.v, raw.f, process=False)
    loc, ray, tri = mesh.ray.intersects_location(o, -d, multiple_hits=False)
    bary = trimesh.triangles.points_to_barycentric(mesh.triangles[tri], loc)
    uv = (raw.uv[raw.f[tri]] * bary[..., None]).sum(1)
    h, w = image.shape[:2]
    px = image[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]
    out, hit = np.zeros((size * size, 3), np.float32), np.zeros(size * size, bool)
    out[ray], hit[ray] = px, True
    near = cKDTree(np.argwhere(hit.reshape(size, size))).query(np.argwhere(~hit.reshape(size, size)))[1] if not hit.all() else []
    out[~hit] = out[hit][near]
    return out.reshape(size, size, 3)


PAD = 0.03


def layout(raw):
    """The shoe with capsule texture coordinates; vertices on the sole seam are doubled."""
    uv = capsule_uv(raw.v)
    v, f = raw.v, raw.f.copy()
    u = uv[f][:, :, 0]
    cross = np.ptp(u, 1) > 0.5
    low = (u < 0.5) & cross[:, None]
    move = np.unique(f[low])
    twin = np.full(len(v), -1)
    twin[move] = len(v) + np.arange(len(move))
    f[low] = twin[f[low]]
    v, uv = np.concatenate([v, v[move]]), np.concatenate([uv, uv[move] + [1, 0]])
    uv[:, 0] = np.clip(uv[:, 0], -PAD, 1 + PAD) * (1 - 2 * PAD) + PAD
    return Raw(v, f, uv)


def kit_boot(length=30.0):
    """The military kit's black boot as a left shoe, untextured."""
    v, f, hard = gear("boot")
    v = v * (length / np.ptp(v[:, 2]))
    v = v - [0, v[:, 1].min(), (v[:, 2].min() + v[:, 2].max()) / 2]
    return Raw(v, f), hard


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


# Gear of the military kit (CC0): sheet rectangle x0, y0, x1, y1. Sheet units are 27 cm; everything faces +Z.
GEAR_CM = 27.0
GEAR = {
    "helmet": (-10.05, 6.0, -8.72, 7.55), "carrier": (-8.5, 3.25, -6.36, 5.72), "belt": (-10.85, 3.35, -8.85, 4.06),
    "kneepad": (-4.52, 1.75, -3.52, 2.9), "radio": (-3.42, 6.3, -2.86, 8.25), "holster": (-5.25, 0.55, -4.12, 1.32),
    "headset": (-3.65, 0.45, -2.25, 1.26), "boot": (-9.45, 1.82, -8.8, 2.94), "pouch": (-10.45, 4.2, -9.85, 5.7),
}


def gear(name):
    """A rigid item in centimetres about its own centre, with a flag per vertex: 1 for straps, buckles and hard plastic."""
    cache = BUILD / f"wraps/gear_{name}.npz"
    if cache.exists():
        z = np.load(cache)
        return z["v"], z["f"], z["hard"]
    x0, y0, x1, y1 = GEAR[name]
    vs, fs, hs, n = [], [], [], 0
    for q in Glb(VENDOR / "milkit/model.glb").parts():
        mid = (q.v.min(0) + q.v.max(0)) / 2
        if x0 < mid[0] < x1 and y0 < mid[1] < y1 and np.ptp(q.v[:, 0]) < (x1 - x0) * 1.3 and np.ptp(q.v[:, 1]) < (y1 - y0) * 1.3:
            vs.append(q.v)
            fs.append(q.f + n)
            hs.append(np.full(len(q.v), any(k in q.material.lower() for k in ("strap", "stap", "velcro", "plastic", "metal", "rubber", "black", "dark"))))
            n += len(q.v)
    v, f, hard = np.concatenate(vs), np.concatenate(fs), np.concatenate(hs)
    v = (v - (v.min(0) + v.max(0)) / 2) * GEAR_CM
    np.savez(cache, v=v, f=f, hard=hard)
    print(f"gear {name}: {len(f)} triangles, size {np.ptp(v, 0).round(1)} cm")
    return v, f, hard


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


def spread_over(mark, v, f, rounds=14, level=0.5):
    """The marked triangles, with their outline drawn smoothly over the cloth instead of jumping from triangle to triangle.
    A higher `level` keeps a margin of them, so that cloth reaches under the band that is sewn over it."""
    n = len(v)
    count = np.maximum(np.bincount(f.ravel(), minlength=n), 1)
    x = np.bincount(f.ravel(), np.repeat(mark.astype(float), 3), n) / count
    A = neighbours(n, f)
    for _ in range(rounds):
        x = 0.5 * x + 0.5 * (A @ x)
    return x[f].mean(1) > level


def unline(raw, donor, depth=2.2, rounds=3, level=0.5):
    """Drop every triangle that another layer of the garment covers from outside: linings, hem allowances, pocket backs.
    Done on the donor, where the layers are still in order; fitting to a wider hip can lift two layers to one height.
    A layer only counts when it faces the same way: a sleeve facing the ribs is a neighbour, not a cover."""
    import trimesh
    v, f = raw.v, raw.f
    skin = Skin(donor.posed, donor.n)
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    if np.median((fn * skin.above(v[f].mean(1))[1]).sum(1)) < 0:  # wound inside out
        f = f[:, ::-1]
    # A shell with thickness: its inner face is wound towards the body and has the outer face somewhere above it.
    c = v[f].mean(1)
    _, n, _ = skin.above(c, k=12)
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    loc, ray, _ = trimesh.Trimesh(v, f, process=False).ray.intersects_location(c + n * 0.02, n, multiple_hits=False)
    inner = np.zeros(len(f), bool)
    inner[ray[np.linalg.norm(loc - c[ray], axis=1) < 6]] = True
    f = f[~spread_over(inner & ((fn * n).sum(1) < 0.1), v, f)]
    points = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]]) / np.array([[3], [6], [6], [6]])
    for _ in range(rounds):
        _, n, _ = skin.above(v[f].mean(1), k=12)
        tm = trimesh.Trimesh(v, f, process=False)
        hits = np.zeros(len(f))
        for w in points:
            p = np.einsum("k,fkc->fc", w, v[f])
            loc, ray, tri = tm.ray.intersects_location(p + n * 0.02, n, multiple_hits=False)
            ok = (np.linalg.norm(loc - p[ray], axis=1) < depth) & ((n[tri] * n[ray]).sum(1) > 0.3)
            hits[ray[ok]] += 1
        f = f[~spread_over(hits >= 2, v, f, level=level)]
        lab = components(len(v), f)
        f = f[np.bincount(lab)[lab] > 200]
    raw.v, raw.f = compact(v, f)
    return raw


def outer(v, f, skin, rays=36, reach=9.0, least=0.3, level=0.5):
    """Drop what hides behind the rest of its own garment: scraps of lining that `unline` could not tell from cloth, because
    only part of them is covered. Judged by how much of the outside each triangle sees."""
    import trimesh
    c = v[f].mean(1)
    _, n, _ = skin.above(c, k=12)
    hit = trimesh.ray.ray_pyembree.RayMeshIntersector(trimesh.Trimesh(v, f, process=False))
    d = np.random.default_rng(0).normal(size=(rays, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    seen = np.zeros(len(f))
    for k in d:
        r = n + k * 0.9
        r /= np.linalg.norm(r, axis=1, keepdims=True)
        loc, idx, _ = hit.intersects_location(c + r * 0.03, r, multiple_hits=False)
        out = np.ones(len(f))
        out[idx[np.linalg.norm(loc - c[idx], axis=1) < reach]] = 0
        seen += out / rays
    keep = ~spread_over(seen <= least, v, f, level=level)
    f = f[keep]
    lab = components(len(v), f)
    return f[np.bincount(lab)[lab] > 600], 1 - keep.mean()


def patch(v, f, longest=26.0):
    """Close holes in cloth: open loops shorter than `longest` cm. Hems, cuffs and collars are far longer than that."""
    for _ in range(6):  # spikes of single triangles around a hole would split its outline
        d = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
        _, inv, count = np.unique(np.sort(d, 1), axis=0, return_inverse=True, return_counts=True)
        single = (count[inv.reshape(-1)] == 1).reshape(3, -1).sum(0)
        if not (single >= 2).any():
            break
        f = f[single < 2]
    d = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, inv, count = np.unique(np.sort(d, 1), axis=0, return_inverse=True, return_counts=True)
    after = {}
    for a, b in d[count[inv.reshape(-1)] == 1]:
        after.setdefault(int(a), []).append(int(b))
    new_v, new_f, closed = [], [], 0
    while after:
        start = next(iter(after))
        loop, at = [start], start
        while at in after:
            at_next = after[at].pop()
            if not after[at]:
                del after[at]
            at = at_next
            if at in loop:  # a pinch: close the small loop that ends here and walk on
                k = loop.index(at)
                ring, loop = loop[k:], loop[: k + 1]
                x = v[ring]
                if len(ring) > 2 and np.linalg.norm(x - np.roll(x, 1, 0), axis=1).sum() < longest:
                    m = len(v) + len(new_v)
                    new_v.append(x.mean(0))
                    new_f += [(ring[(j + 1) % len(ring)], ring[j], m) for j in range(len(ring))]
                    closed += 1
            else:
                loop.append(at)
    if closed:
        first = len(v)
        v, f = np.concatenate([v, new_v]), np.concatenate([f, np.array(new_f)])
        # Round the patches: split their triangles twice and relax only what is new.
        for _ in range(2):
            t = f[(f >= first).any(1)]
            keep = f[~(f >= first).any(1)]
            mid = len(v) + np.arange(len(t))
            v = np.concatenate([v, v[t].mean(1)])
            f = np.concatenate([keep] + [np.stack([t[:, i], t[:, (i + 1) % 3], mid], 1) for i in range(3)])
        A, move = neighbours(len(v), f), np.arange(len(v)) >= first
        for _ in range(30):
            v = np.where(move[:, None], A @ v, v)
    return v, f, closed


def even(v, f, rounds=24, shortest=26.0):
    """Smooth ragged hems: every long open outline is relaxed along itself, and the cloth next to it follows."""
    d = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, inv, count = np.unique(np.sort(d, 1), axis=0, return_inverse=True, return_counts=True)
    e = d[count[inv.reshape(-1)] == 1]
    if not len(e):
        return v
    n = len(v)
    A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr()
    lab = connected_components(A, directed=False)[1]
    length = np.bincount(lab[e[:, 0]], np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1), lab.max() + 1)
    rim_ = np.zeros(n, bool)
    rim_[np.unique(e)] = True
    rim_ &= length[lab] > shortest
    A = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    x = v.copy()
    for k in range(rounds):  # a plain average would shrink a cuff, so every second step gives some back
        x = np.where(rim_[:, None], x + (0.55 if k % 2 == 0 else -0.50) * (A @ x - x), x)
    for _ in range(4):
        x = np.where(rim_[:, None], x + 0.5 * (A @ x - x), x)
    move, B = x - v, neighbours(n, f)
    spread = move.copy()
    for _ in range(10):
        spread = np.where(rim_[:, None], move, 0.9 * (B @ spread))
    return v + spread


def trim(v, f, before):
    """Drop slivers that fitting has stretched between a collar and what is left of its lining, then loose crumbs.
    `before`: the vertices on the donor. Judged by stretch, because a large flat triangle is legitimate cloth."""
    def longest(x):
        return np.linalg.norm(x[f] - x[f[:, [1, 2, 0]]], axis=2).max(1)

    now = longest(v)
    f = f[(now < 1.5) | (now < 2.8 * longest(before))]
    for _ in range(4):  # whiskers: triangles hanging on by a single edge
        u, inv, count = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0, return_inverse=True, return_counts=True)
        open_edges = (count[inv.reshape(-1)] == 1).reshape(3, -1).sum(0)
        f = f[open_edges < 2]
    lab = components(len(v), f)
    return f[np.bincount(lab)[lab] > 600]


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
        lift = (np.where(ok, need[np.where(ok, k, 0)], 0) * np.where(ok, np.clip(2.5 - 2.5 * d, 0, 1), 0)).max(1)
        v = v + n * lift[:, None]
        most = max(most, float(lift.max()))
    return v, most


if __name__ == "__main__":
    if sys.argv[1] == "kit":
        fit_suit(kit("suit"), "kit")
