"""Writes a model as one GLB: named nodes that can move, detail levels as index ranges over shared vertices."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import meshoptimizer as mo
import numpy as np

from .mesh import Model, simplify, unit


def runtime(v):
    """Pipeline (x right, y forward, z up) to runtime (x right, y up, -z forward)."""
    v = np.asarray(v, float)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


def levels_of(parts, errors):
    """Vertices shared by all levels, and one index list per level."""
    V, N, uv, F, k = [], [], [], [], 0
    per = [[] for _ in range(len(errors) + 1)]
    for p in parts:
        f = p.final
        V.append(f["V"]); N.append(f["N"]); uv.append(f["uv"])
        per[0].append(f["F"] + k)
        size = np.sort(np.ptp(f["V"], axis=0))[1:]
        for lv, e in enumerate(errors, 1):
            if p.levels <= lv or size.max() < 5 * e or size.min() < 1.2 * e:
                continue
            g = simplify(f["V"], f["N"], f["F"], e, 0.6)
            if len(g):
                per[lv].append(g + k)
        k += len(f["V"])
    empty = np.zeros((0, 3), np.int64)
    return np.concatenate(V), np.concatenate(N), np.concatenate(uv), [np.concatenate(x) if x else empty for x in per]


class Writer:
    def __init__(self):
        mo.encode_vertex_version(0)
        mo.encode_index_version(1)
        self.blob, self.views, self.acc, self.raw = b"", [], [], 0
        self.meshes, self.materials = [], []

    def view(self, data, count, stride, mode, target):
        v = dict(buffer=1, byteOffset=self.raw, byteLength=count * stride, target=target,
                 extensions=dict(EXT_meshopt_compression=dict(buffer=0, byteOffset=len(self.blob), byteLength=len(data), byteStride=stride, count=count, mode=mode)))
        if mode == "ATTRIBUTES":
            v["byteStride"] = stride
        self.views.append(v)
        self.raw += count * stride + (-count * stride % 4)
        self.blob += data + b"\0" * (-len(data) % 4)
        return len(self.views) - 1

    def attribute(self, a, comp, kind, norm=False, pad=0):
        n = a.shape[1]
        if pad:
            a = np.concatenate([a, np.zeros((len(a), pad), a.dtype)], 1)
        a = np.ascontiguousarray(a)
        stride = a.nbytes // len(a)
        d = dict(bufferView=self.view(mo.encode_vertex_buffer(a.view(np.uint8).reshape(len(a), stride), len(a), stride), len(a), stride, "ATTRIBUTES", 34962), componentType=comp, count=len(a), type=kind)
        if norm:
            d["normalized"] = True
        else:
            d |= dict(min=a[:, :n].min(0).tolist(), max=a[:, :n].max(0).tolist())
        self.acc.append(d)
        return len(self.acc) - 1

    def material(self, name):
        if name not in self.materials:
            self.materials.append(name)
        return self.materials.index(name)

    def primitive(self, V, N, uv, levels, material, grid, wrap=False):
        """Reorders for the GPU, quantises and appends. Returns the glTF primitive."""
        order = np.concatenate([x.ravel() for x in levels]).astype(np.uint32)
        lods, start, out = [], 0, []
        for f in levels:
            i = f.astype(np.uint32).ravel()
            if len(i):
                o = np.zeros_like(i)
                mo.optimize_vertex_cache(o, i, len(i), len(V))
                i = o
            out.append(i)
            lods.append([start, len(i)])
            start += len(i)
        idx = np.concatenate(out)
        remap = np.zeros(len(V), np.uint32)
        used = mo.optimize_vertex_fetch_remap(remap, idx, len(idx), len(V))
        idx = remap[idx]
        inv = np.zeros(used, np.int64)
        ok = remap != 0xFFFFFFFF
        inv[remap[ok]] = np.nonzero(ok)[0]
        V, N, uv = V[inv], N[inv], uv[inv]
        P = (np.round(runtime(V) / grid) * grid).astype(np.float32)
        Q = (np.round(unit(runtime(N)) * 2047) * 16).astype(np.int16)  # 12 bits: finer steps only cost bytes
        at = dict(POSITION=self.attribute(P, 5126, "VEC3"), NORMAL=self.attribute(Q, 5122, "VEC3", True, pad=1))
        at["TEXCOORD_0"] = self.attribute(uv.astype(np.float32), 5126, "VEC2") if wrap else self.attribute(np.round(np.clip(uv, 0, 1) * 65535).astype(np.uint16), 5123, "VEC2", True)
        self.acc.append(dict(bufferView=self.view(mo.encode_index_buffer(idx.astype(np.uint32), len(idx), len(V)), len(idx), 4, "TRIANGLES", 34963), componentType=5125, count=len(idx), type="SCALAR"))
        return dict(attributes=at, indices=len(self.acc) - 1, material=self.material(material), extras=dict(lods=lods))

    def save(self, path: Path, nodes, extras):
        ext = ["EXT_meshopt_compression", "KHR_mesh_quantization"]
        doc = dict(asset=dict(version="2.0", generator="flowpk props"), extensionsUsed=ext, extensionsRequired=ext, scene=0,
                   scenes=[dict(nodes=[i for i, n in enumerate(nodes) if n.get("root")], extras=extras)],
                   nodes=[{k: v for k, v in n.items() if k != "root"} for n in nodes], meshes=self.meshes, materials=[dict(name=m) for m in self.materials],
                   buffers=[dict(byteLength=len(self.blob)), dict(byteLength=self.raw, extensions=dict(EXT_meshopt_compression=dict(fallback=True)))], bufferViews=self.views, accessors=self.acc)
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(self.blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(self.blob), b"BIN\0") + self.blob)
        tmp.replace(path)
        return path.stat().st_size


def export(model: Model, out: Path, errors, material_of, grid=1 / 8192):
    """`material_of(part)` names the atlas of a baked part, or None for see-through parts, which keep metre coordinates."""
    w = Writer()
    names = list(model.nodes)
    nodes, count = [], np.zeros(len(errors) + 1, int)
    for n in model.nodes.values():
        base = np.array(model.nodes[n.parent].pivot if n.parent else (0, 0, 0), float)
        d = dict(name=n.name, translation=runtime(np.array(n.pivot) - base).round(6).tolist())
        if n.extras:
            d["extras"] = {k: v for k, v in n.extras.items()}
        kids = [names.index(m.name) for m in model.nodes.values() if m.parent == n.name]
        if kids:
            d["children"] = kids
        if not n.parent:
            d["root"] = True
        groups: dict[str, list] = {}
        for p in n.parts:
            a = material_of(p)
            if a is None:
                p.final = dict(V=p.V, N=p.N, uv=p.UV, F=p.F)
            groups.setdefault(a or p.mat, []).append(p)
        prims = []
        for mat, ps in groups.items():
            V, N, uv, lv = levels_of(ps, errors)
            count += [len(x) for x in lv]
            prims.append(w.primitive(V - np.array(n.pivot), N, uv, lv, mat, grid, wrap=material_of(ps[0]) is None))
        if prims:
            w.meshes.append(dict(name=n.name, primitives=prims))
            d["mesh"] = len(w.meshes) - 1
        nodes.append(d)
    size = w.save(out / f"{model.name}.glb", nodes, model.extras)
    print(f"  {model.name}.glb: triangles {' / '.join(f'{c:,}' for c in count)}, {size / 1e6:.2f} MB", flush=True)
    return count.tolist()
