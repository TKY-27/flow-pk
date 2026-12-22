"""Lightmap packing and contract files: GLB per chunk and LOD, collision, rods, world.json. Format: docs/city/export-format.md."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import meshoptimizer as mo
import numpy as np

from .mesh import MAT, NO_CHART, Builder
from .weather import Rays, masks

PAGE = 2048
PAD = 2
SIGNS = ("sign_", "shop_", "street_", "number_", "office_", "place_", "metro_", "road_", "spray_", "chalk_", "paper_", "helipad_")
#: Lightmap texels per metre at density 1.
TEXELS = 8.0


def runtime(v: np.ndarray) -> np.ndarray:
    """Pipeline Z-up to runtime Y-up."""
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


# --- lightmap ------------------------------------------------------------------------------------------------------------
def pack_charts(charts, texels=TEXELS):
    """Shelf-pack one chunk's charts. Returns placement (x, y, rotated, scale, width, height in texels) per chart and the region size."""
    if not charts:
        return np.zeros((0, 6)), (4, 4)
    c = np.array(charts)
    limit = PAGE - 2 * PAD - 2
    scale = np.minimum(texels * c[:, 2], (limit - 1) / np.maximum(c[:, 0], c[:, 1]))
    w, h = np.ceil(c[:, 0] * scale).astype(int) + 1 + 2 * PAD, np.ceil(c[:, 1] * scale).astype(int) + 1 + 2 * PAD
    rot = h > w
    w, h = np.where(rot, h, w), np.where(rot, w, h)
    area = (w * h).sum()
    width = int(np.clip(max(np.sqrt(area * 1.12), w.max() + 1), 16, PAGE))
    out = np.zeros((len(c), 6))
    out[:, 4], out[:, 5] = c[:, 0] * scale, c[:, 1] * scale
    # Shelves by falling height. A shelf keeps taking charts that still fit, so short leftovers fill the ends.
    shelves: list[list[int]] = []
    y = 1
    for i in np.lexsort((-w, -h)):
        for s in shelves[-24:]:
            if s[2] + w[i] <= width and h[i] <= s[1]:
                break
        else:
            s = [y, h[i], 1]
            shelves.append(s)
            y += h[i]
        out[i, :4] = s[2], s[0], rot[i], scale[i]
        s[2] += w[i]
    return out, (width, y)


def pack_pages(sizes, near=None):
    """Place chunk regions on PAGE x PAGE pages. Returns (page, x, y) per region.

    Chunks flagged `near` come first and never share a page with the others, so they can be baked alone.
    """
    near = [True] * len(sizes) if near is None else near
    out = np.zeros((len(sizes), 3), int)
    pages: list[list[list[int]]] = []
    last = True
    first = 0
    for i in sorted(range(len(sizes)), key=lambda i: (not near[i], -sizes[i][1], -sizes[i][0])):
        if near[i] != last:
            last, first = near[i], len(pages)
        w, h = sizes[i]
        if w > PAGE or h > PAGE:
            raise ValueError(f"chunk {i} needs {w}x{h} texels; split it or lower its density")
        placed = False
        for p, shelves in list(enumerate(pages))[first:]:
            for s in shelves:
                if s[2] + w <= PAGE and h <= s[1]:
                    out[i] = p, s[2], s[0]
                    s[2] += w
                    placed = True
                    break
            if not placed:
                top = shelves[-1][0] + shelves[-1][1]
                if top + h <= PAGE:
                    shelves.append([top, h, w])
                    out[i] = p, 0, top
                    placed = True
            if placed:
                break
        if not placed:
            pages.append([[0, h, w]])
            out[i] = len(pages) - 1, 0, 0
    return out, len(pages)


