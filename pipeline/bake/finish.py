"""Turns raw bakes into shipped light: repairs hidden texels, denoises, derives the light direction, encodes.

usage: uv run --project pipeline python pipeline/bake/finish.py <world dir> <raw bake dir> [--no-lightmaps] [--partial]

Per lightmap: <id>.light.avif   RGB = sqrt(irradiance / pi / scale), with scale from the next file
              <id>.scale.bin    r16float, 128 x 128, filtered: the local peak, so dark walls use all 8 bits as bright roofs do
              <id>.dir.avif     RG = dominant direction in lightmapFrame() / 3 + 0.5, B = sun visibility
Per probe volume: <id>.probes.bin    rgba16f, six slabs along z (+X -X +Y -Y +Z -Z); alpha = sun visibility
Per reflection probe: <id>.reflection.bin   rgb9e5 octahedral, 512 x 512
Sizes go to light.json. The runtime compresses the images to BC7 on the GPU.
"""
import ctypes
import json
import pathlib
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from matlib import ROOT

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


SCALE = 128  # cells of the scale map along one side


def local_peak(light):
    """Brightest channel around each cell. Covering the neighbours too keeps the filtered map above every texel it scales."""
    k = light.shape[0] // SCALE
    cells = light.max(-1).reshape(SCALE, k, SCALE, k).max((1, 3))
    peak = ndimage.maximum_filter(cells, 3, mode="nearest")
    return np.maximum(peak * 1.002, 2e-3).astype("<f2").astype("f4")


def expand(cells, size):
    """What a clamped bilinear sampler returns at every texel centre."""
    t = np.clip((np.arange(size) + .5) / size * SCALE - .5, 0, SCALE - 1)
    i = np.minimum(t.astype(int), SCALE - 2)
    f = (t - i).astype("f4")
    rows = cells[i] * (1 - f)[:, None] + cells[i + 1] * f[:, None]
    return rows[:, i] * (1 - f) + rows[:, i + 1] * f


def avif(path, rgb, quality):
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + .5).astype("u1")).save(path, quality=quality, subsampling="4:4:4", speed=6)
    return path.stat().st_size


def lightmap(raw, out, name, denoise):
    load = lambda k: np.load(raw / f"{name}-{k}.npy")
    e = load("irradiance")
    touched = e[..., 0] >= 0
    inside = load("inside")
    good = touched & (inside < .2)
    print(f"{name}: {touched.mean():.0%} of texels used, {(touched & ~good).sum() / touched.sum():.1%} of them hidden inside geometry")
    clean = np.maximum(denoise(fill(e, good)), 0)
    clean = fill(clean, good)
    noise = np.abs((e - clean) @ LUMA)[good].mean() / (clean @ LUMA)[good].mean()
    scale = local_peak(clean)
    peak = expand(scale, clean.shape[0])[..., None]
    assert (peak * 1.0001 >= np.minimum(clean, scale.max())).all(), "the scale map must never fall below the light it scales"
    scale.astype("<f2").tofile(out / f"{name}.scale.bin")
    sizes = [avif(out / f"{name}.light.avif", np.sqrt(np.clip(clean / peak, 0, 1)), 90)]
    sun = fill(np.clip(load("sun"), 0, 1), good)
    d = np.zeros((*sun.shape, 2), "f4")
    if (raw / f"{name}-tilt0.npy").exists():
        t = np.stack([load(f"tilt{k}") for k in range(3)], -1)
        t = np.maximum(denoise(fill(t, good)), 0)
        ang = np.arange(3) * 2 * np.pi / 3
        g = (t @ np.stack([np.cos(ang), np.sin(ang)], 1)) * (2 / 3) / np.sin(TILT)
        d = fill(np.clip(g / np.maximum(clean @ LUMA, 1e-3)[..., None], -1.5, 1.5), good)
        print(f"  directionality |g|: median {np.median(np.linalg.norm(d[good], axis=-1)):.2f}, p95 {np.quantile(np.linalg.norm(d[good], axis=-1), .95):.2f}")
    sizes.append(avif(out / f"{name}.dir.avif", np.concatenate([d / 3 + .5, sun[..., None]], -1), 85))
    back = np.asarray(Image.open(out / f"{name}.light.avif"), "f4") / 255
    rel = np.abs(back ** 2 * peak - clean)[good] / np.maximum(clean[good], 1e-4)
    print(f"  noise removed {noise:.1%}, peaks {scale.min():.4f}-{scale.max():.2f}, mean irradiance/pi {clean[good].mean(0).round(3)}, codec error per texel: median {np.median(rel):.2%}, p95 {np.quantile(rel, .95):.2%}, {sizes[0] / 1e6:.2f} + {sizes[1] / 1e6:.2f} MB")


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


