"""Packs material sets for the runtime: build/textures/<name>/ -> public/assets/textures/.

usage: uv run --project pipeline python pipeline/bake/pack_textures.py [name ...]

<name>.color.avif    RGB = sqrt(linear albedo), A = metalness for metals and coated steel, occlusion for everything else
<name>.surface.avif  R, G = normal x and y (OpenGL), B = roughness
<name>.relief.avif   height for rows with relief = "parallax"
detail.<name>.avif   close-range layers: R, G = normal, B = albedo, A = roughness, all centred on 0.5
decals.*.avif, signs.*.avif (4096), leafcards.*.avif (2048)   one page each, same channels as a material (color A = coverage)
Rows run bottom to top, so texture v grows with UV0.v. Missing sets get a procedural placeholder.
The runtime builds mip maps and BC7/BC5 blocks on the GPU (src/render/wgsl/compress.wgsl).
"""
import concurrent.futures
import json
import pathlib
import subprocess
import sys
import tomllib

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from matlib import ROOT, table

OUT = ROOT / "public/assets/textures"
MASK_IS_METAL = {"sheet_vehicle", "sheet_kit", "steel_painted_white", "steel_painted_dark", "galvanised", "rust", "enamel_white", "copper_patina", "aluminium_brushed"}
STREAK = {"car_paint": .85, "sheet_vehicle": .7, "sheet_cloth": .15, "sheet_leaf": .3, "gravel_roof": .5, "asphalt": .6, "soil": 0, "ballast_rail": .3, "glass_facade": 0, "solar_glass": .3, "fabric_awning": .35, "plastic_white": .8, "aluminium_brushed": .5, "galvanised": .6}


def periodic_noise(n, beta, rng, lo=1, hi=None):
    f = np.fft.fftfreq(n) * n
    r = np.hypot(*np.meshgrid(f, f))
    amp = np.where((r >= lo) & (r <= (hi or n / 2)), np.maximum(r, 1) ** -beta, 0)
    x = np.fft.ifft2(amp * np.exp(2j * np.pi * rng.random((n, n)))).real
    return (x - x.mean()) / x.std()


