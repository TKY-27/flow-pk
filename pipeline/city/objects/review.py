"""The city with the props of this package in place, in a folder of its own, without touching the shipped world.

    uv run python -m city.objects.review car_small ac_small          rebuild these props and refresh build/props-world
    uv run python -m city.objects.review --all
    uv run python -m city.objects.review car_small --line 378.9,210,1.9,0 car_small car_van     also put a row of them there

Then `node tools/shot.mjs --scene city --param world=/build/props-world ...`. A line is x, y in pipeline metres, step and
direction in degrees, then if wanted the height, its change per copy, and the turn of each copy against the line.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import subprocess
from pathlib import Path

import numpy as np

from geo import export as ex

ROOT = Path(__file__).resolve().parents[3]
SHIPPED, OUT = ROOT / "public/assets/world", ROOT / "build/props-world"


def export(job):
    name, out = job
    from . import build
    b = build(name)
    r = ex.write_chunk(Path(out), "props", b, 1.0, np.zeros((0, 4)), np.zeros(2), None)
    return name, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="take the shipped world again")
    ap.add_argument("--line", nargs="+", action="append", default=[])
    ap.add_argument("--clear", action="store_true", help="drop earlier lines")
    a = ap.parse_args()
    from . import LIB, VARIANTS, library, pick
    if a.fresh or not (OUT / "world.json").exists():
        subprocess.run(["rm", "-rf", str(OUT)], check=True)
        subprocess.run(["cp", "-cR", str(SHIPPED), str(OUT)], check=True)  # a clone, it takes no space
        (OUT / "shipped.json").write_bytes((OUT / "world.json").read_bytes())
        (OUT / "made.json").write_text("{}")
    names = list(LIB) if a.all else a.names
    if unknown := set(names) - set(LIB):
        raise SystemExit(f"unknown {sorted(unknown)}")
    made = json.loads((OUT / "made.json").read_text())
    library(names)
    jobs = [(n, str(OUT)) for n in names]
    if len(jobs) > 1:
        with mp.get_context("spawn").Pool(min(3, len(jobs))) as pool:
            done = list(pool.imap_unordered(export, jobs, chunksize=1))
    else:
        done = [export(j) for j in jobs]
    for n, r in done:
        made[n] = r
        print(n, [d["tris"] for d in r["lods"]], f"{sum(d['bytes'] for d in r['lods']) / 1000:.0f} kB", f"hit {r['hits']}", f"{len(r.get('cards', []))} cards")
    (OUT / "made.json").write_text(json.dumps(made))
    w = json.loads((OUT / "shipped.json").read_text())
    for n, r in made.items():
        far = r["distances"]
        w["props"][n] = dict(lods=[dict(file=d["file"], tris=d["tris"], distance=far[d["lod"]] if k else 0) for k, d in enumerate(r["lods"])],
                             **({"collision": r["collision"]} if r["collision"] else {}), **({"cards": r["cards"]} if r.get("cards") else {}))
    for i in w["instances"]:
        i["prop"] = pick(i["prop"], i["rand"], w["props"]) if i["prop"] in VARIANTS else i["prop"]
    keep = OUT / "lines.json"
    lines = [] if a.clear or not keep.exists() else json.loads(keep.read_text())
    lines += a.line
    keep.write_text(json.dumps(lines))
    from .. import plan
    for at, *row in lines:
        x, y, step, yaw, *more = map(float, at.split(","))
        z, dz, turn = (*more, *(None, 0.0, 0.0)[len(more):])
        c = np.radians(yaw)
        for k, n in enumerate(row):
            px, py = x + np.cos(c) * step * k, y + np.sin(c) * step * k
            pos = ex.runtime(np.array([px, py, float(plan.ground(px, py)) if z is None else z + dz * k]))
            w["instances"].append(dict(prop=n, chunk="line", pos=pos.round(4).tolist(), yaw=round(float(c) + np.radians(turn), 4), scale=1.0, tilt=[0, 0], rand=round((k * .618 + .13) % 1, 4)))
    (OUT / "world.json").write_text(json.dumps(w, separators=(",", ":")))


if __name__ == "__main__":
    main()
