"""Builds the hero props: `uv run python -m props.build [names] [--fast] [--maps]` from pipeline/.

Writes public/assets/hero/<name>.glb with its images, and src/props/hero.json, which holds what code needs to know
without loading a model: pivots, axes, contact points and detail levels.
"""
from __future__ import annotations

import argparse
import fcntl
import importlib
import json
import subprocess
import sys
import time
from pathlib import Path

from .kit import atlas, glb
from .objects import marks

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public/assets/hero"
INDEX = ROOT / "src/props/hero.json"

#: name -> module that has a function of the same name
OBJECTS = dict(can="papers", pistol="pistol", case="pistol", holster="pistol", radio="radio", gaivota="gaivota", kestrel="kestrel", rifle="arms", baton="arms", bodyradio="radio", cuffs="arms", canister="arms",
               launcher="arms", foam="foam", coach="vehicles", coach_far="vehicles", van="vehicles", column="street", grille="street", cabinet="papers", phone="table", terminal="table", cafe="table", orange="table")


def build(name, fast=False, maps=False):
    t0 = time.time()
    if not (OUT / "marks.avif").exists():
        OUT.mkdir(parents=True, exist_ok=True)
        marks.build(OUT)
    model = getattr(importlib.import_module(f"props.objects.{OBJECTS[name]}"), name)()
    see_through = lambda p: p.mat.startswith("glass")
    own = lambda p: p.atlas or name
    for a, spec in model.atlases.items():
        spec = dict(spec)
        if fast:
            spec["res"] //= 2
            spec["rays"] = 4
        parts = [p for p in model.parts if own(p) == a and not see_through(p)]
        atlas.bake(model, parts, paints=model.paints, out=OUT, name=a, occluders=[p for p in model.parts if not see_through(p)], debug=maps, **spec)
    tris = glb.export(model, OUT, model.errors, lambda p: None if see_through(p) else own(p) + p.mat[p.mat.index("#"):] if "#" in p.mat else own(p) if not see_through(p) else None)
    parts = [p.V for p in model.parts]
    lo, hi = (glb.runtime(f([getattr(v, k)(0) for v in parts], axis=0)) for f, k in ((min_, "min"), (max_, "max")))
    entry = dict(atlases=list(model.atlases), triangles=tris, bounds=[[min(a, b) for a, b in zip(lo, hi)], [max(a, b) for a, b in zip(lo, hi)]],
                 nodes={n.name: dict(parent=n.parent, pivot=glb.runtime(n.pivot).round(5).tolist(), **n.extras) for n in model.nodes.values() if n.parent}, **model.extras)
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    lock = open(ROOT / "build/hero.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # builds of several objects may end together
    index = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    index[name] = json.loads(json.dumps(entry, default=float), parse_float=lambda x: round(float(x), 5))
    INDEX.write_text(json.dumps(dict(sorted(index.items())), indent=1, ensure_ascii=False) + "\n")
    print(f"{name}: {time.time() - t0:.0f} s", flush=True)


def min_(a, axis):
    import numpy as np
    return np.min(a, axis=axis)


def max_(a, axis):
    import numpy as np
    return np.max(a, axis=axis)


def main():
    q = argparse.ArgumentParser(description=__doc__)
    q.add_argument("names", nargs="*", help=", ".join(OBJECTS))
    q.add_argument("--fast", action="store_true", help="half resolution, for shape work")
    q.add_argument("--maps", action="store_true", help="also write PNG copies to build/hero/maps")
    a = q.parse_args()
    names = a.names or list(OBJECTS)
    unknown = set(names) - set(OBJECTS)
    if unknown:
        sys.exit(f"unknown: {', '.join(sorted(unknown))}")
    if len(names) == 1:
        return build(names[0], a.fast, a.maps)
    # One process each, one after the other: every object frees its memory, and one failure is named.
    failed = [n for n in names if subprocess.run([sys.executable, "-m", "props.build", n, *(["--fast"] if a.fast else []), *(["--maps"] if a.maps else [])]).returncode]
    if failed:
        sys.exit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
