# /// script
# requires-python = ">=3.11"
# dependencies = ["opencv-python-headless", "numpy"]
# ///
"""Camera motion from POV footage of someone moving over roughly flat ground.

  uv run tools/reference/motion/headmotion.py track CLIP [--from S --to S] [--hfov 118]   -> build/motion/track_<id>.npz
  uv run tools/reference/motion/headmotion.py calib CLIP --from S --to S                  -> residual against assumed HFOV
  uv run tools/reference/motion/headmotion.py selftest                                    -> recovers a known synthetic motion

Method: Lucas-Kanade tracks between consecutive frames, undistorted with an equidistant fisheye model, give a
homography H = R + t n'/d induced by the ground. Its decomposition gives the rotation R, the translation in units of
camera height d and the ground normal n. EYE converts to metres. Camera axes: x right, y down, z forward.
Limits: assumed HFOV scales all angles, assumed eye height scales all lengths, rolling shutter is ignored.
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MEDIA = ROOT / "reference/media/motion"
OUT = ROOT / "build/motion"
EYE = 1.60  # m, camera height above ground while running, adult of 1.75 m
W = 960


def find(clip: str) -> str:
    return clip if Path(clip).exists() else str(next(MEDIA.glob(f"*_{clip}.mp4")))


def undistort(p: np.ndarray, w: int, h: int, hfov: float) -> np.ndarray:
    """Pixels to normalised pinhole coordinates, r = f * theta. Points beyond 62 degrees off axis become nan.

    A negative hfov means an ordinary perspective image, which is what games render.
    """
    if hfov < 0:
        return (p - np.array([w / 2, h / 2])) * np.tan(np.radians(-hfov / 2)) / (w / 2)
    f = (w / 2) / np.radians(hfov / 2)
    q = p - np.array([w / 2, h / 2])
    r = np.linalg.norm(q, axis=1)
    th = r / f
    s = np.where(r > 1e-6, np.tan(np.minimum(th, 1.1)) / np.maximum(r, 1e-6), 1 / f)
    out = q * s[:, None]
    out[th > np.radians(62)] = np.nan
    return out


def rotvec(R: np.ndarray) -> np.ndarray:
    return cv2.Rodrigues(R)[0].ravel()


def ground_motion(a: np.ndarray, b: np.ndarray, n_prev: np.ndarray, tol: float):
    """Rotation, translation/d, normal, inlier share and median residual for matched normalised points."""
    H, m = cv2.findHomography(a, b, cv2.RANSAC, tol, maxIters=1000, confidence=0.995)
    if H is None or m.sum() < 25:
        return None
    m = m.ravel().astype(bool)
    pr = cv2.perspectiveTransform(a[m][None], H)[0]
    res = float(np.median(np.linalg.norm(pr - b[m], axis=1)))
    k, Rs, ts, ns = cv2.decomposeHomographyMat(H, np.eye(3))
    best, score = None, -2.0
    for R, t, n in zip(Rs, ts, ns):
        n, t = n.ravel(), t.ravel()
        if n @ n_prev < 0:
            n, t = -n, -t
        s = n @ n_prev - 0.5 * np.linalg.norm(rotvec(R))
        if s > score:
            best, score = (R, t, n), s
    R, t, n = best
    return R, t, n, m.mean(), res


def rotation(a: np.ndarray, b: np.ndarray, tol: float) -> np.ndarray:
    """Camera rotation between frames for any static scene (five-point essential matrix), as a rotation vector."""
    try:
        E, m = cv2.findEssentialMat(a, b, np.eye(3), cv2.RANSAC, 0.99, tol, 200)
    except cv2.error:  # degenerate polynomial when nothing moves between two duplicated frames
        return np.full(3, np.nan)
    if E is None or E.shape != (3, 3):
        return np.full(3, np.nan)
    _, R, _, _ = cv2.recoverPose(E, a, b, np.eye(3), mask=m)
    v = rotvec(R)
    return v if np.linalg.norm(v) < 0.4 else np.full(3, np.nan)


def track(clip, t0, t1, hfov, step=1):
    cap = cv2.VideoCapture(find(clip))
    fps = cap.get(cv2.CAP_PROP_FPS)
    f0 = int(round((t0 or 0) * fps))
    f1 = int(round(t1 * fps)) if t1 else int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    prev, n, rows = None, np.array([0, np.cos(0.5), np.sin(0.5)]), []
    for i in range(f0, f1):
        ok, im = cap.read()
        if not ok:
            break
        if (i - f0) % step:
            continue
        h = round(W * im.shape[0] / im.shape[1])
        g = cv2.cvtColor(cv2.resize(im, (W, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        row, rot = [i] + [np.nan] * 12, np.full(3, np.nan)
        if prev is not None:
            p = cv2.goodFeaturesToTrack(prev, 350, 0.004, 12)
            if p is not None and len(p) > 40:
                kw = dict(winSize=(21, 21), maxLevel=4)
                q, s1, _ = cv2.calcOpticalFlowPyrLK(prev, g, p, None, **kw)
                r, s2, _ = cv2.calcOpticalFlowPyrLK(g, prev, q, None, **kw)
                good = (s1.ravel() == 1) & (s2.ravel() == 1) & (np.abs(p - r).reshape(-1, 2).max(1) < 0.7)
                a, b = (undistort(x[good].reshape(-1, 2).astype(float), W, h, hfov) for x in (p, q))
                keep = np.isfinite(a).all(1) & np.isfinite(b).all(1)
                share = keep.sum() / len(p)
                if keep.sum() > 40:
                    f = (W / 2) / np.radians(abs(hfov) / 2)
                    rot = rotation(a[keep], b[keep], 1.0 / f) * fps / step
                    sol = ground_motion(a[keep], b[keep], n, 2.0 / f)
                    if sol:
                        R, t, nm, inl, res = sol
                        n_pred = R @ n
                        if nm @ n > 0.9 and inl > 0.35:
                            nm2 = R @ nm
                            n_pred = n_pred + min(1, 3 / fps * step) * (nm2 - n_pred)
                        # keep the reference near a plausible head pitch when the ground is not visible
                        n = n_pred / np.linalg.norm(n_pred)
                        w = rotvec(R) * fps / step
                        row = [i, *w, *(-(R.T @ t) * EYE * fps / step), *n, inl, share, res * f]
            else:
                n = np.array([0, np.cos(0.5), np.sin(0.5)])
        rows.append(row + list(rot))
        prev = g
    return fps / step, np.array(rows, float)


def world(rows: np.ndarray) -> dict:
    """Per-frame quantities in a gravity frame. Angles in degrees, speeds in m/s, up positive.

    Pitch up, yaw right and roll clockwise (right ear down) are positive.
    """
    w, v, n = rows[:, 1:4], rows[:, 4:7], rows[:, 7:10]
    up = -n
    vz = (v * up).sum(1)
    horiz = v - vz[:, None] * up
    pitch_down = np.degrees(np.arctan2(n[:, 2], np.hypot(n[:, 0], n[:, 1])))
    roll = np.degrees(np.arctan2(n[:, 0], n[:, 1]))
    fwd = np.array([0, 0, 1.0]) - n[:, 2:3] * n
    fwd /= np.linalg.norm(fwd, axis=1, keepdims=True)
    right = np.cross(n, fwd)
    return dict(frame=rows[:, 0], speed=np.linalg.norm(horiz, axis=1), v_fwd=(horiz * fwd).sum(1),
                v_lat=(horiz * right).sum(1), v_up=vz, pitch=-pitch_down, roll=roll,
                w_pitch=-np.degrees((w * right).sum(1)), w_yaw=-np.degrees((w * n).sum(1)),
                w_roll=-np.degrees((w * fwd).sum(1)), inlier=rows[:, 10], share=rows[:, 11], res=rows[:, 12],
                # camera axes, any scene: pitch up, pan right, roll clockwise as the viewer sees the camera turn
                **{k: np.degrees(rows[:, 13 + j]) * sg for j, (k, sg) in enumerate((("c_pitch", -1), ("c_pan", -1), ("c_roll", -1)))})


def selftest() -> None:
    """Project random ground points from a known bobbing camera and check the recovered motion."""
    rng = np.random.default_rng(1)
    fps, hfov, h = 60.0, 118.0, 540
    f = (W / 2) / np.radians(hfov / 2)
    t = np.arange(120) / fps
    y_up = 0.04 * np.sin(2 * np.pi * 3 * t)
    pit = np.radians(-30 + 2.0 * np.sin(2 * np.pi * 3 * t + 1))
    rol = np.radians(1.5 * np.sin(2 * np.pi * 1.5 * t))

    def pose(i):
        cp, sp, cr, sr = np.cos(pit[i]), np.sin(pit[i]), np.cos(rol[i]), np.sin(rol[i])
        Rx = np.array([[1, 0, 0], [0, cp, sp], [0, -sp, cp]])  # world (x right, y down, z fwd) to camera, pitch up +
        Rz = np.array([[cr, sr, 0], [-sr, cr, 0], [0, 0, 1]])
        return Rz @ Rx, np.array([0, -(EYE + y_up[i]), 6.0 * t[i]])

    def project(R, c, P):
        X = (P - c) @ R.T
        th = np.arctan2(np.hypot(X[:, 0], X[:, 1]), X[:, 2])
        ph = np.arctan2(X[:, 1], X[:, 0])
        return np.c_[f * th * np.cos(ph) + W / 2, f * th * np.sin(ph) + h / 2], th

    n, rows = np.array([0, np.cos(0.5), np.sin(0.5)]), [[0] + [np.nan] * 15]
    for i in range(1, len(t)):
        P = np.c_[rng.uniform(-6, 6, 900), np.zeros(900), 6 * t[i] + rng.uniform(0.3, 12, 900)]
        (R0, c0), (R1, c1) = pose(i - 1), pose(i)
        (a, ta), (b, tb) = project(R0, c0, P), project(R1, c1, P)
        ok = (ta < 1) & (tb < 1) & (a[:, 1] > 0) & (a[:, 1] < h) & (a[:, 0] > 0) & (a[:, 0] < W)
        a, b = a[ok] + rng.normal(0, 0.1, (ok.sum(), 2)), b[ok] + rng.normal(0, 0.1, (ok.sum(), 2))
        R, tt, nm, inl, res = ground_motion(undistort(a, W, h, hfov), undistort(b, W, h, hfov), n, 2 / f)
        n = R @ n
        n = n + 0.05 * (R @ nm - n)
        n /= np.linalg.norm(n)
        Q = np.c_[rng.uniform(-6, 6, 500), rng.uniform(-6, 0, 500), 6 * t[i] + rng.uniform(1, 12, 500)]
        (qa, ta), (qb, tb) = project(R0, c0, Q), project(R1, c1, Q)
        ok = (ta < 1) & (tb < 1)
        a, b = (np.r_[u, v[ok] + rng.normal(0, 0.1, (ok.sum(), 2))] for u, v in ((a, qa), (b, qb)))
        rot = rotation(undistort(a, W, h, hfov), undistort(b, W, h, hfov), 1 / f) * fps
        rows.append([i, *(rotvec(R) * fps), *(-(R.T @ tt) * EYE * fps), *n, inl, 1, res * f, *rot])
    d = world(np.array(rows, float))
    s = slice(30, 119)
    checks = {
        "speed": (np.nanmean(d["speed"][s]), 6.0, 0.15),
        "vertical speed amplitude": (np.nanstd(d["v_up"][s]) * 2**.5, 0.04 * 2 * np.pi * 3, 0.08),
        "pitch amplitude": (np.nanstd(d["pitch"][s]) * 2**.5, 2.0, 0.25),
        "mean pitch": (np.nanmean(d["pitch"][s]), -30, 1.0),
        "roll amplitude": (np.nanstd(d["roll"][s]) * 2**.5, 1.5, 0.25),
    }
    for k, (got, want, tol) in checks.items():
        print(f"{k:26s} got {got:8.3f} want {want:8.3f}")
        assert abs(got - want) < tol, k
    true = {"c_pitch": np.gradient(np.degrees(pit)) * fps, "c_roll": np.gradient(np.degrees(rol)) * fps}
    for k, w in true.items():
        c = np.polyfit(w[s], d[k][s], 1)[0]
        print(f"{k} against truth slope {c:.2f}")
        assert abs(c - 1) < 0.1, k
    # rates must agree in sign and size with the derivative of the angles
    for a, w in (("pitch", "w_pitch"), ("roll", "w_roll")):
        c = np.polyfit(np.gradient(d[a][s]) * fps, d[w][s], 1)[0]
        print(f"{w} against d({a})/dt slope {c:.2f}")
        assert abs(c - 1) < 0.15, w


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["track", "calib", "selftest"])
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--from", dest="t0", type=float)
    ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("--hfov", type=float, default=118)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cmd == "selftest":
        sys.exit(selftest())
    if a.cmd == "calib":
        for hf in (80, 90, 100, 110, 118, 126, 134, 145):
            _, r = track(a.clip, a.t0, a.t1, hf)
            print(hf, "median residual px %.3f" % np.nanmedian(r[:, 12]), "inliers %.2f" % np.nanmedian(r[:, 10]))
        sys.exit()
    fps, r = track(a.clip, a.t0, a.t1, a.hfov)
    part = f"@{a.t0:g}" if a.t0 else ""
    out = OUT / f"track_{Path(find(a.clip)).stem.split('_', 1)[1]}{part}.npz"
    np.savez(out, fps=fps, hfov=a.hfov, **world(r))
    print(out.name, len(r), "frames, usable", int(np.isfinite(r[:, 1]).sum()))