def keep_places(names, sizes, near, before):
    """As `pack_pages`, but a chunk whose size did not change stays where the world.json `before` has it.

    Its file then stays the same to the byte and its light stays valid. The rest goes to pages nobody uses: a page is only a
    name here, the runtime packs the light itself.
    """
    old = {c["id"]: c for c in before.get("chunks", ())}
    where = np.full((len(names), 3), -1)
    for i, n in enumerate(names):
        if n in old and old[n]["lightmapRect"][2:] == [int(v) for v in sizes[i]]:
            where[i] = int(old[n]["lightmap"][2:]), *old[n]["lightmapRect"][:2]
    rest = np.flatnonzero(where[:, 0] < 0)
    if len(rest):
        new, count = pack_pages([sizes[i] for i in rest], [near[i] for i in rest])
        free = np.setdiff1d(np.arange(len(names) + count), where[:, 0])
        where[rest] = np.column_stack([free[new[:, 0]], new[:, 1:]])
    return where, int(where[:, 0].max()) + 1


def chart_uv(C, L, place, origin):
    """Page UV for chart-local metres. Vertices without a chart get exactly (0, 0)."""
    uv = np.zeros((len(C), 2))
    m = C != NO_CHART
    if m.any():
        x, y, rot, s, w, h = place[C[m]].T
        # Edges reach 0.02 texels past the first and last texel centre. A renderer skips centres that lie exactly on an edge,
        # and a sill one texel deep would then get no light of its own.
        l = L[m] * s[:, None]
        l = l * (1 + 0.04 / np.maximum(np.stack([w, h], 1), 0.04)) - 0.02
        l = np.where(rot[:, None] > 0, l[:, ::-1], l)
        uv[m] = (l + np.stack([x, y], 1) + PAD + 0.5 + origin) / PAGE
    return uv


def coherent(P, F, M):
    """Order triangles by facing inside small cells, so that every run of 128 makes a tight cluster for culling."""
    p = P[F].astype(float)
    c = p.mean(1)
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    face = np.argmax(np.concatenate([n, -n], 1), 1)
    q = np.clip((c - c.min(0)) / max(np.ptp(c, axis=0).max(), 1e-6) * 1023, 0, 1023).astype(np.int64)
    code = np.zeros(len(F), np.int64)
    for bit in range(10):
        for a in range(3):
            code |= ((q[:, a] >> bit) & 1) << (3 * bit + a)
    glass = np.isin(M[F[:, 0]], (MAT["glass_facade"], MAT["glass_clear"]))
    return F[np.lexsort((code, face, code >> 12, glass))]


# --- vertices ------------------------------------------------------------------------------------------------------------
def finish(b: Builder, lod: int, rays: Rays | None, soil: float, place, origin) -> dict | None:
    a = b.lods[lod].arrays()
    if not a:
        return None
    F, P, N, T, L, C, WE, M = a
    P = np.round(P * b.grid) / b.grid
    bad = (P[F[:, 0]] == P[F[:, 1]]).all(1) | (P[F[:, 1]] == P[F[:, 2]]).all(1) | (P[F[:, 0]] == P[F[:, 2]]).all(1)
    F = F[~bad]
    if getattr(b, "own", False):  # a prop from city.objects brings its dirt and occlusion along
        da, L = L, np.zeros_like(L)
    else:
        da = masks(P.astype(float), N.astype(float), F, rays, soil, 24 if lod == 0 else 12, stains=b.stains, indoor=b.kind == "interior") if rays else np.tile([0.15, 1.0], (len(P), 1))
    col = (np.clip(np.stack([WE[:, 0], da[:, 0], WE[:, 1], da[:, 1]], 1), 0, 1) * 255 + 0.5).astype(np.uint8)
    # Coated glass carries room data instead of weathering: storey / 8 m, room width / 16 m, random, occlusion. 1.0 is an opaque panel.
    pane = M == MAT["glass_facade"]
    col[pane, 0] = np.where(WE[pane, 0] > 0, col[pane, 0], 255)
    col[pane, 1] = np.clip(L[pane, 0], 0, 1) * 255
    uv1 = (np.clip(chart_uv(C, L, place, origin), 0, 1) * 65535 + 0.5).astype(np.uint16)
    nq = np.zeros((len(N), 4), np.int16)
    # The town is stored in coarser steps than the slice: 2 mm beside the lines, 4 mm elsewhere, normals to half a degree.
    near = b.grid > 1000
    nq[:, :3] = np.round(runtime(N) * 32767) if near else np.round(runtime(N) * 127) * 258
    step = b.grid / (4 if near or b.grid < 500 else 2)
    keep = 0xFC if near else 0xF8 if b.grid > 500 else 0xF0
    rec = np.zeros(len(P), dtype=[("p", "<f4", 3), ("n", "<i2", 4), ("t", "<f4", 2), ("l", "<u2", 2), ("m", "u1", 4), ("c", "u1", 4)])
    rec["p"], rec["n"], rec["t"], rec["l"], rec["c"] = runtime(P), nq, np.round(T * step) / step, uv1, col & keep
    rec["m"][:, 0] = M
    rec["p"] += 0.0  # turn -0 into 0 so equal vertices compare equal
    raw = rec.view(np.dtype((np.void, rec.dtype.itemsize)))
    _, first, inv = np.unique(raw, return_index=True, return_inverse=True)
    F = inv.reshape(-1)[F].astype(np.uint32)
    rec = rec[first]
    idx = coherent(rec["p"], F, rec["m"][:, 0]).reshape(-1)
    used, inv2 = np.unique(idx, return_index=True)
    order = used[np.argsort(inv2)]
    remap = np.zeros(len(rec), np.uint32)
    remap[order] = np.arange(len(order), dtype=np.uint32)
    return dict(v=rec[order], i=remap[idx])


