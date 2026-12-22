"""Synthesise the material library.

    uv run python -m textures.build                 everything in materials.toml, plus detail layers
    uv run python -m textures.build render_white    named sets only

Writes build/textures/<name>/{albedo,normal,orm,height}.png and meta.json, and build/textures/manifest.json.
"""
import argparse
import json
import time
import tomllib
import pathlib

from . import aggregate, interior, metal, mineral, paving, wood  # noqa: F401  registers surfaces
from .core import OUT, Tile
from .registry import DETAILS, SURFACES

TABLE = pathlib.Path(__file__).resolve().parents[1] / "materials.toml"


def rows():
    return {m["name"]: m for m in tomllib.loads(TABLE.read_text())["material"]}


def build(name):
    start = time.time()
    if name in DETAILS:
        fn, size, res, scale = DETAILS[name]
        meta = fn(Tile(res * scale, size, 1755), name)
    else:
        base = name.split("@")[0]
        row = rows()[base]
        fn, scale = SURFACES[name]
        meta = fn(Tile(row["res"] * scale, row["tile_m"] * 1000, 1755), name)
    print(f"{name:24} {time.time() - start:6.1f} s  {json.dumps({k: v for k, v in meta.items() if k not in ('tile_m', 'res')})}", flush=True)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    names = ap.parse_args().names or [*DETAILS, *SURFACES]
    for n in names:
        build(n)
