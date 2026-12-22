"""Skinned meshes for the runtime: data type, LOD simplification and a compact GLB writer.

Positions and shape deltas are 16-bit, normals and tangents 8-bit, weights 8-bit; buffers use
EXT_meshopt_compression. The inverse bind matrices undo the position quantisation, so any glTF loader reads the file.
"""
import ctypes
import json
import struct
from dataclasses import dataclass, field, replace
from pathlib import Path

import meshoptimizer as mo
import numpy as np
import scipy.sparse as sp
from meshoptimizer.simplifier import lib
from scipy.sparse.csgraph import connected_components

import rig

# The binding leaves this function undeclared, so ctypes would pass 32-bit sizes on the stack and refuse the float.
_f, _u, _z = ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_uint), ctypes.c_size_t
lib.meshopt_simplifyWithAttributes.argtypes = [_u, _u, _z, _f, _z, _z, _f, _z, _f, _z, ctypes.POINTER(ctypes.c_ubyte), _z, ctypes.c_float,
                                               ctypes.c_uint, _f]
lib.meshopt_simplifyWithAttributes.restype = _z

SPAN = 1.15  # half extent of the quantisation box, metres
CENTRE = np.array([0.0, 0.95, 0.0])


@dataclass
class Mesh:
    name: str
    material: str
    v: np.ndarray
    n: np.ndarray
    f: np.ndarray
    uv: np.ndarray
    w: np.ndarray  # dense (N, joints)
    t: np.ndarray | None = None  # (N, 4) tangents
    c: np.ndarray | None = None  # (N, 4) 0..1
    shapes: dict = field(default_factory=dict)  # name -> (N, 3) offsets

    def take(self, f):
        """Keep only the vertices used by `f`."""
        used, inv = np.unique(f, return_inverse=True)

        def pick(a):
            return None if a is None else a[used]

        return replace(self, v=self.v[used], n=self.n[used], f=inv.reshape(-1, 3), uv=self.uv[used], w=self.w[used], t=pick(self.t),
                       c=pick(self.c), shapes={k: d[used] for k, d in self.shapes.items()})


def merge(parts):
    """Join meshes that share a material into one draw."""
    if len(parts) == 1:
        return parts[0]
    off = np.cumsum([0] + [len(m.v) for m in parts])

    def cat(k):
        return None if getattr(parts[0], k) is None else np.concatenate([getattr(m, k) for m in parts])

    return replace(parts[0], v=cat("v"), n=cat("n"), f=np.concatenate([m.f + o for m, o in zip(parts, off)]), uv=cat("uv"), w=cat("w"), t=cat("t"), c=cat("c"))


