"""Wrap parts of the MHR surface onto other meshes, so their shape and colour arrive on one shared topology.

uv run --project pipeline --with torch python -I pipeline/characters/wrap.py hand|makehuman|angelica
Reads build/characters/views/NAME (landmarks) and the mesh recorded there. Writes build/characters/wraps/NAME.npz:
    idx      LOD0 vertex ids covered by the wrap
    posed    their positions on the target, centimetres, MHR axes
    rest     the same points taken back to the MHR rest pose
    fitted   rest positions of the plain MHR body that was fitted (rest - fitted is the sculpted detail)
    to_file  4x4 matrix from MHR centimetres to the target's file space
"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import torch
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit import FINGERS, Subset, regions, robust, vertex_normals  # noqa: E402
from gltf_in import blender_to_file, load_parts, read_obj  # noqa: E402
from mhr import ROOT, Mhr, euler_q, qmul, qrot  # noqa: E402

BUILD = ROOT / "build/characters"


def similarity(a, b, w):
    """Weighted Umeyama: s, R, t with b = s R a + t."""
    w = w / w.sum()
    ca, cb = (w[:, None] * a).sum(0), (w[:, None] * b).sum(0)
    U, S, Vt = np.linalg.svd((w[:, None] * (b - cb)).T @ (a - ca))
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    R = U @ D @ Vt
    s = (S * np.diag(D)).sum() / (w * ((a - ca) ** 2).sum(1)).sum()
    return s, R, cb - s * R @ ca


def edges_of(f):
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    return np.unique(e, axis=0)


def nonrigid(v, f, tv, tn, stiffness, lm_idx=None, lm_pos=None, lm_w=1.0, reach=1.0, facing=0.5, hold=None):
    """Non-rigid ICP on a displacement field with a smoothness that relaxes over `stiffness`. Units: centimetres."""
    tree, e, x = cKDTree(tv), edges_of(f), v.copy()
    n = len(v)
    D = sp.csr_matrix((np.r_[np.ones(len(e)), -np.ones(len(e))], (np.tile(np.arange(len(e)), 2), np.r_[e[:, 0], e[:, 1]])), (len(e), n))
    L = (D.T @ D).tocsc()
    for level, (alpha, use_lm) in enumerate(stiffness):
        # Look far while the surface is stiff, so a crown several centimetres away is still found.
        reach_now = reach * max(1.0, 3.0 - level)
        for _ in range(3):
            vn = vertex_normals(x, f)
            dist, near = tree.query(x, workers=4)
            ok = (dist < reach_now) & ((vn * tn[near]).sum(1) > facing)
            w = ok.astype(float) * (1 - np.clip(dist / reach_now, 0, 1) ** 2)
            if hold is not None:
                w = np.where(hold, 0, w)
            rhs = w[:, None] * (tv[near] - v)
            diag = w + 1e-6 + (hold * 10.0 if hold is not None else 0)
            if lm_idx is not None and use_lm:
                np.add.at(diag, lm_idx, lm_w * use_lm)
                np.add.at(rhs, lm_idx, (lm_w * use_lm * np.ones(len(lm_idx)))[:, None] * (lm_pos - v[lm_idx]))
            x = v + splu(alpha * L + sp.diags(diag, format="csc")).solve(rhs)
    return x


def unskin(m, posed, idx, skel):
    """Inverse linear blend skinning for some vertices."""
    T, Q, S = skel
    bt, bq, bs = m.inv_bind[:, :3], m.inv_bind[:, 3:7], m.inv_bind[:, 7]
    q, s = qmul(Q, bq), S * bs
    t = T + qrot(Q, bt * S[:, None])
    basis = torch.eye(3, dtype=q.dtype).expand(len(q), 3, 3)
    R = torch.stack([qrot(q, basis[:, k]) for k in range(3)], -1) * s[:, None, None]
    si, sw = m.si[idx], m.sw[idx]
    M = (R[si] * sw[..., None, None]).sum(1)
    tt = (t[si] * sw[..., None]).sum(1)
    return torch.linalg.solve(M, (torch.as_tensor(posed, dtype=q.dtype) - tt)[..., None])[..., 0].numpy()


def wrap_hand(name, side="left"):
    d = BUILD / "views" / name
    cams = json.loads((d / "cams.json").read_text())
    lm = np.array(json.loads((d / "landmarks.json").read_text())["hand"])
    tv, tf, _ = load_parts(cams["mesh"])
    lp, lw = blender_to_file(lm[:, :3]), lm[:, 3].copy()

    m = Mhr(0, dtype=torch.float64)
    p0 = side[0] + "_"
    names = [p0 + "wrist"] + [p0 + s for g in FINGERS for s in (g + "1", g + "2", g + "3", g + "_null")]
    J = torch.tensor([m.index[n] for n in names])
    rest_j = m.skeleton(torch.zeros(204, dtype=torch.float64))[0][J].numpy()
    palm = [0, 5, 9, 13, 17, 1]
    s, R, t = similarity(lp[palm], rest_j[palm], np.ones(len(palm)))
    tv_cm, lp_cm = tv @ (s * R).T + t, lp @ (s * R).T + t
    tn = vertex_normals(tv_cm, tf)
    tree = cKDTree(tv_cm)
    print(f"scale {s:.4f}, palm residual {np.abs(lp_cm[palm] - rest_j[palm]).max():.2f} cm")

    si, sw = m.si.numpy(), m.sw.numpy()
    mine = [i for i, n in enumerate(m.joints) if n.startswith(p0) and (n[2:] == "wrist" or any(g in n for g in FINGERS))]
    w_hand = (np.isin(si, mine) * sw).sum(1)
    idx = np.where(w_hand > 0.35)[0]
    lut = -np.ones(len(m.base), int)
    lut[idx] = np.arange(len(idx))
    f = lut[m.faces]
    f = f[(f >= 0).all(1)]

    free = [i for i, n in enumerate(m.params[:204]) if n.startswith(p0) and any(g in n for g in FINGERS)
            or n.startswith("scale_" + p0) or n in (p0 + "wrist_ry", p0 + "wrist_rz")]
    free = torch.tensor(free)
    q = torch.zeros(len(free), dtype=torch.float64, requires_grad=True)
    shape = torch.zeros(45, dtype=torch.float64, requires_grad=True)
    rigid = torch.zeros(6, dtype=torch.float64, requires_grad=True)
    lpt, lwt = torch.tensor(lp_cm), torch.tensor(lw)
    pivot = torch.tensor(rest_j[0])
    is_scale = torch.tensor([m.params[i].startswith("scale") for i in free.tolist()])

    sub_i = torch.tensor(idx[:: max(1, len(idx) // 2500)])
    sub = Subset(m, sub_i)

    def forward():
        p = torch.zeros(204, dtype=torch.float64).index_add(0, free, q)
        skel = m.skeleton(p)
        rot = euler_q(rigid[3:])

        def place(x):
            return qrot(rot.expand(*x.shape[:-1], 4), x - pivot) + pivot + rigid[:3]

        return p, skel, place

    for iters, lr, wsurf in ((250, 0.03, 0.0), (250, 0.015, 1.0)):
        opt = torch.optim.Adam([{"params": [q, rigid], "lr": lr}, {"params": [shape], "lr": lr}])
        for _ in range(iters):
            opt.zero_grad()
            _, skel, place = forward()
            loss = (lwt * robust((place(skel[0][J]) - lpt).norm(dim=-1), 3.0)).mean()
            if wsurf:
                x = place(sub.skin(sub.rest(shape), skel))
                dist, near = tree.query(x.detach().numpy(), workers=4)
                nn = torch.tensor(tn[near])
                sd = ((x - torch.tensor(tv_cm[near])) * nn).sum(-1)
                loss = 0.15 * loss + wsurf * robust(sd, 1.0)[torch.tensor(dist < 1.5)].mean() * 4
            reg = 0.002 * (q[~is_scale] ** 2).sum() + 0.05 * (q[is_scale] ** 2).sum() + 0.002 * (shape ** 2).sum()
            (loss + reg).backward()
            opt.step()
        print(f"  loss {loss.item():.4f}")

    with torch.no_grad():
        p, skel, place = forward()
        fitted_rest = m.rest(shape).numpy()[idx]
        posed_local = m.skin(m.rest(shape), skel)[torch.tensor(idx)]
        rot = euler_q(rigid[3:])
        posed = place(posed_local).numpy()
    # The cut end of the sculpt is not skin: do not let the wrap chase it.
    hold = w_hand[idx] < 0.6
    x = nonrigid(posed, f, tv_cm, tn, [(60, 0), (15, 0), (4, 0), (1, 0), (0.25, 0), (0.06, 0)], reach=0.9, hold=hold)
    d_after = tree.query(x)[0]
    print(f"wrap distance: median {np.median(d_after[~hold]) * 10:.3f} mm, 99% {np.quantile(d_after[~hold], .99) * 10:.2f} mm; "
          f"moved from fit: median {np.median(np.linalg.norm(x - posed, axis=1)) * 10:.2f} mm")
    # Undo the rigid placement, then the pose.
    with torch.no_grad():
        inv = rot * rot.new_tensor([-1, -1, -1, 1])
        back = qrot(inv.expand(len(x), 4), torch.tensor(x) - pivot - rigid[:3]) + pivot
        rest = unskin(m, back.numpy(), torch.tensor(idx), skel)
    to_file = np.eye(4)
    to_file[:3, :3] = R.T / s
    to_file[:3, 3] = -(R.T / s) @ t
    out = BUILD / "wraps" / f"{name}.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, idx=idx, faces=f, posed=x, rest=rest, fitted=fitted_rest, to_file=to_file, hold=hold,
                        shape=shape.detach().numpy(), params=p.numpy())
    print("wrote", out)


def face_vertices(m):
    """LOD0 vertex nearest to each of the 478 face landmarks, detected once on the MHR head itself."""
    d = BUILD / "views/mhrface"
    if not (d / "landmarks.json").exists():
        v = m.base.numpy()
        keep = (v[m.faces][:, :, 1] > 146).all(1) & (np.abs(v[m.faces][:, :, 0]) < 13).all(1)
        d.mkdir(parents=True, exist_ok=True)
        rows = ["v %f %f %f" % tuple(q) for q in v / 100] + ["s 1"] + ["f %d %d %d" % tuple(t) for t in m.faces[keep] + 1]
        (d / "head.obj").write_text("\n".join(rows) + "\n")
        sys.exit(f"Run scan_views.py (kind face) and landmarks.py on mhrface={d / 'head.obj'} first")
    lm = np.array(json.loads((d / "landmarks.json").read_text())["face"])
    head = np.where(regions(m)["head"] > 0.5)[0]
    dist, near = cKDTree(m.base.numpy()[head]).query(blender_to_file(lm[:, :3]) * 100)
    return head[near], dist < 0.6


def densify(v, f, uv, times):
    """Midpoint subdivision so a nearest-vertex query stands in for a nearest-surface query on coarse meshes."""
    for _ in range(times):
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
        u, inv = np.unique(e, axis=0, return_inverse=True)
        a, b, c = (inv.reshape(3, -1) + len(v))
        v = np.concatenate([v, v[u].mean(1)])
        uv = np.concatenate([uv, uv[u].mean(1)])
        f = np.concatenate([np.stack(t, 1) for t in ((f[:, 0], a, c), (a, f[:, 1], b), (c, b, f[:, 2]), (a, b, c))])
    return v, f, uv


def region_faces(m, idx):
    lut = -np.ones(len(m.base), int)
    lut[idx] = np.arange(len(idx))
    f = lut[m.faces]
    return f[(f >= 0).all(1)]


def wrap_makehuman(name):
    """Upper body and arms onto the MakeHuman base mesh. Stores its texture coordinates for every LOD0 vertex."""
    z = np.load(BUILD / "views/mhbody/fit.npz")
    m = Mhr(0, dtype=torch.float64)
    with torch.no_grad():
        skel = m.skeleton(torch.tensor(z["p"], dtype=torch.float64))
        posed = m.skin(m.rest(torch.tensor(z["s"], dtype=torch.float64)), skel).numpy()
    v, vt, f, ft = read_obj(ROOT / "vendor-eval/makehuman/body.obj")
    # One vertex per texture corner keeps the seams of the skin apart.
    corner, inv = np.unique(np.stack([f.ravel(), ft.ravel()], 1), axis=0, return_inverse=True)
    tv, tf, tuv = densify(v[corner[:, 0]] * 10, inv.reshape(-1, 3), vt[corner[:, 1]], 2)
    welded, back = np.unique(np.round(tv, 5), axis=0, return_inverse=True)
    tn = vertex_normals(welded, back.reshape(-1)[tf])[back.reshape(-1)]
    idx = np.where(m.base.numpy()[:, 1] > 118)[0]
    hands = np.where(regions(m)["hand"] > 0.05)[0]
    idx = np.unique(np.concatenate([idx, hands, np.where(regions(m)["forearm"] > 0.05)[0]]))
    fi, ok = face_vertices(m)
    lm = np.array(json.loads((BUILD / "views/mhhead/landmarks.json").read_text())["face"])
    ok &= lm[:, 3] > 0.3
    lut = {int(g): k for k, g in enumerate(idx)}
    use = np.array([k for k in np.where(ok)[0] if int(fi[k]) in lut])
    x = nonrigid(posed[idx], region_faces(m, idx), tv, tn, [(80, 1), (20, 1), (5, 0.5), (1.5, 0.2)],
                 np.array([lut[int(fi[k])] for k in use]), blender_to_file(lm[use, :3]) * 10, reach=2.5)
    dist, near = cKDTree(tv).query(x)
    print(f"makehuman wrap: median {np.median(dist) * 10:.2f} mm, 95% {np.quantile(dist, .95) * 10:.1f} mm")
    out = BUILD / "wraps" / f"{name}.npz"
    np.savez_compressed(out, idx=idx, posed=x, target_v=tv, target_n=tn, target_uv=tuv)
    print("wrote", out)


def wrap_head(name, mesh_filter):
    """Head and neck onto another head. The result keeps the MHR rest frame, so it drops into any body."""
    d = BUILD / "views" / name
    lm = np.array(json.loads((d / "landmarks.json").read_text())["face"])
    tv, tf, tuv = load_parts(json.loads((d / "cams.json").read_text())["mesh"], mesh_filter)
    m = Mhr(0, dtype=torch.float64)
    fi, ok = face_vertices(m)
    ok &= lm[:, 3] > 0.3
    base = m.base.numpy()
    s, R, t = similarity(blender_to_file(lm[ok, :3]), base[fi[ok]], np.ones(ok.sum()))
    tv, target = tv @ (s * R).T + t, blender_to_file(lm[:, :3]) @ (s * R).T + t
    tn = vertex_normals(tv, tf)
    idx = np.where((regions(m)["head"] > 0.02) | ((base[:, 1] > 143) & (np.abs(base[:, 0]) < 9)))[0]
    lut = {int(g): k for k, g in enumerate(idx)}
    use = np.array([k for k in np.where(ok)[0] if int(fi[k]) in lut])
    x = nonrigid(base[idx], region_faces(m, idx), tv, tn, [(80, 1), (20, 1), (5, 0.6), (1, 0.2), (0.3, 0.05)],
                 np.array([lut[int(fi[k])] for k in use]), target[use], reach=2.0)
    dist = cKDTree(tv).query(x)[0]
    print(f"{name} wrap: scale {s:.4f}, median {np.median(dist) * 10:.2f} mm, 95% {np.quantile(dist, .95) * 10:.1f} mm")
    out = BUILD / "wraps" / f"{name}.npz"
    np.savez_compressed(out, idx=idx, posed=x, rest=x, fitted=base[idx], target_v=tv, target_n=tn, target_uv=tuv, scale=s, R=R, t=t)
    print("wrote", out)


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "hand":
        wrap_hand("hand800")
    elif kind == "makehuman":
        wrap_makehuman("makehuman")
    elif kind == "angelica":
        wrap_head("angelica", lambda q: q.material == "Head")
