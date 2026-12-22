"""Bake the hand sculpt into the skin atlas: tangent-space slopes, height in millimetres and finger coordinates.

uv run --project pipeline --with torch python -I pipeline/characters/hand_bake.py
Writes build/characters/maps/hands.npz and a preview. The right hand is the mirrored left one.
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas  # noqa: E402
from fit import FINGERS, regions, vertex_normals  # noqa: E402
from gltf_in import load_parts  # noqa: E402
from mhr import ROOT, Mhr  # noqa: E402

BUILD = ROOT / "build/characters"
FLIP = np.array([-1.0, 1.0, 1.0])


def mirror_map(base):
    """LOD0 vertex on the other side of the body for every vertex."""
    dist, near = cKDTree(base).query(base * FLIP)
    return near, dist


def rest_hands(m):
    """Rest-pose LOD0 vertices with the sculpted left hand and its mirror image blended in at the wrists."""
    z = np.load(BUILD / "wraps/hand800.npz")
    base = m.base.numpy()
    near, _ = mirror_map(base)
    delta = np.zeros_like(base)
    w = regions(m)["hand"]
    delta[z["idx"]] = z["rest"] - z["fitted"]
    fade = np.clip((w - 0.6) / 0.35, 0, 1)
    fade = (fade * fade * (3 - 2 * fade))[:, None]
    left = base[:, 0] > 0
    delta = np.where(left[:, None], delta * fade, 0)
    delta = np.where(left[:, None], delta, delta[near] * FLIP)
    return delta, z


def finger_frames(m, p=None):
    """Rest frames of the distal bones: origin, along, dorsal, lateral, length. Both sides."""
    with torch.no_grad():
        T, Q, _ = m.skeleton(torch.zeros(204, dtype=m.base.dtype) if p is None else p)
    from mhr import qrot
    out = {}
    for s in "lr":
        wrist = T[m.index[s + "_wrist"]].numpy()
        for g in FINGERS:
            j = m.index[f"{s}_{g}3"]
            a, tip = T[j].numpy(), T[m.index[f"{s}_{g}_null"]].numpy()
            along = tip - a
            L = np.linalg.norm(along)
            along /= L
            flex = qrot(Q[j], torch.tensor([0.0, 0.0, 1.0], dtype=Q.dtype)).numpy()
            dorsal = np.cross(flex, along)
            dorsal /= np.linalg.norm(dorsal)
            # Curling moves the tip towards the palm, so the dorsal side is the one facing away from the chain's bend.
            prev = T[m.index[f"{s}_{g}2"]].numpy()
            bend = np.cross(a - prev, tip - a)
            out[s + g] = dict(o=a, x=along, y=dorsal, z=np.cross(along, dorsal), L=L, wrist=wrist, bend=bend)
    return out


def main():
    m = Mhr(0, dtype=torch.float64)
    base = m.base.numpy()
    z = np.load(BUILD / "wraps/hand800.npz")
    px, block = atlas.to_pixels(m.uv, m.uv_faces)
    hand_w = regions(m)["hand"]
    near_v, _ = mirror_map(base)

    posed_l = np.full_like(base, np.nan)
    posed_l[z["idx"]] = z["posed"]
    posed = np.where((base[:, 0] > 0)[:, None], posed_l, posed_l[near_v] * FLIP)
    ok = ~np.isnan(posed).any(1)
    use = np.where((block == list(atlas.BLOCKS).index("hands")) & ok[m.faces].all(1))[0]
    posed = np.nan_to_num(posed)
    f = m.faces[use]
    vn = vertex_normals(posed, f)
    T, sign = atlas.tangents(posed, f, px[use], vn)

    tv, tf, _ = load_parts(ROOT / "vendor-eval/objaverse/hand800/model.glb")
    M = np.linalg.inv(z["to_file"])
    tv = tv @ M[:3, :3].T + M[:3, 3]
    tn = vertex_normals(tv, tf)
    ids, (yy, xx), t, bary = atlas.rasterise(px, use)
    row = np.searchsorted(use, t)  # `use` is sorted
    P = (posed[f[row]] * bary[..., None]).sum(1)
    N = (vn[f[row]] * bary[..., None]).sum(1)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    Tt = (T[row] * bary[..., None]).sum(1)
    Tt -= N * (Tt * N).sum(1, keepdims=True)
    Tt /= np.linalg.norm(Tt, axis=1, keepdims=True)
    Bt = np.cross(N, Tt) * sign[row][:, None]
    side = P[:, 0] > 0
    q = np.where(side[:, None], P, P * FLIP)
    dist, k = cKDTree(tv).query(q, k=8, workers=6)
    w = np.exp(-(dist / 0.028) ** 2) + 1e-9
    Nq = np.where(side[:, None], N, N * FLIP)
    w *= np.clip((tn[k] * Nq[:, None]).sum(-1), 0, 1) ** 2 + 1e-6
    w /= w.sum(1, keepdims=True)
    hi = (tn[k] * w[..., None]).sum(1)
    hi /= np.linalg.norm(hi, axis=1, keepdims=True)
    height = (((tv[k] - q[:, None]) * Nq[:, None]).sum(-1) * w).sum(1)
    hi = np.where(side[:, None], hi, hi * FLIP)
    nz = np.clip((hi * N).sum(1), 0.25, None)
    # Fade to the smooth surface where the sculpt ends at the wrist.
    fade = np.clip(((hand_w[f[row]] * bary).sum(1) - 0.55) / 0.35, 0, 1) * (dist[:, 0] < 0.12)
    slope = np.stack([(hi * Tt).sum(1) / nz, (hi * Bt).sum(1) / nz], 1) * fade[:, None]

    slopes = np.zeros((atlas.H, atlas.W, 2), np.float32)
    hmap = np.zeros((atlas.H, atlas.W), np.float32)
    slopes[yy, xx], hmap[yy, xx] = slope, height * fade * 10
    out = BUILD / "maps"
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "hands.npz", slopes=slopes[512:, 2048:].astype(np.float16), height=hmap[512:, 2048:].astype(np.float16))
    n = np.dstack([slopes, np.ones((atlas.H, atlas.W))])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    cv2.imwrite(str(out / "hands_normal.png"), ((n[512:, 2048:, ::-1] * 0.5 + 0.5) * 255).astype(np.uint8))
    print("texels", len(t), "height mm p1/p99", np.quantile(height * 10, [0.01, 0.99]).round(3), "slope p99", np.quantile(np.abs(slope), 0.99).round(3))


if __name__ == "__main__":
    main()
