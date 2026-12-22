"""Fast CPU preview with Embree: world sun, sky, one diffuse bounce. No GPU lock needed. For shape and composition, not for materials.

    uv run python -m city.clay --views lane,roofs            named viewpoints
    uv run python -m city.clay --random 6 --seed 3           unselected viewpoints
    uv run python -m city.clay --only q14_1 --cam x,y,z,tx,ty,tz[,fov]
"""
from __future__ import annotations

import argparse
import tomllib

import numpy as np
from embreex import rtcore_scene as rtcs
from embreex.mesh_construction import TriangleMesh
from PIL import Image

from geo.mesh import GLASS, MAT, PIPELINE
from geo.weather import instance_matrix

from . import build, plan, preview, views
from .sheet import sheet

W = tomllib.loads((PIPELINE / "world.toml").read_text())["sun"]
_az, _el = np.radians(W["azimuth_deg"]), np.radians(W["elevation_deg"])
SUN = np.array([np.sin(_az) * np.cos(_el), np.cos(_az) * np.cos(_el), np.sin(_el)])
ALBEDO = {
    "render_white": (.74, .735, .71), "render_warm": (.73, .70, .63), "precast_white": (.68, .675, .65), "concrete_raw": (.44, .43, .40), "concrete_screed": (.47, .46, .43),
    "gravel_roof": (.46, .44, .40), "membrane_white": (.62, .62, .60), "bitumen_mineral": (.20, .20, .20), "paver_roof": (.50, .48, .44), "asphalt": (.10, .10, .10), "calcada": (.52, .50, .46),
    "granite_kerb": (.46, .45, .42), "tile_white_glazed": (.70, .72, .71), "enamel_white": (.74, .745, .74), "galvanised": (.46, .47, .48), "steel_painted_white": (.70, .70, .68),
    "steel_painted_dark": (.06, .065, .07), "aluminium_brushed": (.52, .52, .52), "rust": (.20, .10, .055), "copper_patina": (.16, .20, .10), "timber_oak": (.38, .26, .16), "timber_deck": (.33, .28, .22),
    "plywood_form": (.45, .33, .18), "terrazzo": (.60, .58, .54), "plasterboard": (.72, .71, .68), "ceiling_tile": (.68, .68, .66), "carpet_office": (.13, .145, .16), "rubber_floor": (.05, .05, .05),
    "plastic_white": (.68, .68, .65), "soil": (.12, .085, .055), "brick_common": (.40, .22, .15), "solar_glass": (.02, .025, .05), "ballast_rail": (.30, .28, .25), "glass_facade": (.03, .035, .04), "glass_clear": (.03, .035, .04),
    "foliage": (.10, .115, .055), "bark": (.22, .18, .14), "terracotta": (.40, .26, .19), "paint_colour": (.5, .5, .5),
}
PALETTE = np.array([(.72, .70, .66), (.16, .26, .38), (.70, .68, .62), (.55, .44, .28), (.30, .42, .40), (.66, .64, .62), (.50, .24, .20), (.62, .60, .50)])


def flatten(chunks, props, lod=0):
    out = {k: [] for k in "PNFME"}
    base = 0

    def add(P, N, F, M, E):
        nonlocal base
        for k, v in zip("PNFME", (P, N, F + base, M, E)):
            out[k].append(v)
        base += len(P)

    lib = {}
    for b in chunks:
        a = b.finest().arrays()
        if a:
            add(a[1], a[2], a[0], a[7], a[6][:, 1])
        for i in b.instances:
            if i["prop"] not in lib:
                lib[i["prop"]] = props[i["prop"]].lods[lod].arrays()
            q = lib[i["prop"]]
            if q:
                R, t = instance_matrix(i)
                add((q[1] @ R.T + t).astype(np.float32), (q[2] @ (R / i["scale"]).T).astype(np.float32), q[0], q[7], (q[6][:, 1] + i["rand"]) % 1)
    return {k: np.concatenate(v) for k, v in out.items()}


