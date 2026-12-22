"""Detect body and hand landmarks in the ring renders and triangulate them robustly.

uvx --python 3.12 --with numpy --from mediapipe python -I pipeline/characters/landmarks.py VIEWDIR [VIEWDIR ...]
Writes VIEWDIR/landmarks.json: {"pose": [[x,y,z,conf]*33], "left": [..21], "right": [..21]} in scan space.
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
    X = np.linalg.svd(A)[2][-1]
    return X[:3] / X[3]


def reproject(P, X):
    h = P @ np.append(X, 1)
    return h[:2] / h[2]


def robust(obs, tol):
    """obs: [(P, xy)]. Exhaustive two-view RANSAC, then a refit on the inliers."""
    best = []
    for a, b in combinations(range(len(obs)), 2):
        X = triangulate([obs[a][0], obs[b][0]], [obs[a][1], obs[b][1]])
        keep = [i for i, (P, xy) in enumerate(obs) if np.linalg.norm(reproject(P, X) - xy) < tol]
        if len(keep) > len(best):
            best = keep
    if len(best) < 3:
        return [0.0, 0.0, 0.0, 0.0]
    X = triangulate([obs[i][0] for i in best], [obs[i][1] for i in best])
    return [*X.tolist(), len(best) / len(obs) * min(1.0, len(best) / 6)]


def run(d, pose, hand):
    c = json.loads((d / "cams.json").read_text())
    Ps, res = np.array(c["P"]), c["res"]
    images = [mp.Image.create_from_file(str(d / f"v{i:02d}.jpg")) for i in range(len(Ps))]
    body = [[] for _ in range(33)]
    for P, im in zip(Ps, images):
        r = pose.detect(im)
        if not r.pose_landmarks:
            continue
        for k, q in enumerate(r.pose_landmarks[0]):
            if q.visibility > 0.5:
                body[k].append((P, np.array([q.x, q.y]) * res))
    P3 = [robust(o, 14) if len(o) >= 3 else [0.0] * 4 for o in body]
    out = {"pose": P3}
    # Crop around each triangulated wrist: the hand detector needs a large hand.
    for side, w, idx in (("left", 15, 19), ("right", 16, 20)):
        obs = [[] for _ in range(21)]
        W, F = np.array(P3[w]), np.array(P3[idx])
        if W[3] > 0:
            centre = W[:3] + ((F[:3] - W[:3]) * 0.7 if F[3] > 0 else 0)
            for P, im in zip(Ps, images):
                p = reproject(P, centre)
                half = 70
                x0, y0 = (np.clip(p - half, 0, res - 2 * half)).astype(int)
                a = im.numpy_view()[y0:y0 + 2 * half, x0:x0 + 2 * half, :3]
                a = np.ascontiguousarray(np.kron(a, np.ones((4, 4, 1), np.uint8)))
                r = hand.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=a))
                for lm, hd in zip(r.hand_landmarks, r.handedness):
                    # The detector names hands as in an unmirrored photograph of the person.
                    if hd[0].category_name.lower() != side or hd[0].score < 0.6:
                        continue
                    for k, q in enumerate(lm):
                        obs[k].append((P, np.array([q.x, q.y]) * 2 * half + (x0, y0)))
        out[side] = [robust(o, 6) if len(o) >= 3 else [0.0] * 4 for o in obs]
    (d / "landmarks.json").write_text(json.dumps(out))
    n = [sum(q[3] > 0 for q in out[k]) for k in ("pose", "left", "right")]
    print(d.name, "pose", n[0], "/33 left", n[1], "/21 right", n[2], "/21", flush=True)


def main():
    pose = V.PoseLandmarker.create_from_options(V.PoseLandmarkerOptions(
        base_options=BASE(model_asset_path=str(MODELS / "pose_landmarker_heavy.task"))))
    hand = V.HandLandmarker.create_from_options(V.HandLandmarkerOptions(
        base_options=BASE(model_asset_path=str(MODELS / "hand_landmarker.task")), num_hands=2,
        min_hand_detection_confidence=0.3))
    for d in sys.argv[1:]:
        run(Path(d), pose, hand)


if __name__ == "__main__":
    main()
