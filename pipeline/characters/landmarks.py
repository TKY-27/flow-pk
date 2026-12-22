"""Detect body, hand or face landmarks in the calibrated renders and triangulate them robustly.

uvx --python 3.12 --with numpy --from mediapipe python -I pipeline/characters/landmarks.py VIEWDIR [VIEWDIR ...]
Writes VIEWDIR/landmarks.json with [x, y, z, confidence] rows in the space of the renders:
body: "pose" (33), "left" (21), "right" (21).  hand: "hand" (21).  face: "face" (478).
"""
import json
import sys
from itertools import combinations
from pathlib import Path

import mediapipe as mp
import numpy as np

MODELS = Path(__file__).resolve().parents[2] / "vendor-eval/mediapipe"
V = mp.tasks.vision
BASE = mp.tasks.BaseOptions


def triangulate(Ps, xy):
    A = np.concatenate([np.stack([x * P[2] - P[0], y * P[2] - P[1]]) for P, (x, y) in zip(Ps, xy)])
    A /= np.linalg.norm(A[:, :3], axis=1, keepdims=True)
    X = np.linalg.svd(A)[2][-1]
    return X[:3] / X[3]


def reproject(P, X):
    h = P @ np.append(X, 1)
    return h[:2] / h[2]


def robust(obs, tol):
    """obs: [(P, xy)]. Exhaustive two-view RANSAC, then a refit on the inliers."""
    if len(obs) < 3:
        return [0.0] * 4
    best = []
    for a, b in combinations(range(len(obs)), 2):
        X = triangulate([obs[a][0], obs[b][0]], [obs[a][1], obs[b][1]])
        keep = [i for i, (P, xy) in enumerate(obs) if np.linalg.norm(reproject(P, X) - xy) < tol]
        if len(keep) > len(best):
            best = keep
    if len(best) < 3:
        return [0.0] * 4
    X = triangulate([obs[i][0] for i in best], [obs[i][1] for i in best])
    return [*X.tolist(), len(best) / len(obs) * min(1.0, len(best) / 6)]


def body(Ps, res, images, tools):
    seen = [[] for _ in range(33)]
    for P, im in zip(Ps, images):
        r = tools["pose"].detect(im)
        if r.pose_landmarks:
            for k, q in enumerate(r.pose_landmarks[0]):
                if q.visibility > 0.5:
                    seen[k].append((P, np.array([q.x, q.y]) * res))
    out = {"pose": [robust(o, 14) for o in seen]}
    # Crop around each triangulated wrist: the hand detector needs a large hand.
    for side, w, idx in (("left", 15, 19), ("right", 16, 20)):
        obs = [[] for _ in range(21)]
        W, F = np.array(out["pose"][w]), np.array(out["pose"][idx])
        if W[3] > 0:
            centre, half = W[:3] + ((F[:3] - W[:3]) * 0.7 if F[3] > 0 else 0), 70
            for P, im in zip(Ps, images):
                x0, y0 = np.clip(reproject(P, centre) - half, 0, res - 2 * half).astype(int)
                a = im.numpy_view()[y0:y0 + 2 * half, x0:x0 + 2 * half, :3]
                a = np.ascontiguousarray(np.kron(a, np.ones((4, 4, 1), np.uint8)))
                r = tools["hand"].detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=a))
                for lm, hd in zip(r.hand_landmarks, r.handedness):
                    # The detector names hands as in an unmirrored photograph of the person.
                    if hd[0].category_name.lower() == side and hd[0].score > 0.6:
                        for k, q in enumerate(lm):
                            obs[k].append((P, np.array([q.x, q.y]) * 2 * half + (x0, y0)))
        out[side] = [robust(o, 6) for o in obs]
    return out


def single(Ps, res, images, tool, field, count, tol):
    seen = [[] for _ in range(count)]
    for P, im in zip(Ps, images):
        found = getattr(tool.detect(im), field)
        if found:
            for k, q in enumerate(found[0][:count]):
                seen[k].append((P, np.array([q.x, q.y]) * res))
    return [robust(o, tol) for o in seen]


def main():
    def make(cls, opt, model, **kw):
        return cls.create_from_options(opt(base_options=BASE(model_asset_path=str(MODELS / model)), **kw))

    tools = {
        "pose": make(V.PoseLandmarker, V.PoseLandmarkerOptions, "pose_landmarker_heavy.task"),
        "hand": make(V.HandLandmarker, V.HandLandmarkerOptions, "hand_landmarker.task", num_hands=2, min_hand_detection_confidence=0.3),
        "face": make(V.FaceLandmarker, V.FaceLandmarkerOptions, "face_landmarker.task", min_face_detection_confidence=0.3),
    }
    for d in map(Path, sys.argv[1:]):
        c = json.loads((d / "cams.json").read_text())
        Ps, res = np.array(c["P"]), c["res"]
        images = [mp.Image.create_from_file(str(d / f"v{i:02d}.jpg")) for i in range(len(Ps))]
        if c["kind"] == "body":
            out = body(Ps, res, images, tools)
        elif c["kind"] == "hand":
            out = {"hand": single(Ps, res, images, tools["hand"], "hand_landmarks", 21, 25)}
        else:
            out = {"face": single(Ps, res, images, tools["face"], "face_landmarks", 478, 6)}
        (d / "landmarks.json").write_text(json.dumps(out))
        print(d.name, {k: f"{sum(q[3] > 0 for q in v)}/{len(v)}" for k, v in out.items()}, flush=True)


if __name__ == "__main__":
    main()
