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

from geo import export as ex
from geo.mesh import NO_CHART, Builder
from geo.weather import Rays, triangles

from . import backdrop, infra, marks, plan, props, q14, q15, q16
from .mass import massing
from .streets import build_ground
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
    for r in all_:
        for mod in (q14, q15, q16):
            if r.id in mod.BUILDERS:
                out[r.slug] = (mod, lambda r=r, f=mod.BUILDERS[r.id]: f(r, everyone))
        out.setdefault(r.slug, ("mass", lambda r=r: massing(r, everyone)))
    out["q16_1_in"] = (q16, lambda: q16.q16_1_inside(everyone["Q16.1"], everyone))
    out["structures_slice"] = (infra, lambda: infra.slice_structures("structures_slice"))

    def streets():
        b = build_ground("ground_slice", GROUND_SLICE, all_)
        infra.dress_streets(b, all_)
        return b

    out["ground_slice"] = (infra, streets)
    out["ground_district"] = ("streets", lambda: far(build_ground("ground_district", (0, 0, 1000, 700), all_, without=GROUND_SLICE, cell=30)))
    v0, v1 = (plan.LINHA["x0"] + k * plan.LINHA["span"] for k in (16, 24))
    out["linha2_slice"] = ("viaduct", lambda: build_viaduct("linha2_slice", v0, v1))
    out["linha2_west"] = ("viaduct", lambda: far(build_viaduct("linha2_west", plan.LINHA["x0"], v0)))
    out["linha2_east"] = ("viaduct", lambda: far(build_viaduct("linha2_east", v1, plan.LINHA["x1"])))
    out |= {n: (backdrop, f) for n, f in backdrop.CHUNKS.items()}
    out |= {n: (backdrop, lambda n=n: quarters()[n]) for n in backdrop.QUARTERS}
    return out


# --- caching -----------------------------------------------------------------------------------------------------------------
_COMMON = ("kit.py", "house.py", "facades.py", "marks.py", "plan.py", "buildings.tbl", "district.tbl", "parts.tbl")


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
    extra = [HERE / "q14.py"] if f.name in ("q16.py", "infra.py", "backdrop.py") else [HERE / "q15.py"] if f.name == "mass.py" else []
    return _digest(name, _base(), f, *extra)


_todo = None


def _build_one(job):
    global _todo
    name, path = job
    if _todo is None:
        _todo = recipes({b.id: b for b in plan.load()})
    b = _todo[name][1]()
    if not b.far and b.kind == "building":
        r = next(r for r in plan.load() if r.slug == name)
        marks.apply(b, r.soil, r.year)
    elif name == "ground_slice":
        marks.weather_street(b, np.random.default_rng(1756), infra.gz, plan.ground)
    b.walls, b.surfaces = [], []
    b.pack()
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(b, protocol=5))
    tmp.rename(path)
    return name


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
    chunks = [pickle.loads(f.read_bytes()) for f in files.values()]
    return [trim(b) for b in chunks], props.build_props(), {r.slug: r.soil for r in everyone.values()}, keys


# --- export ------------------------------------------------------------------------------------------------------------------
def nearby(chunks: list[Builder], lib: dict[str, Builder]):
    """Occluder triangles within ray reach of each chunk. Vegetation and cloth are left out: they move."""
    tris, lo, hi = [], [], []
    for b in chunks:
        t = triangles(b)
        parts = [t]
        from geo.weather import instance_matrix

        for i in b.instances:
            if not i["prop"].startswith(("cloth", "tree", "shrub", "grass", "vine", "pot_")):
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
RING = 110.0


def trim(b: Builder) -> Builder:
    """Leave out what cannot be seen or touched from the playable part."""
    for k, v in vars(Builder(b.name)).items():  # chunks cached before a field existed
        b.__dict__.setdefault(k, v)
    if b.kind in ("backdrop", "water"):
        b.grid = 64.0
        if b.lods[1].parts:  # nobody gets close enough for the finest level
            b.lods[0].parts, b.lods[0].count = [], 0
    elif b.far:
        P = b.finest().arrays()[1]
        x0, y0, x1, y1 = plan.SLICE
        away = np.hypot(max(x0 - P[:, 0].max(), P[:, 0].min() - x1, 0), max(y0 - P[:, 1].max(), P[:, 1].min() - y1, 0))
        b.grid = 256.0
        if away > RING and b.kind == "building":
            b.lods[1].parts, b.lods[1].count = [], 0
            b.decals = []
            b.col.parts, b.rods, b.instances = [], [], [i for i in b.instances if i["prop"] in TALL]
    return b


#: Props that break a skyline. Others vanish beyond the ring.
TALL = {"yagi", "tank_round", "tank_steel", "solar_heater", "chiller", "ahu", "streetlamp"}


