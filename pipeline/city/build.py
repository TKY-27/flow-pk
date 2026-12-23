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
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from geo import export as ex
from geo.mesh import NO_CHART, Builder
from geo.weather import Rays, triangles

from . import backdrop, edge, fittings, flow, infra, marks, objects, plan, props, q01, q14, q15, q16, roof_life, ship, span, street_life, views
from .mass import fine_houses, massing
from .streets import build_ground, build_town_ground, ground_tiles
from .viaduct import build_viaduct

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = ROOT / "public/assets/world"
CACHE = ROOT / "build/city"
def mix_cars(chunks):
    """Give every parked car the make that is farthest away. Copies share a number plate, so two alike never stand together."""
    cars = sorted((i for b in chunks for i in b.instances if i["prop"] in ("car_small", "car_van", "scooter")), key=lambda i: (i["pos"][0] // 40, i["pos"][1], i["pos"][0]))
    stood: dict[str, list] = {}
    for i in cars:
        p = np.array(i["pos"][:2])
        options = {objects.pick(i["prop"], r): r for r in np.linspace(0.01, 0.99, 34)}
        away = lambda name: min((float(np.hypot(*(p - q))) for q in stood.get(name, ())), default=1e9)
        best = max(options, key=lambda name: min(away(name), 90.0) + 4.0 * i["rand"] * (hash_(name) % 3))
        i["rand"] = round(float(options[best]), 4)
        stood.setdefault(best, []).append(p)


def hash_(name: str) -> int:
    return int(hashlib.sha1(name.encode()).hexdigest()[:6], 16)


#: Triangles a chunk file may hold at its finest level (docs/city/export-format.md).
BIGGEST = 78_000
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
        if chunk not in out:
            fine = [r for r in houses if r.id in fine_houses()]
            for name, some in ((chunk, fine), (f"{chunk}_b", [r for r in houses if r not in fine])) if fine else ((chunk, houses),):
                if some:
                    out[name] = ("mass", lambda c=name, h=some: massing(c, h, everyone))
    out["q01_1_in"] = (q01, lambda: q01.annex_inside(everyone["Q01.1"], everyone))
    out["q16_1_in"] = (q16, lambda: q16.q16_1_inside(everyone["Q16.1"], everyone))
    out["structures_slice"] = (infra, lambda: infra.slice_structures("structures_slice"))
    def decks(name):
        b = span.town_structures(name, everyone)
        i, j = int(name[-2]), int(name[-1])
        tile = shapely.box(i * span.TILE, j * span.TILE, (i + 1) * span.TILE, (j + 1) * span.TILE)
        flow.pace_decks(b, tile)
        flow.pace_metro(b, tile)
        return b

    out |= {n: (span, lambda n=n: decks(n)) for n in span.tiles()}

    def streets():
        b = build_ground("ground_slice", GROUND_SLICE, all_)
        infra.dress_streets(b, all_)
        return b

    out["ground_slice"] = (infra, streets)
    def tile(name):
        b = build_town_ground(name, all_, plan.yards(), GROUND_SLICE)
        street_life.dress_tile(b, shapely.box(*ground_tiles()[name]))
        return b

    out |= {n: (street_life, lambda n=n: tile(n)) for n in ground_tiles()}
    v0, v1 = (plan.LINHA["x0"] + k * plan.LINHA["span"] for k in (16, 24))
    out["linha2_slice"] = ("viaduct", lambda: build_viaduct("linha2_slice", v0, v1))
    out["linha2_west"] = ("viaduct", lambda: far(build_viaduct("linha2_west", plan.LINHA["x0"], v0)))
    out["linha2_east"] = ("viaduct", lambda: far(build_viaduct("linha2_east", v1, plan.LINHA["x1"])))
    out |= {n: (backdrop, f) for n, f in backdrop.CHUNKS.items()}

    def harbour():
        b = backdrop.mole_harbour()
        flow.pace_decks(b, shapely.box(0, -300, 1000, 80))
        flow.pace_mole(b)
        b.cut = (0, 623.3790283203125)  # the navigation map was made from these two halves
        return b

    out["mole_harbour"] = (backdrop, harbour)
    out["mole_ferry"] = (ship, ship.mole_ferry)
    out |= {n: (edge, f) for n, f in edge.CHUNKS.items()}
    out |= {n: (backdrop, lambda n=n: quarters()[n]) for n in backdrop.QUARTERS}
    return out


# --- caching -----------------------------------------------------------------------------------------------------------------
_COMMON = ("kit.py", "house.py", "facades.py", "marks.py", "fittings.py", "roof_life.py", "flow.py", "routes.py", "plan.py", "fabric.py", "grow.py", "buildings.tbl", "district.tbl", "parts.tbl", "structures.tbl", "traverse.py")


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
    extra = [HERE / "q14.py", HERE / "infra.py", HERE / "streets.py"] if f.name in ("q16.py", "infra.py", "backdrop.py", "span.py", "street_life.py") else [HERE / "q14.py", HERE / "q15.py", HERE / "scenes.py"] if f.name in ("mass.py", "q01.py") else []
    if f.name in ("ship.py", "edge.py"):
        extra += [HERE / "backdrop.py", HERE / "props.py"]
    return _digest(name, _base(), f, *extra)


_todo = None


def _build_one(job):
    global _todo
    name, path = job
    if _todo is None:
        _todo = recipes({b.id: b for b in plan.load()})
    b = _todo[name][1]()
    if b.kind == "building" and not b.far:  # no bare roofs where a runner comes
        for r in plan.load():
            if name == r.chunk and (plan.in_slice(r) or r.id in fine_houses()):
                flow.pace(b, r)
                roof_life.fill(b, r, gap=roof_life.GAP if plan.in_slice(r) else 8.0)
                if not plan.in_slice(r):  # the slice was laid out by hand
                    flow.top_up(b, r)
                    flow.opened(b, r)
    if b.kind != "backdrop" and (b.beside or not b.far):
        fittings.close_ends(b)
    if b.kind == "interior":
        fittings.fit_out(b)
        marks.apply(b, 1.0, 1986)
    elif (b.beside or not b.far) and b.kind == "building":
        r = next(r for r in plan.load() if r.chunk == name.removesuffix("_b"))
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
    return {n for n in recipes({r.id: r for r in town}) if n.removesuffix("_b") not in away}


def assemble(names: set[str] | None = None, dev: bool = False, whole: bool = False) -> tuple[list[Builder], dict[str, Builder], dict[str, float], dict[str, str]]:
    """Chunks, props, dirt multipliers and cache keys. `names` limits the chunks.

    With `dev`, distant chunks may come from an older source version, so work on the slice stays quick. With `whole`, big
    chunks are not cut into files.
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
    chunks = []
    for name, f in files.items():
        b = trim(pickle.loads(f.read_bytes()))
        for lod in (1, 2):
            if any(finer.parts for finer in b.lods[:lod]):  # the finest level a chunk has is never touched
                sift(b, lod)
        for i, part in enumerate([b] if whole else split(b)):
            keys[part.name] = f"{keys[name]}.{i}"
            chunks.append(part)
    mix_cars(chunks)
    street_life.clear_stairs(chunks)
    for b in chunks:  # one placed name stands for several makes and ages
        for i in b.instances:
            i["prop"] = objects.pick(i["prop"], i["rand"])
    return chunks, props.build_props({i["prop"] for b in chunks for i in b.instances}), {r.chunk + s: r.soil for r in everyone.values() for s in ("", "_b")} | {"mole_ferry": 1.6}, keys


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
        if b.lods[1].parts:  # nobody gets close enough for the finest level, and the coarsest saves next to nothing
            for k in (0, 2):
                b.lods[k].parts, b.lods[k].count = [], 0
    elif b.far:
        b.grid = 256.0
        if b.kind == "building" and not b.beside:  # off the three lines: whole to walk on, without the small things
            b.decals, b.instances = [], [i for i in b.instances if i["prop"] in TALL]
    elif town(b):
        b.grid = 512.0
    return b


#: Props that break a skyline. Zones off the three lines keep only these.
TALL = {"yagi", "tank_round", "tank_steel", "solar_heater", "chiller", "ahu", "streetlamp"}


#: All that can be played: from the canal to the noise wall behind the motorway, from the pilot station to the escarpment.
DISTRICT = (0.0, -240.0, 1069.0, 700.0)


def world_facts(chunks):
    """Spawn, landing sites, probe volumes and review positions in runtime space."""
    p = lambda x, y, z: ex.runtime(np.array([x, y, z], float)).round(3).tolist()

    def span(x0, y0, z0, x1, y1, z1):
        a, c = np.array(p(x0, y0, z0)), np.array(p(x1, y1, z1))
        return dict(min=np.minimum(a, c).tolist(), max=np.maximum(a, c).tolist())

    x0, y0, x1, y1 = plan.SLICE
    # Boxes of 0.4 m around places where a body can stand with a view, drawn by the seeded generator.
    solid = [b for b in chunks if b.kind not in ("backdrop", "water")]
    ways = shapely.union_all([shapely.LineString(p).buffer(12) for _, w in flow.walks() for _, p, *_ in w if len(p) > 1])
    review = []
    for v in views.random_views(solid, 480, 1755, DISTRICT, favour=ways):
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


def cut(F, attrs, axis, at, sign):
    """The part of a triangle soup on one side of a plane. attrs[0] are positions; real numbers are interpolated along cut edges."""
    d = (attrs[0][:, axis].astype(float) - at) * sign
    hold = d <= 0
    n = hold[F].sum(1)
    out = [[q[F[(n == 3) & ((d[F] < 0).any(1) | (sign > 0))].ravel()]] for q in attrs]

    def between(i, j):
        t = d[i] / (d[i] - d[j])
        return [(q[i] + (q[j].astype(float) - q[i]) * t.reshape(-1, *[1] * (q.ndim - 1))).astype(q.dtype) if q.dtype.kind == "f" else q[i] for q in attrs]

    for count, lone in ((1, True), (2, False)):
        T = F[n == count]
        if not len(T):
            continue
        first = np.argmax(hold[T] == lone, 1)  # turn each triangle so that its odd corner comes first
        a, b, c = (T[np.arange(len(T)), (first + k) % 3] for k in range(3))
        if lone:
            tris = [[q[a] for q in attrs], between(a, b), between(a, c)]
        else:
            ab, ac = between(b, a), between(c, a)
            tris = [ab, [q[b] for q in attrs], [q[c] for q in attrs], ab, [q[c] for q in attrs], ac]
        for k in range(len(attrs)):
            for m in range(0, len(tris), 3):
                out[k].append(np.stack([tris[m + e][k] for e in range(3)], 1).reshape(-1, *attrs[k].shape[1:]))
    joined = [np.concatenate(q) for q in out]
    return np.arange(len(joined[0])).reshape(-1, 3), joined


#: Parts of a coarse level that go: thinner than a pixel and short, or with less face than a few pixels, at the distance
#: where the level takes over (45 and 140 m; a pixel is about 5 and 16 cm there). (thin, short, face), metres.
SPECKS = {1: (0.05, 1.2, 0.04), 2: (0.13, 4.0, 0.35)}


def sift(b: Builder, lod: int):
    """Drop loose parts of a coarse level that nobody could make out."""
    a = b.lods[lod].arrays()
    if not a:
        return
    F, P = a[:2]
    _, weld = np.unique(np.round(P * 1000).astype(np.int64), axis=0, return_inverse=True)
    T = weld.reshape(-1)[F]
    n = T.max() + 1
    _, part = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), shape=(n, n)), directed=False)
    own = part[T[:, 0]]
    lo, hi = np.full((part.max() + 1, 3), np.inf), np.full((part.max() + 1, 3), -np.inf)
    for k in range(3):
        np.minimum.at(lo, own, P[F[:, k]])
        np.maximum.at(hi, own, P[F[:, k]])
    size = np.sort(np.where(np.isfinite(lo), hi - lo, 0), axis=1)
    thin, short, face = SPECKS[lod]
    keep = ~((size[:, 1] < thin) & (size[:, 2] < short) | (size[:, 1] * size[:, 2] < face))[own]
    if keep.any():
        used, inv = np.unique(F[keep], return_inverse=True)
        b.lods[lod].parts, b.lods[lod].count = [(inv.reshape(-1, 3), *(q[used] for q in a[1:]))], len(used)


def split(b: Builder) -> list[Builder]:
    """Cut a chunk in two across its longer side until no part has more than `BIGGEST` triangles at its finest level.

    Every level is cut exactly at the plane, triangles included. So a near part may be fine while a far one is coarse, and
    neither holds a piece of the other's wall.
    """
    a = b.finest().arrays()
    if not a or (len(a[0]) <= BIGGEST and not b.cut) or b.kind == "water":
        return [b]
    c = a[1][a[0]].mean(1)[:, :2]
    axis = int(np.argmax(np.ptp(c, axis=0)))
    axis, at = b.cut or (axis, float(np.median(c[:, axis])))
    out = []
    for k, sign in enumerate((1.0, -1.0)):
        p = Builder(b.name, kind=b.kind)
        for name, value in vars(b).items():
            if name not in ("name", "lods", "col", "charts", "instances", "decals", "rods", "facts", "cut", "flights"):
                setattr(p, name, value)
        side = lambda q: (q[axis] - at) * sign <= 0 if k == 0 else (q[axis] - at) * sign < 0
        used: dict[int, int] = {}
        for lod, layer in enumerate(b.lods):
            arrays = layer.arrays()
            if not arrays:
                continue
            F, rest = cut(arrays[0], arrays[1:], axis, at, sign)
            if len(F):
                chart = rest[4]
                for i in np.unique(chart[chart != NO_CHART]):
                    used.setdefault(int(i), len(used))
                rest[4] = np.array([used.get(int(i), NO_CHART) for i in chart], chart.dtype)
                p.lods[lod].add(F, *rest)
        p.charts = [b.charts[i] for i in used]
        for F, P, S, infill in b.col.parts:  # both halves are always loaded, so a triangle simply goes where its middle is
            mine = side(P[F].mean(1).T)
            if mine.any():
                keep, inv = np.unique(F[mine], return_inverse=True)
                p.col.parts.append((inv.reshape(-1, 3) + p.col.count, P[keep], S[mine], infill[mine]))
                p.col.count += len(keep)
        p.instances = [i for i in b.instances if side(i["pos"])]
        p.decals = [d for d in b.decals if side(d["pos"])]
        p.rods = [r for r in b.rods if side(np.add(r[0], r[1]) / 2)]
        p.facts = [f for f in b.facts if side(next(v for v in f[2].values() if isinstance(v, (tuple, list)) and len(v) == 3))]
        out += split(p)
    out[0].flights = b.flights
    for k, p in enumerate(out[1:], 2):  # the first part keeps the name
        p.name = f"{b.name}_{k}"
    return out


def town(b: Builder) -> bool:
    """Outside the slice: one texel per metre holds the bounce light, sun and shadow are drawn live."""
    return b.far or b.units or b.kind == "backdrop" or b.name.startswith(("span_", "mole_"))


def export_world(out: Path, chunks, lib, soil, keys):
    """Pack the lightmap, write every changed file, then world.json and rods.json."""
    for sub in ("chunks", "collision", "props"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    # Eight texels per metre near the player, about one in the distance.
    regions = [ex.pack_charts([(w, h, d * (0.13 if town(b) else 1.0)) for w, h, d in b.charts]) for b in chunks]
    live = OUT / "world.json"
    where, pages = ex.keep_places([b.name for b in chunks], [r[1] for r in regions], [not town(b) and b.kind != "water" for b in chunks],
                                  json.loads(live.read_text()) if live.exists() else {})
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