# --- files ---------------------------------------------------------------------------------------------------------------
_STREAMS = [("POSITION", "p", 5126, "VEC3", False), ("NORMAL", "n", 5122, "VEC3", True), ("TEXCOORD_0", "t", 5126, "VEC2", False),
            ("TEXCOORD_1", "l", 5123, "VEC2", True), ("_MAT", "m", 5121, "SCALAR", False), ("COLOR_0", "c", 5121, "VEC4", True)]


def write_glb(path: Path, mesh: dict) -> int:
    """One primitive with EXT_meshopt_compression and no filters, which the bake can read as well."""
    mo.encode_vertex_version(0)
    mo.encode_index_version(1)
    v, idx = mesh["v"], mesh["i"]
    blob, views, acc, raw = b"", [], [], 0

    def view(data: bytes, count, stride, mode, target):
        nonlocal blob, raw
        views.append(dict(buffer=1, byteOffset=raw, byteLength=count * stride, target=target,
                          extensions=dict(EXT_meshopt_compression=dict(buffer=0, byteOffset=len(blob), byteLength=len(data), byteStride=stride, count=count, mode=mode))))
        if mode == "ATTRIBUTES":
            views[-1]["byteStride"] = stride
        raw += count * stride + (-count * stride % 4)
        blob += data + b"\0" * (-len(data) % 4)
        return len(views) - 1

    for name, key, comp, kind, norm in _STREAMS:
        a = np.ascontiguousarray(v[key])
        stride = a.nbytes // len(a)
        d = dict(bufferView=view(mo.encode_vertex_buffer(a.view(np.uint8).reshape(len(a), stride), len(a), stride), len(a), stride, "ATTRIBUTES", 34962),
                 componentType=comp, count=len(a), type=kind)
        if norm:
            d["normalized"] = True
        if name == "POSITION":
            d |= dict(min=a.min(0).tolist(), max=a.max(0).tolist())
        acc.append(d)
    acc.append(dict(bufferView=view(mo.encode_index_buffer(idx, len(idx), len(v)), len(idx), 4, "TRIANGLES", 34963), componentType=5125, count=len(idx), type="SCALAR"))
    ext = ["EXT_meshopt_compression", "KHR_mesh_quantization"]
    doc = dict(asset=dict(version="2.0", generator="flowpk geo"), extensionsUsed=ext, extensionsRequired=ext, scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)],
               buffers=[dict(byteLength=len(blob)), dict(byteLength=raw, extensions=dict(EXT_meshopt_compression=dict(fallback=True)))],
               bufferViews=views, accessors=acc, meshes=[dict(primitives=[dict(attributes={s[0]: k for k, s in enumerate(_STREAMS)}, indices=len(_STREAMS))])])
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    return path.stat().st_size