def world_facts():
    """Spawn, landing sites, probe volumes and review areas in runtime space."""
    p = lambda x, y, z: ex.runtime(np.array([x, y, z], float)).round(3).tolist()

    def span(x0, y0, z0, x1, y1, z1):
        a, c = np.array(p(x0, y0, z0)), np.array(p(x1, y1, z1))
        return dict(min=np.minimum(a, c).tolist(), max=np.maximum(a, c).tolist())

    everyone = plan.load()
    x0, y0, x1, y1 = plan.SLICE
    review = []
    for b in everyone:
        if plan.in_slice(b) and b.roof not in ("sawtooth",):
            for poly, z, _ in b.regions():
                for g in getattr(poly, "geoms", [poly]):
                    a = g.buffer(-0.9).bounds
                    if len(a) == 4 and a[2] - a[0] > 1 and a[3] - a[1] > 1 and g.area / ((g.bounds[2] - g.bounds[0]) * (g.bounds[3] - g.bounds[1])) > 0.95:
                        review.append(span(a[0], a[1], z, a[2], a[3], z + 2))
    for a in ((424.6, 200, 427.0, 322), (388, 262.8, 466, 265.2), (468.6, 252, 469.4, 322), (386, 326.6, 540, 328.9)):
        z = float(plan.ground(0, a[1]))
        review.append(span(a[0], a[1], z, a[2], a[3], z + 2))
    return dict(
        sliceSpawn=dict(pos=p(394, 320.6, 28.32), yaw=-90.0),
        spawn=dict(pos=p(60, 430, 34.35), yaw=-90.0),
        landingSites=[dict(id="hospital", pos=p(860, 518, 50.0)), dict(id="pilot_tower", pos=p(640, -231, 24.0))],
        # The renderer takes one volume for now. Rooms need their own once it takes more: q16_1 floor 4 and the stair.
        probeVolumes=[dict(id="slice", spacing=2.5, **span(x0, y0, 5, x1, y1 + 14, 47))],
        reflectionProbes=sorted([dict(id="roof", pos=p(442, 314, 28.5), **span(x0, y0, 5, x1, 326, 60)), dict(id="avenue", pos=p(452, 332, 10.5), **span(x0, 326, 8, x1, 353, 60)),
                          dict(id="lane", pos=p(425.7, 285, 9.4), **span(424, 200, 6, 427.5, 326, 30)), dict(id="q16_1_floor4", pos=p(512, 302, 24.8), **span(489, 270, 23.2, 528, 324, 26.1))],
                                key=lambda r: float(np.prod(np.subtract(r["max"], r["min"])))),
        reviewArea=review,
    )


def export_world(out: Path, chunks, lib, soil, keys):
    """Pack the lightmap, write every changed file, then world.json and rods.json."""
    for sub in ("chunks", "collision", "props"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    # Eight texels per metre near the player, about one in the distance.
    regions = [ex.pack_charts([(w, h, d * (0.13 if b.far or b.kind == "backdrop" else 1.0)) for w, h, d in b.charts]) for b in chunks]
    where, pages = ex.pack_pages([r[1] for r in regions], [not b.far and b.kind not in ("backdrop", "water") for b in chunks])
    for b in lib.values():
        for layer in b.lods:
            layer.parts = [(*q[:5], np.full_like(q[5], NO_CHART), *q[6:]) for q in layer.parts]
    code = _digest(HERE.parent / "geo/export.py", HERE.parent / "geo/weather.py", HERE.parent / "geo/mesh.py")
    record = CACHE / "export.json"
    old = json.loads(record.read_text()) if record.exists() and out == OUT else {}
    lib_key = _digest(code, HERE / "props.py", HERE / "kit.py", HERE / "infra.py")
    world_key = _digest(*sorted(keys.values()), lib_key)  # neighbours cast occlusion, so any changed chunk can matter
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
        if hit and hit["key"] == lib_key and all((out / f).exists() for f in hit["files"]):
            results[f"prop:{name}"] = new[f"prop:{name}"] = hit
        else:
            jobs.append((f"prop:{name}", lib_key, ("props", str(out), b, 1.0, np.zeros((0, 4)), np.zeros(2), triangles(b))))
    if jobs:
        with mp.get_context("spawn").Pool(WORKERS) as pool:
            for (name, key, _), r in zip(jobs, pool.imap(_export_one, [j[2] for j in jobs])):
                results[name] = new[name] = r | dict(key=key)
    if out == OUT:
        record.write_text(json.dumps(new))
    stats = ex.write_index(out, chunks, regions, where, pages, lib, results, world_facts())
    return stats | dict(rebuilt=len(jobs), key=world_key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--dev", action="store_true", help="reuse older builds of distant chunks; never for a release")
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    t = time.time()
    chunks, lib, soil, keys = assemble(dev=a.dev)
    print(f"geometry {time.time() - t:.1f} s", flush=True)
    t = time.time()
    stats = export_world(a.out, chunks, lib, soil, keys)
    print(f"masks and export {time.time() - t:.1f} s")
    (CACHE / "stats.json").write_text(json.dumps(stats, indent=1, default=int))
    print(json.dumps(stats, default=int))


if __name__ == "__main__":
    main()
