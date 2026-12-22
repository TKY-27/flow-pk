"""Turns the raw bakes of finished blocks into shipped light: repairs hidden texels, denoises, derives the light direction, encodes.

usage: uv run --project pipeline python pipeline/bake/finish.py <job dir> <raw dir> <world dir>

Everything goes to <world dir>/light, one file per chunk, probe zone and reflection, each a JSON header and blobs, see write():
  <chunk>.chunk.bin        image  RGB = sqrt(irradiance / pi / scale)
                           scale  r16float, one cell per 16 texels, filtered: the local peak, so dark walls use all 8 bits as bright roofs do
                           dir    RG = dominant direction in lightmapFrame() / 3 + 0.5, B = sun visibility
                           cubes  per copy of a prop that stands on the chunk, in the order of world.json: the last field of Instance in common.wgsl
  <zone>.zone.bin          light  rgb9e5, axis (+X -X +Y -Y +Z -Z), z, y, x;  sun  one byte per probe
  <probe>.reflection.bin   image and scale as above, 512 x 512, octahedral
light.json says what is there and what it was baked from. The runtime compresses the images to BC7 on the GPU.
"""
import ctypes
import io
import json
import pathlib
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(pathlib.Path(__file__).parent))
LUMA = np.array([.2126, .7152, .0722], "f4")
TILT = np.radians(40)


class Denoiser:
    """Open Image Denoise from the installed Blender, through its C API. That build has no RTLightmap weights, so this uses the general HDR filter."""

    def __init__(self):
        root = pathlib.Path("/Applications/Blender.app/Contents/Resources/lib")
        lib = self.lib = ctypes.CDLL(str(root / "libOpenImageDenoise.dylib"))
        p, s, z = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t
        for name, res, args in (("oidnNewDevice", p, [ctypes.c_int]), ("oidnCommitDevice", None, [p]), ("oidnNewFilter", p, [p, s]), ("oidnNewBuffer", p, [p, z]),
                                ("oidnSetFilterImage", None, [p, s, p, ctypes.c_int, z, z, z, z, z]), ("oidnSetFilterBool", None, [p, s, ctypes.c_bool]), ("oidnCommitFilter", None, [p]),
                                ("oidnExecuteFilter", None, [p]), ("oidnGetDeviceError", ctypes.c_int, [p, ctypes.POINTER(s)]), ("oidnWriteBuffer", None, [p, z, z, p]),
                                ("oidnReadBuffer", None, [p, z, z, p]), ("oidnReleaseFilter", None, [p]), ("oidnReleaseBuffer", None, [p])):
            f = getattr(lib, name)
            f.restype, f.argtypes = res, args
        self.dev = lib.oidnNewDevice(0)
        lib.oidnCommitDevice(self.dev)

    def __call__(self, rgb, normal=None):
        """Removes noise from irradiance. A constant albedo tells the network that any fine pattern it sees is noise, not texture."""
        h, w = rgb.shape[:2]
        lib = self.lib
        up = np.zeros((h, w, 3), "f4")
        up[..., 2] = 1
        planes = {b"color": np.ascontiguousarray(rgb, "f4"), b"albedo": np.ones((h, w, 3), "f4"), b"normal": up if normal is None else np.ascontiguousarray(normal, "f4")}
        f = lib.oidnNewFilter(self.dev, b"RT")
        buffers = {}
        for n, a in {**planes, b"output": None}.items():
            buffers[n] = lib.oidnNewBuffer(self.dev, h * w * 12)
            if a is not None:
                lib.oidnWriteBuffer(buffers[n], 0, a.nbytes, a.ctypes.data)
            lib.oidnSetFilterImage(f, n, buffers[n], 3, w, h, 0, 0, 0)
        lib.oidnSetFilterBool(f, b"hdr", True)
        lib.oidnSetFilterBool(f, b"cleanAux", True)
        lib.oidnCommitFilter(f)
        lib.oidnExecuteFilter(f)
        out = np.empty((h, w, 3), "f4")
        lib.oidnReadBuffer(buffers[b"output"], 0, out.nbytes, out.ctypes.data)
        msg = ctypes.c_char_p()
        if lib.oidnGetDeviceError(self.dev, ctypes.byref(msg)):
            raise RuntimeError(msg.value.decode())
        lib.oidnReleaseFilter(f)
        for x in buffers.values():
            lib.oidnReleaseBuffer(x)
        return out


