"""Download photoscans (Poly Haven, CC0) to reference/media/materials/scans as comparison targets.

They are looked at and rendered next to our materials. No build step may read them.
"""
import concurrent.futures
import json
import pathlib
import urllib.request

OUT = pathlib.Path(__file__).resolve().parents[2] / "reference/media/materials/scans"

# our material -> scans of the nearest real surface
SCANS = {
    "render_white": ["white_stucco", "plastered_wall"],
    "render_warm": ["painted_plaster_wall", "plastered_wall_04"],
    "precast_white": ["concrete_wall_009", "concrete_wall_008"],
    "concrete_raw": ["concrete_wall_007", "concrete_layers_02"],
    "concrete_screed": ["brushed_concrete", "smooth_concrete_floor"],
    "gravel_roof": ["clean_pebbles", "gravel_floor_02"],
    "paver_roof": ["concrete_pavers_02", "granite_tile"],
    "asphalt": ["asphalt_02", "clean_asphalt"],
    "calcada": ["cobblestone_square", "patterned_cobblestone"],
    "terrazzo": ["terrazzo_tiles"],
    "rust": ["rust_coarse_01"],
    "steel_painted_white": ["green_metal_rust"],
    "brick_common": ["red_brick_03"],
    "timber_deck": ["weathered_planks"],
    "plywood_form": ["plywood"],
    "carpet_office": ["dirty_carpet"],
    "soil": ["farm_soil"],
    "ballast_rail": ["dry_river_pebbles"],
    "bark": ["bark_platanus", "pine_bark"],
}
MAPS = {"diff": "Diffuse", "nor_gl": "nor_gl", "rough": "Rough", "disp": "Displacement"}
AGENT = {"User-Agent": "material-reference/1.0"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60).read()


def fetch(name):
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
    info = json.loads(get(f"https://api.polyhaven.com/info/{name}"))
    (folder / "meta.json").write_text(json.dumps({"tile_m": info["dimensions"][0] / 1000}))
    for short, key in MAPS.items():
        target = folder / f"{short}.jpg"
        if key in files and not target.exists():
            target.write_bytes(get(files[key]["2k"]["jpg"]["url"]))
    return name


if __name__ == "__main__":
    names = sorted({n for group in SCANS.values() for n in group})
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for done in pool.map(fetch, names):
            print(done)
