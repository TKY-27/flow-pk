"""The skin atlas: which part of MHR's texture space ships where, and per-texel geometry on it.

Atlas image 4096 x 2560. Head block 2048², hands block 2048² (0.17 mm per texel), arm strip 4096 x 512.
Source UVs run bottom-up (v up); atlas pixels run top-down, as in glTF.
"""
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
W, H = 4096, 2560
# name: source u0, v0, u1, v1, then pixel x, y, w, h
BLOCKS = {
    "head": (0.0, 0.0, 0.5, 0.5, 0, 512, 2048, 2048),
    "hands": (0.5, 0.0, 1.0, 0.5, 2048, 512, 2048, 2048),
    "arms": (0.0, 0.875, 0.5, 1.0, 0, 0, 4096, 512),
}


def to_pixels(uv, uv_faces):
    """Pixel corners per triangle (F,3,2) and the block of each triangle (-1 where the atlas does not carry it)."""
    c = uv[uv_faces]
    mid = c.mean(1)
    px, block = np.full(c.shape, -1.0), np.full(len(c), -1)
    for k, (u0, v0, u1, v1, x, y, w, h) in enumerate(BLOCKS.values()):
        s = (mid[:, 0] >= u0) & (mid[:, 0] < u1) & (mid[:, 1] >= v0) & (mid[:, 1] < v1)
        px[s, :, 0] = x + (c[s, :, 0] - u0) / (u1 - u0) * w
        px[s, :, 1] = y + (v1 - c[s, :, 1]) / (v1 - v0) * h
        block[s] = k
    return px, block


def rasterise(px, faces_used, scale=1.0):
    """Triangle id (int32, -1 empty) and barycentrics per texel centre."""
    h, w = int(H * scale), int(W * scale)
    ids = np.full((h, w), -1, np.int32)
    q = px * scale - 0.5
    for t in faces_used:
        # Round outwards a little: an overdrawn edge texel is harmless, a gap is not.
        cv2.fillConvexPoly(ids, np.round(q[t] * 16).astype(np.int32), int(t), lineType=cv2.LINE_8, shift=4)
    yy, xx = np.nonzero(ids >= 0)
    t = ids[yy, xx]
    a, b, c = q[t, 0], q[t, 1], q[t, 2]
    p = np.stack([xx, yy], 1).astype(float)
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    d = np.where(np.abs(d) < 1e-9, 1e-9, d)
    w1 = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (p[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / d
    w2 = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (p[:, 0] - a[:, 0])) / d
    bary = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1)
    return ids, (yy, xx), t, bary / bary.sum(1, keepdims=True)


def fill(img, ids):
    """Bleed used texels outwards so mip maps never pick up empty ones."""
    empty = (ids < 0).astype(np.uint8)
    _, lab = cv2.distanceTransformWithLabels(empty, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
    look = np.zeros(lab.max() + 1, np.int64)
    src = np.flatnonzero(ids.ravel() >= 0)
    look[lab.ravel()[src]] = src
    flat = img.reshape(-1, *img.shape[2:])
    return flat[look[lab.ravel()]].reshape(img.shape)


def tangents(v, f, px, normals):
    """Per-vertex unit tangents along +u of the atlas (px x), orthogonal to the normals, plus handedness.
    MHR has few texture seams; vertices on one get a tangent per side through `corner` data.
    Returns arrays per triangle corner: T (F,3,3), sign (F,)."""
    e1, e2 = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    d1, d2 = px[:, 1] - px[:, 0], px[:, 2] - px[:, 0]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    r = 1 / np.where(np.abs(det) < 1e-12, 1e-12, det)
    T = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r[:, None]
    B = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r[:, None]
    # Merge corners that share a vertex and a texture position.
    key = np.concatenate([f.reshape(-1, 1).astype(float), np.round(px.reshape(-1, 2), 2)], 1)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3))
    np.add.at(acc, inv, np.repeat(T, 3, 0))
    n = normals[f].reshape(-1, 3)
    t = acc[inv]
    t -= n * (t * n).sum(1, keepdims=True)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    # glTF bitangents point along +v of an image whose v runs down, which is +y in pixels.
    sign = np.sign((np.cross(np.cross(e1, e2), T) * B).sum(1))
    return t.reshape(-1, 3, 3), np.where(sign == 0, 1, sign)
