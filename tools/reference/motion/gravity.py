# /// script
# requires-python = ">=3.11"
# dependencies = ["opencv-python-headless", "numpy"]
# ///
"""Recover the capture rate of a slow-motion clip from free fall, static camera.

uv run tools/reference/motion/gravity.py CLIP FLIGHT_FROM FLIGHT_TO --stand FRAME [--height 1.78] [--roi x0,y0,x1,y1]

The silhouette centroid (difference to the median background) is fitted with a parabola between the two flight
frames. Scale comes from the silhouette height in the standing frame. capture fps = sqrt(g * px_per_m / a_px).
Perspective, silhouette changes and an assumed stature make this good to about 15 %: enough to tell 120 from 240.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np

MEDIA = Path(__file__).resolve().parents[3] / "reference/media/motion"
ap = argparse.ArgumentParser()
ap.add_argument("clip")
ap.add_argument("a", type=int)
ap.add_argument("b", type=int)
ap.add_argument("--stand", type=int, required=True)
ap.add_argument("--height", type=float, default=1.78)
ap.add_argument("--roi", default="0,0,1,1")
ap.add_argument("--trace", type=int, help="also print head-top height in cm every 8 frames up to this frame, 240 fps time")
a = ap.parse_args()

cap = cv2.VideoCapture(str(next(MEDIA.glob(f"*_{a.clip}.mp4"))))
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))


def read(i: int) -> np.ndarray:
    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    im = cap.read()[1]
    h, w = im.shape[:2]
    x0, y0, x1, y1 = map(float, a.roi.split(","))
    return cv2.GaussianBlur(im[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)], (5, 5), 0)


bg = np.median([read(i) for i in np.linspace(0, total * 0.95, 25).astype(int)], axis=0).astype(np.int16)


def person(im: np.ndarray):
    m = (np.abs(im.astype(np.int16) - bg).max(2) > 28).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15)))
    k, lab, st, cen = cv2.connectedComponentsWithStats(m)
    j = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    return st[j], cen[j]


st, _ = person(read(a.stand))
scale = st[cv2.CC_STAT_HEIGHT] / a.height
f = np.arange(a.a, a.b + 1, max(1, (a.b - a.a) // 30))
obs = [person(read(int(i))) for i in f]
y = np.array([c[1] for _, c in obs])
fit = np.polyfit(f, y, 2)
rms = np.std(y - np.polyval(fit, f))
acc = 2 * fit[0]
print(f"scale {scale:.0f} px/m, a {acc:.4f} px/frame^2, fit rms {rms:.1f} px, capture fps {np.sqrt(9.81 * scale / acc):.0f}")
if a.trace:
    f = np.arange(a.b, a.trace + 1, 8)
    top = np.array([person(read(int(i)))[0][cv2.CC_STAT_TOP] for i in f])
    print("ms", *((f - a.b) * 1000 // 240))
    print("cm", *np.round(-(top - top[0]) / scale * 100).astype(int))
