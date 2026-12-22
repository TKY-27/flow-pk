"""Library props with real construction. Each function fills one Builder; `LIB` holds them by name.

`VARIANTS` maps a name the city places to the props that may stand for it. The copy's own random number picks one,
so placements never change when a variant is added.
"""
from __future__ import annotations

import functools
import hashlib
import inspect
import multiprocessing as mp
import os
import pickle
import re
from pathlib import Path

from geo.mesh import Builder

from . import bikes, cars as v

HERE = Path(__file__).parent
CACHE = HERE.parents[2] / "build/cache/objects"
f = functools.partial
LIB = {
    "car_small": v.hatch,
    "car_small_b": f(v.hatch, plate_no=1, style=1, cover="steel", cloth="seat_blue", age=1.25),
    "car_saloon": f(v.saloon, plate_no=2, cover="steel", cloth="seat_tan", chrome=True, age=1.0),
    "car_taxi": f(v.saloon, plate_no=3, paint="enamel_white", cloth="seat_grey", age=.5, style=2, extra=v.taxi),
    "car_council": f(v.hatch, plate_no=4, paint="enamel_white", cover="steel", age=.9, blind=True, extra=v.council),
    "car_van": f(v.van, plate_no=5, paint="enamel_white", cover="steel", age=1.1),
    "car_van_b": f(v.van, plate_no=6, paint="enamel_white", age=.8, extra=v.bakery),
    "lorry": bikes.lorry,
    "scooter": f(bikes.scooter, old=False, plate_no=0),
    "scooter_b": f(bikes.scooter, old=True, plate_no=1, age=1.2),
    "scooter_c": f(bikes.scooter, old=False, plate_no=2, age=1.3, box_on=True),
    "motorbike": bikes.motorbike,
    "bike": f(bikes.bicycle, basket=True),
    "bike_b": f(bikes.bicycle, basket=False, age=1.3),
}
VARIANTS = {
    "car_small": ("car_small", "car_small_b", "car_saloon", "car_small", "car_taxi", "car_council"),
    "car_van": ("car_van", "car_van_b", "lorry"),
    "scooter": ("scooter", "scooter_b", "scooter_c", "motorbike"),
    "bike": ("bike", "bike_b"),
}


def pick(name, rand, have=LIB):
    """Which variant a copy with this random number shows."""
    names = [n for n in VARIANTS.get(name, (name,)) if n in have]
    return names[int(rand * 997) % len(names)] if names else name


def make(name) -> Builder:
    b = Builder(name, kind="prop")
    b.density = 0
    LIB[name](b)
    return b


def key(name) -> str:
    """Changes when the prop, its module or the shared tools change."""
    fn = LIB[name]
    while isinstance(fn, functools.partial):
        fn = fn.func
    files = [HERE / "core.py", HERE / "coach.py", HERE / "sheets.py", Path(inspect.getfile(fn)), *sorted(HERE.glob("*_art.py")), HERE.parents[1] / "materials.toml", *(HERE.parents[1] / "props/kit" / n for n in ("sdf.py", "mesh.py"))]
    h = hashlib.sha1(re.sub(r" at 0x[0-9a-f]+", "", repr((name, LIB[name]))).encode())
    for p in files:
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _store(name):
    p = CACHE / f"{name}.{key(name)}.pickle"
    b = make(name)
    b.pack()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{os.getpid()}")
    tmp.write_bytes(pickle.dumps(b, protocol=5))
    tmp.rename(p)


def build(name) -> Builder:
    return library([name])[name]


def library(names=None) -> dict[str, Builder]:
    """Finished props, from the cache when nothing changed."""
    names = list(names or LIB)
    path = {n: CACHE / f"{n}.{key(n)}.pickle" for n in names}
    stale = [n for n in names if not path[n].exists()]
    if len(stale) > 1:
        with mp.get_context("spawn").Pool(3) as pool:
            list(pool.imap_unordered(_store, stale, chunksize=1))
    elif stale:
        _store(stale[0])
    for n in names:
        for old in CACHE.glob(f"{n}.*.pickle"):
            if old != path[n]:
                old.unlink(missing_ok=True)
    return {n: pickle.loads(p.read_bytes()) for n, p in path.items()}
