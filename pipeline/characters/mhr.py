"""Meta Momentum Human Rig (MHR, Apache-2.0) as a small differentiable torch model.

Reads only the plain arrays of the release (`rig.npz`, `lodN.npz`). It never loads the TorchScript file
that ships beside them, because that would execute code from a downloaded archive.
Units are centimetres, Y up, as in the release. Rotations are quaternions xyzw.
"""
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
MHR_DIR = ROOT / "vendor-eval/mhr"


def qmul(a, b):
    ax, ay, az, aw = a.unbind(-1)
    bx, by, bz, bw = b.unbind(-1)
    return torch.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                        aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def qrot(q, v):
    u = q[..., :3].expand_as(v)
    t = 2 * torch.cross(u, v, dim=-1)
    return v + q[..., 3:] * t + torch.cross(u, t, dim=-1)


def euler_q(r):
    """Rz * Ry * Rx, the Momentum order."""
    h = r / 2
    c, s = torch.cos(h), torch.sin(h)
    z = torch.zeros_like(c[..., 0])
    qx = torch.stack([s[..., 0], z, z, c[..., 0]], -1)
    qy = torch.stack([z, s[..., 1], z, c[..., 1]], -1)
    qz = torch.stack([z, z, s[..., 2], c[..., 2]], -1)
    return qmul(qz, qmul(qy, qx))


class Mhr:
    """`p` holds 204 parameters: 136 pose, then 68 skeleton scales. `shape` holds up to 45 identity, then 72 face weights."""

    def __init__(self, lod=1, dtype=torch.float32):
        r = np.load(MHR_DIR / "common/rig.npz", allow_pickle=False)
        m = np.load(MHR_DIR / f"lod{lod}/lod{lod}.npz", allow_pickle=False)

        def t(a):
            return torch.tensor(np.asarray(a), dtype=dtype)

        self.joints = [str(n) for n in r["joint_names"]]
        self.parents = r["joint_parents"].tolist()
        self.params = [str(n) for n in r["parameter_names"]]
        self.index = {n: i for i, n in enumerate(self.joints)}
        self.offsets, self.prerot = t(r["joint_offsets"]), t(r["joint_prerotations"])
        self.transform = t(r["parameter_transform"])[:, :204]
        self.inv_bind = t(r["inverse_bind_pose"])
        self.limits = (r["limit_parameter_index"], r["limit_min"], r["limit_max"])
        self.base, self.shapes = t(m["base_shape"]), t(m["shape_vectors"])
        self.faces = m["faces"].astype(np.int64)
        self.uv, self.uv_faces = m["texcoords"], m["texcoord_faces"].astype(np.int64)
        self.si, self.sw = torch.tensor(m["skin_indices"].astype(np.int64)), t(m["skin_weights"])

    def skeleton(self, p):
        """Global translation (127,3), rotation (127,4) and scale (127,) of every joint."""
        j = (self.transform @ p).view(-1, 7)
        lt = self.offsets + j[:, :3]
        lq = qmul(self.prerot, euler_q(j[:, 3:6]))
        ls = torch.exp2(j[:, 6])
        T, Q, S = [], [], []
        for i, par in enumerate(self.parents):
            if par < 0:
                T.append(lt[i])
                Q.append(lq[i])
                S.append(ls[i])
            else:
                T.append(T[par] + qrot(Q[par], lt[i] * S[par]))
                Q.append(qmul(Q[par], lq[i]))
                S.append(S[par] * ls[i])
        return torch.stack(T), torch.stack(Q), torch.stack(S)

    def rest(self, shape):
        return self.base + torch.einsum("k,kvc->vc", shape, self.shapes[: len(shape)])

    def skin(self, rest, skel):
        T, Q, S = skel
        bt, bq, bs = self.inv_bind[:, :3], self.inv_bind[:, 3:7], self.inv_bind[:, 7]
        q, s = qmul(Q, bq), S * bs
        t = T + qrot(Q, bt * S[:, None])
        i = self.si
        v = qrot(q[i], rest[:, None] * s[i][..., None]) + t[i]
        return (v * self.sw[..., None]).sum(1)

    def __call__(self, p, shape):
        skel = self.skeleton(p)
        return self.skin(self.rest(shape), skel), skel


def self_check():
    """Zero parameters must return the bind mesh, and bending an elbow must move only what hangs below it."""
    m = Mhr(1)
    p, s = torch.zeros(204), torch.zeros(45)
    v, (T, _, _) = m(p, s)
    err = (v - m.base).norm(dim=-1).max().item()
    print(f"bind reproduction: max vertex error {err:.6f} cm")
    assert err < 1e-2
    p[m.params.index("l_elbow_bend")] = 1.0
    w, (T2, _, _) = m(p, s)
    moved = (T2 - T).norm(dim=-1)
    below = [n for n, d in zip(m.joints, moved) if d > 1e-3]
    print("elbow moves", len(below), "joints; wrist by", round(moved[m.index["l_wrist"]].item(), 2), "cm")
    assert all(n.startswith("l_") for n in below) and moved[m.index["l_uparm"]] < 1e-4
    for n in ("l_uparm", "l_lowarm", "l_wrist", "c_head", "l_foot", "r_foot"):
        print(n, [round(x, 1) for x in T[m.index[n]].tolist()])


if __name__ == "__main__":
    self_check()
