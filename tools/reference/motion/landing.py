# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Camera pitch, pan and roll around a contact, integrated from the rotation rates of a finished track.

uv run tools/reference/motion/landing.py TRACK CONTACT_FRAME [--before 0.4] [--after 1.4]
TRACK is the name after build/motion/track_, for example LUjR7gWmBvY@163.5. Angles are relative to the contact.
Rates come from background features, so frames with only hands or blur are interpolated. The share of
interpolated frames is printed: distrust anything above 0.2.
"""
import argparse
from pathlib import Path

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("track")
ap.add_argument("frame", type=int)
ap.add_argument("--before", type=float, default=0.4)
ap.add_argument("--after", type=float, default=1.4)
a = ap.parse_args()
z = np.load(Path(__file__).resolve().parents[3] / f"build/motion/track_{a.track}.npz")
fps, fr = float(z["fps"]), z["frame"]
i0 = int(np.flatnonzero(fr == a.frame)[0])
i, j = max(1, i0 - int(a.before * fps)), min(len(fr), i0 + int(a.after * fps))
t = (np.arange(i, j) - i0) / fps
out = {}
for k in ("c_pitch", "c_pan", "c_roll"):
    v = z[k][i:j].copy()
    bad = ~np.isfinite(v) | (np.abs(v) > 900)
    v[bad] = np.interp(t[bad], t[~bad], v[~bad])
    ang = np.cumsum(v) / fps
    out[k] = ang - ang[i0 - i]
    print(f"{k} interpolated {bad.mean():.2f}, peak rate {np.abs(v).max():.0f} deg/s at {1000 * t[np.argmax(np.abs(v))]:.0f} ms")
s = slice(None, None, max(1, round(fps * 0.05)))
print("ms     ", *(f"{1000 * x:5.0f}" for x in t[s]))
for k, v in out.items():
    print(k.ljust(7), *(f"{x:5.0f}" for x in v[s]))
