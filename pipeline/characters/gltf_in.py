"""Read triangle meshes and embedded images from a downloaded GLB with numpy only.

The files are untrusted: nothing in them is executed, external URIs are refused, and every accessor is bounds-checked by numpy.
"""
import io
import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


@dataclass
class Part:
    name: str
    material: str
    v: np.ndarray
    f: np.ndarray
    uv: np.ndarray | None
    images: dict  # slot -> image index
    joints: np.ndarray | None = None
    weights: np.ndarray | None = None


class Glb:
    def __init__(self, path):
        raw = Path(path).read_bytes()
        assert raw[:4] == b"glTF", "not a GLB"
        n = struct.unpack("<I", raw[12:16])[0]
        self.j = json.loads(raw[20:20 + n])
        self.bin = raw[20 + n + 8:]
        assert not any("uri" in b for b in self.j["buffers"]), "external buffers are refused"

    def accessor(self, i):
        a = self.j["accessors"][i]
        v = self.j["bufferViews"][a["bufferView"]]
        t, w = np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride") or t.itemsize * w
        rows = np.lib.stride_tricks.as_strided(
            np.frombuffer(self.bin, np.uint8, stride * (a["count"] - 1) + t.itemsize * w, start),
            (a["count"], t.itemsize * w), (stride, 1))
        x = np.ascontiguousarray(rows).view(t).reshape(a["count"], w)
        if a.get("normalized"):
            x = x.astype(np.float32) / np.iinfo(t).max
        return x

    def image(self, i):
        im = self.j["images"][i]
        v = self.j["bufferViews"][im["bufferView"]]
        s = v.get("byteOffset", 0)
        return Image.open(io.BytesIO(self.bin[s:s + v["byteLength"]]))

    def world(self):
        nodes = self.j["nodes"]
        local = []
        for n in nodes:
            if "matrix" in n:
                m = np.array(n["matrix"], float).reshape(4, 4).T
            else:
                x, y, z, w = n.get("rotation", (0, 0, 0, 1))
                r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                              [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                              [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
                m = np.eye(4)
                m[:3, :3] = r * np.array(n.get("scale", (1, 1, 1)))
                m[:3, 3] = n.get("translation", (0, 0, 0))
            local.append(m)
        out = [None] * len(nodes)
        stack = [(i, np.eye(4)) for i in self.j["scenes"][self.j.get("scene", 0)]["nodes"]]
        while stack:
            i, p = stack.pop()
            out[i] = p @ local[i]
            stack += [(c, out[i]) for c in nodes[i].get("children", ())]
        return out

    def parts(self):
        """Every triangle primitive in world space (glTF axes: Y up). Skinned parts are returned in their bind pose."""
        world, out = self.world(), []
        for i, n in enumerate(self.j["nodes"]):
            if "mesh" not in n or world[i] is None:
                continue
            for p in self.j["meshes"][n["mesh"]]["primitives"]:
                if p.get("mode", 4) != 4:
                    continue
                at = p["attributes"]
                v = self.accessor(at["POSITION"]).astype(float)
                skinned = "skin" in n
                if not skinned:
                    v = v @ world[i][:3, :3].T + world[i][:3, 3]
                f = self.accessor(p["indices"]).reshape(-1, 3).astype(np.int64)
                if not skinned and np.linalg.det(world[i][:3, :3]) < 0:
                    f = f[:, ::-1]
                m = self.j.get("materials", [{}])[p["material"]] if "material" in p else {}
                pbr = m.get("pbrMetallicRoughness", {})
                spec = m.get("extensions", {}).get("KHR_materials_pbrSpecularGlossiness", {})
                slots = {"color": pbr.get("baseColorTexture") or spec.get("diffuseTexture"),
                         "rough": pbr.get("metallicRoughnessTexture"), "normal": m.get("normalTexture")}
                out.append(Part(n.get("name", str(i)), m.get("name", ""), v, f,
                                self.accessor(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else None,
                                {k: self.j["textures"][t["index"]]["source"] for k, t in slots.items() if t},
                                self.accessor(at["JOINTS_0"]) if skinned else None,
                                self.accessor(at["WEIGHTS_0"]) if skinned else None))
        return out


def read_obj(path, group=None):
    """Positions, texture coordinates, triangles and their texture indices; polygons are fanned. `group` keeps one `g` section."""
    v, vt, f, ft, keep = [], [], [], [], group is None
    with open(path) as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif line.startswith("vt "):
                vt.append(line.split()[1:3])
            elif line.startswith("g ") and group is not None:
                keep = line.split()[1] == group
            elif line.startswith("f ") and keep:
                c = [p.split("/") for p in line.split()[1:]]
                for k in range(1, len(c) - 1):
                    f.append([c[0][0], c[k][0], c[k + 1][0]])
                    if len(c[0]) > 1 and c[0][1]:
                        ft.append([c[0][1], c[k][1], c[k + 1][1]])
    return np.array(v, float), np.array(vt, float), np.array(f, int) - 1, np.array(ft, int) - 1


def read_mhclo(path, base):
    """Vertex positions of a MakeHuman garment or hairstyle on the base mesh: three base vertices, weights and a scaled offset each."""
    scale, rows, on = np.ones(3), [], False
    for line in open(path):
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] in ("x_scale", "y_scale", "z_scale"):
            k = "xyz".index(p[0][0])
            scale[k] = abs(base[int(p[1]), k] - base[int(p[2]), k]) / float(p[3])
        elif p[0] == "verts":
            on = True
        elif on and p[0].lstrip("-").isdigit():
            if len(p) == 1:
                rows.append((int(p[0]), 0, 1, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0))
            elif len(p) >= 9:
                rows.append((*map(int, p[:3]), *map(float, p[3:9])))
        elif on and rows:
            break
    a = np.array(rows)
    i, w = a[:, :3].astype(int), a[:, 3:6]
    return (base[i] * w[..., None]).sum(1) + a[:, 6:9] * scale


def load_parts(path, want=None):
    """Merge the parts of a GLB or OBJ. Returns vertices, faces and uv per vertex (GLB only), in file axes (Y up)."""
    if str(path).endswith(".glb"):
        parts = [p for p in Glb(path).parts() if want is None or want(p)]
        off = np.cumsum([0] + [len(p.v) for p in parts])
        uv = np.concatenate([p.uv for p in parts]) if all(p.uv is not None for p in parts) else None
        return np.concatenate([p.v for p in parts]), np.concatenate([p.f + o for p, o in zip(parts, off)]), uv
    v, _, f, _ = read_obj(path)
    return v, f, None


def blender_to_file(x):
    """Landmarks are triangulated in Blender's Z-up world; glTF and OBJ sources are Y up."""
    x = np.asarray(x, float)
    return np.stack([x[..., 0], x[..., 2], -x[..., 1]], -1)


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        g = Glb(path)
        print(path)
        for q in g.parts():
            print(f"  {q.name[:28]:28s} {q.material[:26]:26s} v{len(q.v):7d} f{len(q.f):7d} lo {q.v.min(0).round(2)} hi {q.v.max(0).round(2)} "
                  f"{ {k: g.image(i).size for k, i in q.images.items()} }")