class Clay:
    gain = 0.40

    def __init__(self, mesh):
        self.m = mesh
        self.scene = rtcs.EmbreeScene()
        TriangleMesh(self.scene, mesh["P"][mesh["F"]].astype(np.float32))
        table = np.full((256, 3), .5)
        for n, i in MAT.items():
            table[i] = ALBEDO.get(n, (.5, .5, .5))
        M = mesh["M"][mesh["F"][:, 0]]
        E = mesh["E"][mesh["F"][:, 0]]
        self.color = table[M] * (0.93 + 0.12 * E[:, None])
        cloth = np.isin(M, [MAT["fabric_awning"], MAT.get("paint_colour", 255)])
        self.color[cloth] = PALETTE[(E[cloth] * len(PALETTE)).astype(int) % len(PALETTE)]
        self.glass = np.isin(M, list(GLASS | {MAT["solar_glass"]}))

    def hit(self, o, d):
        r = self.scene.run(o.astype(np.float32), d.astype(np.float32), output=1)
        return r["primID"], r["tfar"], r["u"], r["v"]

    def clear(self, o, d):
        return self.scene.run(o.astype(np.float32), d.astype(np.float32), query="OCCLUDED") == -1

    def sky(self, d):
        up = np.clip(d[:, 2:], 0, 1)
        c = np.array([.42, .60, .95]) * (0.75 - 0.4 * up**0.5) + np.array([.8, .82, .85]) * 0.32 * np.exp(-up * 7)
        return c * (1 + 0.9 * np.clip(d @ SUN, 0, 1)[:, None] ** 6)

    def shade(self, o, d, bounce, rng):
        n = len(o)
        out = self.sky(d)
        p, t, u, v = self.hit(o, d)
        h = np.nonzero(p >= 0)[0]
        # Sea or land below the model.
        low = (p < 0) & (d[:, 2] < -0.002)
        out[low] = (.10, .15, .19)
        if not len(h):
            return out
        F, N = self.m["F"][p[h]], self.m["N"]
        w = 1 - u[h] - v[h]
        nn = N[F[:, 0]] * w[:, None] + N[F[:, 1]] * u[h, None] + N[F[:, 2]] * v[h, None]
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        nn *= -np.sign((nn * d[h]).sum(1, keepdims=True))
        x = o[h] + d[h] * t[h, None] + nn * 0.004
        alb = self.color[p[h]]
        ndl = np.clip(nn @ SUN, 0, None)
        lit = np.zeros(len(h))
        s = np.nonzero(ndl > 0)[0]
        jit = SUN + rng.normal(size=(len(s), 3)) * 0.004
        lit[s] = self.clear(x[s], jit) * ndl[s]
        light = lit[:, None] * np.array([1.0, .95, .88]) * 3.3
        if bounce:
            k = bounce
            acc = np.zeros((len(h), 3))
            for _ in range(k):
                r = rng.normal(size=(len(h), 3))
                r = nn + r / np.linalg.norm(r, axis=1, keepdims=True) * 0.999
                r /= np.linalg.norm(r, axis=1, keepdims=True)
                acc += self.shade(x, r, 0, rng)
            light = light + acc / k
        else:
            light = light + np.array([.30, .36, .46]) * (0.5 + 0.5 * nn[:, 2:]) + 0.10
        out[h] = alb * light
        g = self.glass[p[h]]
        if g.any() and bounce:
            q = h[g]
            r = d[q] - 2 * (d[q] * nn[g]).sum(1, keepdims=True) * nn[g]
            f = 0.08 + 0.92 * (1 - np.clip(-(d[q] * nn[g]).sum(1), 0, 1)) ** 5
            out[q] = out[q] * (1 - f[:, None]) + self.shade(x[g], r, 0, rng) * f[:, None] * 1.0
        return out

    def render(self, view, size, spp, bounce=3):
        w, h = size
        y, p = np.radians(view["yaw"]), np.radians(view["pitch"])
        f = np.array([np.cos(y) * np.cos(p), np.sin(y) * np.cos(p), np.sin(p)])
        r = np.array([np.sin(y), -np.cos(y), 0])
        u = np.cross(r, f)
        k = np.tan(np.radians(view.get("fov", 84)) / 2)
        rng = np.random.default_rng(5)
        X, Y = np.meshgrid(np.arange(w), np.arange(h))
        acc = np.zeros((w * h, 3))
        for _ in range(spp):
            a = ((X.ravel() + rng.random(w * h)) / w * 2 - 1) * k
            c = (1 - (Y.ravel() + rng.random(w * h)) / h * 2) * k * h / w
            d = f + a[:, None] * r + c[:, None] * u
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            acc += np.minimum(self.shade(np.tile(np.array(view["eye"], float), (w * h, 1)), d, bounce, rng), 4)
        c = acc / spp * self.gain
        c = c * (1 + c / 1.7) / (1 + c)  # soft shoulder
        srgb = np.where(c < .0031308, 12.92 * c, 1.055 * np.clip(c, 1e-6, None) ** (1 / 2.4) - .055)
        return Image.fromarray((np.clip(srgb, 0, 1).reshape(h, w, 3) * 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--views")
    ap.add_argument("--random", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cam", action="append", default=[], help="x,y,z,tx,ty,tz[,fov]")
    ap.add_argument("--only", help="build just these chunks")
    ap.add_argument("--inside", action="store_true", help="rooms: clear panes left out, exposure for lamplight")
    ap.add_argument("--near", action="store_true", help="leave out everything far from the slice")
    ap.add_argument("--region", default=",".join(map(str, plan.SLICE)))
    ap.add_argument("--size", default="760x428")
    ap.add_argument("--spp", type=int, default=2)
    ap.add_argument("--out", default=str(preview.ROOT / "build/clay"))
    a = ap.parse_args()
    chunks, lib, *_ = build.assemble(set(a.only.split(",")) if a.only else None, dev=not a.only)
    if a.near and not a.only:  # keep what stands within sight of the slice
        x0, y0, x1, y1 = plan.SLICE
        c = [b.finest().parts[0][1] for b in chunks]
        chunks = [b for b, p in zip(chunks, c) if p[:, 0].max() > x0 - 90 and p[:, 0].min() < x1 + 90 and p[:, 1].max() > y0 - 90 and p[:, 1].min() < y1 + 90 and b.kind != "backdrop"]
    mesh = flatten(chunks, lib)
    if a.inside:
        mesh["F"] = mesh["F"][mesh["M"][mesh["F"][:, 0]] != MAT["glass_clear"]]
    c = Clay(mesh)
    c.gain = 2.6 if a.inside else 0.40
    todo = [v for v in preview.NAMED if a.views and (v["name"] in a.views.split(",") or a.views == "all")]
    for i, s in enumerate(a.cam):
        q = list(map(float, s.split(",")))
        todo.append(views.look(f"cam{i}", q[:3], q[3:6], q[6] if len(q) > 6 else 78))
    if a.random:
        todo += views.random_views(chunks, a.random, a.seed, tuple(map(float, a.region.split(","))))
    out = preview.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    files = [out / f"{v['name']}.jpg" for v in todo]
    for v, f in zip(todo, files):
        c.render(v, tuple(map(int, a.size.split("x"))), a.spp).save(f, quality=90)
    sheet(out / "sheet.jpg", 2, int(a.size.split("x")[0]), files)
    for v in todo:
        print(v["name"], v["eye"], round(v["yaw"]), round(v["pitch"]))


if __name__ == "__main__":
    main()
