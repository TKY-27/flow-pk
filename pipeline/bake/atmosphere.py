"""Clear-sky atmosphere for a fixed sun. One spectral solution feeds both the Cycles bake and the runtime.

Radiometric unit used everywhere in FlowPK: a Lambertian surface of albedo 1 that faces the sun squarely, lit by
the sun alone, has luminance 1. So sun irradiance has luminance pi.

usage: uv run --project pipeline python pipeline/bake/atmosphere.py
writes build/sky/equirect.npy (Blender space, for Cycles), public/assets/sky/{sky.bin,aerial.bin,sky.json}
"""
import json
import pathlib
import tomllib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
W = tomllib.loads((ROOT / "pipeline/world.toml").read_text())
RG, RT = 6360e3, 6420e3
OBSERVER = W["site"]["altitude_m"] + 10.0
AOD_550, ANGSTROM, MIE_H, MIE_G, GROUND = 0.038, 1.3, 1200.0, 0.78, 0.16  # dry air two days after rain; matches docs/reference/visual-standard.md section 1

# Bruneton 2017 tables, 360-830 nm in 10 nm steps.
_NM = np.arange(360, 840, 10.0)
_SUN = np.array([1.11776, 1.14259, 1.01249, 1.14716, 1.72765, 1.73054, 1.6887, 1.61253, 1.91198, 2.03474, 2.02042, 2.02212,
    1.93377, 1.95809, 1.91686, 1.8298, 1.8685, 1.8931, 1.85149, 1.8504, 1.8341, 1.8345, 1.8147, 1.78158, 1.7533, 1.6965, 1.68194,
    1.64654, 1.6048, 1.52143, 1.55622, 1.5113, 1.474, 1.4482, 1.41018, 1.36775, 1.34188, 1.31429, 1.28303, 1.26758, 1.2367,
    1.2082, 1.18737, 1.14683, 1.12362, 1.1058, 1.07124, 1.04992])
_O3 = np.array([1.18e-27, 2.182e-28, 2.818e-28, 6.636e-28, 1.527e-27, 2.763e-27, 5.52e-27, 8.451e-27, 1.582e-26, 2.316e-26,
    3.669e-26, 4.924e-26, 7.752e-26, 9.016e-26, 1.48e-25, 1.602e-25, 2.139e-25, 2.755e-25, 3.091e-25, 3.5e-25, 4.266e-25,
    4.672e-25, 4.398e-25, 4.701e-25, 5.019e-25, 4.305e-25, 3.74e-25, 3.215e-25, 2.662e-25, 2.238e-25, 1.852e-25, 1.473e-25,
    1.209e-25, 9.423e-26, 7.455e-26, 6.566e-26, 5.105e-26, 4.15e-26, 4.228e-26, 3.237e-26, 2.451e-26, 2.801e-26, 2.534e-26,
    1.624e-26, 1.465e-26, 2.078e-26, 1.383e-26, 7.105e-27])
NM = np.arange(390, 731, 20.0)
SUN = np.interp(NM, _NM, _SUN)
RAY = 1.24062e-6 * (NM / 1000) ** -4
MIE = AOD_550 / MIE_H * (NM / 550) ** -ANGSTROM
OZO = np.interp(NM, _NM, _O3) * (320 * 2.687e20 / 15000)


def cmf(nm):  # Wyman, Sloan and Shirley 2013
    g = lambda m, a, b: np.exp(-0.5 * ((nm - m) * np.where(nm < m, a, b)) ** 2)
    x = 0.362 * g(442.0, .0624, .0374) + 1.056 * g(599.8, .0264, .0323) - 0.065 * g(501.1, .0490, .0382)
    y = 0.821 * g(568.8, .0213, .0247) + 0.286 * g(530.9, .0613, .0322)
    z = 1.217 * g(437.0, .0845, .0278) + 0.681 * g(459.0, .0385, .0725)
    return np.stack([x, y, z])


