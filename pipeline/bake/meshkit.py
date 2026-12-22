"""Small mesh builder for renderer test content: contract attributes, lightmap charts, chart packing and GLB output.

The city uses its own kernel in pipeline/geo. This one exists so the renderer can be proven without waiting for it.
Pipeline space (z up). Every surface gets UV0 in metres and, unless `chart=None`, a rectangular lightmap chart.
A vertex whose TEXCOORD_1 is exactly (0, 0) has no lightmap and is lit by the probe volume.
"""
import json
import struct

import numpy as np

X, Y, Z = np.eye(3)


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def rot_z(deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Mesh:
    def __init__(self, seed=0):
        self.parts, self.charts, self.count = [], [], 0
        self.rng = np.random.default_rng(seed)
        self.xf = (np.eye(3), np.zeros(3))
        self.density = 12.0

    def chart(self, w, h, density=None):
        self.charts.append((w, h, density or self.density))
        return len(self.charts) - 1

    def add(self, p, n, uv, tri, mat, chart=None, cuv=None, col=(0, 0, None, 1)):
        k = len(p)
        rot, off = self.xf
        c = np.zeros((k, 4))
        rnd = self.rng.random()
        for i, v in enumerate(col):
            c[:, i] = rnd if v is None else v
        self.parts.append((p @ rot.T + off, n @ rot.T, uv, np.asarray(tri) + self.count, np.full(k, mat),
                           np.full(k, -1 if chart is None else chart), np.zeros((k, 2)) if cuv is None else cuv, c))
        self.count += k

    def plane(self, o, u, v, w, h, mat, holes=(), step=1.5, chart=True, col=None, uv0=None, density=None):
        """Rectangle at o spanning w along u and h along v, facing u x v, minus rectangular holes (u0, v0, u1, v1)."""
        o, u, v = np.asarray(o, float), unit(u), unit(v)
        gu = [0, w, *np.linspace(0, w, max(2, int(np.ceil(w / step)) + 1))]
        gv = [0, h, *np.linspace(0, h, max(2, int(np.ceil(h / step)) + 1))]
        for a, b, c, d in holes:
            gu += [a, c]
            gv += [b, d]

        def merge(g):  # keep hole edges, drop regular lines that nearly touch them
            keep = sorted(set(np.round([0, *([x for q in holes for x in q[::2]] if g is gu else [x for q in holes for x in q[1::2]]), g[1]], 5)))
            return np.array(sorted(keep + [x for x in g if min(abs(x - y) for y in keep) > .2]))
        gu, gv = merge(gu), merge(gv)
        U, V = np.meshgrid(gu, gv)
        p = o + U.reshape(-1, 1) * u + V.reshape(-1, 1) * v
        nu, nv = len(gu), len(gv)
        cu, cv = (gu[1:] + gu[:-1]) / 2, (gv[1:] + gv[:-1]) / 2
        keep = np.ones((nv - 1, nu - 1), bool)
        for a, b, c, d in holes:
            keep &= ~((cv[:, None] > b) & (cv[:, None] < d) & (cu > a) & (cu < c))
        j, i = np.nonzero(keep)
        a = j * nu + i
        tri = np.concatenate([np.stack([a, a + 1, a + nu + 1], 1), np.stack([a, a + nu + 1, a + nu], 1)])
        loc = np.stack([U.ravel(), V.ravel()], 1)
        uv = np.stack([p @ u, p @ v], 1) if uv0 is None else loc + uv0
        c = col(loc, p) if callable(col) else (0, .15, None, 1) if col is None else col
        self.add(p, np.tile(np.cross(u, v), (len(p), 1)), uv, tri, mat, self.chart(w, h, density) if chart else None, loc, c)

    def box(self, lo, hi, mat, bevel=.008, chart=True, skip="", col=(.2, .2, None, 1), top=None, density=None):
        """Bevelled box. skip lists faces to leave out: any of x X y Y z Z (lower case is the negative side)."""
        lo, hi = np.minimum(lo, hi).astype(float), np.maximum(lo, hi).astype(float)
        b = min(bevel, *(.45 * (hi - lo)))
        mid = (lo + hi) / 2
        for axis, sign, name in ((0, -1, "x"), (0, 1, "X"), (1, -1, "y"), (1, 1, "Y"), (2, -1, "z"), (2, 1, "Z")):
            if name in skip:
                continue
            n = np.zeros(3)
            n[axis] = sign
            v = Z if axis != 2 else Y
            u = np.cross(v, n)
            hu, hv = abs(u) @ (hi - lo) / 2, abs(v) @ (hi - lo) / 2
            f = mid + n * (hi - lo)[axis] / 2
            # Each face owns the half of every bevel next to it, so its UVs and chart stay continuous over the edge.
            sgn = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
            inner = sgn * (hu - b, hv - b)
            e, c3 = b * .5 ** .5, b * 3 ** -.5
            at = lambda q, du, dv, drop: f + (q[:, :1] + du) * u + (q[:, 1:] + dv) * v - drop * n
            su, sv = sgn[:, :1], sgn[:, 1:]
            p = np.concatenate([at(inner, 0, 0, 0), at(inner, su * e, 0, b - e), at(inner, 0, sv * e, b - e), at(inner, su * c3, sv * c3, b - c3)])
            nn = np.concatenate([np.tile(n, (4, 1)), n + su * u, n + sv * v, n + su * u + sv * v])
            nn /= np.linalg.norm(nn, axis=1)[:, None]
            quads = [(0, 1, 2, 3), (0, 8, 9, 1), (1, 5, 6, 2), (2, 10, 11, 3), (3, 7, 4, 0), *[(k, 4 + k, 12 + k, 8 + k) for k in range(4)]]
            q = np.array([t for a, b_, c, d in quads for t in ((a, b_, c), (a, c, d))])
            g = np.cross(p[q[:, 1]] - p[q[:, 0]], p[q[:, 2]] - p[q[:, 0]])
            flip = (g * nn[q].sum(1)).sum(1) < 0
            q[flip] = q[flip][:, ::-1]
            cc = np.tile([col[0], col[1], self.rng.random() if col[2] is None else col[2], col[3]], (16, 1)).astype(float)
            cc[4:, 0] = min(1, col[0] + .5)
            loc = np.stack([(p - f) @ u + hu, (p - f) @ v + hv], 1)
            big = max(hu, hv) > .12
            self.add(p, nn, np.stack([p @ u, p @ v], 1), q, top if top is not None and name == "Z" else mat,
                     self.chart(2 * hu, 2 * hv, density) if chart and big else None, loc, cc.T)

    def repeat(self, first, offsets):
        """Copies everything added since part number `first` to each offset. Copies carry no lightmap charts."""
        made = self.parts[first:]
        base = made[0][3].min()
        p, n, uv, tri, mat, _, cuv, col = (np.concatenate(a) for a in zip(*made))
        k, c = len(offsets), len(p)
        self.parts.append(((p[None] + offsets[:, None]).reshape(-1, 3), np.tile(n, (k, 1)), np.tile(uv, (k, 1)),
                           (tri[None] - base + self.count + np.arange(k)[:, None, None] * c).reshape(-1, 3), np.tile(mat, k), np.full(k * c, -1), np.zeros((k * c, 2)), np.tile(col, (k, 1))))
        self.count += k * c

    def tube(self, pts, r, mat, seg=10, caps=True, chart=False, col=(.1, .2, None, 1)):
        pts = np.asarray(pts, float)
        pts = pts[np.concatenate([[True], np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-6])]
        d = np.diff(pts, axis=0)
        ln = np.linalg.norm(d, axis=1)
        d /= ln[:, None]
        tan = np.concatenate([d[:1], d[1:] + d[:-1], d[-1:]])
        tan /= np.linalg.norm(tan, axis=1)[:, None]
        a = unit(np.cross(Z if abs(d[0] @ Z) < .9 else X, d[0]))
        P, N, UV = [], [], []
        run = np.concatenate([[0], np.cumsum(ln)])
        ang = np.linspace(0, 2 * np.pi, seg + 1)
        for i, p in enumerate(pts):
            base = d[min(i, len(d) - 1)]
            a = unit(a - base * (a @ base)) if abs(a @ base) < .95 else unit(np.cross(d[max(i - 2, 0)], base))
            b = np.cross(base, a)
            ring = np.cos(ang)[:, None] * a + np.sin(ang)[:, None] * b
            t = tan[i]
            off = ring * r
            off = off - base * (off @ t / max(.35, base @ t))[:, None]
            P.append(p + off)
            N.append(ring)
            UV.append(np.stack([ang * r, np.full(seg + 1, run[i])], 1))
        k = seg + 1
        tri = [(i * k + j, i * k + j + 1, (i + 1) * k + j + 1) for i in range(len(pts) - 1) for j in range(seg)]
        tri += [(i * k + j, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(len(pts) - 1) for j in range(seg)]
        uv = np.concatenate(UV)
        self.add(np.concatenate(P), np.concatenate(N), uv, tri, mat, self.chart(2 * np.pi * r, run[-1]) if chart else None, uv, col)
        if caps:
            for i, s in ((0, -1), (len(pts) - 1, 1)):
                n = d[min(i, len(d) - 1)] * s
                ring = P[i][:-1]
                fan = [(0, j, j + 1) if s < 0 else (0, j + 1, j) for j in range(1, seg - 1)]
                fan = np.array(fan)
                g = np.cross(ring[fan[0, 1]] - ring[0], ring[fan[0, 2]] - ring[0]) @ n
                self.add(ring, np.tile(n, (seg, 1)), np.stack([np.cos(ang[:-1]), np.sin(ang[:-1])], 1) * r, fan if g > 0 else fan[:, ::-1], mat, col=col)

    def sheet(self, grid, mat, thickness=.004, col=(0, .1, None, 1)):
        """Two-sided cloth from a (rows, cols, 3) grid of points."""
        r, c = grid.shape[:2]
        du, dv = np.gradient(grid, axis=1), np.gradient(grid, axis=0)
        n = np.cross(du, dv)
        n /= np.linalg.norm(n, axis=-1)[..., None]
        j, i = np.meshgrid(np.arange(r - 1), np.arange(c - 1), indexing="ij")
        a = (j * c + i).ravel()
        tri = np.concatenate([np.stack([a, a + 1, a + c + 1], 1), np.stack([a, a + c + 1, a + c], 1)])
        uv = np.stack(np.meshgrid(np.arange(c) * np.linalg.norm(du[0, 0]), np.arange(r) * np.linalg.norm(dv[0, 0])), -1).reshape(-1, 2)
        for s in (1, -1):
            self.add((grid + n * s * thickness / 2).reshape(-1, 3), (n * s).reshape(-1, 3), uv, tri if s > 0 else tri[:, ::-1], mat, col=col)

    def finish(self, size, pad=2):
        """Packs charts into a size x size atlas and returns contract arrays."""
        p, n, uv, tri, mat, chart, cuv, col = (np.concatenate(a) for a in zip(*self.parts))
        if not self.charts:
            self.charts = [(.1, .1, 1)]
        rect = np.array([(max(2, np.ceil(w * d) + 1), max(2, np.ceil(h * d) + 1)) for w, h, d in self.charts]).reshape(-1, 2)
        turn = rect[:, 1] > rect[:, 0]
        wh = np.where(turn[:, None], rect[:, ::-1], rect)
        scale = 1.0
        while True:
            box = np.maximum(2, np.ceil(wh * scale)) + pad * 2
            pos = shelf_pack(box, size)
            if pos is not None:
                break
            scale *= .94
            if scale < .2:
                raise ValueError(f"{len(rect)} charts do not fit a {size} atlas")
        uv1 = np.zeros((len(p), 2))
        has = chart >= 0
        ch = chart[has]
        whd = np.array(self.charts)
        t = cuv[has] / whd[ch, :2]
        t = np.where(turn[ch][:, None], t[:, ::-1], t)
        # Edges land a hair outside texel centres: bilinear lookups stay in the chart, and the bake still covers the outer rows.
        inner = box[ch] - 2 * pad - 1 + .04
        uv1[has] = (pos[ch] + pad + .48 + np.clip(t, 0, 1) * inner) / size
        used = (box.prod(1)).sum() / size ** 2
        print(f"{len(tri)} triangles, {len(p)} vertices, {len(self.charts)} charts, atlas {size}: {used:.0%} used, density scale {scale:.2f}")
        return dict(position=p.astype("<f4"), normal=(n / np.linalg.norm(n, axis=1)[:, None]).astype("<f4"), uv0=uv.astype("<f4"), uv1=uv1.astype("<f4"),
                    mat=mat.astype("u1"), color=(np.clip(col, 0, 1) * 255 + .5).astype("u1"), index=tri.astype("<u4"))


def shelf_pack(box, size):
    """Next-fit by decreasing height. Row 0 stays empty, because uv (0, 0) means "no lightmap"."""
    pos = np.zeros_like(box)
    x, y, shelf = 0, 1, 0
    for i in np.lexsort((-box[:, 0], -box[:, 1])):
        w, h = box[i]
        if x + w > size:
            x, y, shelf = 0, y + shelf, 0
        if w > size or y + h > size:
            return None
        pos[i] = x, y
        x, shelf = x + w, max(shelf, h)
    return pos


def coherent(m):
    """Orders triangles by facing, then along a Morton curve, so fixed runs of the index buffer make tight clusters."""
    p, t = m["position"], m["index"]
    c = p[t].mean(1)
    g = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    face = np.argmax(np.concatenate([g, -g], 1), 1).astype(np.uint64)
    q = np.clip((c - c.min(0)) / max(np.ptp(c, axis=0).max(), 1e-6) * 1023, 0, 1023).astype(np.uint64)
    code = np.zeros(len(t), np.uint64)
    for b in range(10):
        for a in range(3):
            code |= ((q[:, a] >> np.uint64(b)) & np.uint64(1)) << np.uint64(3 * b + a)
    glass = np.isin(m["mat"][t[:, 0]], (28, 29)).astype(np.uint64)
    cell = code >> np.uint64(12)
    m["index"] = t[np.lexsort((code, face, cell, glass))]
    return m


def write_glb(path, m):
    """Runtime axes: (x, y, z) -> (x, z, -y)."""
    conv = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1).astype("<f4")
    pos = conv(m["position"])
    mat4 = np.zeros((len(pos), 4), "u1")
    mat4[:, 0] = m["mat"]
    streams = [("POSITION", pos, 5126, "VEC3", 34962, False), ("NORMAL", conv(m["normal"]), 5126, "VEC3", 34962, False),
               ("TEXCOORD_0", m["uv0"], 5126, "VEC2", 34962, False), ("TEXCOORD_1", m["uv1"], 5126, "VEC2", 34962, False),
               ("_MAT", mat4, 5121, "SCALAR", 34962, False), ("COLOR_0", m["color"], 5121, "VEC4", 34962, True),
               ("index", m["index"].reshape(-1), 5125, "SCALAR", 34963, False)]
    blob, views, acc = b"", [], []
    for name, a, comp, kind, target, norm in streams:
        views.append(dict(buffer=0, byteOffset=len(blob), byteLength=a.nbytes, target=target) | ({"byteStride": 4} if name == "_MAT" else {}))
        acc.append(dict(bufferView=len(views) - 1, componentType=comp, count=len(a), type=kind)
                   | ({"normalized": True} if norm else {})
                   | ({"min": pos.min(0).tolist(), "max": pos.max(0).tolist()} if name == "POSITION" else {}))
        blob += a.tobytes()
    doc = dict(asset=dict(version="2.0", generator="flowpk"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], buffers=[dict(byteLength=len(blob))],
               bufferViews=views, accessors=acc, meshes=[dict(primitives=[dict(attributes={s[0]: i for i, s in enumerate(streams[:-1])}, indices=6)])])
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def read_glb(path):
    """Reads one contract primitive back into pipeline axes. Meshopt-compressed files need `meshoptimizer` in the project."""
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + n])
    blob = memoryview(data)[28 + n:]
    prim = doc["meshes"][0]["primitives"][0]
    kinds = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
    width = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)

    def view(i):
        v = doc["bufferViews"][i]
        ext = v.get("extensions", {}).get("EXT_meshopt_compression") or v.get("extensions", {}).get("KHR_meshopt_compression")
        if not ext:
            return blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]], v.get("byteStride")
        import meshoptimizer as mo
        src = bytes(blob[ext.get("byteOffset", 0):ext.get("byteOffset", 0) + ext["byteLength"]])
        if ext["mode"] != "ATTRIBUTES":
            return mo.decode_index_buffer(ext["count"], ext["byteStride"], src).tobytes(), ext["byteStride"]
        if ext.get("filter", "NONE") != "NONE":
            raise ValueError(f"{path.name}: meshopt filter {ext['filter']} is not supported by the bake; export without filters")
        return mo.decode_vertex_buffer(ext["count"], ext["byteStride"], src).tobytes(), ext["byteStride"]

    def read(i):
        a = doc["accessors"][i]
        raw, stride = view(a["bufferView"])
        t, w = np.dtype(kinds[a["componentType"]]), width[a["type"]]
        stride = stride or t.itemsize * w
        rows = np.frombuffer(raw, "u1")[a.get("byteOffset", 0):]
        rows = np.lib.stride_tricks.as_strided(rows, (a["count"], t.itemsize * w), (stride, 1))
        out = np.ascontiguousarray(rows).view(t).reshape(a["count"], w)
        if a.get("normalized") and t.kind in "ui":
            out = out.astype("f4") / np.iinfo(t).max
        return out

    at = {k: read(i) for k, i in prim["attributes"].items()}
    back = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype("f4")
    return dict(position=back(at["POSITION"]), normal=back(at["NORMAL"]), uv0=at["TEXCOORD_0"].astype("f4"), uv1=at["TEXCOORD_1"].astype("f4"),
                mat=at["_MAT"][:, 0].astype("u1"), color=at["COLOR_0"], index=read(prim["indices"]).reshape(-1, 3).astype("u4"))
