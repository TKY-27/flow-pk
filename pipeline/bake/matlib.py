"""Material table shared by the texture packer and the bake: contract rows plus fallback appearance.

Fallbacks are linear Rec.709 (albedo or F0), roughness and metalness, used until build/textures/<name>/ exists.
"""
import json
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
FALLBACK = {
    "render_white": ((.74, .725, .695), .88, 0), "render_warm": ((.70, .655, .575), .92, 0), "precast_white": ((.66, .65, .62), .75, 0), "concrete_raw": ((.36, .35, .33), .82, 0),
    "concrete_screed": ((.33, .32, .30), .7, 0), "gravel_roof": ((.30, .285, .26), .9, 0), "membrane_white": ((.64, .64, .62), .6, 0), "bitumen_mineral": ((.16, .16, .16), .93, 0),
    "paver_roof": ((.42, .41, .385), .85, 0), "asphalt": ((.085, .083, .08), .88, 0), "calcada": ((.46, .44, .40), .7, 0), "granite_kerb": ((.38, .37, .35), .75, 0),
    "tile_white_glazed": ((.72, .72, .69), .16, 0), "enamel_white": ((.74, .74, .72), .32, 0), "galvanised": ((.60, .61, .62), .42, 1), "steel_painted_white": ((.70, .70, .68), .38, 0),
    "steel_painted_dark": ((.035, .037, .04), .42, 0), "aluminium_brushed": ((.78, .78, .79), .33, 1), "rust": ((.22, .10, .045), .9, 0), "copper_patina": ((.22, .38, .32), .75, 0),
    "timber_oak": ((.40, .26, .14), .55, 0), "timber_deck": ((.30, .25, .20), .85, 0), "plywood_form": ((.45, .32, .19), .7, 0), "terrazzo": ((.55, .53, .49), .3, 0),
    "plasterboard": ((.76, .755, .73), .85, 0), "ceiling_tile": ((.74, .73, .71), .95, 0), "carpet_office": ((.09, .10, .12), .98, 0), "rubber_floor": ((.05, .05, .052), .75, 0),
    "glass_facade": ((.03, .035, .045), .03, 0), "glass_clear": ((.04, .04, .04), .03, 0), "fabric_awning": ((.68, .67, .64), .92, 0), "plastic_white": ((.66, .65, .60), .5, 0),
    "soil": ((.13, .125, .075), .95, 0), "brick_common": ((.33, .16, .095), .9, 0), "solar_glass": ((.012, .014, .025), .12, 0), "ballast_rail": ((.22, .20, .18), .92, 0),
}


def table():
    """Contract rows in id order, each with linear mean albedo, roughness, metalness and the texture folder if it exists."""
    rows = tomllib.loads((ROOT / "pipeline/materials.toml").read_text())["material"]
    for r in rows:
        albedo, rough, metal = FALLBACK.get(r["name"], ((.5, .5, .5), .8, 0))
        folder = ROOT / "build/textures" / r["name"]
        r["folder"] = folder if (folder / "meta.json").exists() else None  # the materials build writes meta.json last
        meta = json.loads((folder / "meta.json").read_text()) if r["folder"] else {}
        r["albedo"], r["roughness"], r["metalness"] = meta.get("albedo_mean", list(albedo)), meta.get("roughness_mean", rough), metal
    assert [r["id"] for r in rows] == list(range(len(rows))), "material ids must be dense and ordered"
    return rows


def lightmap_frame(n):
    """Tangent frame for directional lightmaps, runtime axes. Must match lightmapFrame() in src/render/wgsl/common.wgsl.

    The minimal rotation from A to n, applied to a fixed tangent. Its only singularity is n = -A, a direction no building uses.
    """
    import numpy as np
    a = np.array([-.36, .80, -.48])
    t0 = np.array([.8, .36, 0]) / np.hypot(.8, .36)
    t = t0 - (a + n) * ((n @ t0) / (1 + n @ a))[:, None]
    return t, np.cross(n, t)