TO_RGB = np.array([[3.2406, -1.5372, -.4986], [-.9689, 1.8758, .0415], [.0557, -.2040, 1.0570]]) @ cmf(NM)  # 3 x wavelengths
LUMA = np.array([.2126, .7152, .0722])


def density(h):
    h = np.maximum(h, 0)
    return np.exp(-h / 8000), np.exp(-h / MIE_H), np.clip(1 - np.abs(h - 25000) / 15000, 0, None)


def extinction(h):
    r, m, o = density(h)
    return r[..., None] * RAY, m[..., None] * MIE, o[..., None] * OZO


def exit_distance(r, mu, radius):
    return -r * mu + np.sqrt(np.maximum(r * r * (mu * mu - 1) + radius * radius, 0))


def ground_distance(r, mu):
    d = r * r * (mu * mu - 1) + RG * RG
    return np.where((mu < 0) & (d > 0), -r * mu - np.sqrt(np.maximum(d, 0)), np.inf)


def transmittance(h, mu, n=80):
    """To the top of the atmosphere, zero where the planet blocks. h, mu broadcast to one shape."""
    h, mu = np.broadcast_arrays(np.asarray(h, float), np.asarray(mu, float))
    r = RG + h
    L = exit_distance(r, mu, RT)
    t = ((np.arange(n) + .5) / n) ** 2
    dt = np.diff((np.arange(n + 1) / n) ** 2)
    s = t * L[..., None]
    hs = np.sqrt(r[..., None] ** 2 + s * s + 2 * r[..., None] * mu[..., None] * s) - RG
    a, b, c = density(hs)
    od = lambda q: (q * dt).sum(-1)[..., None] * L[..., None]
    tau = od(a) * RAY + od(b) * MIE * 1.1 + od(c) * OZO
    return np.exp(-tau) * (ground_distance(r, mu) == np.inf)[..., None]


H_GRID = np.linspace(0, 1, 64) ** 2 * 60e3
MU_GRID = np.linspace(-0.2, 1, 128)
T_LUT = transmittance(H_GRID[:, None], MU_GRID[None, :])


def lookup(lut, h, mu):
    x = np.clip(np.sqrt(np.clip(h, 0, 60e3) / 60e3) * 63, 0, 62.999)
    y = np.clip((mu + .2) / 1.2 * 127, 0, 126.999)
    i, j = x.astype(int), y.astype(int)
    fx, fy = (x - i)[..., None], (y - j)[..., None]
    return (lut[i, j] * (1 - fx) + lut[i + 1, j] * fx) * (1 - fy) + (lut[i, j + 1] * (1 - fx) + lut[i + 1, j + 1] * fx) * fy


def fibonacci(n):
    k = np.arange(n) + .5
    z = 1 - 2 * k / n
    p = np.pi * (1 + 5 ** .5) * k
    s = np.sqrt(1 - z * z)
    return np.stack([np.cos(p) * s, np.sin(p) * s, z], -1)


def multiple_scattering():
    """Hillaire 2020: isotropic infinite-bounce factor on the (height, sun zenith) grid."""
    dirs, n = fibonacci(64), 24
    mus = MU_GRID[::4]
    hs = H_GRID[::4]
    out = np.zeros((len(hs), len(mus), len(NM)))
    for i, h in enumerate(hs):
        r = RG + max(h, 1.0)
        mu = dirs[:, 2]
        tg = ground_distance(r, mu)
        L = np.minimum(exit_distance(r, mu, RT), tg)
        s = (np.arange(n) + .5) / n * L[:, None]
        ds = L[:, None] / n
        hh = np.sqrt(r * r + s * s + 2 * r * mu[:, None] * s) - RG
        a, b, c = extinction(hh)
        sca, ext = a + b, a + b * 1.1 + c
        trans = np.exp(-np.cumsum(ext * ds[..., None], 1) + .5 * ext * ds[..., None])
        for j, m in enumerate(mus):
            sd = np.array([np.sqrt(max(0, 1 - m * m)), 0, m])
            up = np.stack([s * dirs[:, 0:1], s * dirs[:, 1:2], r + s * dirs[:, 2:3]], -1)
            mus_s = (up @ sd) / np.linalg.norm(up, axis=-1)
            Ts = lookup(T_LUT, hh, mus_s)
            L2 = (trans * sca * Ts * ds[..., None]).sum(1) / (4 * np.pi)
            hit = np.isfinite(tg)
            if hit.any():
                L2[hit] += trans[hit, -1] * lookup(T_LUT, np.zeros(hit.sum()), mus_s[hit, -1]) * np.clip(mus_s[hit, -1], 0, 1)[:, None] * GROUND / np.pi
            fms = (trans * sca * ds[..., None]).sum(1).mean(0)
            out[i, j] = L2.mean(0) / (1 - fms)
    from_i = np.linspace(0, len(hs) - 1, 64)
    from_j = np.linspace(0, len(mus) - 1, 128)
    tmp = np.stack([[np.interp(from_j, np.arange(len(mus)), out[i, :, k]) for k in range(len(NM))] for i in range(len(hs))])
    return np.stack([[np.interp(from_i, np.arange(len(hs)), tmp[:, k, j]) for k in range(len(NM))] for j in range(128)]).transpose(2, 0, 1)


