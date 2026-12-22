"""Physical and signal primitives shared by every synthesised sound. Mono float64 at 48 kHz, 1.0 = full scale."""

from __future__ import annotations

import numpy as np
from numba import njit
from scipy import signal

SR = 48000
ALU_RHO = 2700.0
Array = np.ndarray


def secs(t: float) -> int:
    return max(1, int(round(t * SR)))


def silence(t: float) -> Array:
    return np.zeros(secs(t))


def db(x: float) -> float:
    return 10.0 ** (x / 20.0)


def add(out: Array, x: Array, at: float = 0.0, gain: float = 1.0) -> Array:
    """Mixes x into out at `at` seconds, clipping to the buffer."""
    i = int(round(at * SR))
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), len(out) - i)
    if n > 0:
        out[i : i + n] += gain * x[:n]
    return out


# --- Filters ---------------------------------------------------------------


def lp(x: Array, f: float, order: int = 2) -> Array:
    return signal.sosfilt(signal.butter(order, min(f, SR * 0.49), "low", fs=SR, output="sos"), x)


def hp(x: Array, f: float, order: int = 2) -> Array:
    return signal.sosfilt(signal.butter(order, max(f, 5.0), "high", fs=SR, output="sos"), x)


def bp(x: Array, lo: float, hi: float, order: int = 2) -> Array:
    return signal.sosfilt(signal.butter(order, [lo, min(hi, SR * 0.49)], "band", fs=SR, output="sos"), x)


def peak(x: Array, f: float, q: float, gain_db: float) -> Array:
    """RBJ peaking equaliser."""
    a = 10 ** (gain_db / 40)
    w = 2 * np.pi * f / SR
    alpha = np.sin(w) / (2 * q)
    b = [1 + alpha * a, -2 * np.cos(w), 1 - alpha * a]
    c = [1 + alpha / a, -2 * np.cos(w), 1 - alpha / a]
    return signal.lfilter(np.array(b) / c[0], np.array(c) / c[0], x)


def tilt(x: Array, db_per_octave: float, pivot: float = 1000.0) -> Array:
    """Zero-phase spectral slope, for matching a radiation or absorption trend."""
    n = len(x) + SR // 4
    spec = np.fft.rfft(x, n)
    f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 20.0)
    return np.fft.irfft(spec * 10 ** (db_per_octave * np.log2(f / pivot) / 20), n)[: len(x)]


def shape_noise(rng: np.random.Generator, n: int, points: list[tuple[float, float]]) -> Array:
    """Gaussian noise whose power spectrum follows (Hz, dB) points on a log-frequency axis. Unit RMS."""
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1.0)
    fs, gs = zip(*points, strict=True)
    spec *= 10 ** (np.interp(np.log(f), np.log(fs), gs) / 20)
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.sqrt(np.mean(x**2)) + 1e-12)


def slow(rng: np.random.Generator, n: int, rate: float, depth: float = 1.0) -> Array:
    """Smooth random control curve, zero mean, about `rate` Hz bandwidth, unit-ish variance times depth."""
    knots = max(4, int(n / SR * rate * 2) + 4)
    k = rng.standard_normal(knots)
    return depth * np.interp(np.linspace(0, knots - 1, n), np.arange(knots), signal.convolve(k, [0.25, 0.5, 0.25], "same")) * 1.6


# --- Contact mechanics -----------------------------------------------------


def hertz_pulse(tc: float, asym: float = 0.5) -> Array:
    """Contact force during an impact of duration tc: a sin^1.5 pulse, optionally rising faster than it falls. Unit area."""
    n = max(3, secs(tc))
    t = np.linspace(0, 1, n)
    warped = np.where(t < asym, 0.5 * t / asym, 0.5 + 0.5 * (t - asym) / (1 - asym))
    p = np.sin(np.pi * warped) ** 1.5
    return p / p.sum()


def contact_time(mass: float, radius: float, e_star: float, v: float) -> float:
    """Hertz contact duration for a sphere of `mass` hitting a half space (SI units)."""
    return 2.87 * (mass**2 / (radius * e_star**2 * max(v, 1e-3))) ** 0.2


@njit(cache=True)
def _bank(force: Array, n: int, freq: Array, decay: Array, gain: Array) -> Array:
    out = np.zeros(n)
    m = len(force)
    for k in range(len(freq)):
        if freq[k] >= SR * 0.47 or freq[k] <= 0:
            continue
        r = np.exp(-1.0 / (decay[k] * SR))
        w = 2 * np.pi * freq[k] / SR
        a1, a2, b = 2 * r * np.cos(w), -r * r, np.sin(w) * gain[k]
        y1 = y2 = 0.0
        x1 = 0.0
        for i in range(n):
            y = a1 * y1 + a2 * y2 + b * x1
            x1 = force[i] if i < m else 0.0
            y2, y1 = y1, y
            out[i] += y
            if i > m and abs(y1) + abs(y2) < 1e-9:
                break
    return out


def modal(force: Array, dur: float, freq, decay, gain) -> Array:
    """Drives a bank of damped modes (Hz, seconds to 1/e, gain) with a contact force."""
    f, d, g = (np.atleast_1d(np.asarray(a, dtype=np.float64)) for a in (freq, decay, gain))
    return _bank(np.asarray(force, dtype=np.float64), secs(dur), f, np.broadcast_to(d, f.shape).copy(), np.broadcast_to(g, f.shape).copy())


