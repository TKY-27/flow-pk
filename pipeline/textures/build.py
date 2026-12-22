"""Synthesise the material library.

    uv run python -m textures.build                          everything: detail layers, surfaces, variants, decals, signs, foliage
    uv run python -m textures.build render_white calcada     named sets only
    uv run python -m textures.build precast_white@b          the same surface from another seed

Writes build/textures/. The same code and seed give the same pixels. See docs/materials.md for the layout.
"""
import argparse
import concurrent.futures
import json
import multiprocessing
import os
import pathlib
import time
import tomllib
import traceback
import zlib

# the machine is shared: three processes of three threads, at low priority. Must be set before numba loads.
os.environ.setdefault("NUMBA_NUM_THREADS", "3")

from . import aggregate, coach, decals, flora, interior, metal, mineral, paving, signs, wood  # noqa: F401  registers surfaces
from .core import OUT, Tile
from .registry import DETAILS, SURFACES

TABLE = pathlib.Path(__file__).resolve().parents[1] / "materials.toml"
SEED = 1755
# second seeds for surfaces whose pattern forbids stochastic tiling
VARIANTS = ["precast_white@b", "concrete_raw@b", "membrane_white@b", "bitumen_mineral@b", "paver_roof@b", "calcada@b"]


def rows():
    return {m["name"]: m for m in tomllib.loads(TABLE.read_text())["material"]}


def build(name):
    start = time.time()
    if name in signs.GROUPS:
        signs.GROUPS[name]()
        meta = {}
    elif name in decals.DECALS:
        meta = decals.build(name)
    elif name in flora.CARDS:
        meta = flora.build_card(name) or {}
    elif name in DETAILS:
        fn, size, res, scale = DETAILS[name]
        meta = fn(Tile(res * scale, size, SEED), name)
    else:
        base, _, variant = name.partition("@")
        row = rows()[base]
        fn, scale = SURFACES.get(name) or SURFACES[base]
        meta = fn(Tile(row["res"] * scale, row["tile_m"] * 1000, SEED if name in SURFACES else SEED + zlib.crc32(variant.encode()) % 1000), name)
    return name, time.time() - start, meta


def attempt(name):
    try:
        return build(name)
    except Exception:
        return name, None, traceback.format_exc()


def manifest():
    """One index for whoever packs the library."""
    table = rows()
    sets = {p.parent.name: json.loads(p.read_text()) for p in sorted(OUT.glob("*/meta.json"))}
    kinds = {k: {p.parent.name: json.loads(p.read_text()) for p in sorted((OUT / k).glob("*/meta.json"))} for k in ("decals", "signs", "foliage")}
    detail = {p.stem: json.loads(p.read_text()) for p in sorted((OUT / "detail").glob("*.json"))}
    (OUT / "manifest.json").write_text(json.dumps({"materials": sets, "detail": detail, **kinds}, indent=1) + "\n")
    return [n for n in table if n not in sets]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--jobs", type=int, default=3, choices=(1, 2, 3))
    args = ap.parse_args()
    everything = [*signs.GROUPS, *SURFACES, *VARIANTS, *DETAILS, *decals.DECALS, *flora.CARDS]
    os.nice(max(0, 10 - os.nice(0)))
    names, start, failed = args.names or everything, time.time(), []
    # spawn: numba's thread pool does not survive a fork
    with concurrent.futures.ProcessPoolExecutor(min(args.jobs, len(names)), multiprocessing.get_context("spawn")) as pool:
        for name, seconds, meta in pool.map(attempt, names):
            if seconds is None:
                failed.append(name)
                print(f"{name} FAILED\n{meta}", flush=True)
            else:
                keep = {k: meta[k] for k in ("albedo_mean", "roughness_mean", "height_min_mm", "height_max_mm", "slope_rms") if k in meta}
                print(f"{name:26} {seconds:5.1f} s  {json.dumps(keep)}", flush=True)
    missing = manifest()
    print(f"{len(names) - len(failed)} of {len(names)} built in {time.time() - start:.0f} s. Rows without a set: {missing or 'none'}")
    raise SystemExit(bool(failed))
