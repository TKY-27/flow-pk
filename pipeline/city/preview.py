"""Cycles previews of the current geometry. From pipeline/:

    uv run python -m city.preview --random 6 --seed 3            unselected viewpoints
    uv run python -m city.preview --views roofs,lane             named viewpoints
    uv run python -m city.preview --only q14_1,q14_2 ...         rebuild only these chunks, take the rest from the last build
"""
from __future__ import annotations

import argparse
import json
import pickle
import subprocess
from pathlib import Path

import numpy as np

from geo.export import GRID
from geo.weather import Rays, instance_matrix, masks, occluders

from . import build, plan, views

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "build/city"
BLENDER = "/Applications/Blender.app/Contents/MacOS/blender"

NAMED = [
    views.look("over_block", (372, 352, 47), (440, 262, 14), 70),
    views.look("roofs", (391, 309, 29.9), (450, 285, 21)),
    views.look("lane", (425.8, 252, 8.4), (425.8, 320, 13)),
    views.look("avenue", (382, 328.2, 9.9), (470, 334, 16)),
    views.look("deck", (384, 336.1, 18.3), (470, 326, 22)),
    views.look("office", (462, 322, 21), (500, 290, 28)),
    views.look("site", (463, 245, 19.4), (505, 228, 24)),
    views.look("south", (440, 250, 25.6), (440, 180, 14)),
]


def dump(chunks, props, soil, path: Path, quick: bool):
    """Flatten LOD0 of every chunk and instance into one mesh for Blender."""
    rays = Rays(occluders(chunks, props))
    out = {k: [] for k in ("P", "N", "T", "C", "M", "F")}
    base = 0

    def add(P, N, T, C, M, F):
        nonlocal base
        for k, v in zip(out, (P, N, T, C, M, F + base)):
            out[k].append(v)
        base += len(P)

    for b in chunks:
        F, P, N, T, _, _, WE, M = b.lods[0].arrays()
        da = np.tile([0.15, 1.0], (len(P), 1)) if quick else masks(P.astype(float), N.astype(float), F, rays, soil.get(b.name, 1), 10, stains=b.stains)
        add(np.round(P * GRID) / GRID, N, T, np.column_stack([WE[:, 0], da[:, 0], WE[:, 1], da[:, 1]]).astype(np.float32), M, F)
    lib = {}
    for b in chunks:
        for i in b.instances:
            if i["prop"] not in lib:
                F, P, N, T, _, _, WE, M = props[i["prop"]].lods[0].arrays()
                lib[i["prop"]] = P, N, T, np.column_stack([WE[:, 0], 0.15 + 0 * WE[:, 0], WE[:, 1], 1 + 0 * WE[:, 0]]).astype(np.float32), M, F
            P, N, T, C, M, F = lib[i["prop"]]
            R, t = instance_matrix(i)
            C = C.copy()
            C[:, 2] = (C[:, 2] + i["rand"]) % 1
            add((P @ R.T + t).astype(np.float32), (N @ (R / i["scale"]).T).astype(np.float32), T, C, M, F)
    np.savez(path, **{k: np.concatenate(v) for k, v in out.items()})
    return sum(len(f) for f in out["F"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--views")
    ap.add_argument("--random", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only")
    ap.add_argument("--reuse", action="store_true", help="render the last dump again")
    ap.add_argument("--quick", action="store_true", help="skip dirt and occlusion masks")
    ap.add_argument("--region", default=",".join(map(str, plan.SLICE)))
    ap.add_argument("--size", default="1120x630")
    ap.add_argument("--samples", type=int, default=40)
    ap.add_argument("--out", default=str(ROOT / "build/preview"))
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    npz = CACHE / "preview.npz"
    if a.reuse:
        chunks = pickle.load(open(CACHE / "world.pickle", "rb"))["chunks"]
    else:
        chunks, props, soil = build.assemble(only=set(a.only.split(",")) if a.only else None)
        pickle.dump(dict(chunks=chunks, props=props), open(CACHE / "world.pickle", "wb"))
        print("tris", dump(chunks, props, soil, npz, a.quick))
    todo = []
    if a.views:
        want = a.views.split(",")
        todo += [v for v in NAMED if v["name"] in want or want == ["all"]]
    if a.random:
        todo += views.random_views(chunks, a.random, a.seed, tuple(map(float, a.region.split(","))))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "views.json").write_text(json.dumps(todo, indent=1))
    (out / "views.runtime.json").write_text(json.dumps([views.for_runtime(v) for v in todo], indent=1))
    if todo:
        subprocess.run([str(ROOT / "tools/gpu-lock.sh"), BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(Path(__file__).with_name("preview_blender.py")), "--",
                        str(npz), str(out / "views.json"), str(out), a.size, str(a.samples)], check=True, stdout=open(out / "blender.log", "w"))
    print("\n".join(str(out / f"{v['name']}.jpg") for v in todo))


if __name__ == "__main__":
    main()
