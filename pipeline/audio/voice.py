"""The runner's voice, as far as it goes: effort, never words. A glottis blowing into a tube of the runner's own length.

The tract is a Kelly-Lochbaum waveguide whose cross-section moves while it sounds. The folds are a Liljencrants-Fant
pulse train with jitter, shimmer and, when pressed, the period doubling of a real strained voice. Air turbulence is
strongest while the folds are open. Traceurs mostly breathe out, so most of these are more air than voice.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numba import njit

from .dsp import Array, SR, fade, hp, secs, shape_noise, slow
from .foley import Rng, env


@dataclass(frozen=True)
class Body:
    tract: float  # metres from the folds to the lips
    pitch: float  # comfortable pitch, Hz
    folds: float  # how much brighter the source is than a low male voice


BODIES = {"m": Body(0.172, 112.0, 1.0), "f": Body(0.146, 205.0, 1.15)}


@njit(cache=True)
def _tract(source: Array, noise: Array, area: Array, steps: Array, place: Array, out: Array) -> None:
    """area: control frames x sections, linearly interpolated over the sample index. Two wave steps per sample."""
    frames, n = area.shape
    right, left = np.zeros(n), np.zeros(n)
    jr, jl = np.zeros(n + 1), np.zeros(n + 1)
    a = np.zeros(n)
    for t in range(len(source)):
        x = steps[t]
        i = min(int(x), frames - 2)
        w = x - i
        for k in range(n):
            a[k] = area[i, k] * (1 - w) + area[i + 1, k] * w
        s = 0.0
        for _ in range(2):
            jr[0] = left[0] * 0.72 + source[t]
            jl[n] = right[n - 1] * -0.86
            for k in range(1, n):
                r = (a[k - 1] - a[k]) / (a[k - 1] + a[k])
                w_ = r * (right[k - 1] + left[k])
                jr[k] = right[k - 1] - w_
                jl[k] = left[k] + w_
            # Turbulence is born where the passage is narrowest.
            q = int(place[t])
            jr[q] += noise[t] * 0.5
            jl[q] += noise[t] * 0.5
            for k in range(n):
                right[k] = jr[k] * 0.9985
                left[k] = jl[k + 1] * 0.9985
            s += right[n - 1]
        out[t] = s * 0.5


def folds(rng: Rng, pitch: Array, press: Array, rough: Array) -> tuple[Array, Array]:
    """Derivative of the glottal flow, and how far open the folds are. press 0 breathy to 1 pressed; rough 0 to 1."""
    n = len(pitch)
    out, opened = np.zeros(n), np.zeros(n)
    t, k = 0.0, 0
    while t < n:
        i = int(t)
        f = max(40.0, pitch[i] * (1 + rng.normal(0, 0.008 + 0.035 * rough[i])))
        if rough[i] > 0.35:  # period doubling: every other cycle is longer and weaker
            f *= 1.0 if k % 2 else 1 - 0.10 * rough[i]
        period = SR / f
        amp = (1 + rng.normal(0, 0.04 + 0.16 * rough[i])) * (1 - 0.45 * rough[i] * (k % 2))
        rd = 2.6 - 2.1 * press[i]
        ra, rk = (-1 + 4.8 * rd) / 100, (22.4 + 11.8 * rd) / 100
        rg = (rk / 4) * (0.5 + 1.2 * rk) / (0.11 * rd - ra * (0.5 + 1.2 * rk))
        tp = 1 / (2 * rg)
        te = min(0.95, tp * (1 + rk))
        m = int(period) + 1
        u = np.arange(m) / period
        grow = 3.4 * press[i] + 0.6
        rise = np.exp(grow * u) * np.sin(np.pi * u / tp)
        close = np.exp(grow * te) * np.sin(np.pi * te / tp)
        back = np.exp(-(u - te) / max(0.008, ra)) - np.exp(-(1 - te) / max(0.008, ra))
        pulse = np.where(u < te, rise / -close, -back)
        stop = min(n, i + m)
        out[i:stop] += amp * pulse[: stop - i]
        opened[i:stop] = np.maximum(opened[i:stop], np.clip(np.sin(np.pi * np.clip(u / te, 0, 1)), 0, 1)[: stop - i])
        t += period
        k += 1
    return out, opened


# Tract shapes as (position from folds 0..1, diameter in cm).
SHAPES = {
    "uh": [(0, 0.8), (0.08, 1.4), (0.3, 1.7), (0.55, 1.75), (0.8, 1.9), (1, 1.7)],
    "ah": [(0, 0.7), (0.08, 1.1), (0.25, 1.15), (0.5, 1.6), (0.75, 2.5), (0.92, 2.6), (1, 2.3)],
    "hh": [(0, 0.9), (0.1, 1.6), (0.3, 1.9), (0.6, 1.7), (0.85, 1.8), (1, 1.3)],
    "ff": [(0, 0.9), (0.1, 1.6), (0.4, 1.8), (0.7, 1.7), (0.9, 1.1), (0.97, 0.5), (1, 0.6)],
    "ng": [(0, 0.7), (0.08, 1.2), (0.3, 1.5), (0.5, 0.75), (0.62, 0.6), (0.8, 1.2), (1, 0.45)],
}


def utter(rng: Rng, who: str, dur: float, *, shapes: list[tuple[float, str]], air, voice, pitch, press, rough) -> Array:
    """Every control is a list of (seconds, value). air and voice are levels; pitch is relative to the runner's own."""
    b = BODIES[who]
    n = secs(dur)
    curve = lambda points: env(points, n)  # noqa: E731
    size = rng.uniform(0.985, 1.015)
    count = int(round(2 * SR * b.tract * size / 351))
    x = np.linspace(0, 1, count)
    area = np.array([np.interp(x, *zip(*SHAPES[name], strict=True)) for _, name in shapes]) ** 2
    area *= np.exp(rng.normal(0, 0.05, count))
    steps = np.interp(np.arange(n) / SR, [t for t, _ in shapes], np.arange(len(shapes)))
    if len(shapes) == 1:
        area = np.repeat(area, 2, 0)
        steps = np.zeros(n)
    f0 = b.pitch * curve(pitch) * (1 + 0.012 * slow(rng, n, 5))
    v, a = curve(voice), curve(air)
    flow, opened = folds(rng, f0, curve(press), curve(rough))
    hiss = shape_noise(rng, n, [(80, -14), (400, -3), (1500, 0), (5000, -3), (12000, -14)])
    lift = 0.35 + 0.65 * opened if v.max() > 0.02 else np.ones(n)
    noise = hiss * a**1.6 * (lift * np.minimum(1, v * 4) + (1 - np.minimum(1, v * 4)))
    # Glottal noise enters low in the throat, frication at the lips when they close.
    narrow = np.array([1 + np.argmin(area[min(int(round(s)), len(area) - 1), count // 3 :]) + count // 3 if shapes[min(int(round(s)), len(shapes) - 1)][1] == "ff" else 2 for s in steps[:: 480]])
    place = np.clip(np.repeat(narrow, 480)[:n], 1, count - 2).astype(np.float64)
    out = np.zeros(n)
    _tract(0.55 * b.folds * flow * v, 0.42 * noise, area, steps, place, out)
    # Radiation from the mouth is a gentle high-pass; the head shadows nothing, because this is one's own.
    return hp(out, 70, 1)


def jump(rng: Rng, who: str, hard: float) -> Array:
    """Air let go on the push. A trace of voice at most."""
    d = rng.uniform(0.17, 0.27)
    v = 0.0 if rng.random() < 0.6 else 0.10 + 0.2 * hard
    x = utter(rng, who, d, shapes=[(0, "hh"), (d * 0.5, "uh"), (d, rng.choice(["hh", "ff"]))], air=[(0, 0), (0.018, 1), (0.07, 0.75), (d, 0)],
              voice=[(0, 0), (0.015, v), (0.08, v * 0.5), (0.13, 0), (d, 0)], pitch=[(0, 1.02), (d, 0.78)], press=[(0, 0.3), (d, 0.1)], rough=[(0, 0.15), (d, 0.5)])
    return fade(x, 0.003, 0.04)


def land(rng: Rng, who: str, hard: float) -> Array:
    """The body folds and drives the air out. The folds are caught half shut, so harder landings have more voice in them."""
    d = rng.uniform(0.16, 0.24) + 0.10 * hard
    v = 0.12 + 0.75 * hard**1.3
    p = rng.uniform(0.86, 1.02)
    x = utter(rng, who, d, shapes=[(0, "uh"), (d * 0.4, "uh"), (d, "hh")], air=[(0, 0), (0.010, 0.75), (0.09, 0.62), (d, 0)],
              voice=[(0, 0), (0.008, v), (0.05, v * 0.8), (0.13, v * 0.22), (d, 0)], pitch=[(0, p * 1.12), (0.05, p), (d, p * 0.68)],
              press=[(0, 0.5 + 0.3 * hard), (d, 0.15)], rough=[(0, 0.25 + 0.3 * hard), (d, 0.8)])
    return fade(x, 0.002, 0.04)


def strain(rng: Rng, who: str, hard: float) -> Array:
    """Holding one's weight: the throat nearly shut, a creaking, uneven leak of voice, then the breath let go."""
    d = rng.uniform(0.55, 0.95)
    v = 0.22 + 0.25 * hard
    p = rng.uniform(0.82, 0.98)
    x = utter(rng, who, d, shapes=[(0, "ng"), (d * 0.7, "ng"), (d * 0.82, "uh"), (d, "hh")], air=[(0, 0), (0.05, 0.22), (d * 0.68, 0.2), (d * 0.76, 0.85), (d, 0)],
              voice=[(0, 0), (0.05, v), (d * 0.35, v * 0.75), (d * 0.62, v), (d * 0.74, v * 0.4), (d * 0.82, 0), (d, 0)], pitch=[(0, p * 0.9), (d * 0.6, p * 1.12), (d, p * 0.75)],
              press=[(0, 0.95), (d * 0.7, 0.9), (d, 0.2)], rough=[(0, 0.95), (d * 0.4, 0.6), (d * 0.7, 0.9), (d, 0.5)])
    return fade(x, 0.012, 0.06)


def pain(rng: Rng, who: str, hard: float) -> Array:
    """Surprised out of the runner, short, bitten off."""
    d = rng.uniform(0.22, 0.34) + 0.12 * hard
    p = rng.uniform(1.25, 1.5) + 0.35 * hard
    x = utter(rng, who, d, shapes=[(0, "uh"), (0.06, "ah"), (d * 0.6, "ah"), (d, "uh")], air=[(0, 0), (0.012, 0.6), (d * 0.6, 0.45), (d, 0)],
              voice=[(0, 0), (0.012, 0.9), (d * 0.45, 0.85), (d * 0.75, 0.3), (d, 0)], pitch=[(0, p * 0.85), (0.05, p), (d * 0.5, p * 0.88), (d, p * 0.58)],
              press=[(0, 0.8), (d * 0.5, 0.7), (d, 0.25)], rough=[(0, 0.3 + 0.4 * hard), (d * 0.5, 0.45), (d, 0.9)])
    return fade(x, 0.002, 0.03)


def recover(rng: Rng, who: str, hard: float) -> Array:
    """After it: a caught breath in, a hold, a long uneven breath out."""
    d = 1.5 + 0.5 * hard
    i = 0.42
    x = utter(rng, who, d, shapes=[(0, "hh"), (i, "hh"), (i + 0.15, "uh"), (d, "hh")], air=[(0, 0), (0.05, 0.55), (i * 0.8, 0.8), (i, 0), (i + 0.12, 0), (i + 0.17, 0.85), (d * 0.6, 0.45), (d, 0)],
              voice=[(0, 0), (i + 0.12, 0), (i + 0.17, 0.05 + 0.08 * hard), (i + 0.4, 0.02), (i + 0.6, 0), (d, 0)], pitch=[(0, 0.9), (d, 0.72)], press=[(0, 0.1), (d, 0.1)], rough=[(0, 0.4), (d, 0.8)])
    n = len(x)
    shiver = 1 + np.interp(np.arange(n) / SR, [0, i, i + 0.2, d], [0, 0, 0.28, 0.1]) * slow(rng, n, 7)
    return fade(x * shiver, 0.02, 0.15)


KINDS = {"jump": jump, "land": land, "strain": strain, "pain": pain, "recover": recover}