def scatter(d, sun, dist, n):
    """In-scattered spectral radiance and transmittance along unit directions d (N,3, z up) over dist (N,)."""
    r = RG + OBSERVER
    mu, nu = d[:, 2], d @ sun
    x = ((np.arange(n) + .5) / n) ** 2
    dx = np.diff((np.arange(n + 1) / n) ** 2)
    s, ds = dist[:, None] * x, dist[:, None] * dx
    hh = np.sqrt(r * r + s * s + 2 * r * mu[:, None] * s) - RG
    p = np.stack([s * d[:, 0:1], s * d[:, 1:2], r + s * d[:, 2:3]], -1)
    ms = (p @ sun) / np.linalg.norm(p, axis=-1)
    a, b, c = extinction(hh)
    ext = (a + b * 1.1 + c) * ds[..., None]
    tr = np.exp(-np.cumsum(ext, 1) + .5 * ext)
    pr = 3 / (16 * np.pi) * (1 + nu * nu)
    g = MIE_G
    pm = 3 / (8 * np.pi) * (1 - g * g) * (1 + nu * nu) / ((2 + g * g) * (1 + g * g - 2 * g * nu) ** 1.5)
    Ts = lookup(T_LUT, hh, ms)
    src = (a * pr[:, None, None] + b * pm[:, None, None]) * Ts + (a + b) * lookup(MS_LUT, hh, ms)
    return (tr * src * ds[..., None]).sum(1) * SUN, np.exp(-ext.sum(1))


def fbm(x, y, rng, octaves=6):
    total, amp = 0, .5
    for _ in range(octaves):
        size = 256
        lat = rng.random((size, size))
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - xi, y - yi
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        g = lambda i, j: lat[(yi + j) % size, (xi + i) % size]
        total = total + amp * ((g(0, 0) * (1 - fx) + g(1, 0) * fx) * (1 - fy) + (g(0, 1) * (1 - fx) + g(1, 1) * fx) * fy)
        x, y, amp = x * 2.03 + 17.1, y * 2.03 + 9.7, amp * .52
    return total


def cirrus(d):
    """Optical depth of thin ice streaks at 9 km, confined to the lower sky."""
    rng = np.random.default_rng(W["seed"]["city"])
    el = np.maximum(d[:, 2], 1e-3)
    dist = -RG * el + np.sqrt((RG * el) ** 2 + 2 * RG * 9000)
    x, y = d[:, 0] * dist / 1000, d[:, 1] * dist / 1000
    a = np.radians(64)
    u, v = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    wx, wy = fbm(u / 21, v / 21, rng, 4) - .5, fbm(u / 21 + 40, v / 21, rng, 4) - .5
    bank = np.clip((fbm(u / 34 + 3, v / 17, rng, 4) - .47) * 5, 0, 1)
    fibre = fbm(u / 9 + wx * 5, v / 1.5 + wy * 9, rng, 7)
    tau = bank * np.clip((fibre - .36) * 2.4, 0, 1) ** 1.5 * .55
    deg = np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))
    return tau * np.clip((deg - .3) / 2, 0, 1) * np.clip((27 - deg) / 16, 0, 1)


