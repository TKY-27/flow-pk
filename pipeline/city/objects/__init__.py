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
import time
from pathlib import Path

from geo.mesh import Builder

from . import bikes, laundry, leaves, plant_room, plants, roof, sheets, site, street, works, cars as v  # noqa: F401  leaves registers its cards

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
    "chute_section": site.chute_section,
    "chute_section_b": f(site.chute_section, seed=5, oval=.012),
    "chute_hopper": site.chute_hopper,
    "net_panel": site.net_panel,
    "net_panel_b": f(site.net_panel, belly=.17, seed=4),
    "net_panel_c": f(site.net_panel, kind="torn", belly=.12, seed=8),
    "ac_small": roof.condenser,
    "ac_small_b": f(roof.condenser, style=1, age=1.2),
    "ac_small_c": f(roof.condenser, w=.80, h=.56, d=.30, style=2, age=.6, body="enamel_white"),
    "ac_old": f(roof.condenser, w=.82, h=.62, d=.31, style=1, age=1.5, old=True, cover=False),
    "ac_twin": f(roof.condenser, w=.95, h=1.35, d=.35, fans=2, body="enamel_white"),
    "ac_twin_b": f(roof.condenser, w=.95, h=1.35, d=.35, fans=2, style=1, age=1.3),
    "roof_fan": roof.roof_fan,
    "vent_pipe": roof.vent_pipe,
    "vent_pipe_b": f(roof.vent_pipe, h=.48, cap=1),
    "vent_pipe_c": f(roof.vent_pipe, h=.55, cap=2),
    "pipe_curb": roof.pipe_curb,
    "tank_round": roof.tank_round,
    "tank_round_b": f(roof.tank_round, kind=1),
    "solar_heater": roof.solar_heater,
    "solar_heater_b": f(roof.solar_heater, plates=1),
    "yagi": roof.yagi,
    "yagi_b": f(roof.yagi, bent=True),
    "dish": roof.dish,
    "dish_b": f(roof.dish, r=.30, old=True),
    "meter_box": roof.meter_box,
    "meter_box_b": f(roof.meter_box, two=True),
    "shrub": plants.shrub,
    "shrub_b": f(plants.shrub, seed=18),
    "pot_lemon": plants.potted_citrus,
    "pot_agave": plants.agave,
    "pot_agave_b": f(plants.agave, r=.30, count=20, seed=9, kind="tin"),
    "pot_geranium": plants.geranium,
    "pot_geranium_b": f(plants.geranium, kind="tin", seed=16, flowers=3),
    "pot_fern": plants.fern,
    "ficus": plants.ficus,
    "grass_tuft": plants.weeds,
    "grass_tuft_b": f(plants.weeds, seed=19),
    "vine": plants.vine,
    "bougainvillea": plants.climber,
    "ivy": f(plants.climber, kind="ivy", w=2.0, h=2.6, cards=430, seed=13),
    "tree_olive": plants.olive_tree,
    "tree_street": plants.plane_tree,
    "tree_street_b": f(plants.plane_tree, seed=23),
    "tree_orange": plants.orange_tree,
    "tree_cypress": plants.cypress,
    "cloth_sheet": laundry.sheet,
    "cloth_sheet_b": f(laundry.sheet, art="linen_blue", seed=11, back=1.02),
    "cloth_sheet_c": f(laundry.sheet, art="linen_ecru", seed=21, front=1.05, back=.6),
    "cloth_towel": laundry.towel,
    "cloth_towel_b": f(laundry.towel, art="towel_green", seed=12),
    "cloth_towel_c": f(laundry.towel, art="towel_blue", seed=22),
    "cloth_towel_d": f(laundry.towel, art="towel_sand", seed=33),
    "cloth_small": laundry.small,
    "cloth_small_b": f(laundry.small, art="socks", seed=13),
    "cloth_shirt": laundry.shirt,
    "cloth_shirt_b": f(laundry.shirt, art="shirt_stripe", seed=15),
    "cloth_shirt_c": f(laundry.shirt, art="shirt_check", seed=24),
    "cloth_shirt_d": f(laundry.shirt, art="tee_white", seed=35, tee=True),
    "cloth_shirt_e": f(laundry.shirt, art="tee_navy", seed=44, tee=True),
    "cloth_trousers": laundry.trousers,
    "cloth_trousers_b": f(laundry.trousers, art="chino", seed=16),
    "cloth_trousers_c": f(laundry.trousers, art="work_blue", seed=27),
    "wash_post": laundry.wash_post,
    "wash_bracket": laundry.wash_bracket,
    "bench": street.bench,
    "bollard": street.bollard,
    "bin_wheelie": street.bin_wheelie,
    "streetlamp": street.streetlamp,
    "table_round": street.table_round,
    "chair_wood": street.chair_cafe,
    "chair_plastic": street.chair_plastic,
    "parasol": street.parasol,
    "parasol_open": f(street.parasol, opened=True),
    "lounger": street.lounger,
    "crate": street.crate,
    "crate_b": f(street.crate, goods=True),
    "bucket": street.bucket,
    "broom": street.broom,
    "gas_bottle": street.gas_bottle,
    "a_board": street.a_board,
    "ball": street.ball,
    "cat_bowl": street.cat_bowl,
    "kiosk": street.kiosk,
    "pallet": works.pallet,
    "cement_pallet": works.cement_pallet,
    "block_stack": works.block_stack,
    "rebar_bundle": works.rebar_bundle,
    "prop_jack": works.prop_jack,
    "barrow": works.barrow,
    "saw_bench": works.saw_bench,
    "site_box": works.site_box,
    "site_lamp": works.site_lamp,
    "mixer": works.mixer,
    "site_hut": works.site_hut,
    "formwork": works.formwork,
    "leftovers": works.leftovers,
    "hose": f(works.leftovers, kind=1),
    "ahu": plant_room.ahu,
    "chiller": plant_room.chiller,
    "pv_panel": plant_room.pv_panel,
    "tank_steel": plant_room.tank_steel,
    "chimney_pot": plant_room.chimney_pot,
    "chimney_pot_b": f(plant_room.chimney_pot, tall=.55),
    "chimney_cowl": f(plant_room.cowl, r=.095, h=.42, hat=.17),
    "cowl": plant_room.cowl,
    "turbine_vent": plant_room.turbine_vent,
    "lamp_bulkhead": plant_room.lamp_bulkhead,
    "switch_box": plant_room.switch_box,
    "roof_drain": plant_room.roof_drain,
}
# About half of all washing is white: whites stand for more than one share of the copies.
VARIANTS = {
    "chimney_pot": ("chimney_pot", "chimney_pot_b", "chimney_pot"),
    "crate": ("crate", "crate", "crate_b"),
    "cloth_sheet": ("cloth_sheet", "cloth_sheet", "cloth_sheet_b", "cloth_sheet", "cloth_sheet_c"),
    "cloth_towel": ("cloth_towel", "cloth_towel_b", "cloth_towel", "cloth_towel_c", "cloth_towel", "cloth_towel_d"),
    "cloth_small": ("cloth_small", "cloth_small_b", "cloth_small"),
    "cloth_shirt": ("cloth_shirt", "cloth_shirt_b", "cloth_shirt_d", "cloth_shirt_c", "cloth_shirt", "cloth_shirt_e", "cloth_shirt_d"),
    "cloth_trousers": ("cloth_trousers", "cloth_trousers_b", "cloth_trousers_c"),
    "shrub": ("shrub", "shrub_b"),
    "pot_agave": ("pot_agave", "pot_agave_b"),
    "pot_geranium": ("pot_geranium", "pot_geranium_b", "pot_geranium", "pot_fern"),
    "grass_tuft": ("grass_tuft", "grass_tuft_b"),
    "tree_street": ("tree_street", "tree_street_b"),
    "ac_small": ("ac_small", "ac_small_b", "ac_small_c", "ac_small", "ac_old"),
    "ac_twin": ("ac_twin", "ac_twin_b"),
    "vent_pipe": ("vent_pipe", "vent_pipe_b", "vent_pipe_c"),
    "tank_round": ("tank_round", "tank_round_b"),
    "solar_heater": ("solar_heater", "solar_heater", "solar_heater_b"),
    "yagi": ("yagi", "yagi_b"),
    "dish": ("dish", "dish_b"),
    "meter_box": ("meter_box", "meter_box_b"),
    "chute_section": ("chute_section", "chute_section_b"),
    "net_panel": ("net_panel", "net_panel_b", "net_panel", "net_panel_b", "net_panel_c"),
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
    # A new picture moves its neighbours on the page, so every prop depends on the whole layout.
    h.update(repr([sheets.digest(n) for n in sheets.SHEETS]).encode())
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
    out = {n: pickle.loads(p.read_bytes()) for n, p in path.items()}
    for n in names:  # other builds may be running with another version, so only old leftovers go
        for old in CACHE.glob(f"{n}.*.pickle"):
            if old != path[n] and time.time() - old.stat().st_mtime > 7200:
                old.unlink(missing_ok=True)
    return out