@njit(cache=True)
def _grains(n: int, at: Array, amp: Array, tc: Array) -> Array:
    out = np.zeros(n)
    for k in range(len(at)):
        width = tc[k] * SR
        start = at[k] * SR
        i0 = int(np.ceil(start))
        i1 = int(start + width)
        # Oversampled derivative of a sin^1.5 pulse: rigid-body acceleration noise of a small hard grain.
        for i in range(max(i0, 0), min(i1 + 1, n)):
            acc = 0.0
            for s in range(4):
                u = (i + s * 0.25 - start) / width
                if 0.0 < u < 1.0:
                    acc += np.sqrt(np.sin(np.pi * u)) * np.cos(np.pi * u)
            out[i] += 0.25 * amp[k] * acc
    return out


def grains(rng: np.random.Generator, dur: float, density: Array, tc: tuple[float, float], heavy: float = 1.6) -> Array:
    """Poisson micro-impacts.

    density: events per second over the buffer. tc: 10th to 90th percentile of the contact time in seconds.
    heavy: exponent of the power-law amplitude distribution, smaller is more uneven.
    """
    n = secs(dur)
    rate = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(density)), density) / SR
    at = np.nonzero(rng.random(n) < rate)[0] / SR
    if len(at) == 0:
        return np.zeros(n)
    at = at + rng.random(len(at)) / SR
    amp = np.minimum((1 - rng.random(len(at))) ** (-1 / heavy), 12.0) * rng.choice([-1.0, 1.0], len(at))
    lo, hi = np.log(tc[0]), np.log(tc[1])
    width = np.exp(rng.normal((lo + hi) / 2, (hi - lo) / 2.56, len(at)))
    # Bigger grains strike longer and louder.
    amp *= (width / np.sqrt(tc[0] * tc[1])) ** 0.6
    return _grains(n, at, amp, np.maximum(width, 2.2 / SR))


def plate_modes(a: float, b: float, h: float, e: float, rho: float, count: int, clamped: float = 1.0) -> Array:
    """Bending mode frequencies of a rectangular plate a x b, thickness h (simply supported; clamped scales up)."""
    d = e * h**3 / (12 * (1 - 0.09))
    m, n = np.meshgrid(np.arange(1, 40), np.arange(1, 40))
    f = np.pi / 2 * np.sqrt(d / (rho * h)) * ((m / a) ** 2 + (n / b) ** 2)
    return np.sort(f.ravel())[:count] * clamped


def tube_modes(length: float, od: float, wall: float, e: float, rho: float, count: int, kind: str = "clamped") -> Array:
    """Bending mode frequencies of a tube between supports."""
    ident = od - 2 * wall
    area = np.pi / 4 * (od**2 - ident**2)
    inertia = np.pi / 64 * (od**4 - ident**4)
    n = np.arange(1, count + 1)
    beta = (n + 0.5) * np.pi if kind != "pinned" else n * np.pi
    return beta**2 / (2 * np.pi * length**2) * np.sqrt(e * inertia / (rho * area))


# --- Finishing -------------------------------------------------------------


def fade(x: Array, attack: float = 0.0005, release: float = 0.01) -> Array:
    x = x.copy()
    a, r = min(secs(attack), len(x) // 2), min(secs(release), len(x) // 2)
    x[:a] *= np.linspace(0, 1, a)
    x[-r:] *= np.linspace(1, 0, r) ** 2
    return x


def trim(x: Array, floor_db: float = -62.0, pad: float = 0.012) -> Array:
    """Cuts the inaudible tail so banks stay small."""
    level = np.max(np.abs(x))
    if level == 0:
        return x[: secs(0.02)]
    loud = np.nonzero(np.abs(x) > level * db(floor_db))[0]
    return fade(x[: min(len(x), loud[-1] + secs(pad))], 0.0003, pad)


def norm(x: Array, peak_db: float = -3.0) -> Array:
    return x * db(peak_db) / (np.max(np.abs(x)) + 1e-12)


def rms_norm(x: Array, rms_db: float) -> Array:
    return x * db(rms_db) / (np.sqrt(np.mean(x**2)) + 1e-12)


def sat(x: Array, drive: float) -> Array:
    """Soft saturation: what air, eardrum and microphone do to very loud things."""
    x = x / (np.max(np.abs(x)) + 1e-12)
    return np.tanh(drive * x) / np.tanh(drive)


def seamless(x: Array, overlap: float) -> Array:
    """Equal-power wrap so a noise-like buffer loops without a seam. Works on (n,) and (n, channels)."""
    k = secs(overlap)
    t = np.linspace(0, np.pi / 2, k)
    if x.ndim == 2:
        t = t[:, None]
    out = x[:-k].copy()
    out[:k] = out[:k] * np.sin(t) + x[-k:] * np.cos(t)
    return out


def friedlander(tpos: float, dur: float, b: float = 1.0) -> Array:
    """Blast wave pressure: instant rise, decay through zero at tpos, shallow negative phase."""
    t = np.arange(secs(dur)) / SR
    return (1 - t / tpos) * np.exp(-b * t / tpos)