def sky_radiance(d, sun, clouds):
    out = np.empty((len(d), 3))
    for k in range(0, len(d), 16384):
        v = d[k:k + 16384]
        r = RG + OBSERVER
        L, _ = scatter(v, sun, exit_distance(r, v[:, 2], RT), 40)
        rgb = L @ TO_RGB.T
        if clouds:
            tau = cirrus(v)
            slant = np.minimum(tau / np.maximum(v[:, 2], .12) * .35, 3)
            nu = v @ sun
            phase = .75 * (1 - .8 ** 2) / (1 + .64 - 1.6 * nu) ** 1.5 + .35
            lit = (SUN * lookup(T_LUT, np.array([9000.]), np.array([sun[2]]))[0]) @ TO_RGB.T
            haze = np.exp(-np.maximum(1 / np.maximum(v[:, 2], .02) - 2, 0) * .035)[:, None]
            cloud = lit * (phase * .062)[:, None] + rgb * .55
            cover = (1 - np.exp(-slant))[:, None] * haze
            rgb = rgb * (1 - cover) + cloud * cover
        out[k:k + 16384] = rgb
    return out


def rgb9e5(c):
    c = np.clip(c, 0, 65408)
    m = np.maximum(c.max(-1), 1e-9)
    e = np.maximum(-16, np.floor(np.log2(m))) + 16
    s = 2.0 ** (e - 24)
    over = np.round(m / s) >= 512
    e, s = np.where(over, e + 1, e), np.where(over, s * 2, s)
    q = np.round(c / s[..., None]).astype(np.uint32)
    return q[..., 0] | q[..., 1] << 9 | q[..., 2] << 18 | e.astype(np.uint32) << 27


az, el = np.radians(W["sun"]["azimuth_deg"]), np.radians(W["sun"]["elevation_deg"])
SUN_DIR = np.array([np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)])
MS_LUT = multiple_scattering()


