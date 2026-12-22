"""Solve finger angles for the standard hand shapes on the shipped skeleton, instead of guessing them.

uv run --project pipeline --with torch python -I pipeline/characters/solve_grips.py
Prints degrees for the HANDS table in src/scenes/characters-poses.ts (flex, side, twist as `turn()` defines them).
Works on bone centre lines, with a finger radius of 8 mm and a thumb radius of 10 mm.
"""
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch  # noqa: E402

import rig  # noqa: E402
from mhr import Mhr  # noqa: E402

m = Mhr(1, dtype=torch.float64)
P = rig.joint_positions(m, torch.zeros(204, dtype=torch.float64)) * 100
AX = rig.axes(m)
with torch.no_grad():
    T0 = m.skeleton(torch.zeros(204, dtype=torch.float64))[0].numpy()
TIP = {g: rig.to_runtime(T0[m.index[f"l_{g.lower()}_null"]]) * 100 for g in rig.FINGER_NAMES}
at = {n: P[i] for n, i in rig.INDEX.items()}
bone, flex = (np.array(AX["leftHand"][k]) for k in ("bone", "flex"))
PALM = np.cross(flex, bone)
PALM /= np.linalg.norm(PALM)
ACROSS = np.cross(bone, PALM)  # towards the thumb or the little finger


def turn(j, f, s=0.0, t=0.0):
    b, x = (np.array(AX[j][k]) for k in ("bone", "flex"))
    side = np.cross(b, x)
    side /= np.linalg.norm(side)
    return R.from_rotvec(x * np.radians(f)) * R.from_rotvec(side * np.radians(s)) * R.from_rotvec(b * np.radians(t))


def chain(g, angles):
    """Joint centres and tip of one finger, hand at rest. angles: [(flex, side, twist), (flex,), (flex,)]"""
    q, p, out = R.identity(), at[f"left{g}1"], [at[f"left{g}1"]]
    for k in (1, 2, 3):
        q = q * turn(f"left{g}{k}", *angles[k - 1])
        nxt = at[f"left{g}{k + 1}"] if k < 3 else TIP[g]
        p = p + q.apply(nxt - at[f"left{g}{k}"])
        out.append(p)
    return np.array(out)


def palm_depth(p):
    """Centimetres above the palm bones, measured towards the palm side."""
    return (p - at["leftMiddle1"]) @ PALM


def fingers(curl, lean, spread=0.0):
    return {g: chain(g, [(curl[0] + lean * i, spread * (1.5 - i)), (curl[1] + lean * i,), (curl[2],)]) for i, g in enumerate(rig.FINGER_NAMES[1:])}


def thumb(x):
    return chain("Thumb", [tuple(x[:3]), (x[3],), (x[4],)])


def solve_thumb(target_tip, target_joint, start=(10, 0, 0, 15, 15)):
    def cost(x):
        c = thumb(x)
        limits = np.array([(-30, 60), (-45, 45), (-50, 50), (-5, 70), (-10, 75)])
        over = np.maximum(0, x - limits[:, 1]) + np.maximum(0, limits[:, 0] - x)
        return ((c[3] - target_tip) ** 2).sum() + 0.35 * ((c[2] - target_joint) ** 2).sum() + 0.0009 * (x ** 2).sum() + (over ** 2).sum()
    best = min((minimize(cost, np.array(start) + d, method="Nelder-Mead", options=dict(maxiter=4000, fatol=1e-5)) for d in ((0, 0, 0, 0, 0), (0, 25, 25, 0, 0), (0, -25, -25, 0, 0))), key=lambda r: r.fun)
    return best.x, np.linalg.norm(thumb(best.x)[3] - target_tip)


def main():
    print("palm side", PALM.round(2), "thumb rest depth", palm_depth(TIP["Thumb"]).round(1), "index tip rest depth", palm_depth(TIP["Index"]).round(1))
    # Fist: finger pads rest on the palm, whose surface is about 1.6 cm in front of the knuckle centres.
    def fist_cost(x):
        f = fingers(x[:3], x[3])
        tips = np.array([c[3] for c in f.values()])
        depth = (palm_depth(tips) - 2.4) ** 2
        reach_back = np.array([(c[3] - c[0]) @ bone for c in f.values()])
        return depth.sum() + 0.3 * ((reach_back + 2.2) ** 2).sum() + 0.002 * ((x[:3] - np.array([82, 100, 62])) ** 2).sum() + 0.02 * x[3] ** 2
    x = minimize(fist_cost, [80, 98, 60, 2], method="Nelder-Mead").x
    f = fingers(x[:3], x[3])
    print("fist curl", x.round(0), "tip depths", [round(float(palm_depth(c[3])), 1) for c in f.values()])
    # The thumb lies across the middle bones of index and middle finger.
    mid = (f["Middle"][1] + f["Middle"][2]) / 2
    idx = (f["Index"][1] + f["Index"][2]) / 2
    n = np.cross(f["Index"][2] - f["Index"][1], ACROSS)
    n /= np.linalg.norm(n)
    n = n if n @ PALM > 0 else -n
    t, e = solve_thumb(mid + n * 1.9, idx + n * 1.9 + (idx - mid) * 0.4)
    print("fist thumb", t.round(0), "miss cm", round(e, 2))

    for name, radius, curl0 in (("bar 40 mm", 2.0, (55, 70, 40)), ("pistol grip 34 x 48 mm", 2.1, (45, 72, 45)), ("rail 90 mm", 4.5, (35, 45, 25))):
        # A cylinder across the palm just under the knuckles; bones stay one finger radius off its surface.
        c = at["leftMiddle1"] - bone * 0.6 + PALM * (radius + 1.25)
        axis = ACROSS

        def off(p):
            d = p - c
            return np.linalg.norm(d - np.outer(d @ axis, axis), axis=1) - radius - 0.75

        def cost(x):
            s = 0
            for ch in fingers(x[:3], x[3]).values():
                pts = np.concatenate([np.linspace(ch[k], ch[k + 1], 5) for k in range(3)])
                s += (off(pts) ** 2).sum()
            return s + 0.0005 * ((x[:3] - np.array(curl0)) ** 2).sum()
        x = minimize(cost, [*curl0, 0], method="Nelder-Mead").x
        f = fingers(x[:3], x[3])
        d = -bone * 0.1 + PALM * 1.0
        d /= np.linalg.norm(d)
        index_mid = f["Index"][2]
        t, e = solve_thumb(index_mid + (index_mid - c) / np.linalg.norm(index_mid - c) * 0.6 - ACROSS * 0 + PALM * 0.4, c + (bone * 0.2 + PALM) * (radius + 1.0) + (at["leftIndex1"] - at["leftMiddle1"]) * 1.1)
        print(name, "curl", x.round(0), "thumb", t.round(0), "miss", round(e, 2))


if __name__ == "__main__":
    main()