def simplify(m: Mesh, triangles: int, uv_weight=0.6, lock_border=False) -> Mesh:
    if len(m.f) <= triangles:
        return m
    # Weld first: seams in attributes would otherwise stop every collapse.
    key = np.round(np.concatenate([m.v, m.uv, m.n * 0.5], 1) * 2e4).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    f = inv.reshape(-1)[m.f]
    v, n, uv, w = m.v[first], m.n[first], m.uv[first], m.w[first]
    major = np.argsort(-m.w.sum(0))[:12]
    if m.name == "cloth":  # its texture coordinates are packed numbers, not places
        uv_weight = 0.0
    attr = np.concatenate([n, uv, w[:, major]], 1).astype(np.float32)
    weights = np.array([0.35] * 3 + [uv_weight] * 2 + [0.25] * len(major), np.float32)
    lab = connected_components(sp.coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (len(v), len(v))), directed=False)[1][f[:, 0]]
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    size = np.bincount(lab, area)
    biggest = np.argsort(-size)
    shells = (size > 0).sum()
    while True:
        # Every loose shell (buckle, strap, stitch) keeps a few triangles. When they alone exceed the target, the smallest go.
        idx = f[np.isin(lab, biggest[:shells])].reshape(-1).astype(np.uint32)
        out = np.zeros(len(idx), np.uint32)
        k = mo.simplify_with_attributes(out, idx, v.astype(np.float32).copy(), attr, weights, target_index_count=triangles * 3, target_error=1.0,
                                        options=1 if lock_border else 0)
        if k <= triangles * 3 * 1.15 or shells == 1:
            break
        shells = max(1, min(int(shells * 0.7), triangles // 8))
    if k > triangles * 3 * 1.15:  # only far away, where a cluster is smaller than a pixel
        k = mo.simplify_sloppy(out, idx, v.astype(np.float32).copy(), target_index_count=triangles * 3, target_error=1.0)
    g = out[:k].reshape(-1, 3)
    return m.take(first[g])


def optimise(m: Mesh) -> Mesh:
    """Order triangles by a coarse spatial key and vertices by first use, which is what the codec likes."""
    c = m.v[m.f].mean(1)
    q = ((c - c.min(0)) / np.maximum(np.ptp(c, 0), 1e-9) * 31).astype(int)
    f = m.f[np.lexsort((q[:, 0], q[:, 2], q[:, 1]))]
    _, first, inv = np.unique(f.reshape(-1), return_index=True, return_inverse=True)
    order = np.argsort(first)
    rank = np.empty(len(order), int)
    rank[order] = np.arange(len(order))
    used = np.unique(f.reshape(-1))[order]
    return replace(
        m, v=m.v[used], n=m.n[used], uv=m.uv[used], w=m.w[used], f=rank[inv.reshape(-1)].reshape(-1, 3),
        t=None if m.t is None else m.t[used], c=None if m.c is None else m.c[used], shapes={k: d[used] for k, d in m.shapes.items()})


def write(path: Path, joints: np.ndarray, lods: list[list[Mesh]], extras: dict) -> int:
    """One node per LOD (`lod0`..), one skinned child per mesh. `joints`: rest positions of rig.NAMES."""
    mo.encode_vertex_version(0)
    mo.encode_index_version(1)
    blob, raw, views, acc = bytearray(), 0, [], []

    def view(a, target, index=False):
        nonlocal raw
        a = np.ascontiguousarray(a)
        count = len(a)
        stride = 4 if index else a.nbytes // count
        data = mo.encode_index_buffer(a, count, int(a.max()) + 1) if index else mo.encode_vertex_buffer(a.view(np.uint8).reshape(count, stride), count, stride)
        v = dict(buffer=1, byteOffset=raw, byteLength=count * stride, extensions=dict(EXT_meshopt_compression=dict(
            buffer=0, byteOffset=len(blob), byteLength=len(data), byteStride=stride, count=count, mode="TRIANGLES" if index else "ATTRIBUTES")))
        if target:
            v["target"] = target
        if not index:
            v["byteStride"] = stride
        views.append(v)
        raw += count * stride + (-count * stride % 4)
        blob.extend(data + b"\0" * (-len(data) % 4))
        return len(views) - 1

    def accessor(a, comp, kind, normalised=False, bounds=False, index=False):
        d = dict(bufferView=view(a, 34963 if index else 34962, index), componentType=comp, count=len(a), type=kind)
        if normalised:
            d["normalized"] = True
        if bounds:
            d |= dict(min=a[:, :3].min(0).tolist(), max=a[:, :3].max(0).tolist())
        acc.append(d)
        return len(acc) - 1

    def pad(a, comp):
        return np.concatenate([a, np.zeros((len(a), comp - a.shape[1]), a.dtype)], 1)

    def i16(x):
        return np.round(np.clip(x, -1, 1) * 32767).astype(np.int16)

    def i8(x):
        return np.round(np.clip(x, -1, 1) * 127).astype(np.int8)

    n_joints = len(rig.NAMES)
    nodes = [dict(name=n, translation=(joints[i] - (joints[rig.PARENT[i]] if rig.PARENT[i] >= 0 else 0)).round(6).tolist(),
                  **({"children": kids} if (kids := [k for k, p in enumerate(rig.PARENT) if p == i]) else {})) for i, n in enumerate(rig.NAMES)]
    ibm = np.tile(np.eye(4, dtype=np.float32), (n_joints, 1, 1))
    ibm[:, :3, :3] *= SPAN
    ibm[:, :3, 3] = CENTRE - joints
    ibm_i = len(acc)
    acc.append(dict(bufferView=view(ibm.transpose(0, 2, 1).reshape(n_joints, 16), None), componentType=5126, count=n_joints, type="MAT4"))
    materials, meshes, roots = [], [], [0]
    names = sorted({m.material for lod in lods for m in lod})
    materials = [dict(name=n) for n in names]
    for k, lod in enumerate(lods):
        group = dict(name=f"lod{k}", children=[])
        for m in lod:
            m = optimise(m)
            j, w = rig.top4(m.w)
            at = dict(POSITION=accessor(pad(i16((m.v - CENTRE) / SPAN), 4), 5122, "VEC3", True, True),
                      NORMAL=accessor(pad(i8(m.n), 4), 5120, "VEC3", True),
                      TEXCOORD_0=accessor(np.round(np.clip(m.uv, 0, 1) * 65535).astype(np.uint16), 5123, "VEC2", True),
                      JOINTS_0=accessor(j, 5121, "VEC4"), WEIGHTS_0=accessor(w, 5121, "VEC4", True))
            if m.t is not None:
                at["TANGENT"] = accessor(i8(m.t), 5120, "VEC4", True)
            if m.c is not None:
                at["COLOR_0"] = accessor(np.round(np.clip(m.c, 0, 1) * 255).astype(np.uint8), 5121, "VEC4", True)
            prim = dict(attributes=at, indices=accessor(m.f.reshape(-1).astype(np.uint32), 5125, "SCALAR", index=True), material=names.index(m.material))
            mesh = dict(name=m.name, primitives=[prim])
            if m.shapes:
                prim["targets"] = [dict(POSITION=accessor(pad(i16(d / SPAN), 4), 5122, "VEC3", True, True)) for d in m.shapes.values()]
                mesh["weights"] = [0.0] * len(m.shapes)
                mesh["extras"] = dict(targetNames=list(m.shapes))
            meshes.append(mesh)
            nodes.append(dict(name=m.name, mesh=len(meshes) - 1, skin=0))
            group["children"].append(len(nodes) - 1)
        nodes.append(group)
        roots.append(len(nodes) - 1)
    ext = ["EXT_meshopt_compression", "KHR_mesh_quantization"]
    doc = dict(asset=dict(version="2.0", generator="flowpk characters"), extensionsUsed=ext, extensionsRequired=ext, scene=0,
               scenes=[dict(nodes=roots)], nodes=nodes, meshes=meshes, materials=materials, accessors=acc, bufferViews=views,
               skins=[dict(joints=list(range(n_joints)), skeleton=0, inverseBindMatrices=ibm_i)],
               buffers=[dict(byteLength=len(blob)), dict(byteLength=raw, extensions=dict(EXT_meshopt_compression=dict(fallback=True)))],
               extras=extras)
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js +
                     struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    return path.stat().st_size
