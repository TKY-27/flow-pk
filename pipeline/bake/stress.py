"""Builds a stress world from the real one: slice blocks repeated until the city has 10 M triangles, props until there are 60,000.

python3 -I pipeline/bake/stress.py [instances] [million triangles]      then ?scene=city&world=/build/stress

Only world.json is written; meshes and light are those of public/assets/world.
"""
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WANT, TRIANGLES = int(sys.argv[1]) if len(sys.argv) > 1 else 60000, float(sys.argv[2]) * 1e6 if len(sys.argv) > 2 else 10e6
world = json.loads((ROOT / "public/assets/world/world.json").read_text())
here = "../../assets/world/"
for lod in [l for c in world["chunks"] for l in c["lods"]] + [l for p in world["props"].values() for l in p["lods"]]:
    lod["file"] = here + lod["file"]
used = {i["chunk"] for i in world["instances"]}
near = [c for c in world["chunks"] if c["id"] in used]
props = list(world["instances"])
# 160 m tiles over the district, nearest to the slice first, so that views from the slice see as many copies as possible.
tiles = sorted(((x, z) for x in range(-2, 4) for z in range(-2, 2) if (x, z) != (0, 0)), key=lambda t: t[0] ** 2 + t[1] ** 2)
total, dice = sum(c["lods"][0]["tris"] for c in world["chunks"]), random.Random(5)
step = sum(c["lods"][0]["tris"] for c in near)
turn = 0
while len(world["instances"]) < WANT or total < TRIANGLES:
    x, z = tiles[turn % len(tiles)]
    d = (x * 160, turn // len(tiles) * 4, z * 160)
    if total < TRIANGLES:
        for c in near:
            world["chunks"].append(c | dict(id=f"{c['id']}~{turn}", offset=d, min=[a + b for a, b in zip(c["min"], d)], max=[a + b for a, b in zip(c["max"], d)]))
        total += step
    for i in props[: max(0, WANT - len(world["instances"]))]:
        world["instances"].append(i | dict(chunk=f"{i['chunk']}~{turn}", pos=[a + b for a, b in zip(i["pos"], d)], rand=dice.random(), yaw=i.get("yaw", 0) + dice.uniform(-.2, .2)))
    turn += 1
out = ROOT / "build/stress"
out.mkdir(parents=True, exist_ok=True)
(out / "world.json").write_text(json.dumps(world))
print(f"{len(world['chunks'])} chunks, {total / 1e6:.1f} M triangles at the finest level, {len(world['instances'])} instances, {turn} tiles")
