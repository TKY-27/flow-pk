"""Rebuild the static world. From pipeline/: uv run python -m city.build

Chunks are built in worker processes and cached under build/city by the source they depend on, so an edit to one
building costs seconds. The export step is cached the same way.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import multiprocessing as mp
import pickle
import time
from pathlib import Path

import numpy as np
import shapely

from geo import export as ex
from geo.mesh import NO_CHART, Builder
from geo.weather import Rays, triangles

from . import backdrop, fittings, infra, marks, objects, plan, props, q01, q14, q15, q16, span, views
from .mass import massing
from .streets import build_ground, build_town_ground, ground_tiles
from .viaduct import build_viaduct

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = ROOT / "public/assets/world"
CACHE = ROOT / "build/city"
#: Other agents share this machine.
WORKERS = 3
#: Pavement and road surface of the slice reach a little past it, to the far kerbs.
GROUND_SLICE = (360.0, 170.0, 565.0, 365.0)


def far(b: Builder) -> Builder:
    """Drop the closest detail level of a chunk that nobody can approach yet."""
    if b.lods[1].parts:
        b.lods[0].parts, b.lods[0].count = [], 0
    b.far = True
    b.grid = 256.0
    return b


def recipes(everyone):
    """Chunk name -> (source file it belongs to, function that builds it)."""
    quarters = functools.cache(lambda: {b.name: b for b in backdrop.quarters()})
    all_ = list(everyone.values())
    out = {}
    zones: dict[str, list] = {}
    for r in all_:
        zones.setdefault(r.chunk, []).append(r)
    for chunk, houses in zones.items():
        for mod in (q01, q14, q15, q16):
            if houses[0].id in mod.BUILDERS:
                out[chunk] = (mod, lambda r=houses[0], f=mod.BUILDERS[houses[0].id]: f(r, everyone))
        out.setdefault(chunk, ("mass", lambda c=chunk, h=houses: massing(c, h, everyone)))
    out["q01_1_in"] = (q01, lambda: q01.annex_inside(everyone["Q01.1"], everyone))
    out["q16_1_in"] = (q16, lambda: q16.q16_1_inside(everyone["Q16.1"], everyone))
    out["structures_slice"] = (infra, lambda: infra.slice_structures("structures_slice"))
    out |= {n: (span, lambda n=n: span.town_structures(n, everyone)) for n in span.tiles()}

    def streets():
        b = build_ground("ground_slice", GROUND_SLICE, all_)
        infra.dress_streets(b, all_)
        return b

    out["ground_slice"] = (infra, streets)
    out |= {n: ("streets", lambda n=n: build_town_ground(n, all_, plan.yards(), GROUND_SLICE)) for n in ground_tiles()}
    v0, v1 = (plan.LINHA["x0"] + k * plan.LINHA["span"] for k in (16, 24))
    out["linha2_slice"] = ("viaduct", lambda: build_viaduct("linha2_slice", v0, v1))
    out["linha2_west"] = ("viaduct", lambda: far(build_viaduct("linha2_west", plan.LINHA["x0"], v0)))
    out["linha2_east"] = ("viaduct", lambda: far(build_viaduct("linha2_east", v1, plan.LINHA["x1"])))
    out |= {n: (backdrop, f) for n, f in backdrop.CHUNKS.items()}
    out |= {n: (backdrop, lambda n=n: quarters()[n]) for n in backdrop.QUARTERS}
    return out


# --- caching -----------------------------------------------------------------------------------------------------------------
_COMMON = ("kit.py", "house.py", "facades.py", "marks.py", "fittings.py", "plan.py", "fabric.py", "grow.py", "buildings.tbl", "district.tbl", "parts.tbl", "structures.tbl", "traverse.py")


def _digest(*parts) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(p.read_bytes() if isinstance(p, Path) else str(p).encode())
    return h.hexdigest()[:16]


@functools.cache
def _base() -> str:
    geo = HERE.parent / "geo"
    return _digest(geo / "mesh.py", geo / "shapes.py", HERE.parent / "materials.toml", *(HERE / f for f in _COMMON))


def source_key(name: str, owner) -> str:
    f = HERE / f"{owner}.py" if isinstance(owner, str) else Path(owner.__file__)
    extra = [HERE / "q14.py"] if f.name in ("q16.py", "infra.py", "backdrop.py") else [HERE / "q14.py", HERE / "q15.py"] if f.name in ("mass.py", "q01.py") else []
    return _digest(name, _base(), f, *extra)


_todo = None


def _build_one(job):
    global _todo
    name, path = job
    if _todo is None:
        _todo = recipes({b.id: b for b in plan.load()})
    b = _todo[name][1]()
    if b.kind != "backdrop" and not b.far:
        fittings.close_ends(b)
    if b.kind == "interior":
        fittings.fit_out(b)
        marks.apply(b, 1.0, 1986)
    elif not b.far and b.kind == "building":
        r = next(r for r in plan.load() if r.chunk == name)
        marks.apply(b, r.soil, r.year)
    elif name == "ground_slice":
        marks.weather_street(b, np.random.default_rng(1756), infra.gz, plan.ground)
    b.walls, b.surfaces = [], []
    b.pack()
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(b, protocol=5))
    tmp.rename(path)
    return name


def around(region, margin=45.0) -> set[str]:
    """Chunks of the houses within `margin` of a rectangle, and everything that is not a house."""
    town = plan.load()
    x0, y0, x1, y1 = region
    block = shapely.box(x0 - margin, y0 - margin, x1 + margin, y1 + margin)
    away = {r.chunk for r in town} - {r.chunk for r in town if r.poly.intersects(block) or r.floors > 20}
    return set(recipes({r.id: r for r in town})) - away


def assemble(names: set[str] | None = None, dev: bool = False) -> tuple[list[Builder], dict[str, Builder], dict[str, float], dict[str, str]]:
    """Chunks, props, dirt multipliers and cache keys. `names` limits the chunks.

    With `dev`, distant chunks may come from an older source version, so work on the slice stays quick.
    """
    everyone = {b.id: b for b in plan.load()}
    todo = recipes(everyone)
    if names is not None:
        if unknown := names - todo.keys():
            raise SystemExit(f"unknown chunks {sorted(unknown)}; have {sorted(todo)}")
        todo = {n: v for n, v in todo.items() if n in names}
    folder = CACHE / "chunks"
    folder.mkdir(parents=True, exist_ok=True)
    keys = {n: source_key(n, owner) for n, (owner, _) in todo.items()}
    files = {n: folder / f"{n}.{k}.pickle" for n, k in keys.items()}
    if dev:
        for n, (owner, _) in todo.items():
            old = sorted(folder.glob(f"{n}.*.pickle"), key=lambda f: f.stat().st_mtime)
            if owner in ("mass", "streets", backdrop) and not files[n].exists() and old:
                files[n], keys[n] = old[-1], old[-1].name.split(".")[-2]
    stale = [(n, str(f)) for n, f in files.items() if not f.exists()]
    if len(stale) > 3:
        with mp.get_context("spawn").Pool(WORKERS) as pool:
            for _ in pool.imap_unordered(_build_one, stale):
                pass
    else:
        for job in stale:
            _build_one(job)
    for n, f in files.items():
        for old in folder.glob(f"{n}.*.pickle"):
            if old != f:
                old.unlink()
    chunks = [trim(pickle.loads(f.read_bytes())) for f in files.values()]
    for b in chunks:  # one placed name stands for several makes and ages
        for i in b.instances:
            i["prop"] = objects.pick(i["prop"], i["rand"])
    return chunks, props.build_props({i["prop"] for b in chunks for i in b.instances}), {r.chunk: r.soil for r in everyone.values()}, keys


# --- export ------------------------------------------------------------------------------------------------------------------
def nearby(chunks: list[Builder], lib: dict[str, Builder]):
    """Occluder triangles within ray reach of each chunk. Vegetation and cloth are left out: they move."""
    tris, lo, hi = [], [], []
    for b in chunks:
        t = triangles(b)
        parts = [t]
        from geo.weather import instance_matrix

        for i in b.instances:
            if not i["prop"].startswith(("unit-", "guard-", "cloth", "tree", "shrub", "grass", "vine", "pot_")):
                R, p = instance_matrix(i)
                parts.append((triangles(lib[i["prop"]], 1) @ R.T + p).astype(np.float32))
        t = np.concatenate(parts)
        tris.append(t)
        lo.append(t.min((0, 1)) if len(t) else np.full(3, 1e9))  # water and glass cast no occlusion
        hi.append(t.max((0, 1)) if len(t) else np.full(3, -1e9))
    for i, b in enumerate(chunks):
        a, c = lo[i] - 3.2, hi[i] + 3.2
        out = []
        for j in range(len(chunks)):
            if (lo[j] < c).all() and (hi[j] > a).all():
                t = tris[j]
                out.append(t if i == j else t[((t.min(1) < c) & (t.max(1) > a)).all(1)])
        yield np.concatenate(out) if out else np.zeros((0, 3, 3), np.float32)


def _export_one(job):
    folder, out, b, soil, place, origin, occluders = job
    rays = Rays(occluders) if occluders is not None else None
    return ex.write_chunk(Path(out), folder, b, soil, place, origin, rays)


#: Close detail and collision of the district are shipped this far around the slice. Production widens it.
def trim(b: Builder) -> Builder:
    """Leave out what cannot be seen or touched from the playable part."""
    for k, v in vars(Builder(b.name)).items():  # chunks cached before a field existed
        b.__dict__.setdefault(k, v)
    if b.kind in ("backdrop", "water"):
        b.grid = 64.0
        if b.lods[1].parts:  # nobody gets close enough for the finest level
            b.lods[0].parts, b.lods[0].count = [], 0
    elif b.far:
        b.grid = 256.0
        if b.kind == "building":  # off the three lines: whole to walk on, without the small things
            b.decals, b.instances = [], [i for i in b.instances if i["prop"] in TALL]
    return b


#: Props that break a skyline. Zones off the three lines keep only these.
TALL = {"yagi", "tank_round", "tank_steel", "solar_heater", "chiller", "ahu", "streetlamp"}


def world_facts(chunks):
    """Spawn, landing sites, probe volumes and review positions in runtime space."""
    p = lambda x, y, z: ex.runtime(np.array([x, y, z], float)).round(3).tolist()

    def span(x0, y0, z0, x1, y1, z1):
        a, c = np.array(p(x0, y0, z0)), np.array(p(x1, y1, z1))
        return dict(min=np.minimum(a, c).tolist(), max=np.maximum(a, c).tolist())

    x0, y0, x1, y1 = plan.SLICE
    # Boxes of 0.4 m around places where a body can stand with a view, drawn by the seeded generator.
    near = [b for b in chunks if not b.far and b.kind not in ("backdrop", "water")]
    review = []
    for v in views.random_views(near, 160, 1755, plan.SLICE):
        x, y, z = v["eye"]
        review.append(span(x - 0.2, y - 0.2, z - views.EYE, x + 0.2, y + 0.2, z + 0.3))
    return dict(
        sliceSpawn=dict(pos=p(394, 320.6, 28.32), yaw=-90.0),
        spawn=dict(pos=p(93.6, q01.DOOR_Y, 34.44), yaw=-90.0),  # first step out of the Annex
        landingSites=[dict(id="hospital", pos=p(860, 518, 50.0)), dict(id="pilot_tower", pos=p(640, -231, 24.0))],
        # Rooms and lanes only, with their faces on the inner walls: the bake adds zones and one reflection per block outdoors.
        probeVolumes=[dict(id="q16_1_floor4", spacing=1.6, **span(489.32, 270.32, 23.26, 527.68, 323.68, 26.11)),
                      dict(id="q16_1_stair", spacing=1.2, **span(q16.SHAFT[0], q16.SHAFT[1], 7.9, q16.SHAFT[2], q16.SHAFT[3], 34.06)),
                      dict(id="annex_archive", spacing=1.5, **span(*q01.ROOM[:2], q01.FLOOR, *q01.ROOM[2:], q01.FLOOR + 2.6)),
                      dict(id="annex_stair", spacing=1.5, **span(*q01.WELL[:2], q01.FLOOR, *q01.WELL[2:], 37.1))],
        reflectionProbes=sorted([dict(id="lane", pos=p(425.7, 285, 9.4), **span(424, 200, 6, 427.5, 326, 30)), dict(id="q16_1_floor4", pos=p(512, 302, 24.8), **span(489, 270, 23.2, 528, 324, 26.1)),
                          dict(id="annex_archive", pos=p(89.0, 403.0, q01.FLOOR + 1.5), **span(*q01.ROOM[:2], q01.FLOOR, *q01.ROOM[2:], q01.FLOOR + 2.6))],
                                key=lambda r: float(np.prod(np.subtract(r["max"], r["min"])))),
        reviewArea=review,
    )


def town(b: Builder) -> bool:
    """Outside the slice: one texel per metre holds the bounce light, sun and shadow are drawn live."""
    return b.far or b.units or b.kind == "backdrop" or b.name.startswith(("span_", "mole_"))


def export_world(out: Path, chunks, lib, soil, keys):
    """Pack the lightmap, write every changed file, then world.json and rods.json."""
    for sub in ("chunks", "collision", "props"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    # Eight texels per metre near the player, about one in the distance.
    regions = [ex.pack_charts([(w, h, d * (0.13 if town(b) else 1.0)) for w, h, d in b.charts]) for b in chunks]
    where, pages = ex.pack_pages([r[1] for r in regions], [not town(b) and b.kind != "water" for b in chunks])
    for b in lib.values():
        for layer in b.lods:
            layer.parts = [(*q[:5], np.full_like(q[5], NO_CHART), *q[6:]) for q in layer.parts]
    code = _digest(HERE.parent / "geo/export.py", HERE.parent / "geo/weather.py", HERE.parent / "geo/mesh.py")
    record = CACHE / "export.json"
    old = json.loads(record.read_text()) if record.exists() and out == OUT else {}
    lib_key = _digest(code, HERE / "fittings.py", HERE / "props.py", HERE / "kit.py", HERE / "infra.py")
    prop_key = lambda name: _digest(code, objects.key(name)) if name in objects.LIB else lib_key
    world_key = _digest(*sorted(keys.values()), lib_key, *sorted(prop_key(n) for n in objects.LIB))  # neighbours cast occlusion, so any changed chunk can matter
    jobs, results, new = [], {}, {}
    for b, (place, size), (page, x, y), occ in zip(chunks, regions, where, nearby(chunks, lib)):
        near = _digest(code, keys[b.name], place.tobytes().hex() if len(place) < 4 else hashlib.sha1(place.tobytes()).hexdigest(), page, x, y, len(occ), hashlib.sha1(occ.tobytes()).hexdigest())
        hit = old.get(b.name)
        if hit and hit["key"] == near and all((out / f).exists() for f in hit["files"]):
            results[b.name] = new[b.name] = hit
            continue
        jobs.append((b.name, near, ("chunks", str(out), b, soil.get(b.name, 1.0), place, np.array([x, y]), None if b.kind in ("backdrop", "water") else occ)))
    for name, b in lib.items():
        hit = old.get(f"prop:{name}")
        if hit and hit["key"] == prop_key(name) and all((out / f).exists() for f in hit["files"]):
            results[f"prop:{name}"] = new[f"prop:{name}"] = hit
        else:
            jobs.append((f"prop:{name}", prop_key(name), ("props", str(out), b, 1.0, np.zeros((0, 4)), np.zeros(2), triangles(b))))
    if jobs:
        with mp.get_context("spawn").Pool(WORKERS) as pool:
            for (name, key, _), r in zip(jobs, pool.imap(_export_one, [j[2] for j in jobs])):
                results[name] = new[name] = r | dict(key=key)
    if out == OUT:
        record.write_text(json.dumps(new))
    stats = ex.write_index(out, chunks, regions, where, pages, lib, results, world_facts(chunks))
    return stats | dict(rebuilt=len(jobs), key=world_key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--near", action="store_true", help="only the slice, its neighbours and the backdrop: for a private --out")
    ap.add_argument("--dev", action="store_true", help="reuse older builds of distant chunks; never for a release")
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    t = time.time()
    if a.near and a.out == OUT:
        ap.error("--near leaves houses out, so it needs an --out of its own")
    chunks, lib, soil, keys = assemble(around(plan.SLICE, 90.0) if a.near else None, dev=a.dev)
    print(f"geometry {time.time() - t:.1f} s", flush=True)
    t = time.time()
    stats = export_world(a.out, chunks, lib, soil, keys)
    print(f"masks and export {time.time() - t:.1f} s")
    (CACHE / "stats.json").write_text(json.dumps(stats, indent=1, default=int))
    print(json.dumps(stats, default=int))


if __name__ == "__main__":
    main()
