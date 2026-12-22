"""Finds out which light is missing or out of date and cuts the work into blocks of 160 m.

usage: uv run --project pipeline python pipeline/bake/plan.py <frozen world dir> <world dir> <job dir> [--all] [--only id,id] [--draft]

Light belongs to chunks, not to lightmap pages: a chunk keeps its light file as long as its own geometry, its charts and
everything within REACH of it stay the same, whatever happens to page numbers, file order or the rest of the city.
Writes one <job dir>/<block>.json per block that has work, and prints the list. Without work it prints nothing.
"""
import hashlib
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from matlib import ROOT, table, tint_numbers
from meshkit import read_glb

VERSION = 1       # raise it when the bake itself changes what light looks like
BLOCK = 160.0     # metres
REACH = 40.0      # a change further away than this does not light a surface again
SHEET = 2048      # texels; tiles are baked together because Blender syncs the scene once per image
CELL = 16         # texels per cell of the scale map; tiles are whole cells
ZONE = 60.0       # metres of one outdoor probe zone
THIN = 0.06       # metres, half of the finest light texel: pipes and wires without a chart leave no trace in the light
SPACING = 4.0
PROBES = 16       # most probes per side of a zone
AIR = 3.0         # metres of air above the highest roof that still belong to a zone


def mix(*columns):
    """One 64-bit number per row. Sums of them do not depend on order, so meshes can be compared however they were written."""
    h = np.full(len(columns[0]), 0x9E3779B97F4A7C15, np.uint64)
    for c in columns:
        h = (h ^ c.astype(np.int64).astype(np.uint64)) * np.uint64(0xBF58476D1CE4E5B9)
        h ^= h >> np.uint64(29)
    return h


class Mesh:
    """What the light depends on: triangles with their bounds and one number each, and the chunk's charts."""

    def __init__(self, path, mats, rect=None, page=SHEET):
        g = read_glb(path)
        f = g["index"]
        p = np.round(g["position"][f] * 2048).astype(np.int64)
        # Mesh compression starts a triangle at any of its corners. Here the same one always goes first.
        turn = (mix(*p.reshape(-1, 3).T).reshape(-1, 3).argmin(1)[:, None] + np.arange(3)) % 3
        f, p = np.take_along_axis(f, turn, 1), np.take_along_axis(p, turn[..., None], 1)
        mat = g["mat"][f[:, 0]]
        seen = g["position"][f][..., [0, 2, 1]] * np.float32([1, 1, -1])  # read_glb turns to pipeline axes, world.json has runtime ones
        self.lo, self.hi = seen.min(1), seen.max(1)
        self.hash = mix(*p.reshape(-1, 9).T, mat, tint_numbers(mats, mat, g["color"][f[:, 0], 2]))
        uv = g["uv1"][f].astype(float) * page
        lit = uv.any((1, 2))
        e = g["position"][f].astype(float) - g["position"][f[:, [1, 2, 0]]]
        self.hash[~lit & (np.linalg.norm(np.cross(e[:, 0], e[:, 1]), axis=1) < THIN * np.linalg.norm(e, axis=2).max(1))] = 0
        self.size, self.charts, self.density = (0, 0), 0, 0.0
        if lit.any():
            x, y, w, h = rect or [*np.floor(uv[lit].min((0, 1))).astype(int), *np.ceil(np.ptp(uv[lit], axis=(0, 1)) + 1).astype(int)]
            self.rect, self.size = [int(x), int(y)], (int(w), int(h))
            q = np.round((uv[lit] - (x, y)) * 4).astype(np.int64)
            with np.errstate(over="ignore"):
                self.charts = int(mix(self.hash[lit].view(np.int64), *q.reshape(-1, 6).T).sum(dtype=np.uint64))
            e, u = g["position"][f][lit].astype(float), uv[lit]
            area = np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1).sum()
            d1, d2 = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]
            self.density = float(np.sqrt(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / max(area, 1e-9)))

    def within(self, lo, hi):
        m = (self.lo <= hi).all(1) & (self.hi >= lo).all(1)
        return int(self.hash[m].sum(dtype=np.uint64))


