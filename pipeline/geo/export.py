"""Lightmap packing and contract files: GLB per chunk and LOD, collision, rods, world.json. Format: docs/city/export-format.md."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import meshoptimizer as mo
import numpy as np

from .mesh import NO_CHART, Builder
from .weather import Rays, masks

PAGE = 2048
PAD = 2
#: Lightmap texels per metre at density 1.
TEXELS = 8.0
GRID = 4096.0


def runtime(v: np.ndarray) -> np.ndarray:
    """Pipeline Z-up to runtime Y-up."""
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


# --- lightmap ------------------------------------------------------------------------------------------------------------
def pack_charts(charts, texels=TEXELS):
    """Shelf-pack one chunk's charts. Returns placement (x, y, rotated, scale) per chart and the region size in texels."""
    if not charts:
        return np.zeros((0, 4)), (4, 4)
    c = np.array(charts)
    limit = PAGE - 2 * PAD - 2
    scale = np.minimum(texels * c[:, 2], (limit - 1) / np.maximum(c[:, 0], c[:, 1]))
    w, h = np.ceil(c[:, 0] * scale).astype(int) + 1 + 2 * PAD, np.ceil(c[:, 1] * scale).astype(int) + 1 + 2 * PAD
    rot = h > w
    w, h = np.where(rot, h, w), np.where(rot, w, h)
    area = (w * h).sum()
    width = int(np.clip(max(np.sqrt(area * 1.12), w.max() + 1), 16, PAGE))
    out = np.zeros((len(c), 4))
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
        out[i] = s[2], s[0], rot[i], scale[i]
        s[2] += w[i]
    return out, (width, y)


def pack_pages(sizes):
    """Place chunk regions on PAGE x PAGE pages. Returns (page, x, y) per region."""
    out = np.zeros((len(sizes), 3), int)
    pages: list[list[list[int]]] = []
    for i in sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0])):
        w, h = sizes[i]
        if w > PAGE or h > PAGE:
            raise ValueError(f"chunk {i} needs {w}x{h} texels; split it or lower its density")
        placed = False
        for p, shelves in enumerate(pages):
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


def chart_uv(C, L, place, origin):
    """Page UV for chart-local metres. Vertices without a chart get exactly (0, 0)."""
    uv = np.zeros((len(C), 2))
    m = C != NO_CHART
    if m.any():
        x, y, rot, s = place[C[m]].T
        l = L[m] * s[:, None]
        l = np.where(rot[:, None] > 0, l[:, ::-1], l)
        uv[m] = (l + np.stack([x, y], 1) + PAD + 0.5 + origin) / PAGE
    return uv


# --- vertices ------------------------------------------------------------------------------------------------------------
def finish(b: Builder, lod: int, rays: Rays | None, soil: float, place, origin) -> dict | None:
    a = b.lods[lod].arrays()
    if not a:
        return None
    F, P, N, T, L, C, WE, M = a
    P = np.round(P * GRID) / GRID
    bad = (P[F[:, 0]] == P[F[:, 1]]).all(1) | (P[F[:, 1]] == P[F[:, 2]]).all(1) | (P[F[:, 0]] == P[F[:, 2]]).all(1)
    F = F[~bad]
    da = masks(P.astype(float), N.astype(float), F, rays, soil, 24 if lod == 0 else 12) if rays else np.tile([0.15, 1.0], (len(P), 1))
    col = (np.clip(np.stack([WE[:, 0], da[:, 0], WE[:, 1], da[:, 1]], 1), 0, 1) * 255 + 0.5).astype(np.uint8)
    uv1 = (np.clip(chart_uv(C, L, place, origin), 0, 1) * 65535 + 0.5).astype(np.uint16)
    nq = np.zeros((len(N), 4), np.int16)
    nq[:, :3] = np.round(runtime(N) * 32767)
    rec = np.zeros(len(P), dtype=[("p", "<f4", 3), ("n", "<i2", 4), ("t", "<f4", 2), ("l", "<u2", 2), ("m", "u1", 4), ("c", "u1", 4)])
    rec["p"], rec["n"], rec["t"], rec["l"], rec["c"] = runtime(P), nq, np.round(T * GRID) / GRID, uv1, col
    rec["m"][:, 0] = M
    rec["p"] += 0.0  # turn -0 into 0 so equal vertices compare equal
    raw = rec.view(np.dtype((np.void, rec.dtype.itemsize)))
    _, first, inv = np.unique(raw, return_index=True, return_inverse=True)
    F = inv.reshape(-1)[F].astype(np.uint32)
    rec = rec[first]
    idx = np.zeros(F.size, np.uint32)
    mo.optimize_vertex_cache(idx, F.reshape(-1).copy(), F.size, len(rec))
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


