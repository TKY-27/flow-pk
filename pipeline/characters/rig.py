"""The one runtime skeleton every character ships with, and how MHR's 127 joints fold into it.

Runtime space: metres, Y up. The character stands at the origin and faces -Z, so its left hand is at -X.
Rest pose: MHR's A-pose, arms about 45 degrees down. Every joint's rest rotation is the identity in model space, so a
joint's local rotation is simply "how far it has turned from rest", about model axes. `axes()` gives the useful ones.
Animate the primary joints. The *Roll joints carry skin twist and are driven from them (see `ROLLS`).
"""
import numpy as np
import torch

from mhr import qrot

FINGER_NAMES = ("Thumb", "Index", "Middle", "Ring", "Pinky")


def _table():
    """(name, parent, MHR joint that supplies the position)."""
    t = [("root", None, None), ("hips", "root", "root"), ("spine1", "hips", "c_spine0"), ("spine2", "spine1", "c_spine1"),
         ("spine3", "spine2", "c_spine2"), ("chest", "spine3", "c_spine3"), ("neck", "chest", "c_neck"), ("head", "neck", "c_head"),
         ("jaw", "head", "c_jaw"), ("leftEye", "head", "l_eye"), ("rightEye", "head", "r_eye")]
    for s, p in (("left", "l_"), ("right", "r_")):
        t += [(s + "Shoulder", "chest", p + "clavicle"), (s + "UpperArm", s + "Shoulder", p + "uparm"),
              (s + "UpperArmRoll", s + "UpperArm", p + "uparm"), (s + "Forearm", s + "UpperArm", p + "lowarm"),
              (s + "ForearmRoll1", s + "Forearm", p + "lowarm_twist2_proc"), (s + "ForearmRoll2", s + "Forearm", p + "wrist"),
              (s + "Hand", s + "Forearm", p + "wrist")]
        for g in FINGER_NAMES:
            for k in (1, 2, 3):
                t.append((f"{s}{g}{k}", f"{s}{g}{k - 1}" if k > 1 else s + "Hand", f"{p}{g.lower()}{k}"))
        t += [(s + "Thigh", "hips", p + "upleg"), (s + "ThighRoll", s + "Thigh", p + "upleg"), (s + "Calf", s + "Thigh", p + "lowleg"),
              (s + "CalfRoll", s + "Calf", p + "foot"), (s + "Foot", s + "Calf", p + "talocrural"), (s + "Toes", s + "Foot", p + "ball")]
    return t


TABLE = _table()
NAMES = [n for n, _, _ in TABLE]
INDEX = {n: i for i, n in enumerate(NAMES)}
PARENT = [INDEX[p] if p else -1 for _, p, _ in TABLE]

# Roll joint: the joint whose twist about the bone drives it, and the share it takes.
ROLLS = {}
for _s in ("left", "right"):
    ROLLS[_s + "UpperArmRoll"] = (_s + "UpperArm", -1.0)
    ROLLS[_s + "ForearmRoll1"] = (_s + "Hand", 0.5)
    ROLLS[_s + "ForearmRoll2"] = (_s + "Hand", 1.0)
    ROLLS[_s + "ThighRoll"] = (_s + "Thigh", -1.0)
    ROLLS[_s + "CalfRoll"] = (_s + "Foot", 1.0)