def main():
    sun_e = (SUN * transmittance(OBSERVER, SUN_DIR[2])) @ TO_RGB.T
    scale = np.pi / (sun_e @ LUMA)
    sun_e = sun_e * scale

    # Runtime sky: azimuth clockwise from north, elevation = 90 deg * v^2, so the horizon gets the resolution.
    w, h = 2048, 512
    a = (np.arange(w) + .5) / w * 2 * np.pi
    e = np.pi / 2 * ((np.arange(h) + .5) / h) ** 2
    A, E = np.meshgrid(a, e)
    d = np.stack([np.sin(A) * np.cos(E), np.cos(A) * np.cos(E), np.sin(E)], -1).reshape(-1, 3)
    sky = np.maximum(sky_radiance(d, SUN_DIR, True) * scale, 0).reshape(h, w, 3)

    dome = fibonacci(8192)
    dome = dome[dome[:, 2] > 0]
    dome_l = np.maximum(sky_radiance(dome, SUN_DIR, True) * scale, 0)
    sky_e = (dome_l * dome[:, 2:3]).sum(0) * (2 * np.pi / len(dome))
    ground_l = (sun_e * SUN_DIR[2] + sky_e) * GROUND / np.pi * np.array([1.03, 1, .95])

    # Cycles environment, Blender's equirectangular convention: u = 0.5 - atan2(y, x) / 2 pi, v from nadir.
    ew, eh = 1024, 512
    phi = (.5 - (np.arange(ew) + .5) / ew) * 2 * np.pi
    th = ((np.arange(eh) + .5) / eh - .5) * np.pi
    P, Th = np.meshgrid(phi, th)
    de = np.stack([np.cos(P) * np.cos(Th), np.sin(P) * np.cos(Th), np.sin(Th)], -1).reshape(-1, 3)
    env = np.tile(ground_l, (ew * eh, 1))
    above = de[:, 2] > 0
    env[above] = np.maximum(sky_radiance(de[above], SUN_DIR, True) * scale, 0)
    (ROOT / "build/sky").mkdir(parents=True, exist_ok=True)
    np.save(ROOT / "build/sky/equirect.npy", env.reshape(eh, ew, 3).astype(np.float32))

    # Aerial perspective: angle from the sun's azimuth 0..pi, elevation -30..30 deg (signed square), distance 24 km * w^2.
    na, ne, nd = 32, 32, 32
    aa = np.arange(na) / (na - 1) * np.pi
    s = np.arange(ne) / (ne - 1) * 2 - 1
    ee = np.radians(30) * np.sign(s) * s * s
    dd = 24000 * (np.arange(nd) / (nd - 1)) ** 2
    D, EE, AA = np.meshgrid(dd, ee, aa, indexing="ij")
    v = np.stack([np.sin(az + AA) * np.cos(EE), np.cos(az + AA) * np.cos(EE), np.sin(EE)], -1).reshape(-1, 3)
    dist = np.minimum(D.reshape(-1), ground_distance(RG + OBSERVER, v[:, 2]) + 2000)
    lum, tr = [], []
    for k in range(0, len(v), 8192):
        L, T = scatter(v[k:k + 8192], SUN_DIR, dist[k:k + 8192], 24)
        lum.append(L @ TO_RGB.T * scale)
        tr.append((T * SUN) @ TO_RGB.T / (SUN @ TO_RGB.T))
    lum, tr = np.concatenate(lum), np.concatenate(tr)
    aerial = np.concatenate([np.maximum(lum, 0), (tr @ LUMA)[:, None]], 1).astype(np.float16)

    # Order-2 SH of incident radiance in runtime axes (x, z, -y), for objects outside every probe volume.
    full = fibonacci(8192)
    rad = np.tile(ground_l, (len(full), 1))
    up = full[:, 2] > 0
    rad[up] = np.maximum(sky_radiance(full[up], SUN_DIR, True) * scale, 0)
    x, y, z = full[:, 0], full[:, 2], -full[:, 1]
    basis = np.stack([np.full_like(x, .282095), .488603 * y, .488603 * z, .488603 * x, 1.092548 * x * y, 1.092548 * y * z,
                      .315392 * (3 * z * z - 1), 1.092548 * x * z, .546274 * (x * x - y * y)], -1)
    sh = basis.T @ rad * (4 * np.pi / len(full))

    out = ROOT / "public/assets/sky"
    out.mkdir(parents=True, exist_ok=True)
    rgb9e5(sky).astype("<u4").tofile(out / "sky.bin")
    aerial.tofile(out / "aerial.bin")
    meta = dict(sky=[w, h], aerial=[na, ne, nd], aerialDistance=24000.0, sunDirection=[SUN_DIR[0], SUN_DIR[2], -SUN_DIR[1]],
                sunIrradiance=sun_e.tolist(), skyIrradiance=sky_e.tolist(), groundRadiance=ground_l.tolist(),
                sunAngularRadius=float(np.radians(W["sun"]["angular_diameter_deg"]) / 2), sh=sh.tolist())
    (out / "sky.json").write_text(json.dumps(meta, indent=1))
    print("sun irradiance", sun_e.round(3), "sky irradiance", sky_e.round(3), "sun:sky on horizontal", round((sun_e @ LUMA) * SUN_DIR[2] / (sky_e @ LUMA), 2))
    print("zenith", sky[-1].mean(0).round(3), "horizon", sky[20].mean(0).round(3))
    for deg in (5, 15, 30, 50, 80):
        row = int((deg / 90) ** .5 * h)
        print(deg, "deg, away from the sun:", sky[row, int(w * 35 / 360)].round(3))
    try:
        from PIL import Image
        Image.fromarray((np.clip(sky[::-1] * 1.1, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).save(ROOT / "build/sky/preview.png")
    except ImportError:
        pass


if __name__ == "__main__":
    main()