def fill(a, good):
    """Every bad texel takes the value of the nearest good one."""
    idx = ndimage.distance_transform_edt(~good, return_distances=False, return_indices=True)
    return a[tuple(idx)]


SCALE = 16  # texels per cell of the scale map, as CELL in plan.py


def local_peak(light):
    """Brightest channel around each cell of 16 texels. Covering the neighbours too keeps the filtered map above every texel it scales."""
    h, w = (n // SCALE for n in light.shape[:2])
    cells = light.max(-1).reshape(h, SCALE, w, SCALE).max((1, 3))
    peak = ndimage.maximum_filter(cells, 3, mode="nearest")
    return np.maximum(peak * 1.002, 2e-3).astype("<f2").astype("f4")


def expand(cells, h, w):
    """What a bilinear sampler returns at every texel centre when it is kept between the centres of the outer cells."""
    def axis(n, k):
        t = np.clip((np.arange(n) + .5) / SCALE - .5, 0, k - 1)
        i = np.minimum(t.astype(int), max(k - 2, 0))
        return i, np.minimum(i + 1, k - 1), (t - i).astype("f4")
    a, b, f = axis(h, cells.shape[0])
    rows = cells[a] * (1 - f)[:, None] + cells[b] * f[:, None]
    a, b, f = axis(w, cells.shape[1])
    return rows[:, a] * (1 - f) + rows[:, b] * f


def avif(rgb, quality):
    out = io.BytesIO()
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + .5).astype("u1")).save(out, "AVIF", quality=quality, subsampling="4:4:4", speed=6)
    return out.getvalue()


def hdr(light, quality=90):
    """Linear light as an image and its scale map: RGB = sqrt(light / scale)."""
    scale = local_peak(light)
    peak = expand(scale, *light.shape[:2])[..., None]
    assert (peak * 1.0001 >= np.minimum(light, scale.max())).all(), "the scale map must never fall below the light it scales"
    return avif(np.sqrt(np.clip(light / peak, 0, 1)), quality), scale