def main():
    world_dir, raw = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    world = json.loads((world_dir / "world.json").read_text())
    needed = [f"{n}-irradiance.npy" for n in world["lightmaps"]] + [f"probes-{v['id']}-irradiance.npy" for v in world["probeVolumes"]] + [f"reflection-{p['id']}.npy" for p in world["reflectionProbes"]]
    missing = [n for n in needed if not (raw / n).exists()]
    if missing and "--partial" not in sys.argv:
        sys.exit(f"{len(missing)} raw bakes are missing from {raw}, first {missing[0]}. The runtime needs all of them; pass --partial to finish the rest anyway.")
    denoise = Denoiser()
    path = world_dir / "light.json"
    meta = json.loads(path.read_text()) if path.exists() else dict(lightmaps={}, probeVolumes={}, reflectionProbes={})
    for name in world["lightmaps"]:
        if "--no-lightmaps" not in sys.argv and (raw / f"{name}-irradiance.npy").exists():
            lightmap(raw, world_dir, name, denoise)
            meta["lightmaps"][name] = dict(scaleSize=SCALE)
    for v in world["probeVolumes"]:
        src = raw / f"probes-{v['id']}-irradiance.npy"
        if not src.exists():
            continue
        dims = np.maximum(2, np.round((np.array(v["max"]) - v["min"]) / v["spacing"]).astype(int) + 1)
        shape = (dims[2], dims[1], 6, dims[0])  # z, y, axis, x
        e, sun, inside = (np.load(raw / f"probes-{v['id']}-{k}.npy").reshape(*shape, -1) for k in ("irradiance", "sun", "inside"))
        good = (inside[..., 0].mean(2) < .12) & (e[..., 0].min(2) >= 0)
        rgba = np.concatenate([e, np.broadcast_to(np.clip(sun, 0, 1).mean(2, keepdims=True), sun.shape)], -1)
        idx = ndimage.distance_transform_edt(~good, return_distances=False, return_indices=True)
        rgba = rgba.transpose(2, 0, 1, 3, 4)[:, *idx]  # axis, z, y, x, 4: a probe inside a wall copies its nearest free neighbour
        rgba.astype("<f2").tofile(world_dir / f"{v['id']}.probes.bin")
        meta["probeVolumes"][v["id"]] = dict(dims=dims.tolist())
        print(f"probe volume {v['id']}: {dims.tolist()}, {(~good).mean():.0%} inside geometry")
    for p in world["reflectionProbes"]:
        src = raw / f"reflection-{p['id']}.npy"
        if not src.exists():
            continue
        eq = np.load(src)
        h, w = eq.shape[:2]
        d = octahedral(512)
        u = .5 + np.arctan2(d[..., 2], d[..., 0]) / (2 * np.pi)  # image centre is +X, +90 deg is runtime +Z (south)
        t = np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi + .5
        wrap = np.concatenate([eq[:, -2:], eq, eq[:, :2]], 1)
        c = np.stack([ndimage.map_coordinates(wrap[..., k], [t * h - .5, u * w - .5 + 2], order=1, mode="nearest") for k in range(3)], -1)
        rgb9e5(c).astype("<u4").tofile(world_dir / f"{p['id']}.reflection.bin")
        meta["reflectionProbes"][p["id"]] = dict(size=512)
    path.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