def fold(mhr_joint):
    """Runtime joints and shares that replace one MHR joint."""
    n = mhr_joint
    fixed = {"body_world": "hips", "root": "hips", "c_spine0": "spine1", "c_spine1": "spine2", "c_spine2": "spine3", "c_spine3": "chest",
             "c_neck": "neck", "c_neck_twist0_proc": "chest", "c_head": "head", "c_jaw": "jaw", "l_eye": "leftEye", "r_eye": "rightEye"}
    if n in fixed:
        return [(fixed[n], 1.0)]
    if n == "c_neck_twist1_proc":
        return [("neck", 0.5), ("chest", 0.5)]
    if n.startswith("c_"):
        return [("jaw" if "tongue" in n or "teeth" in n or "jaw" in n else "head", 1.0)]
    if "eye" in n:
        return [("leftEye" if n[0] == "l" else "rightEye", 1.0)]
    s, b = ("left" if n[0] == "l" else "right"), n[2:]
    level = {f"twist{k}_proc": k for k in range(5)}
    for limb, main, roll in (("uparm", "UpperArm", "UpperArmRoll"), ("upleg", "Thigh", "ThighRoll")):
        if b == limb:
            return [(s + main, 1.0)]
        if b.startswith(limb + "_"):
            f = level[b[len(limb) + 1:]] / 4
            return [(s + main, f), (s + roll, 1 - f)]
    if b.startswith("lowarm_"):
        f = level[b[7:]] * 0.2
        lo, hi, r = ("Forearm", "ForearmRoll1", f * 2) if f < 0.5 else ("ForearmRoll1", "ForearmRoll2", f * 2 - 1)
        return [(s + lo, 1 - r), (s + hi, r)]
    if b.startswith("lowleg_"):
        f = level[b[7:]] * 0.2
        return [(s + "Calf", 1 - f), (s + "CalfRoll", f)]
    simple = {"clavicle": "Shoulder", "lowarm": "Forearm", "wrist_twist": "ForearmRoll2", "wrist": "Hand", "pinky0": "Hand", "thumb0": "Hand",
              "lowleg": "Calf", "foot": "CalfRoll", "talocrural": "Foot", "subtalar": "Foot", "transversetarsal": "Foot", "ball": "Toes"}
    if b in simple:
        return [(s + simple[b], 1.0)]
    for g in FINGER_NAMES:
        if b.startswith(g.lower()):
            k = b[len(g):]
            return [(f"{s}{g}{'3' if k == '_null' else k}", 1.0)]
    raise KeyError(n)


def to_runtime(v):
    """MHR centimetres facing +Z to runtime metres facing -Z."""
    return np.asarray(v) * np.array([-0.01, 0.01, -0.01])


def fold_weights(m, indices, weights):
    """MHR skin weights (N,8) to a dense (N, joints) matrix on the runtime skeleton."""
    F = np.zeros((len(m.joints), len(NAMES)))
    for j, n in enumerate(m.joints):
        for r, share in fold(n):
            F[j, INDEX[r]] = share
    out = np.zeros((len(indices), len(NAMES)))
    for k in range(indices.shape[1]):
        out += F[indices[:, k]] * weights[:, k:k + 1]
    return out / out.sum(1, keepdims=True)


def top4(W):
    j = np.argsort(-W, axis=1)[:, :4]
    w = np.take_along_axis(W, j, 1)
    w = np.where(w < 0.004, 0, w)
    w /= w.sum(1, keepdims=True)
    q = np.round(w * 255).astype(int)
    q[:, 0] += 255 - q.sum(1)
    return np.where(q > 0, j, 0).astype(np.uint8), q.astype(np.uint8)


def joint_positions(m, p):
    """Runtime rest positions of every joint (metres) for MHR parameters with zero pose."""
    with torch.no_grad():
        T = m.skeleton(p)[0].numpy()
    pos = np.array([T[m.index[src]] if src else [0, 0, 0] for _, _, src in TABLE])
    return to_runtime(pos)


def axes(m):
    """Useful unit axes per joint in runtime model space at rest: `bone` towards the child, `flex` such that a positive turn
    curls a finger to the palm, bends an elbow or a knee, lifts a foot."""
    with torch.no_grad():
        T, Q, _ = m.skeleton(torch.zeros(204, dtype=m.base.dtype))
    flip = np.array([-1.0, 1.0, -1.0])
    ends = {"Hand": "middle1", "Foot": "ball"}
    out = {}
    for name, _, src in TABLE:
        if not src or src[1] != "_" or src[0] == "c" or "eye" in src or "Roll" in name:
            continue
        j = m.index[src]
        kids = [k for k, q in enumerate(m.parents) if q == j and "proc" not in m.joints[k]]
        body = name.replace("left", "").replace("right", "")
        tip = m.index[src[:2] + ends[body]] if body in ends else kids[0] if kids else None
        if tip is None:
            continue
        bone = (T[tip] - T[j]).numpy()
        z = qrot(Q[j], torch.tensor([0.0, 0.0, 1.0], dtype=Q.dtype)).numpy()
        out[name] = {"bone": (bone / np.linalg.norm(bone) * flip).round(5).tolist(), "flex": (z * flip).round(5).tolist()}
    return out
