"""Things that happen to a surface: tools dragged over it, voids, cracks, water, sawn timber pressed into it."""
import numpy as np
from numba import njit, prange

from .core import _hash3


# ---------------------------------------------------------------- tools

@njit(fastmath=True, cache=True)
def _drag(h, base, px, cx, cy, radius, start, sweep, width, press, ridge, lean, profile, wander, out_id, out_t):
    n = h.shape[0]
    m = profile.shape[1]
    for s in range(len(cx)):
        half = width[s] / 2
        # bounding box of the arc
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for k in range(17):
            a = start[s] + sweep[s] * k / 16
            x, y = cx[s] + np.cos(a) * radius[s], cy[s] + np.sin(a) * radius[s]
            x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
        pad = half * 1.3 + 2 * px
        i0, i1 = int((y0 - pad) / px), int((y1 + pad) / px)
        j0, j1 = int((x0 - pad) / px), int((x1 + pad) / px)
        length = abs(sweep[s]) * radius[s]
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                x, y = j * px - cx[s], i * px - cy[s]
                r = np.sqrt(x * x + y * y)
                a = (np.arctan2(y, x) - start[s]) / sweep[s]
                turn = 2 * np.pi / abs(sweep[s])
                a -= np.floor(a / turn) * turn
                if a > 1:
                    continue
                along = a * length
                w = wander[s, int(a * (wander.shape[1] - 1))]
                t = r - radius[s] + w * 3
                edge = half * (1 + 0.04 * w)
                e = edge - abs(t)
                if e < -half * 0.25:
                    continue
                v, u = i % n, j % n
                q = min(max(t / width[s] + 0.5, 0.0), 0.9999) * (m - 1)
                k = int(q)
                p = profile[s, k] * (1 - q + k) + profile[s, k + 1] * (q - k)
                ends = min(1.0, min(along, length - along) / (0.25 * half + 3 * px))
                inside = min(max(e / (0.06 * half + px), 0.0), 1.0) * ends
                target = base[v, u] + p + lean[s] * t
                h[v, u] += (target - h[v, u]) * press[s] * inside
                h[v, u] += ridge[s] * np.exp(-(e / (0.035 * half + px)) ** 2) * ends * (0.4 + 0.6 * w)
                if inside > 0.5:
                    out_id[v, u] = s
                    out_t[v, u] = p


def profiles(rng, count, samples, rough):
    """One-dimensional tool-edge profiles, unit rms: a few broad waves plus nicks and dragged grains."""
    f = np.fft.rfftfreq(samples)
    spec = (rng.normal(size=(count, len(f))) + 1j * rng.normal(size=(count, len(f)))) * np.where(f > 0, 1, 0)
    spec *= np.maximum(f, 1 / samples) ** (-rough)
    p = np.fft.irfft(spec, samples)
    return (p / p.std(1, keepdims=True)).astype(np.float32)


def drag(tile, key, h, count, width, length, radius, press, scratch, ridge, lean=0.0, heading=None, rough=0.6, base=None):
    """Drag a tool over h along arcs. Each pass flattens to the local mean, scores it, and leaves a ridge at its edge.

    Returns (height, id of the last pass, its score profile). Ranges are (low, high) tuples.
    """
    rng = tile.rng(key)
    u = lambda r: rng.uniform(*r, count) if isinstance(r, tuple) else np.full(count, float(r))
    rad, wid = u(radius), u(width)
    sweep = u(length) / rad * rng.choice([-1, 1], count)
    # direction of travel at mid stroke, then back out where the pivot must be
    go = rng.uniform(0, 2 * np.pi, count) if heading is None else np.radians(rng.normal(heading[0], heading[1], count))
    mid = go - np.sign(sweep) * np.pi / 2
    x, y = rng.uniform(0, tile.size, (2, count))
    # rows run downwards, so negate y to keep +y up
    cx, cy = x - np.cos(mid) * rad, y - np.sin(mid) * rad
    out = h.astype(np.float32).copy()
    ident = np.full(h.shape, -1, np.int32)
    score = np.zeros(h.shape, np.float32)
    prof = profiles(rng, count, 512, rough) * u(scratch)[:, None].astype(np.float32)
    _drag(out, (tile.blur(h, 25) if base is None else base).astype(np.float32), tile.px, cx, cy, rad, mid - sweep / 2, sweep, wid,
          u(press), u(ridge), rng.normal(0, 1, count) * lean, prof, profiles(rng, count, 64, 1.2), ident, score)
    return out, ident, score


# ---------------------------------------------------------------- voids, chips and spots