def collision_arrays(b: Builder, infill=True):
    """Welded collision mesh in pipeline space: positions, triangles, surface ids. Without `infill`, solid parts only."""
    a = b.col.arrays()
    if not a:
        return None
    F, P, S = a[0], np.round(a[1] * b.grid) / b.grid + 0.0, np.concatenate([p[2] for p in b.col.parts])
    P, inv = np.unique(P, axis=0, return_inverse=True)
    F = inv.reshape(-1)[F]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    if not infill:
        ok &= ~np.concatenate([p[3] for p in b.col.parts])
    return P.astype(np.float32), F[ok].astype(np.uint32), S[ok]


def write_collision(path: Path, b: Builder) -> int:
    """FCOL header (magic, version, vertices, triangles), then f32 xyz, u32 indices, u8 surface ids. Runtime axes."""
    c = collision_arrays(b)
    if c is None:
        return 0
    P, F, S = c
    path.write_bytes(struct.pack("<4sIII", b"FCOL", 1, len(P), len(F)) + runtime(P).astype("<f4").tobytes() + F.astype("<u4").tobytes() + S.tobytes())
    return len(F)


def write_chunk(out: Path, folder: str, b: Builder, soil: float, place, origin, rays) -> dict:
    """All detail levels and the collision of one chunk or prop. Returns what the index needs to know."""
    files, lods = [], []
    for lod in range(len(b.lods)):
        m = finish(b, lod, rays, soil, place, origin)
        if m is None or not len(m["i"]):
            continue
        f = f"{folder}/{b.name}.lod{lod}.glb"
        size = write_glb(out / f, m)
        files.append(f)
        lods.append(dict(file=f, tris=len(m["i"]) // 3, lod=lod, bytes=size, verts=len(m["v"])))
    f = f"{'collision' if folder == 'chunks' else folder}/{b.name}.bin"
    hits = write_collision(out / f, b)
    if hits:
        files.append(f)
    more = {k: getattr(b, k) for k in ("distances", "cards") if getattr(b, k, None)}
    return dict(files=files, lods=lods, collision=f if hits else None, hits=hits, **more)


def reach(lo, hi) -> float:
    """Metres to add to a chunk's switching distances. The renderer measures from the middle of the box, a runner stands
    at its end: without this, a roof 80 m long shows its coarse level underfoot. Leaves 30 m of finest level past a corner."""
    return max(0.0, float(np.hypot(hi[0] - lo[0], hi[2] - lo[2])) / 2 - 15.0)


def write_index(out: Path, chunks, regions, where, pages, props, results, facts, distances=(45, 140)) -> dict:
    """world.json and rods.json from the written files. Removes files of chunks that no longer exist."""
    def levels(r):
        far = r.get("distances")
        return [dict(file=d["file"], tris=d["tris"], distance=0 if k == 0 else far[d["lod"]] if far else distances[r["lods"][k - 1]["lod"]]) for k, d in enumerate(r["lods"])]

    entries, rods = [], []
    for b, (_, size), (page, x, y) in zip(chunks, regions, where):
        r = results[b.name]
        P = runtime(np.concatenate([p[1] for p in b.finest().parts]))
        e = dict(id=b.name, kind=b.kind, min=P.min(0).round(3).tolist(), max=P.max(0).round(3).tolist(), lods=levels(r), lightmap=f"lm{page}",
                 lightmapRect=[int(x), int(y), int(size[0]), int(size[1])])
        if b.kind not in ("backdrop", "water"):
            for level in e["lods"][1:]:
                level["distance"] = round(level["distance"] + reach(e["min"], e["max"]))
        if r["collision"]:
            e["collision"] = r["collision"]
        entries.append(e)
        rods += [dict(a=runtime(np.array(a)).round(4).tolist(), b=runtime(np.array(c)).round(4).tolist(), radius=round(q, 4), surface=s, chunk=b.name) for a, c, q, s in b.rods]
    lib = {}
    for n in props:
        r = results[f"prop:{n}"]
        lib[n] = dict(lods=levels(r), **(dict(collision=r["collision"]) if r["collision"] else {}), **(dict(cards=r["cards"]) if r.get("cards") else {}))
    inst = [dict(prop=i["prop"], chunk=b.name, pos=runtime(np.array(i["pos"])).round(4).tolist(), yaw=round(np.radians(i["yaw"]), 5), scale=round(i["scale"], 4),
                 tilt=np.radians(i["tilt"]).round(5).tolist(), rand=round(i["rand"], 4)) for b in chunks for i in b.instances]
    marks = [dict(name=d["name"], pos=runtime(np.array(d["pos"])).round(4).tolist(), normal=(runtime(np.array(d["normal"])) + 0.0).round(4).tolist(), up=(runtime(np.array(d["up"])) + 0.0).round(4).tolist(),
                  size=np.round(d["size"], 3).tolist(), opacity=round(d["opacity"], 2), flip=d["flip"]) for b in chunks for d in b.decals]
    # The renderer's atlas holds stains and repairs only. Signs wait in their own list until it takes them.
    signs = [d for d in marks if d["name"].startswith(SIGNS)]
    marks = [d for d in marks if not d["name"].startswith(SIGNS)]
    game = dict(places={}, doors=[], lines=[], panes=[])
    for b in chunks:
        for kind, name, data in b.facts:
            e = {k: runtime(np.array(v)).round(4).tolist() if isinstance(v, list) and len(v) == 3 else v for k, v in data.items()}
            t = e.pop("toward", None)
            if kind == "panes":
                e["normal"] = t
            elif t:  # yaw 0 looks north, positive turns left
                e["yaw"] = round(float(np.arctan2(-t[0], -t[2])), 5)
            if kind == "places":
                game["places"][name] = e
            else:
                game[kind].append(({"kind": name} if name else {}) | e | dict(chunk=b.name))
    doc = dict(version=1, lightmaps={f"lm{i}": dict(size=PAGE) for i in range(pages)}, **facts, chunks=entries, props=lib, instances=inst, decals=marks, signs=signs, places=game["places"], doors=game["doors"], layout=dict(lines=game["lines"], panes=game["panes"]))
    (out / "world.json").write_text(json.dumps(doc, separators=(",", ":")))
    (out / "rods.json").write_text(json.dumps(rods, separators=(",", ":")))
    written = {f for r in results.values() for f in r["files"]}
    for sub, pattern in (("chunks", "*.lod?.glb"), ("props", "*.lod?.glb"), ("collision", "*.bin"), ("props", "*.bin")):
        for f in (out / sub).glob(pattern):
            if f"{sub}/{f.name}" not in written:
                f.unlink()
    near = [b.name for b in chunks if not b.far and b.kind not in ("backdrop", "water")]
    tri = lambda names, lod: sum(d["tris"] for n in names for d in results[n]["lods"] if d["lod"] == lod)
    names = [b.name for b in chunks]
    return dict(slice_lod0=tri(near, 0), slice_lod1=tri(near, 1), city_finest=sum(results[n]["lods"][0]["tris"] for n in names), city_lod2=tri(names, 2),
                props_lod0=sum(results[f"prop:{i['prop']}"]["lods"][0]["tris"] for i in inst), collision=sum(results[n]["hits"] for n in names),
                megabytes=round(sum(d["bytes"] for r in results.values() for d in r["lods"]) / 1e6, 1), pages=pages, texels=sum(r[1][0] * r[1][1] for r in regions),
                rods=len(rods), instances=len(inst), decals=len(marks), signs=len(signs), **{k: len(v) for k, v in game.items()}, chunks=len(entries), props=len(lib))
