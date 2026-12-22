"""Impulse responses from energy ray tracing in boxes with real absorption, scattering and missing walls.

The level is physical: 0 dB is the direct sound at 1 m, so the engine sends a source at its 1 m level and gets the right
amount of room. Discrete nearby echoes are left to the engine, which takes them from the actual geometry.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numba import njit, prange
from scipy import signal

from .dsp import SR, Array

C = 343.0
CENTRES = np.array([125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0])
AIR = np.array([0.0001, 0.0003, 0.0006, 0.0011, 0.0026, 0.0085, 0.030])  # energy loss per metre, 1/m

# Energy absorption per octave band.
OPEN = np.ones(7)
RENDER = np.array([0.02, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08])
FACADE = np.array([0.18, 0.14, 0.11, 0.10, 0.10, 0.12, 0.15])  # render with windows, reveals and balconies
CONCRETE = np.array([0.01, 0.01, 0.02, 0.02, 0.03, 0.04, 0.06])
PAVING = np.array([0.02, 0.03, 0.04, 0.05, 0.07, 0.10, 0.14])
GRAVEL = np.array([0.15, 0.30, 0.45, 0.60, 0.65, 0.70, 0.75])
PARTITION = np.array([0.25, 0.14, 0.08, 0.06, 0.06, 0.07, 0.09])
TILES = np.array([0.35, 0.40, 0.55, 0.65, 0.70, 0.70, 0.65])  # mineral ceiling
FLOOR = np.array([0.03, 0.04, 0.06, 0.12, 0.22, 0.30, 0.35])  # thin carpet
STEEL = np.array([0.20, 0.15, 0.10, 0.08, 0.07, 0.07, 0.08])


def mix(a: Array, b: Array, t: float) -> Array:
    return a * (1 - t) + b * t


@dataclass(frozen=True)
class Space:
    size: tuple[float, float, float]  # x, y, z(up), metres
    faces: tuple  # absorption of -x, +x, -y, +y, floor, ceiling
    scatter: float
    ear: tuple[float, float, float]
    seconds: float  # convolution cost is proportional to this; cut where the city masks the tail


SPACES: dict[str, Space] = {
    # A roof among roofs: the only walls are the facades of taller neighbours, mostly gaps.
    "roof": Space((95, 80, 60), (mix(FACADE, OPEN, 0.80), mix(FACADE, OPEN, 0.86), mix(FACADE, OPEN, 0.78), mix(FACADE, OPEN, 0.9), GRAVEL, OPEN), 0.4, (40, 33, 1.6), 1.0),
    "street": Space((160, 18, 26), (OPEN, OPEN, FACADE, FACADE, PAVING, OPEN), 0.30, (80, 7, 1.6), 1.6),
    "lane": Space((70, 3.8, 15), (mix(FACADE, OPEN, 0.6), mix(FACADE, OPEN, 0.7), mix(RENDER, FACADE, 0.5), mix(RENDER, FACADE, 0.5), PAVING, OPEN), 0.18, (30, 1.6, 1.6), 1.0),
    "stair": Space((2.9, 5.6, 19), (mix(RENDER, OPEN, 0.03), RENDER, RENDER, mix(RENDER, OPEN, 0.09), mix(CONCRETE, OPEN, 0.05), CONCRETE), 0.55, (1.2, 2.2, 8.0), 2.0),
    "corridor": Space((34, 2.1, 2.6), (PARTITION, mix(PARTITION, OPEN, 0.3), PARTITION, PARTITION, FLOOR, mix(TILES, PARTITION, 0.35)), 0.22, (12, 1.0, 1.6), 0.9),
    "room": Space((11, 7.5, 2.8), (PARTITION, PARTITION, PARTITION, RENDER, FLOOR, TILES), 0.45, (4, 3, 1.6), 0.7),
    "hall": Space((46, 28, 13), (mix(FACADE, OPEN, 0.10), FACADE, mix(FACADE, OPEN, 0.06), FACADE, mix(CONCRETE, FLOOR, 0.6), mix(STEEL, OPEN, 0.05)), 0.35, (19, 12, 1.6), 2.7),
    "carpark": Space((62, 34, 2.7), (mix(CONCRETE, OPEN, 0.62), mix(CONCRETE, OPEN, 0.62), mix(CONCRETE, OPEN, 0.5), CONCRETE, CONCRETE, CONCRETE), 0.30, (25, 14, 1.6), 1.9),
}


@njit(parallel=True, cache=True)
def _trace(size, absorb, scatter, src, ear, radius, rays, tmax, bins, seed):
    chunks = 32
    grid = np.zeros((chunks, 2, 7, bins))
    for c in prange(chunks):
        np.random.seed(seed * 1000 + c)
        for _ in range(rays // chunks):
            z = 2 * np.random.random() - 1
            a = 2 * np.pi * np.random.random()
            s = np.sqrt(1 - z * z)
            d = np.array([s * np.cos(a), s * np.sin(a), z])
            p = src.copy()
            e = np.ones(7)
            dist = 0.0
            first = True
            while dist < tmax * C:
                best, axis, side = 1e9, 0, 0
                for k in range(3):
                    if d[k] > 1e-9:
                        t = (size[k] - p[k]) / d[k]
                        if t < best:
                            best, axis, side = t, k, 1
                    elif d[k] < -1e-9:
                        t = -p[k] / d[k]
                        if t < best:
                            best, axis, side = t, k, 0
                # Passing through the listening sphere? The direct path is excluded.
                rel = ear - p
                along = rel[0] * d[0] + rel[1] * d[1] + rel[2] * d[2]
                if 0 < along < best and not first:
                    off = rel[0] ** 2 + rel[1] ** 2 + rel[2] ** 2 - along * along
                    if off < radius * radius:
                        path = dist + along
                        b = int(path / C / tmax * bins)
                        if b < bins:
                            right = 0.5 - 0.42 * d[0]  # arriving energy: from +x is the right ear
                            for k in range(7):
                                w = e[k] * np.exp(-AIR[k] * path)
                                grid[c, 0, k, b] += w * (1 - right)
                                grid[c, 1, k, b] += w * right
                first = False
                dist += best
                for k in range(3):
                    p[k] += d[k] * best
                p[axis] = size[axis] if side else 0.0
                f = axis * 2 + side
                alive = 0.0
                for k in range(7):
                    e[k] *= 1 - absorb[f, k]
                    alive += e[k]
                if alive < 1e-6:
                    break
                if np.random.random() < scatter:
                    # Lambert reflection off balconies, reveals, parked cars.
                    u, v = np.random.random(), 2 * np.pi * np.random.random()
                    r = np.sqrt(u)
                    q = np.zeros(3)
                    q[(axis + 1) % 3] = r * np.cos(v)
                    q[(axis + 2) % 3] = r * np.sin(v)
                    q[axis] = np.sqrt(1 - u) * (-1 if side else 1)
                    d = q
                else:
                    d[axis] = -d[axis]
    total = np.zeros((2, 7, bins))
    for c in range(chunks):
        total += grid[c]
    return total


def render(name: str, seed: int = 5) -> Array:
    s = SPACES[name]
    size, ear = np.array(s.size, float), np.array(s.ear, float)
    src = ear + np.array([0.35, 0.3, -min(1.2, ear[2] - 0.2)])  # the shoes, usually
    # Volume of the listening sphere sets the variance, not the level.
    radius = 0.22 * min(s.size) ** 0.5 + 0.25
    rays, bins = 480_000, int(s.seconds * 500)
    grid = _trace(size, np.array(s.faces), s.scatter, src, ear, radius, rays, s.seconds, bins, seed)
    energy = grid / rays * 4 / radius**2 * 2  # relative to the direct energy at 1 m: rays per steradian over the disc
    n = int(s.seconds * SR)
    # Ground bounce belongs to the source and the nearest walls to the engine. The room begins once the nearest closed
    # side wall has answered; anything earlier is rays skimming the floor.
    walls = [d for d, f in zip((ear[0], size[0] - ear[0], ear[1], size[1] - ear[1]), s.faces[:4], strict=True) if f[3] < 0.95]
    first = float(np.clip(2 * min(walls) / C, 0.010, 0.080))
    rng = np.random.default_rng(seed)
    t = (np.arange(n) / SR) / s.seconds * bins - 0.5
    out = np.zeros((n, 2))
    for ch in range(2):
        for k, f in enumerate(CENTRES):
            env = np.interp(t, np.arange(bins), energy[ch, k])
            env *= np.interp(np.arange(n) / SR, [first * 0.7, first], [0, 1])
            # Sparse at first, dense later: echo density grows with time squared.
            sparse = rng.standard_normal(n)
            carrier = signal.sosfilt(signal.butter(3, [f / 2**0.5, min(f * 2**0.5, SR * 0.48)] if k else [40, f * 2**0.5], "band", fs=SR, output="sos"), rng.standard_normal(n))
            carrier /= np.sqrt(np.mean(carrier**2))
            # Energy per bin becomes power per sample; bands share the direct sound's white spectrum by bandwidth.
            share = (min(f * 2**0.5, 24000) - f / 2**0.5) / 24000
            out[:, ch] += carrier * np.sqrt(np.maximum(env, 0) * bins / n * share)
    out[-n // 4 :] *= np.cos(np.linspace(0, np.pi / 2, n // 4))[:, None]
    return out


def octave(x: Array, f: float) -> Array:
    return signal.sosfilt(signal.butter(3, [f / 2**0.5, f * 2**0.5], "band", fs=SR, output="sos"), x)


def rt60(ir: Array, f: float = 1000.0) -> float:
    """Decay time from the slope between -5 and -25 dB of the backward-integrated energy."""
    x = octave(ir.sum(1), f)
    edc = 10 * np.log10(np.cumsum(x[::-1] ** 2)[::-1] / np.sum(x**2) + 1e-12)
    a, b = np.argmax(edc < -5), np.argmax(edc < -25)
    return (b - a) / SR * 3


def level(ir: Array, f: float = 1000.0) -> float:
    """Reverberant level in one octave, dB relative to the direct sound at 1 m."""
    click = np.zeros(SR)
    click[100] = 1
    return 10 * np.log10(sum(np.sum(octave(ir[:, c], f) ** 2) for c in (0, 1)) / 2 / np.sum(octave(click, f) ** 2))


def eyring(name: str) -> tuple[float, float]:
    """Textbook decay time and diffuse level for the same box, 1 kHz. Meaningful only for closed rooms."""
    s = SPACES[name]
    x, y, z = s.size
    areas = np.array([y * z, y * z, x * z, x * z, x * y, x * y])
    alpha = np.array([f[3] for f in s.faces]) @ areas / areas.sum()
    room = areas.sum() * alpha / (1 - alpha)
    return 0.161 * x * y * z / (-areas.sum() * np.log(1 - alpha) + 4 * AIR[3] * x * y * z), 10 * np.log10(16 * np.pi / room)


if __name__ == "__main__":
    for key in SPACES:
        ir = render(key)
        t, l = eyring(key)
        print(f"{key:9s} RT60 125 Hz {rt60(ir, 125):.2f} | 1 kHz {rt60(ir):.2f} (Eyring {t:.2f}) | 4 kHz {rt60(ir, 4000):.2f} s | level {level(ir):+.1f} dB (diffuse theory {l:+.1f})")