@njit(fastmath=True, cache=True)
def _spots(out, px, x, y, r, squash, angle, wobble, mode):
    """Irregular blobs. Writes the smallest normalised radius (0 centre, 1 rim) seen at each texel."""
    n = out.shape[0]
    for s in range(len(x)):
        w = int(np.ceil(r[s] * 1.6 * max(squash[s], 1) / px)) + 1
        ci, cj = int(y[s] / px), int(x[s] / px)
        ca, sa = np.cos(angle[s]), np.sin(angle[s])
        for i in range(-w, w + 1):
            for j in range(-w, w + 1):
                # sub-texel centre
                dx, dy = (cj + j + 0.5) * px - x[s], (ci + i + 0.5) * px - y[s]
                a, b = (dx * ca + dy * sa) / squash[s], -dx * sa + dy * ca
                rho = np.sqrt(a * a + b * b) / r[s]
                if rho > 1.8:
                    continue
                t = np.arctan2(b, a)
                k = 1.0
                for q in range(wobble.shape[1] // 2):
                    k += wobble[s, 2 * q] * np.cos((q + 2) * t + wobble[s, 2 * q + 1])
                rho /= max(k, 0.3)
                v, u = (ci + i) % n, (cj + j) % n
                if mode == 0:
                    out[v, u] = min(out[v, u], rho)
                elif rho < 1:
                    out[v, u] = max(out[v, u], r[s] * np.sqrt(1 - rho * rho))


def spots(tile, x, y, r, rng, squash=1.0, angle=None, wobble=0.12, sphere=False):
    """Normalised radius field of irregular spots (default), or the depth in mm of spherical voids."""
    count = len(r)
    out = np.full((tile.n, tile.n), 0.0 if sphere else 9.0, np.float32)
    w = np.empty((count, 10))
    w[:, 0::2] = rng.normal(0, 1, (count, 5)) * wobble / np.arange(1, 6) ** 0.7
    w[:, 1::2] = rng.uniform(0, 2 * np.pi, (count, 5))
    _spots(out, tile.px, np.asarray(x, float), np.asarray(y, float), np.asarray(r, float),
           np.broadcast_to(np.asarray(squash, float), count),
           rng.uniform(0, np.pi, count) if angle is None else np.broadcast_to(np.asarray(angle, float), count), w, int(sphere))
    return out


def power_radii(rng, count, lo, hi, exponent=2.6):
    """Many small, few large: the size law of air voids and chips."""
    u = rng.random(count)
    a = 1 - exponent
    return (lo ** a + u * (hi ** a - lo ** a)) ** (1 / a)


def scatter(tile, rng, count, density=None):
    """Points in mm (x right, y DOWN the image), optionally drawn from a density map."""
    if density is None:
        return rng.uniform(0, tile.size, (2, count))
    p = np.cumsum(np.maximum(density, 0).ravel().astype(np.float64))
    k = np.searchsorted(p, rng.uniform(0, p[-1], count))
    return (k % tile.n + rng.random(count)) * tile.px, (k // tile.n + rng.random(count)) * tile.px


# ---------------------------------------------------------------- lines and cracks

@njit(fastmath=True, cache=True)
def _lines(dist, px, x0, y0, x1, y1, value, out_value, reach):
    n = dist.shape[0]
    for s in range(len(x0)):
        i0, i1 = int((min(y0[s], y1[s]) - reach) / px), int((max(y0[s], y1[s]) + reach) / px)
        j0, j1 = int((min(x0[s], x1[s]) - reach) / px), int((max(x0[s], x1[s]) + reach) / px)
        dx, dy = x1[s] - x0[s], y1[s] - y0[s]
        ll = dx * dx + dy * dy + 1e-9
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                ax, ay = (j + 0.5) * px - x0[s], (i + 0.5) * px - y0[s]
                t = min(max((ax * dx + ay * dy) / ll, 0.0), 1.0)
                d = np.sqrt((ax - t * dx) ** 2 + (ay - t * dy) ** 2)
                v, u = i % n, j % n
                if d < dist[v, u]:
                    dist[v, u] = d
                    out_value[v, u] = value[s]


def lines(tile, segments, value, reach):
    """Distance in mm to the nearest segment (x0, y0, x1, y1 rows, y down) and that segment's value."""
    d = np.full((tile.n, tile.n), reach, np.float32)
    v = np.zeros((tile.n, tile.n), np.float32)
    s = np.asarray(segments, np.float64).reshape(-1, 4)
    _lines(d, tile.px, s[:, 0], s[:, 1], s[:, 2], s[:, 3], np.asarray(value, np.float64), v, reach)
    return d, v


@njit(fastmath=True, cache=True)
def _grow(busy, cell, x, y, a, budget, weak, turn, fork, step, noise, out, width, max_out):
    n = busy.shape[0]
    m = weak.shape[0]
    live = len(x)
    cap = 4000
    X, Y, A, B = np.empty(cap), np.empty(cap), np.empty(cap), np.empty(cap)
    I = np.empty(cap, np.int64)
    H, D = np.empty(cap), np.zeros(cap)
    H[:live] = a
    G = np.zeros(cap, np.int64)
    X[:live], Y[:live], A[:live], B[:live] = x, y, a, budget
    for i in range(live):
        I[i] = i + 1
    k = q = 0
    size = n * cell
    while True:
        moved = False
        for s in range(live):
            if B[s] <= 0:
                continue
            moved = True
            q = (q + 1) % len(noise)
            # keep a heading, wander about it, and break round individual grains
            D[s] = D[s] * 0.93 + noise[q] * turn
            q = (q + 1) % len(noise)
            A[s] = H[s] + D[s] + noise[q] * 0.32
            # steer to the weaker side
            best, pick = 1e9, 0.0
            for d in (-0.35, 0.0, 0.35):
                u = int((X[s] + np.cos(A[s] + d) * step * 3) / size * m) % m
                v = int((Y[s] + np.sin(A[s] + d) * step * 3) / size * m) % m
                if weak[v, u] < best:
                    best, pick = weak[v, u], d
            H[s] += pick * 0.10
            A[s] += pick * 0.35
            nx, ny = X[s] + np.cos(A[s]) * step, Y[s] + np.sin(A[s]) * step
            u, v = int(np.floor(nx / cell)) % n, int(np.floor(ny / cell)) % n
            if k < max_out:
                out[k] = (X[s], Y[s], nx, ny)
                width[k] = min(1.0, B[s] / 60)
                k += 1
            G[s] += 1
            if busy[v, u] != 0 and busy[v, u] != I[s] and G[s] > 6:
                B[s] = 0
                continue
            busy[v, u] = I[s]
            X[s], Y[s] = nx, ny
            B[s] -= step
            q = (q + 1) % len(noise)
            if abs(noise[q]) > fork and live < cap and B[s] > 40:
                X[live], Y[live], B[live] = nx, ny, B[s] * 0.6
                H[live] = A[live] = H[s] + (1.2 if noise[q] > 0 else -1.2)
                I[live] = I[s]
                live += 1
        if not moved or k >= max_out:
            return k


def cracks(tile, key, count, length, weak, turn=0.10, fork=2.9, step=3.0, both=True):
    """Shrinkage cracks: grow through a weakness field, wander, fork, and stop square against older cracks.

    Returns (distance in mm up to 30, relative width 0..1 tapering to the tips).
    """
    rng = tile.rng(key)
    x, y = rng.uniform(0, tile.size, (2, count))
    a = rng.uniform(0, 2 * np.pi, count)
    b = rng.uniform(*length, count)
    if both:
        x, y, a, b = np.r_[x, x], np.r_[y, y], np.r_[a, a + np.pi], np.r_[b, b]
    out = np.empty((400000, 4))
    width = np.empty(400000)
    m = int(tile.size / step)
    k = _grow(np.zeros((m, m), np.int64), tile.size / m, x, y, a, b, weak[::4, ::4].astype(np.float32), turn, fork, step,
              rng.normal(size=100003), out, width, len(out))
    return lines(tile, out[:k], width[:k], 30.0)


# ---------------------------------------------------------------- water

@njit(fastmath=True, cache=True)
def _run(acc, gx, px, x, y, length, load, stray, noise):
    n = acc.shape[0]
    q = 0
    for s in range(len(x)):
        u, v, w = x[s] / px, y[s] / px, 0.0
        steps = int(length[s] / px)
        for k in range(steps):
            q = (q + 1) % len(noise)
            i, j = int(v) % n, int(u) % n
            w = w * 0.9 - gx[i, j] * 0.9 + noise[q] * stray
            u += min(max(w, -0.9), 0.9)
            v += 1
            f = u - np.floor(u)
            a = load[s] * (1 - k / steps) ** 1.5
            acc[i, int(np.floor(u)) % n] += a * (1 - f)
            acc[i, (int(np.floor(u)) + 1) % n] += a * f


def runoff(tile, key, h, x, y, length, load=1.0, stray=0.05):
    """Water released at (x, y down), following gravity and the relief, leaving less the further it goes."""
    rng = tile.rng(key)
    acc = tile.zeros()
    count = len(x)
    _run(acc, tile.slope(h)[0], tile.px, np.asarray(x, float), np.asarray(y, float),
         np.broadcast_to(np.asarray(length, float), count), np.broadcast_to(np.asarray(load, float), count), stray,
         rng.normal(size=100003))
    return acc


def weep(tile, key, h, count, length, width=2.2, reach=220):
    """Rain streaks from random clustered sources, 0..1."""
    rng = tile.rng(key)
    x, y = scatter(tile, rng, count, density=np.clip(tile.noise(key + "src", 12, reach, 1.0) - 0.6, 0, 1))
    acc = tile.blur(runoff(tile, key + "run", h, x, y, rng.uniform(*length, count)), width, width * 4)
    return np.clip(acc / np.percentile(acc, 99.4), 0, 1)


# ---------------------------------------------------------------- sawn timber

@njit(parallel=True, fastmath=True, cache=True)
def _timber(u, v, ident, pith_v, pith_d, taper, wave, ring, knots, seed):
    """Ring phase and knot mask for boards sawn from logs. u runs along the board, v across, in mm."""
    n, m = u.shape
    phase = np.empty((n, m), np.float32)
    knot = np.zeros((n, m), np.float32)
    slip = np.empty((n, m), np.float32)

    def smooth1(x, s):
        i = int(np.floor(x))
        f = x - i
        f = f * f * (3 - 2 * f)
        return (_hash3(i, s, 7, seed) * (1 - f) + _hash3(i + 1, s, 7, seed) * f) * 2 - 1

    for i in prange(n):
        for j in range(m):
            b = ident[i, j]
            a, c = u[i, j], v[i, j]
            c0 = c
            near = 0.0
            ringed = -1.0
            for k in range(knots.shape[1]):
                kx, ky, kr = knots[b, k, 0], knots[b, k, 1], knots[b, k, 2]
                if kr <= 0:
                    continue
                dx, dy = (a - kx) / (kr * 2.6), (c0 - ky) / (kr * 1.15)
                g = np.exp(-(dx * dx) - abs(dy) * 0.9)
                # fibres part around a knot
                c += (1 if c0 > ky else -1) * -kr * 0.75 * g * (1 - np.exp(-abs(c0 - ky) / (kr * 0.25)))
                r = np.sqrt((a - kx) ** 2 * 0.75 + (c0 - ky) ** 2) / kr
                if r < 1.15:
                    near = max(near, 1.15 - r)
                    ringed = r * kr / 1.7
            d = pith_d[b] + taper[b] * a + wave[b] * (smooth1(a / 380, b * 3) + 0.4 * smooth1(a / 90, b * 3 + 1))
            w = c - pith_v[b] + 5 * smooth1(a / 260, b * 3 + 2)
            r = np.sqrt(w * w + d * d)
            phase[i, j] = r / ring[b] if ringed < 0 else ringed
            slip[i, j] = w
            knot[i, j] = min(near / 0.15, 1.0) if near > 0 else 0.0
    return phase, knot, slip


def timber(tile, key, u, v, ident, count, width, ring=(2.2, 4.5), knots=2, span=3000.0, knot_mm=(6, 16), pith=(15, 120)):
    """Late-wood 0..1, knot mask and ring phase for boards. u along and v across (from the board centre) in mm."""
    rng = tile.rng(key)
    k = np.zeros((count, max(knots, 1) * 2, 3))
    k[..., 0] = rng.uniform(0, span, k.shape[:2])
    k[..., 1] = rng.uniform(-width * 0.45, width * 0.45, k.shape[:2])
    k[..., 2] = rng.uniform(*knot_mm, k.shape[:2]) * (rng.random(k.shape[:2]) < 0.5) * (knots > 0)
    phase, knot, _ = _timber(u.astype(np.float32), v.astype(np.float32), ident.astype(np.int32),
                             rng.normal(0, width * 0.45, count), rng.uniform(*pith, count), rng.normal(0, 0.012, count),
                             rng.uniform(2, 14, count), rng.uniform(*ring, count), k, tile.seed)
    # years differ in width, so jitter the phase before taking the fraction
    year = np.floor(phase)
    f = phase - year
    late = np.clip((f - 0.45) / 0.45, 0, 1) ** 1.6 * np.clip((1 - f) / 0.06, 0, 1)
    vary = np.random.default_rng([tile.seed, 91]).uniform(0.55, 1.0, 4096).astype(np.float32)
    return late * vary[(year.astype(int) + ident * 57) % 4096], knot, phase
