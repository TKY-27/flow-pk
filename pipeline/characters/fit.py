"""Fit MHR (pose, skeleton scales, identity) to a posed, clothed scan.

uv run --project pipeline --with torch python -I pipeline/characters/fit.py VIEWDIR [--bare forearms,legs]
Reads VIEWDIR/cams.json (mesh path) and landmarks.json. Writes VIEWDIR/fit.npz in centimetres, Y up.
Cloth sits outside skin, so a body vertex outside the scan costs far more than one inside it.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mhr import Mhr  # noqa: E402

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
POSE_JOINTS = {11: "l_uparm", 12: "r_uparm", 13: "l_lowarm", 14: "r_lowarm", 15: "l_wrist", 16: "r_wrist",
               23: "l_upleg", 24: "r_upleg", 25: "l_lowleg", 26: "r_lowleg", 27: "l_foot", 28: "r_foot",
               2: "l_eye", 5: "r_eye"}
POSE_WEIGHT = {11: 0.4, 12: 0.4, 13: 2.0, 14: 2.0, 23: 0.05, 24: 0.05, 2: 0.6, 5: 0.6}


def to_mhr(v):
    """Scan space (metres, Z up) to MHR space (centimetres, Y up)."""
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1) * 100


def read_obj(path):
    v, vt, f, ft = [], [], [], []
    with open(path) as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif line.startswith("vt "):
                vt.append(line.split()[1:3])
            elif line.startswith("f "):
                c = [p.split("/") for p in line.split()[1:4]]
                f.append([p[0] for p in c])
                ft.append([p[1] for p in c])
    return np.array(v, float), np.array(vt, float), np.array(f, int) - 1, np.array(ft, int) - 1


def vertex_normals(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    out = np.zeros_like(v)
    for k in range(3):
        np.add.at(out, f[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def regions(m):
    """Per-vertex skin weight summed by body region."""
    group = {}
    for j, n in enumerate(m.joints):
        key = ("head" if n.startswith(("c_head", "c_jaw", "c_teeth", "c_tongue")) or "eye" in n else
               "hand" if any(k in n for k in FINGERS) or n.endswith("_wrist") else
               "forearm" if "lowarm" in n or "wrist_twist" in n else
               "leg" if "lowleg" in n else
               "foot" if any(k in n for k in ("foot", "talo", "subtalar", "transverse", "ball")) else "body")
        group.setdefault(key, []).append(j)
    si, sw = m.si.numpy(), m.sw.numpy()
    return {k: (np.isin(si, js) * sw).sum(1) for k, js in group.items()}


def fit(d, bare, log=print):
    torch.manual_seed(0)
    m = Mhr(1)
    cams = json.loads((d / "cams.json").read_text())
    lm = json.loads((d / "landmarks.json").read_text())
    v, _, f, _ = read_obj(cams["mesh"])
    v = to_mhr(v)
    vn = vertex_normals(v, f)
    tree = cKDTree(v)

    base, reg = m.base.numpy(), regions(m)
    head = np.where(reg["head"] > 0.9)[0]
    mid = head[np.abs(base[head, 0]) < 0.6]
    nose = mid[np.argmax(base[mid, 2])]
    ears = [head[np.argmax(s * base[head, 0])] for s in (1, -1)]

    joints, targets, weights = [], [], []
    for k, n in POSE_JOINTS.items():
        q = lm["pose"][k]
        if q[3] > 0:
            joints.append(m.index[n])
            targets.append(q[:3])
            weights.append(q[3] * POSE_WEIGHT.get(k, 1.0))
    for side in ("left", "right"):
        p = side[0] + "_"
        names = [p + "wrist"] + [p + s for g in FINGERS for s in ((g + "1", g + "2", g + "3", g + "_null"))]
        for n, q in zip(names, lm[side]):
            if q[3] > 0.15:
                joints.append(m.index[n])
                targets.append(q[:3])
                weights.append(1.5 * q[3])
    surf, starget, sweight = [], [], []
    toe = [np.where((reg["foot"] > 0.5) & (s * base[:, 0] > 0))[0] for s in (1, -1)]
    extra = {0: nose, 7: ears[0], 8: ears[1], 31: toe[0][np.argmax(base[toe[0], 2])], 32: toe[1][np.argmax(base[toe[1], 2])],
             29: toe[0][np.argmin(base[toe[0], 2])], 30: toe[1][np.argmin(base[toe[1], 2])]}
    for k, i in extra.items():
        q = lm["pose"][k]
        if q[3] > 0:
            surf.append(int(i))
            starget.append(q[:3])
            sweight.append(q[3] * (1.5 if k == 0 else 0.5))
    J, JT, JW = torch.tensor(joints), torch.tensor(to_mhr(targets), dtype=torch.float32), torch.tensor(weights, dtype=torch.float32)
    ST, SW = torch.tensor(to_mhr(starget), dtype=torch.float32), torch.tensor(sweight, dtype=torch.float32)

    # How strongly a vertex that sinks below the scan is pulled back out: skin tracks the scan, cloth does not.
    pull = np.full(len(base), 0.35)
    slack = np.full(len(base), 1.2)  # centimetres of cloth and air
    face = (reg["head"] > 0.8) & (base[:, 2] > base[head, 2].mean() + 2) & (base[:, 1] < base[head, 1].max() - 7)
    pull[face] = 1.0
    pull[reg["hand"] > 0.5] = 0.6
    if "forearms" in bare:
        pull[reg["forearm"] > 0.6] = 1.0
    if "legs" in bare:
        pull[reg["leg"] > 0.6] = 1.0

    slack[pull > 0.5] = 0.0
    slack[reg["foot"] > 0.5] = 0.8
    scalp = (reg["head"] > 0.8) & ~face
    pull[scalp], slack[scalp] = 0.02, 0.0

    li, lo, hi = m.limits
    lo, hi = torch.tensor(lo), torch.tensor(hi)
    li = torch.tensor(li.astype(np.int64))
    p = torch.zeros(204, requires_grad=True)
    s = torch.zeros(45, requires_grad=True)
    flexible = torch.tensor(["flexible" in n for n in m.params[:136]])
    with torch.no_grad():
        chest = JT[[i for i, j in enumerate(joints) if m.joints[j] in ("l_uparm", "r_uparm", "l_upleg", "r_upleg")]]
        p[:3] = (chest.mean(0) - m.skeleton(p)[0][[m.index[n] for n in ("l_uparm", "r_uparm", "l_upleg", "r_upleg")]].mean(0)) / 10
        across = JT[joints.index(m.index["l_uparm"])] - JT[joints.index(m.index["r_uparm"])]
        p[4] = float(torch.atan2(-across[2], across[0]))

    stages = [(260, 0.05, 0.0, 60.0), (120, 0.03, 0.3, 30.0), (160, 0.015, 1.0, 12.0)]
    surf_t = torch.tensor(surf)
    rng = np.random.default_rng(0)
    for iters, lr, w_surface, reach in stages:
        opt = torch.optim.Adam([{"params": [p], "lr": lr}, {"params": [s], "lr": lr * 2}])
        for it in range(iters):
            opt.zero_grad()
            skel = m.skeleton(p)
            idx = np.concatenate([surf, rng.choice(len(base), 3500, replace=False)]).astype(np.int64)
            it_t = torch.tensor(idx)
            sub = Subset(m, it_t)
            vp = sub.skin(sub.rest(s), skel)
            e_j = (JW * robust((skel[0][J] - JT).norm(dim=-1), reach)).sum() / JW.sum()
            e_s = (SW * robust((vp[: len(surf_t)] - ST).norm(dim=-1), reach)).sum() / SW.sum()
            loss = e_j + 0.5 * e_s
            if w_surface:
                q = vp.detach().numpy()
                dist, near = tree.query(q, workers=4)
                n = torch.tensor(vn[near], dtype=torch.float32)
                sd = ((vp - torch.tensor(v[near], dtype=torch.float32)) * n).sum(-1)
                ok = torch.tensor(dist < 12, dtype=torch.float32)
                w, air = (torch.tensor(a[idx], dtype=torch.float32) for a in (pull, slack))
                loss = loss + w_surface * (ok * (robust(torch.relu(sd), 3.0) + w * robust(torch.relu(-sd - air), 4.0))).mean() * 4
            pose = p[:136]
            over = torch.relu(p[li] - hi) + torch.relu(lo - p[li])
            prior = 0.002 * (pose[6:] ** 2).sum() + 3.0 * (pose[flexible] ** 2).sum() + 5 * (over ** 2).sum()
            prior = prior + 0.05 * (p[136:147] ** 2).sum() + 0.3 * (p[147:] ** 2).sum() + 0.03 * (s ** 2).sum()
            (loss + prior).backward()
            opt.step()
        log(f"  joints {e_j.item():.2f} surface-landmarks {e_s.item():.2f} total {loss.item():.2f} |shape| {s.norm().item():.2f}")

    with torch.no_grad():
        vp, skel = m(p, s)
        err = (skel[0][J] - JT).norm(dim=-1)
    dist, near = tree.query(vp.numpy())
    sd = ((vp.numpy() - v[near]) * vn[near]).sum(1)
    np.savez_compressed(d / "fit.npz", p=p.detach().numpy(), s=s.detach().numpy(), verts=vp.numpy(), faces=m.faces,
                        joint_t=skel[0].numpy(), joint_q=skel[1].numpy(), joint_s=skel[2].numpy())
    skin = pull > 0.55
    log(f"{d.name}: joint error median {err.median():.1f} max {err.max():.1f} cm ({m.joints[joints[int(err.argmax())]]}); "
        f"skin distance median {np.median(np.abs(sd[skin])):.2f} cm; body outside scan by >1 cm: {(sd > 1).mean():.1%}")


class Subset:
    """The same model restricted to some vertices."""

    def __init__(self, m, idx):
        self.base, self.shapes, self.si, self.sw, self.inv_bind = m.base[idx], m.shapes[:45, idx], m.si[idx], m.sw[idx], m.inv_bind

    rest = Mhr.rest
    skin = Mhr.skin


def robust(x, c):
    """Geman-McClure in centimetres: quadratic near zero, saturating past c."""
    return c * c * x * x / (c * c + x * x)


def main():
    args = sys.argv[1:]
    bare = set()
    if "--bare" in args:
        i = args.index("--bare")
        bare = set(args[i + 1].split(","))
        del args[i:i + 2]
    for a in args:
        fit(Path(a), bare)


if __name__ == "__main__":
    main()