def placeholder(row, n=512):
    rng = np.random.default_rng(row["id"])
    name = row["name"]
    h = periodic_noise(n, 1.4, rng) * .35 + periodic_noise(n, .6, rng, 40) * .3
    u = (np.arange(n) + .5) / n * row["tile_m"]
    U, V = np.meshgrid(u, u)
    joint = np.zeros((n, n))

    def grid(a, b, w, shift=0):
        x = U + np.where(np.floor(V / b) % 2 == 1, shift, 0)
        d = np.minimum(np.abs((x / a + .5) % 1 - .5) * a, np.abs((V / b + .5) % 1 - .5) * b)
        return np.clip(1 - d / w, 0, 1)
    if name == "paver_roof":
        joint = grid(.5, .5, .006)
    elif name == "calcada":
        joint = grid(.1, .1, .012, .05)
    elif name == "brick_common":
        joint = grid(.25, .075, .008, .125)
    elif name == "tile_white_glazed":
        joint = grid(.15, .15, .003)
    elif name == "timber_deck":
        joint = grid(9, 1 / 7, .004)
    if name in ("gravel_roof", "ballast_rail", "calcada"):
        h = periodic_noise(n, .2, rng, 18, 60)
    height = h * .001 * (6 if name in ("gravel_roof", "ballast_rail") else .25) - joint * .004
    k = n / row["tile_m"]
    dx, dy = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * k / 2, (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * k / 2
    nrm = np.stack([-dx, -dy, np.ones_like(dx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1)[..., None]
    albedo = np.array(row["albedo"]) * (1 + .035 * periodic_noise(n, 1.1, rng) + .02 * h)[..., None] * (1 - .55 * joint[..., None])
    rough = np.clip(row["roughness"] + .03 * h + .1 * joint, .03, 1)
    occ = np.clip(1 - joint * .5 + np.minimum(h, 0) * .08, 0, 1)
    return albedo, nrm[..., :2] * .5 + .5, rough, occ, np.full((n, n), float(row["metalness"])), (height - height.min()) / max(np.ptp(height), 1e-9)


def srgb_to_linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def load(row):
    read = lambda f: np.asarray(Image.open(row["folder"] / f"{f}.png"))
    unit = lambda a: a.astype("f4") / (65535 if a.dtype != np.uint8 else 255)
    albedo = srgb_to_linear(unit(read("albedo"))[..., :3])[::-1]
    normal, orm, height = unit(read("normal"))[::-1, :, :2], unit(read("orm"))[::-1], unit(read("height"))[::-1]
    return albedo, normal, orm[..., 1], orm[..., 0], orm[..., 2], height if height.ndim == 2 else height[..., 0]


def save(name, planes, quality, size=None):
    im = Image.fromarray((np.clip(np.stack(planes, -1) if len(planes) > 1 else planes[0], 0, 1) * 255 + .5).astype("u1"))
    if size and im.width != size:
        im = im.resize((size, size), Image.Resampling.LANCZOS if im.width > size else Image.Resampling.BICUBIC)
    im.save(OUT / name, quality=quality, subsampling="4:4:4", speed=6)
    return (OUT / name).stat().st_size


def pack(row):
    real = row["folder"] is not None
    a, n, r, o, m, h = load(row) if real else placeholder(row)
    masked = row["name"] in MASK_IS_METAL
    size = row["res"] if real else 512
    c = np.sqrt(a)
    # Fine grain on a smooth wall is the first thing compression takes, and costs little to keep. Gravel hides everything.
    calm = 22 if np.abs(np.diff(c.mean(-1), axis=1)).mean() * 255 < 3 else 0
    total = save(f"{row['name']}.color.avif", [c[..., 0], c[..., 1], c[..., 2], m if masked else o], 62 + calm, size)
    total += save(f"{row['name']}.surface.avif", [n[..., 0], n[..., 1], r], 60 + calm, size)
    relief = row.get("relief") == "parallax"
    if relief:
        total += save(f"{row['name']}.relief.avif", [h], 60, size)
    meta = json.loads((row["folder"] / "meta.json").read_text()) if real else {}
    return dict(id=row["id"], name=row["name"], tile=row["tile_m"], res=row["res"], stochastic=not row.get("pattern", False), tint=row.get("tint", False), metalMask=masked, metal=1.0 if masked else row["metalness"], relief=relief,
                heightRange=(meta.get("height_max_mm", 6) - meta.get("height_min_mm", -6)) / 1000, detail=row.get("detail"), streak=STREAK.get(row["name"], 1.0), surface=row["surface"],
                placeholder=not real, bytes=total)


def linear(hue):
    """sRGB "#rrggbb" or [r, g, b] in 0..1 or 0..255 to linear."""
    c = np.array([int(hue[i:i + 2], 16) for i in (1, 3, 5)] if isinstance(hue, str) else hue, float)
    return [round(float(v), 4) for v in srgb_to_linear(c / 255 if c.max() > 1 else c)]


def pack_details(names):
    for n in names:
        src, dst = ROOT / f"build/textures/detail/{n}.png", OUT / f"detail.{n}.avif"
        if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
            Image.fromarray(np.asarray(Image.open(src))[::-1]).save(dst, quality=62, subsampling="4:4:4", speed=6)


def pack_atlas(kind, page, size=4096, pad=8):
    """Shelf-packs build/textures/<kind>/* into one page. Returns name -> page, rect in atlas uv, size in metres and anchor."""
    page_name = "leafcards" if kind == "foliage" else kind  # there is a material called foliage
    assert page_name not in {r["name"] for r in table()}, f"{page_name} would overwrite a material"
    folders = sorted(d for d in (ROOT / "build/textures" / kind).glob("*") if (d / "meta.json").exists())
    shapes = [Image.open(d / "albedo.png").size for d in folders]

    def layout(k):
        items = sorted(((d, max(4, int(w * k) // 4 * 4), max(4, int(h * k) // 4 * 4)) for d, (w, h) in zip(folders, shapes)), key=lambda t: -t[2])
        out, x, y, shelf = [], 0, 0, 0
        for d, w, h in items:
            if x + w + 2 * pad > size:
                x, y, shelf = 0, y + shelf, 0
            if y + h + 2 * pad > size or w + 2 * pad > size:
                return None
            out.append((d, x, y, w, h))
            x, shelf = x + w + 2 * pad, max(shelf, h + 2 * pad)
        return out
    scale = next(k for k in (1, .75, .5, .375, .25) if layout(k) is not None)
    color, surface = np.zeros((size, size, 4), "u1"), np.full((size, size, 3), 128, "u1")
    color[..., :3] = 150
    out = {}
    for d, x, y, w, h in layout(scale):
        fit = lambda im: np.asarray(im.resize((w, h), Image.Resampling.LANCZOS))[::-1]
        a, n, o = fit(Image.open(d / "albedo.png").convert("RGBA")), fit(Image.open(d / "normal.png").convert("RGB")), fit(Image.open(d / "orm.png").convert("RGB"))
        rows, cols = np.clip(np.arange(-pad, h + pad), 0, h - 1), np.clip(np.arange(-pad, w + pad), 0, w - 1)
        rgb = np.sqrt(srgb_to_linear(a[..., :3] / 255)) * 255 + .5
        block = np.concatenate([rgb, a[..., 3:]], -1).astype("u1")[rows][:, cols]
        meta = json.loads((d / "meta.json").read_text())
        if kind != "signs" and meta.get("anchor") != "panel":  # stains fade out and leaves end in air; a sign and a strip of netting keep their edge
            block[:pad, :, 3] = block[-pad:, :, 3] = 0
            block[:, :pad, 3] = block[:, -pad:, 3] = 0
        color[y:y + h + 2 * pad, x:x + w + 2 * pad] = block
        surface[y:y + h + 2 * pad, x:x + w + 2 * pad] = np.stack([n[..., 0], n[..., 1], o[..., 1]], -1)[rows][:, cols]
        out[d.name] = dict(page=page, rect=[(x + pad) / size, (y + pad) / size, w / size, h / size], size=meta["size_m"], anchor=meta.get("anchor", "centre"), surface=meta.get("surface", "wall"))
    Image.fromarray(color).save(OUT / f"{page_name}.color.avif", quality=64 if kind == "decals" else 85, subsampling="4:4:4", speed=6)
    Image.fromarray(surface).save(OUT / f"{page_name}.surface.avif", quality=62, subsampling="4:4:4", speed=6)
    print(f"{len(out)} {kind} at {scale:.0%} resolution, {((OUT / f'{kind}.color.avif').stat().st_size + (OUT / f'{kind}.surface.avif').stat().st_size) / 1e6:.1f} MB")
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rows = table()
    index = OUT / "materials.json"
    old = {m["name"]: m for m in json.loads(index.read_text())["materials"]} if index.exists() else {}
    # Skip sets that have not changed since they were packed.
    stamp = lambda r: (r["folder"] / "meta.json").stat().st_mtime if r["folder"] else 0
    todo = [r for r in rows if r["name"] in sys.argv[1:] or r["name"] not in old or old[r["name"]]["placeholder"] != (r["folder"] is None)
            or stamp(r) > (OUT / f"{r['name']}.color.avif").stat().st_mtime]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for m in pool.map(pack, todo):
            old[m["name"]] = m
            print(f"{m['name']:22} {'placeholder' if m['placeholder'] else 'real':12} {m['bytes'] / 1e6:.2f} MB")
    for r in rows:  # flags can change without the textures changing
        old[r["name"]] |= dict(tile=r["tile_m"], stochastic=not r.get("pattern", False), tint=r.get("tint", False), detail=r.get("detail"), relief=r.get("relief") == "parallax")
    details = sorted({r["detail"] for r in rows if r.get("detail") and (ROOT / f"build/textures/detail/{r['detail']}.png").exists()})
    pack_details(details)
    decals = pack_atlas("decals", 0) | pack_atlas("signs", 1)
    leaves = pack_atlas("foliage", 0, size=2048)
    detail_tiles = {n: json.loads((ROOT / f"build/textures/detail/{n}.json").read_text())["tile_m"] for n in details}
    tint = {k: [linear(c) for c in v] for k, v in tomllib.loads((ROOT / "pipeline/materials.toml").read_text()).get("tint", {}).items()}
    for r in rows:
        if r.get("tint") and r["name"] not in tint:
            print(f"warning: {r['name']} has tint = true but no hues in [tint]; it stays neutral")
    index.write_text(json.dumps(dict(materials=[old[r["name"]] for r in rows], details=details, detailTiles=detail_tiles, tint=tint, decals=decals, leaves=leaves), indent=1))
    print(f"{len(rows)} materials, {sum(m['bytes'] for m in old.values()) / 1e6:.1f} MB")
    # The game starts with small copies and stops if one is missing.
    subprocess.run([sys.executable, str(ROOT / "tools/play/low_textures.py")], check=True)
