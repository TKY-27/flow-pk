"""Evidence sheets: each material under the world's sun and sky, above a photoscan in the same rig and photographs.

    uv run python -m textures.sheet render_white gravel_roof     -> build/textures/_sheets/<name>.png

Layout, left to right: 0.4 m, 1.5 m, grazing, then a 12 m stretch from 8 m. The second row is photoscans at 0.4 and
1.5 m, then photographs. Those come from reference/media/materials and are optional.
"""
import argparse
import json
import pathlib
import subprocess
import tempfile
import tomllib

from PIL import Image, ImageDraw

from .core import OUT
from .fetch_scans import OUT as SCAN_DIR, SCANS

ROOT = pathlib.Path(__file__).resolve().parents[2]
# exposure -5 puts a sunlit white Lambertian floor at 1.0, as a daylight exposure would
BLENDER = "/Applications/Blender.app/Contents/MacOS/blender"
# photographs of real surfaces, from the visual research collection
PHOTOS = {
    "render_white": ["052", "034"], "render_warm": ["012", "003"], "precast_white": ["051", "052"], "concrete_raw": ["051", "028"],
    "concrete_screed": ["048"], "gravel_roof": ["094"], "asphalt": ["049", "064", "060", "061"], "calcada": ["066", "073", "071"],
    "galvanised": ["089", "081"], "terrazzo": ["055", "048"], "brick_common": ["075"], "rust": ["021", "020"], "steel_painted_white": ["021", "091"],
}
VIEWS = ["near", "mid", "graze", "far"]
FLOORS = {"concrete_screed", "gravel_roof", "membrane_white", "bitumen_mineral", "paver_roof", "asphalt", "calcada",
          "granite_kerb", "timber_deck", "terrazzo", "carpet_office", "rubber_floor", "soil", "ballast_rail"}


def rows():
    table = tomllib.loads((ROOT / "pipeline/materials.toml").read_text())["material"]
    return {m["name"]: m for m in table}


def ours(folder, row, wall, displace):
    meta = json.loads((folder / "meta.json").read_text())
    entry = {"name": folder.name, "wall": wall, "views": VIEWS, "tile": meta["tile_m"], "displace": displace,
             "relief_m": (meta["height_max_mm"] - meta["height_min_mm"]) / 1000}
    entry |= {k: str(folder / f"{k}.png") for k in ("albedo", "normal", "orm", "height")}
    if row.get("detail"):
        d = OUT / "detail" / f"{row['detail']}.png"
        entry |= {"detail": str(d), "detail_tile": json.loads(d.with_suffix(".json").read_text())["tile_m"],
                  "detail_strength": row.get("detail_strength", 1.0)}
    return entry


def scan(name, wall):
    folder = SCAN_DIR / name
    return {"name": f"scan_{name}", "wall": wall, "views": VIEWS[:2], "displace": False,
            "tile": json.loads((folder / "meta.json").read_text())["tile_m"],
            "albedo": str(folder / "diff.jpg"), "normal": str(folder / "nor_gl.jpg"), "rough": str(folder / "rough.jpg")}


def render(materials, out, size=(520, 390), samples=64, exposure=-5.0):
    out.mkdir(parents=True, exist_ok=True)
    job = {"world": str(ROOT / "pipeline/world.toml"), "materials": materials, "out": str(out), "size": size,
           "samples": samples, "exposure": exposure}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(job, f)
    run = subprocess.run([str(ROOT / "tools/gpu-lock.sh"), BLENDER, "-b", "--factory-startup", "--python-exit-code", "1",
                          "-P", str(pathlib.Path(__file__).with_name("rig.py")), "--", f.name],
                         capture_output=True, text=True)
    pathlib.Path(f.name).unlink()
    if run.returncode:
        raise SystemExit(run.stdout[-3000:] + run.stderr[-3000:])


def compose(name, tiles, size=(520, 390), cols=4):
    w, h = size
    rows_ = -(-len(tiles) // cols)
    canvas = Image.new("RGB", (cols * w, rows_ * (h + 16)), "white")
    draw = ImageDraw.Draw(canvas)
    for i, (label, path) in enumerate(tiles):
        x, y = i % cols * w, i // cols * (h + 16)
        im = Image.open(path).convert("RGB")
        s = max(w / im.width, h / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        left, top = (im.width - w) // 2, (im.height - h) // 2
        canvas.paste(im.crop((left, top, left + w, top + h)), (x, y + 16))
        draw.text((x + 4, y + 2), label, fill="black")
    target = OUT / "_sheets" / f"{name}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target)
    return target


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--no-scans", action="store_true")
    ap.add_argument("--photos", type=int, default=4)
    ap.add_argument("--flat", action="store_true", help="normal map only, even for parallax materials")
    ap.add_argument("--size", type=int, default=520, help="width of one view in pixels")
    ap.add_argument("--exposure", type=float, default=-5.0)
    args = ap.parse_args()
    size = (args.size, args.size * 3 // 4)
    table = rows()
    frames = OUT / "_sheets/frames"
    jobs, plan = [], {}
    for name in args.names:
        row = table.get(name.split("@")[0], {})
        wall = name.split("@")[0] not in FLOORS
        jobs.append(ours(OUT / name, row, wall, row.get("relief") == "parallax" and not args.flat))
        plan[name] = [(f"{name} {v}", frames / f"{name}_{v}.png") for v in VIEWS]
        for s in [] if args.no_scans else SCANS.get(name, []):
            if not (frames / f"scan_{s}_mid.png").exists():
                jobs.append(scan(s, wall))
            plan[name] += [(f"photoscan {s} {v}", frames / f"scan_{s}_{v}.png") for v in VIEWS[:2]]
        photos = [SCAN_DIR.parents[1] / f"visual/materials/{p}.jpg" for p in PHOTOS.get(name, [])][:args.photos]
        plan[name] += [(f"photo {p.stem[:50]}", p) for p in photos if p.exists()]
    render(jobs, frames, size, exposure=args.exposure)
    for name, tiles in plan.items():
        print(compose(name, tiles, size))
