# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Find steady running in the tracks written by headmotion.py and describe the head motion per step.

uv run tools/reference/motion/gait.py [--win 2.5] [--json OUT]      all build/motion/track_*.npz
uv run tools/reference/motion/gait.py --selftest

A window counts as steady running when 90 % of its frames tracked, forward speed is 1.5 to 10 m/s with little
drift, and vertical speed has a clear spectral line between 2.0 and 4.8 Hz (at least 35 % of its 1 to 10 Hz power
within 0.4 Hz). Windows are ranked by that share and must not overlap. Displacements are integrals of measured
speeds, harmonic by harmonic, so slow drift does not enter. Phase 0 is the lowest head position of a step.
"""
import argparse
import json
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[3] / "build/motion"


def fill(x: np.ndarray) -> np.ndarray:
    ok = np.isfinite(x)
    return np.interp(np.arange(len(x)), np.flatnonzero(ok), x[ok])


def harmonic(x: np.ndarray, t: np.ndarray, f: float) -> complex:
    """Complex amplitude c with x ~ Re(c exp(i 2 pi f t)), least squares together with offset and trend."""
    A = np.c_[np.cos(2 * np.pi * f * t), -np.sin(2 * np.pi * f * t), np.ones_like(t), t]
    a, b, *_ = np.linalg.lstsq(A, x, rcond=None)[0]
    return a + 1j * b


def share(x: np.ndarray, fps: float, f: float, lo=1.0, hi=10.0, tol=0.4) -> float:
    n = 4096
    X = np.abs(np.fft.rfft((x - np.polyval(np.polyfit(np.arange(len(x)), x, 1), np.arange(len(x)))) * np.hanning(len(x)), n))**2
    fr = np.fft.rfftfreq(n, 1 / fps)
    b = (fr >= lo) & (fr <= hi)
    return float(X[b & (np.abs(fr - f) < tol)].sum() / X[b].sum())


def step_freq(vup: np.ndarray, t: np.ndarray, lo: float = 2.0) -> float:
    fs = np.arange(lo, 4.8, 0.02)
    return float(fs[np.argmax([abs(harmonic(vup, t, f)) for f in fs])])


def describe(d: dict, s: slice, fps: float) -> dict | None:
    g = {k: np.asarray(d[k][s], float) for k in ("v_fwd", "speed", "v_up", "v_lat", "pitch", "roll", "w_pitch", "w_yaw", "w_roll", "share", "inlier")}
    if np.isfinite(g["v_up"]).mean() < 0.9:
        return None
    g = {k: fill(v) for k, v in g.items()}
    t = np.arange(len(g["v_up"])) / fps
    sp = g["v_fwd"]
    m = float(np.median(sp))
    if not 1.5 < m < 10 or np.std(sp) / m > 0.35 or np.median(g["inlier"]) < 0.5:
        return None
    f = step_freq(g["v_up"], t)
    q = share(g["v_up"], fps, f)
    if q < 0.35:
        return None
    z1, z2 = (harmonic(g["v_up"], t, k * f) / (2j * np.pi * k * f) for k in (1, 2))
    rot = lambda c, k: c * np.exp(-1j * k * (np.angle(z1) - np.pi))  # phase 0 at the lowest point of the step
    r = dict(speed=m, cadence=f, step_length=m / f, line_share=q, bob_pp_cm=200 * abs(z1), bob_h2_cm=200 * abs(z2),
             look_down_deg=float(-np.median(g["pitch"])))
    for name, k in (("pitch", 1), ("yaw", 0.5), ("roll", 0.5), ("pitch_half", 0.5), ("roll_step", 1), ("yaw_step", 1)):
        ch = name.split("_")[0]
        c = harmonic(g[f"w_{ch}"], t, k * f) / (2j * np.pi * k * f)
        r[f"{name}_pp_deg"] = 2 * abs(c)
        if k == 1:
            r[f"{name}_phase"] = float(np.degrees(np.angle(rot(c, 1))) % 360)
    lat = harmonic(g["v_lat"], t, f / 2) / (1j * np.pi * f)
    r["sway_pp_cm"] = 200 * abs(lat)
    for ch in ("pitch", "yaw", "roll"):
        r[f"{ch}_rate_rms"] = float(np.std(g[f"w_{ch}"]))
        r[f"{ch}_rate_p95"] = float(np.percentile(np.abs(g[f"w_{ch}"] - np.median(g[f"w_{ch}"])), 95))
        w = g[f"w_{ch}"] - g[f"w_{ch}"].mean()
        X = np.abs(np.fft.rfft(w * np.hanning(len(w)), 2048))**2
        fr = np.fft.rfftfreq(2048, 1 / fps)
        for lo, hi in ((0.2, 1), (1, 2.2), (2.2, 4.8), (4.8, 10), (10, 25)):
            r[f"{ch}_band_{lo}_{hi}"] = float(X[(fr >= lo) & (fr < hi)].sum() / X[(fr >= 0.2) & (fr < 25)].sum())
    return r


def describe_rotation(d: dict, s: slice, fps: float) -> dict | None:
    """Camera-axis rotation per step, for windows where the ground plane is not usable. No speed, no centimetres."""
    g = {k: np.asarray(d[k][s], float) for k in ("c_pitch", "c_pan", "c_roll")}
    if min(np.isfinite(v).mean() for v in g.values()) < 0.9:
        return None
    med = {k: np.nanmedian(np.abs(v)) for k, v in g.items()}
    g = {k: fill(np.where(np.abs(v) > 12 * med[k] + 60, np.nan, v)) for k, v in g.items()}  # drop cuts and failures
    t = np.arange(len(g["c_pitch"])) / fps
    f = step_freq(g["c_pitch"], t, 2.3)
    q = share(g["c_pitch"], fps, f)
    qr = max(share(g[k], fps, f / 2, 0.8) for k in ("c_pan", "c_roll"))
    if q < 0.45 or qr < 0.25 or not 2.35 < f < 4.7:
        return None
    r = dict(cadence=f, line_share=q, stride_share=qr)
    for k, h in (("c_pitch", 1), ("c_pan", 0.5), ("c_roll", 0.5), ("c_pitch", 0.5), ("c_pitch", 2)):
        r[f"{k}@{h}_pp_deg"] = 2 * abs(harmonic(g[k], t, h * f)) / (2 * np.pi * h * f)
    for k, v in g.items():
        r[f"{k}_rms"] = float(np.std(v))
        r[f"{k}_p95"] = float(np.percentile(np.abs(v - np.median(v)), 95))
        X = np.abs(np.fft.rfft((v - v.mean()) * np.hanning(len(v)), 2048))**2
        fr = np.fft.rfftfreq(2048, 1 / fps)
        for lo, hi in ((0.2, 1), (1, 2.2), (2.2, 4.8), (4.8, 10)):
            r[f"{k}_band_{lo}_{hi}"] = float(X[(fr >= lo) & (fr < hi)].sum() / X[(fr >= 0.2) & (fr < 10)].sum())
    return r


def scan(path: Path, win: float, describe=describe) -> list[dict]:
    z = np.load(path)
    d, fps = {k: z[k] for k in z.files if z[k].ndim}, float(z["fps"])
    n, cand = int(win * fps), []
    for a in range(0, len(d["frame"]) - n, max(1, n // 10)):
        r = describe(d, slice(a, a + n), fps)
        if r:
            cand.append((r["line_share"], a, r))
    out, used = [], []
    for _, a, r in sorted(cand, key=lambda c: -c[0]):
        if all(abs(a - u) >= n for u in used):
            used.append(a)
            out.append(dict(clip=path.stem[6:], start=round(float(d["frame"][a] / fps), 2), **r))
    return sorted(out, key=lambda r: r["start"])


def selftest() -> None:
    fps, t = 60.0, np.arange(150) / 60
    f = 3.0
    d = dict(v_up=0.04 * 2 * np.pi * f * np.cos(2 * np.pi * f * t), v_fwd=6 + 0 * t, speed=6 + 0 * t,
             v_lat=0 * t, pitch=-20 + 0 * t, roll=0 * t, w_yaw=0 * t, share=1 + 0 * t, inlier=1 + 0 * t,
             w_pitch=1.5 * 2 * np.pi * f * np.cos(2 * np.pi * f * t + np.pi),
             w_roll=2 * np.pi * f / 2 * np.cos(np.pi * f * t))
    r = describe(d, slice(0, 150), fps)
    assert abs(r["cadence"] - 3) < 0.03 and abs(r["bob_pp_cm"] - 8) < 0.2, r
    assert abs(r["pitch_pp_deg"] - 3) < 0.1 and abs(r["roll_pp_deg"] - 2) < 0.1, r
    assert min(r["pitch_phase"], 360 - r["pitch_phase"]) < 5, r  # pitch up when the head is lowest
    print("ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--win", type=float, default=2.5)
    ap.add_argument("--json")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    rows = [r for p in sorted(OUT.glob("track_*.npz")) for r in scan(p, a.win)]
    cols = ("speed", "cadence", "step_length", "line_share", "bob_pp_cm", "sway_pp_cm", "look_down_deg", "pitch_pp_deg", "pitch_phase", "yaw_pp_deg", "roll_pp_deg", "pitch_rate_rms", "yaw_rate_rms", "roll_rate_rms")
    print("clip".ljust(18), "start", *(c[:9].rjust(9) for c in cols))
    for r in rows:
        print(r["clip"].ljust(18), f"{r['start']:6.1f}", *(f"{r[c]:9.2f}" for c in cols))
    rot = [r for p in sorted(OUT.glob("track_*.npz")) for r in scan(p, a.win, describe_rotation)]
    cols = ("cadence", "line_share", "stride_share", "c_pitch@1_pp_deg", "c_pitch@0.5_pp_deg", "c_pan@0.5_pp_deg", "c_roll@0.5_pp_deg", "c_pitch_rms", "c_pan_rms", "c_roll_rms")
    print("\nrotation only".ljust(18), " start", *(c.replace("c_", "").replace("_deg", "")[:12].rjust(12) for c in cols))
    for r in rot:
        print(r["clip"].ljust(18), f"{r['start']:6.1f}", *(f"{r[c]:12.2f}" for c in cols))
    # the raw set of the standard: no in-camera stabilisation, no games, no hard steering, running cadence
    raw = [r for r in rot if not r["clip"].startswith(("RAL", "MHh", "48O", "5j0", "MGh")) and r["c_pan_rms"] < 100 and r["cadence"] > 2.6]
    for c in cols if raw else ():
        print("raw median, min, max", c, np.round([f([r[c] for r in raw]) for f in (np.median, min, max)], 2), len(raw))
    if a.json:
        Path(a.json).write_text(json.dumps(dict(ground=rows, rotation=rot), indent=1))
