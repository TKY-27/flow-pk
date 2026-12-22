"""Check the built slice and the exported files against the contract. From pipeline/: uv run python -m city.verify"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely

from bake.meshkit import read_glb
from geo import check
from geo.export import collision_arrays
from geo.weather import Rays, instance_matrix, triangles

from . import build, plan


def slice_report(b, lib) -> dict:
    out = {}
    F, P = b.lods[0].arrays()[:2]
    hi, lo, area, _ = check.uv_stretch(b)
    ok = (hi < 1.12) & (lo > 0.88)
    out["uv"] = area[ok].sum() / area.sum()
    # Overlap at the texel size of the bake.
    twice, once, region = check.chart_overlap(b)
    out["overlap"], out["fill"] = twice / max(once, 1), once / region
    c, solid = collision_arrays(b), collision_arrays(b, infill=False)
    tris = [P[F]]
    for i in b.instances:
        R, t = instance_matrix(i)
        tris.append((triangles(lib[i["prop"]], 0, glass=True) @ R.T + t).astype(np.float32))
    # From collision to picture: an invisible wall. From picture to collision: a hand that passes through.
    gap, _ = check.surface_gap(solid[0], solid[1].astype(np.int64), Rays(np.concatenate(tris)), 12000)
    out["invisible"] = (gap > 0.03).mean()
    p = P[F].astype(float)
    e = np.stack([np.linalg.norm(p[:, i] - p[:, i - 1], axis=1) for i in range(3)])
    size = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / np.maximum(e.max(0), 1e-9)
    big = size > 0.12  # parts a hand or foot can use
    gap, _ = check.surface_gap(P, F[big], Rays(c[0][c[1].astype(np.int64)]), 12000)
    out["untouchable"] = (gap > 0.03).mean()
    return out


def roof_holes(r, b) -> list[str]:
    """Every roof of the plan must carry a foot. Returns the levels where more than 1 % of it does not."""
    c = collision_arrays(b)
    rays = Rays(c[0][c[1].astype(np.int64)])
    out = []
    for poly, z, what in r.regions():
        x0, y0, x1, y1 = poly.bounds
        g = np.stack(np.meshgrid(np.arange(x0 + 0.5, x1, 0.4), np.arange(y0 + 0.5, y1, 0.4)), -1).reshape(-1, 2)
        g = g[shapely.contains_xy(poly.buffer(-0.45), g[:, 0], g[:, 1])]
        if len(g):
            t = rays.distance(np.column_stack([g, np.full(len(g), z + 14)]), np.tile([0, 0, -1.0], (len(g), 1)), 60)
            lost = (t > 14.4).mean()
            if lost > 0.01:
                out.append(f"{what} at {z:.1f} m: {100 * lost:.0f} % open")
    return out


#: Openings the plan wants: the crane's atrium and the shafts of Obra 17.
OPEN = {"Q16.2"}


def main():
    chunks, lib, *_ = build.assemble(whole=True)
    near = [b for b in chunks if not b.far and b.kind not in ("backdrop", "water")]
    bad = 0
    print(f"{'chunk':18}{'uv ok':>8}{'overlap':>9}{'fill':>7}{'invisible':>11}{'untouchable':>13}")
    for b in near:
        r = slice_report(b, lib)
        flags = [r["uv"] < 0.97, r["overlap"] > 0.002, False, r["invisible"] > 0.01, r["untouchable"] > 0.02]
        bad += any(flags)
        print(f"{b.name:18}" + "".join(f"{100 * v:{w}.2f}{'*' if f else ' '}" for v, f, w in zip(r.values(), flags, (7, 8, 6, 10, 12))))
    named = {b.name: b for b in near}
    for r in plan.load():
        if r.slug in named and r.id not in OPEN:
            for line in roof_holes(r, named[r.slug]):
                bad += 1
                print(f"{r.id}: hole in {line}")
    world = json.loads((build.OUT / "world.json").read_text())
    n = 0
    for e in world["chunks"] + [dict(id=k, min=None, max=None, **v) for k, v in world["props"].items()]:
        for lod in e["lods"]:
            m = read_glb(build.OUT / lod["file"])
            n += 1
            errors = []
            if not all(np.isfinite(m[k]).all() for k in ("position", "normal", "uv0", "uv1")):
                errors.append("numbers that are not finite")
            if len(m["index"]) != lod["tris"] or m["index"].max() >= len(m["position"]):
                errors.append("index")
            if e["min"] and lod is e["lods"][0]:
                P = np.stack([m["position"][:, 0], m["position"][:, 2], -m["position"][:, 1]], 1)
                if np.abs(P.min(0) - e["min"]).max() > 0.02 or np.abs(P.max(0) - e["max"]).max() > 0.02:
                    errors.append("bounds")
            if errors:
                bad += 1
                print(f"{lod['file']}: {', '.join(errors)}")
    print(f"{n} meshes read back, {bad} problems. * marks a value outside its limit")
    return bad


if __name__ == "__main__":
    sys.exit(main() > 0)