def collision_arrays(b: Builder):
    """Welded collision mesh in pipeline space: positions, triangles, surface ids."""
    a = b.col.arrays()
    if not a:
        return None
    F, P, S = a[0], np.round(a[1] * GRID) / GRID + 0.0, np.concatenate([p[2] for p in b.col.parts])
    P, inv = np.unique(P, axis=0, return_inverse=True)
    F = inv.reshape(-1)[F]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    return P.astype(np.float32), F[ok].astype(np.uint32), S[ok]


def write_collision(path: Path, b: Builder) -> int:
    """FCOL header (magic, version, vertices, triangles), then f32 xyz, u32 indices, u8 surface ids. Runtime axes."""
    c = collision_arrays(b)
    if c is None:
        return 0
    P, F, S = c
    path.write_bytes(struct.pack("<4sIII", b"FCOL", 1, len(P), len(F)) + runtime(P).astype("<f4").tobytes() + F.astype("<u4").tobytes() + S.tobytes())
    return len(F)


def export(out: Path, chunks: list[Builder], props: dict[str, Builder], world: dict, rays: Rays | None, soil: dict[str, float], distances=(45, 140)) -> dict:
    """Write everything and return the statistics that the build prints."""
    for sub in ("chunks", "collision", "props"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    regions = [pack_charts(b.charts) for b in chunks]
    where, pages = pack_pages([r[1] for r in regions])
    entries, rods, written = [], [], set()
    stats = dict(tris=[0, 0, 0], collision=0, bytes=0, pages=pages, texels=0)

    def lod_files(b, folder, place, origin, r):
        files = []
        for lod in range(3):
            m = finish(b, lod, r, soil.get(b.name, 1.0), place, origin)
            if m is None or not len(m["i"]):
                continue
            f = f"{folder}/{b.name}.lod{lod}.glb"
            stats["bytes"] += write_glb(out / f, m)
            written.add(f)
            files.append(dict(file=f, tris=len(m["i"]) // 3, lod=lod))
            if folder == "chunks":
                stats["tris"][lod] += len(m["i"]) // 3
        for k, d in enumerate(files):  # distance at which a level takes over from the finer one
            d["distance"] = 0 if k == 0 else distances[files[k - 1].pop("lod")]
        files[-1].pop("lod")
        return files

    for b, (place, size), (page, x, y) in zip(chunks, regions, where):
        files = lod_files(b, "chunks", place, np.array([x, y]), rays)
        P = runtime(np.concatenate([p[1] for p in b.lods[0].parts]))
        e = dict(id=b.name, kind=b.kind, min=P.min(0).round(3).tolist(), max=P.max(0).round(3).tolist(), lods=files, lightmap=f"lm{page}",
                 lightmapRect=[int(x), int(y), int(size[0]), int(size[1])])
        f = f"collision/{b.name}.bin"
        n = write_collision(out / f, b)
        if n:
            e["collision"] = f
            written.add(f)
            stats["collision"] += n
        stats["texels"] += size[0] * size[1]
        entries.append(e)
        for a, c, r, s in b.rods:
            rods.append(dict(a=runtime(np.array(a)).round(4).tolist(), b=runtime(np.array(c)).round(4).tolist(), radius=round(r, 4), surface=s, chunk=b.name))
    lib = {}
    for name, b in props.items():
        place, _ = pack_charts([])
        for layer in b.lods:
            layer.parts = [(*p[:5], np.full_like(p[5], NO_CHART), *p[6:]) for p in layer.parts]
        own = Rays(np.concatenate([p[1][p[0]] for p in b.lods[0].parts]))
        lib[name] = dict(lods=lod_files(b, "props", place, np.zeros(2), own))
        f = f"props/{name}.bin"
        if write_collision(out / f, b):
            lib[name]["collision"] = f
            written.add(f)
    inst = [dict(prop=i["prop"], chunk=b.name, pos=runtime(np.array(i["pos"])).round(4).tolist(), yaw=round(np.radians(i["yaw"]), 5), scale=i["scale"],
                 tilt=np.radians(i["tilt"]).round(5).tolist(), rand=round(i["rand"], 4)) for b in chunks for i in b.instances]
    doc = dict(version=1, lightmaps={f"lm{i}": dict(size=PAGE) for i in range(pages)}, **world, chunks=entries, props=lib, instances=inst)
    (out / "world.json").write_text(json.dumps(doc, separators=(",", ":")))
    (out / "rods.json").write_text(json.dumps(rods, separators=(",", ":")))
    # A renamed or dropped chunk must not linger in the shipped folder. Only files this exporter names are touched.
    for sub, pattern in (("chunks", "*.lod?.glb"), ("props", "*.lod?.glb"), ("collision", "*.bin"), ("props", "*.bin")):
        for f in (out / sub).glob(pattern):
            if f"{sub}/{f.name}" not in written:
                f.unlink()
    stats |= dict(rods=len(rods), instances=len(inst), chunks=len(entries), props=len(lib))
    return stats