def write(path, head, **blobs):
    """A u32 with the length of a JSON header, the header, then the blobs it lists as [offset, bytes] counted from the end of the header."""
    at, body = 0, b""
    for name, data in blobs.items():
        data = data.tobytes() if isinstance(data, np.ndarray) else data
        head[name] = [at, len(data)]
        data += b"\0" * (-len(data) % 4)
        at, body = at + len(data), body + data
    js = json.dumps(head, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.write_bytes(np.uint32(len(js)).tobytes() + js + body)
    return path.stat().st_size


def rgb9e5(c):
    c = np.clip(c, 0, 65408)
    m = np.maximum(c.max(-1), 1e-9)
    e = np.maximum(-16, np.floor(np.log2(m))) + 16
    s = 2.0 ** (e - 24)
    e = np.where(np.round(m / s) >= 512, e + 1, e)
    q = np.round(c / (2.0 ** (e - 24))[..., None]).astype(np.uint32)
    return q[..., 0] | q[..., 1] << 9 | q[..., 2] << 18 | e.astype(np.uint32) << 27


def octahedral(n):
    """Runtime directions of an n x n octahedral map, +Y in the middle."""
    v, u = np.meshgrid((np.arange(n) + .5) / n * 2 - 1, (np.arange(n) + .5) / n * 2 - 1, indexing="ij")
    y = 1 - np.abs(u) - np.abs(v)
    x = np.where(y < 0, (1 - np.abs(v)) * np.sign(u), u)
    z = np.where(y < 0, (1 - np.abs(u)) * np.sign(v), v)
    d = np.stack([x, y, z], -1)
    return d / np.linalg.norm(d, axis=-1)[..., None]


def sheet(raw, k, info, denoise):
    """One baked image to light, direction and sun for every tile on it."""
    load = lambda name: np.load(raw / f"sheet{k}-{name}.npy")
    e, inside = load("irradiance"), load("inside")
    touched = e[..., 0] >= 0
    good = touched & (inside < .2)
    clean = fill(np.maximum(denoise(fill(e, good)), 0), good)
    sun = fill(np.clip(load("sun"), 0, 1), good)
    t = np.maximum(denoise(fill(np.stack([load(f"tilt{i}") for i in range(3)], -1), good)), 0)
    ang = np.arange(3) * 2 * np.pi / 3
    g = (t @ np.stack([np.cos(ang), np.sin(ang)], 1)) * (2 / 3) / np.sin(TILT)
    d = fill(np.clip(g / np.maximum(clean @ LUMA, 1e-3)[..., None], -1.5, 1.5), good)
    print(f"  sheet {k}: {touched.mean():.0%} used, {(touched & ~good).sum() / max(touched.sum(), 1):.1%} of it hidden inside geometry, noise removed {np.abs((e - clean) @ LUMA)[good].mean() / max((clean @ LUMA)[good].mean(), 1e-6):.1%}")
    out = {}
    for tile in info["tiles"]:
        box = np.s_[tile["y"]:tile["y"] + tile["h"], tile["x"]:tile["x"] + tile["w"]]
        if not good[box].any():
            continue
        # A neighbour's light must not reach into the empty corners of a tile.
        light, own = fill(clean[box], good[box]), good[box]
        image, scale = hdr(light)
        out[tile["id"]] = dict(image=image, scale=scale, dir=avif(np.concatenate([fill(d[box], own) / 3 + .5, fill(sun[box], own)[..., None]], -1), 85), size=[tile["w"], tile["h"]])
    return out


def cubes(e, sun, inside):
    """Six-sided light per copy of a prop. A side that lies in a wall or in the floor gets a third of what the free ones receive."""
    good = (inside < .2) & (e[..., 0] >= 0)
    n = np.maximum(good.sum(1), 1)[:, None]
    mean = np.where(good[..., None], np.maximum(e, 0), 0).sum(1) / n
    e = np.where(good[..., None], np.maximum(e, 0), mean[:, None] * .35)
    out = np.zeros((len(e), 8), "<u4")
    out[:, :6] = rgb9e5(e)
    out[:, 6] = (np.where(good, np.clip(sun, 0, 1), 0).sum(1) / n[:, 0]).astype("<f4").view("<u4")
    return out


def zone(z, e, sun, inside):
    """rgb9e5 along six axes and sun visibility per probe. A probe inside a wall copies its nearest free neighbour."""
    shape = (6, z["dims"][2], z["dims"][1], z["dims"][0])
    e, sun, inside = e.reshape(*shape, 3), sun.reshape(shape), inside.reshape(shape)
    good = (inside.mean(0) < .12) & (e[..., 0].min(0) >= 0)
    if not good.any():
        good[:] = True
    idx = ndimage.distance_transform_edt(~good, return_distances=False, return_indices=True)
    return rgb9e5(np.maximum(e, 0)[:, *idx]).astype("<u4"), (np.clip(sun, 0, 1).mean(0)[tuple(idx)] * 255 + .5).astype("u1")


def equirect_to_octahedral(eq, n=512):
    h, w = eq.shape[:2]
    d = octahedral(n)
    u = .5 + np.arctan2(d[..., 2], d[..., 0]) / (2 * np.pi)  # image centre is +X, +90 deg is runtime +Z (south)
    t = np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi + .5
    wrap = np.concatenate([eq[:, -2:], eq, eq[:, :2]], 1)
    return np.stack([ndimage.map_coordinates(wrap[..., k], [t * h - .5, u * w - .5 + 2], order=1, mode="nearest") for k in range(3)], -1)


def main():
    jobs, raw, world_dir = (pathlib.Path(a) for a in sys.argv[1:4])
    known = json.loads((jobs / "known.txt").read_text())
    path, folder = world_dir / "light.json", world_dir / "light"
    folder.mkdir(exist_ok=True)
    meta = json.loads(path.read_text()) if path.exists() else {}
    if meta.get("version") != 2:
        meta = dict(version=2, chunks={}, zones={}, reflections={})
    denoise = Denoiser()
    for f in sorted(jobs.glob("*.json")):
        here = raw / f.stem
        if not (here / "done").exists():
            continue
        job = json.loads(f.read_text())
        t0, size = time.time(), 0
        tiles = {}
        for k, info in enumerate(job["sheets"]):
            tiles |= sheet(here, k, info, denoise)
        at = 0
        points = {k: np.load(here / f"points-{k}.npy") for k in ("irradiance", "sun", "inside")} if (here / "points-sun.npy").exists() else {}

        def take(n):
            nonlocal at
            at += n
            return points["irradiance"][at - n:at], points["sun"][at - n:at, 0], points["inside"][at - n:at, 0]

        for z in job["zones"]:
            colour, sun = zone(z, *take(6 * int(np.prod(z["dims"]))))
            size += write(folder / f"{z['id']}.zone.bin", {}, light=colour, sun=sun)
            meta["zones"][z["id"]] = {k: z[k] for k in ("key", "min", "max", "dims")}
        for c in job["tiles"]:
            n = len(c["instances"])
            e, sun, inside = (a.reshape(n, 6, *a.shape[1:]) for a in take(n * 6)) if n else (np.zeros((0, 6, 3)), np.zeros((0, 6)), np.zeros((0, 6)))
            t = tiles.get(c["id"])
            size += write(folder / f"{c['id']}.chunk.bin", dict(copies=n), cubes=cubes(e, sun, inside), **(dict(image=t["image"], dir=t["dir"], scale=t["scale"].astype("<f2")) if t else {}))
            meta["chunks"][c["id"]] = dict(key=c["key"], copies=n) | (dict(size=t["size"], rect=c["rect"], page=c["page"]) if t else {})
        for p in job["reflections"]:
            image, scale = hdr(equirect_to_octahedral(np.load(here / f"reflection-{p['id']}.npy")).astype("f4"), 88)
            size += write(folder / f"{p['id']}.reflection.bin", {}, image=image, scale=scale.astype("<f2"))
            meta["reflections"][p["id"]] = {k: p[k] for k in ("key", "pos", "min", "max")}
        print(f"block {f.stem}: baked in {(here / 'done').read_text()} s, finished in {time.time() - t0:.1f} s, {size / 1e6:.2f} MB, {sum(t['w'] * t['h'] for s in job['sheets'] for t in s['tiles']) / 1e6:.2f} M texels", flush=True)
        # Each block is complete before the next begins, so an interrupted bake loses at most one.
        for kind in ("chunks", "zones", "reflections"):
            meta[kind] = {k: v for k, v in sorted(meta[kind].items()) if k in known[kind]}
        path.write_text(json.dumps(meta, separators=(",", ":")))
        f.unlink()
        for a in here.glob("*"):
            a.unlink()
        here.rmdir()
    wanted = {f"{n}.{ext}.bin" for kind, ext in (("chunks", "chunk"), ("zones", "zone"), ("reflections", "reflection")) for n in meta[kind]}
    for f in folder.glob("*.bin"):
        if f.name not in wanted:
            f.unlink()


if __name__ == "__main__":
    main()