def digest(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def shelves(tiles):
    """Packs (id, w, h) onto sheets. Sizes are rounded up to whole cells."""
    up = lambda n: -(-n // CELL) * CELL
    sheets = []
    for name, w, h in sorted(tiles, key=lambda t: (-t[2], -t[1], t[0])):
        w, h = up(w), up(h)
        for s in sheets:
            row = next((r for r in s["rows"] if r[2] + w <= SHEET and h <= r[1]), None)
            if not row and s["top"] + h <= SHEET:
                row = [s["top"], h, 0]
                s["rows"].append(row)
                s["top"] += h
            if row:
                break
        else:
            row = [0, h, 0]
            s = dict(rows=[row], top=h, tiles=[])
            sheets.append(s)
        s["tiles"].append(dict(id=name, x=row[2], y=row[0], w=w, h=h))
        row[2] += w
    return [dict(width=max(t["x"] + t["w"] for t in s["tiles"]), height=s["top"], tiles=s["tiles"]) for s in sheets]


def zones_of(world):
    """Outdoor zones on a fixed grid over everything that is not backdrop, plus the volumes of world.json cut into pieces."""
    out = []
    boxes = np.array([[*c["min"], *c["max"]] for c in world["chunks"] if c["kind"] not in ("backdrop", "water")], float).reshape(-1, 6)
    own = [(np.array(v["min"], float), np.array(v["max"], float)) for v in world["probeVolumes"]]
    small = boxes[(boxes[:, 3] - boxes[:, 0] < 300) & (boxes[:, 5] - boxes[:, 2] < 300)]
    cells = {(i, k) for b in small for i in range(int(b[0] // ZONE), int(b[3] // ZONE) + 1) for k in range(int(b[2] // ZONE), int(b[5] // ZONE) + 1)}
    for i, k in sorted(cells):
        lo, hi = np.array([i * ZONE, k * ZONE]), np.array([(i + 1) * ZONE, (k + 1) * ZONE])
        if any((a[[0, 2]] <= lo).all() and (b[[0, 2]] >= hi).all() for a, b in own):
            continue
        here = small[(small[:, 0] < hi[0]) & (small[:, 3] > lo[0]) & (small[:, 2] < hi[1]) & (small[:, 5] > lo[1])]
        if not len(here):  # a chunk that ends exactly on the grid line only touches this zone
            continue
        bottom, top = np.floor(here[:, 1].min() / SPACING) * SPACING, here[:, 4].max() + AIR
        n = int(np.ceil((top - bottom) / SPACING))
        for part in range(0, n, PROBES - 1):
            rows = min(n - part, PROBES - 1)
            y = bottom + part * SPACING
            out.append(dict(id=f"z{i}_{k}" + (f"_{part // (PROBES - 1)}" if part else ""), min=[lo[0], y, lo[1]], max=[hi[0], y + rows * SPACING, hi[1]], dims=[PROBES, rows + 1, PROBES]))
    for v in world["probeVolumes"]:
        lo, hi = np.array(v["min"], float), np.array(v["max"], float)
        dims = np.maximum(2, np.round((hi - lo) / v["spacing"]).astype(int) + 1)
        step = (hi - lo) / (dims - 1)
        cuts = [[(a, min(a + PROBES - 1, d - 1)) for a in range(0, d - 1, PROBES - 1)] for d in dims]
        for a in cuts[0]:
            for b in cuts[1]:
                for c in cuts[2]:
                    s, e = np.array([a[0], b[0], c[0]]), np.array([a[1], b[1], c[1]])
                    out.append(dict(id=f"{v['id']}_{s[0]}_{s[1]}_{s[2]}", min=(lo + s * step).tolist(), max=(lo + e * step).tolist(), dims=(e - s + 1).tolist()))
    return out


def reflections_of(world):
    """The probes of world.json, and one above the roofs of every block that has none."""
    listed = world["reflectionProbes"]
    heights = {}
    for c in world["chunks"]:
        if c["kind"] in ("building", "infra") and c["max"][0] - c["min"][0] < 300:
            heights.setdefault(block_of(c["min"], c["max"]), []).append((c["min"][1], c["max"][1]))
    covered = {block_of(p["pos"], p["pos"]) for p in listed}
    extra = []
    for (i, k), ys in sorted(heights.items()):
        if (i, k) in covered:
            continue
        floor, top = min(y for y, _ in ys), float(np.median([y for _, y in ys]))
        extra.append(dict(id=f"over{i}_{k}", pos=[(i + .5) * BLOCK, top + 4, (k + .5) * BLOCK], min=[i * BLOCK, floor, k * BLOCK], max=[(i + 1) * BLOCK, max(y for _, y in ys) + 30, (k + 1) * BLOCK]))
    return listed + extra


def block_of(lo, hi):
    return int((lo[0] + hi[0]) / 2 // BLOCK), int((lo[2] + hi[2]) / 2 // BLOCK)


def main():
    src, dst, jobs = (pathlib.Path(a) for a in sys.argv[1:4])
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    draft = "--draft" in sys.argv
    world = json.loads((src / "world.json").read_text())
    for c in world["chunks"]:
        c.setdefault("kind", "building")
    path = dst / "light.json"
    old = json.loads(path.read_text()) if path.exists() and "--all" not in sys.argv else {}
    old = old if old.get("version") == 2 else {}
    mats = table()
    rows = [[r["name"], *np.round(r["albedo"], 4).tolist(), round(r["roughness"], 3), r["metalness"], r["tints"]] for r in mats]
    sky = hashlib.sha1((ROOT / "public/assets/sky/sky.json").read_bytes()).hexdigest()
    basis = digest(VERSION, rows, sky, draft)

    chunks = [c for c in world["chunks"] if c["kind"] != "water"]
    meshes = {c["id"]: Mesh(src / c["lods"][0]["file"], mats, c.get("lightmapRect"), world["lightmaps"][c["lightmap"]]["size"]) for c in chunks}
    props = {k: Mesh(src / v["lods"][0]["file"], mats) for k, v in world.get("props", {}).items()}
    for m in props.values():
        m.total = int(m.hash.sum(dtype=np.uint64)) & (2 ** 62 - 1)
    placed = world.get("instances", [])
    at = np.array([i["pos"] for i in placed], float).reshape(-1, 3)
    turned = np.array([[*i["pos"], i.get("yaw", 0), *i.get("tilt", (0, 0)), i.get("scale", 1)] for i in placed], float).reshape(-1, 7)
    copies = mix(*np.round(turned * 512).T, np.array([props[i["prop"]].total for i in placed], np.int64)) if placed else np.zeros(0, np.uint64)
    bounds = np.array([[*c["min"], *c["max"]] for c in chunks], float)

    def around(lo, hi, reach=REACH):
        lo, hi = np.array(lo, float) - reach, np.array(hi, float) + reach
        near = (bounds[:, :3] <= hi).all(1) & (bounds[:, 3:] >= lo).all(1)
        with np.errstate(over="ignore"):
            geometry = sum(meshes[chunks[i]["id"]].within(lo, hi) for i in np.flatnonzero(near)) % 2 ** 64
            things = int(copies[((at >= lo) & (at <= hi)).all(1)].sum(dtype=np.uint64)) if placed else 0
        return digest(basis, geometry, things)

    blocks = {}
    block = lambda lo, hi: blocks.setdefault(block_of(lo, hi), dict(tiles=[], zones=[], reflections=[]))
    known = dict(chunks={}, zones={}, reflections={})
    stands = {}
    for n, i in enumerate(placed):
        stands.setdefault(i.get("chunk"), []).append(n)
    for c in chunks:
        m = meshes[c["id"]]
        mine = stands.get(c["id"], [])
        if not m.size[0] and not mine:
            continue
        key = digest(around(c["min"], c["max"]), m.charts, m.size, [int(copies[n]) for n in mine])
        known["chunks"][c["id"]] = key
        if (only and c["id"] not in only) or (not only and old.get("chunks", {}).get(c["id"], {}).get("key") == key):
            continue
        block(c["min"], c["max"])["tiles"].append(dict(id=c["id"], key=key, size=m.size, rect=getattr(m, "rect", [0, 0]), page=world["lightmaps"][c["lightmap"]]["size"], fine=m.density > 3 and c["kind"] != "backdrop", instances=mine))
    for kind, items in (("zones", zones_of(world)), ("reflections", reflections_of(world))):
        for z in items:
            key = digest(around(z["min"], z["max"], 20 if kind == "zones" else 0), z)
            known[kind][z["id"]] = key
            if not only and old.get(kind, {}).get(z["id"], {}).get("key") != key:
                block(z["min"], z["max"])[kind].append(z | dict(key=key))

    jobs.mkdir(parents=True, exist_ok=True)
    for f in jobs.glob("*.json"):
        f.unlink()
    for (i, k), b in sorted(blocks.items()):
        sheets = []
        for fine in (True, False):
            tiles = [(t["id"], *t["size"]) for t in b["tiles"] if t["fine"] == fine and t["size"][0]]
            sheets += [s | dict(fine=fine) for s in shelves(tiles)]
        name = f"b{i}_{k}"
        (jobs / f"{name}.json").write_text(json.dumps(b | dict(sheets=sheets, draft=draft)))
        print(name, f"{len(b['tiles'])} chunks on {len(sheets)} sheets, {sum(s['width'] * s['height'] for s in sheets) / 1e6:.1f} M texels, {len(b['zones'])} probe zones, {len(b['reflections'])} reflections")
    (jobs / "known.txt").write_text(json.dumps(known))


if __name__ == "__main__":
    main()
