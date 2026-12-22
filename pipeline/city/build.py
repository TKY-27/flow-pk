"""Rebuild the static world. From pipeline/: uv run python -m city.build  (add --fast to skip the ray-cast masks)."""
from __future__ import annotations

import argparse
import json
import pickle
import time
from pathlib import Path

import numpy as np

from geo.export import export, runtime
from geo.weather import Rays, occluders

from . import infra, plan, props, q14, q15, q16
from .mass import massing
from .streets import build_ground
from .viaduct import build_viaduct

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public/assets/world"


def recipes(everyone):
    """Chunk name -> function that builds it."""
    x0, y0, x1, y1 = plan.SLICE
    authored = {**q14.BUILDERS, **q15.BUILDERS, **q16.BUILDERS}
    out = {}
    for r in everyone.values():
        if plan.in_slice(r):
            out[r.slug] = lambda r=r: authored.get(r.id, massing)(r, everyone)
    out["q16_1_in"] = lambda: q16.q16_1_inside(everyone["Q16.1"], everyone)
    out["structures_slice"] = lambda: infra.slice_structures("structures_slice")

    def streets():
        b = build_ground("ground_slice", (x0 - 20, y0 - 10, x1 + 25, y1 + 25), list(everyone.values()))
        infra.dress_streets(b, list(everyone.values()))
        return b

    out["ground_slice"] = streets
    out["linha2_slice"] = lambda: build_viaduct("linha2_slice", x0 - 14, x1 + 14)
    return out


def assemble(only: set[str] | None = None, alone: set[str] | None = None):
    """Every chunk and prop of the world, not yet exported.

    With `only`, the other chunks come from the last build. With `alone`, there are no other chunks.
    """
    everyone = {b.id: b for b in plan.load()}
    todo = recipes(everyone)
    if alone:
        todo = {n: f for n, f in todo.items() if n in alone}
    old = {}
    if only is not None:
        if unknown := only - todo.keys():
            raise SystemExit(f"unknown chunks {sorted(unknown)}; have {sorted(todo)}")
        old = {b.name: b for b in pickle.load(open(ROOT / "build/city/world.pickle", "rb"))["chunks"]}
    chunks = [old[n] if only is not None and n not in only and n in old else f() for n, f in todo.items()]
    return chunks, props.build_props(), {r.slug: r.soil for r in everyone.values()}


def world_facts():
    """Spawn and landing sites, in runtime space."""
    p = lambda x, y, z: runtime(np.array([x, y, z], float)).round(3).tolist()
    return dict(
        sliceSpawn=dict(pos=p(394, 316, 28.4), yaw=-90.0),
        spawn=dict(pos=p(60, 430, 30.0), yaw=-90.0),
        landingSites=[dict(id="hospital", pos=p(860, 520, 40.0)), dict(id="pilot_tower", pos=p(640, -230, 24.0))],
        probeZones=[dict(id="exterior", kind="exterior")],
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="skip occlusion and dirt masks")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    t = time.time()
    chunks, props, soil = assemble()
    print(f"geometry {time.time() - t:.1f} s")
    t = time.time()
    rays = None if a.fast else Rays(occluders(chunks, props))
    stats = export(a.out, chunks, props, world_facts(), rays, soil)
    print(f"masks and export {time.time() - t:.1f} s")
    cache = ROOT / "build/city"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "stats.json").write_text(json.dumps(stats, indent=1, default=int))
    pickle.dump(dict(chunks=chunks, props=props), open(cache / "world.pickle", "wb"))
    print(json.dumps(stats, default=int))


if __name__ == "__main__":
    main()
