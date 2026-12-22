"""The runner's own breath and heart. The runner does not speak."""

from __future__ import annotations

import numpy as np

from .dsp import Array, SR, add, bp, fade, grains, hertz_pulse, lp, modal, peak, secs, shape_noise, silence, slow
from .foley import Rng, env, ramp

# Open-mouth tract resonances (Hz). Inhaling narrows the back of the tongue and lifts the second formant.
OUT_TRACT = [(690, 3.0, 13), (1320, 4.5, 12), (2500, 6.0, 10), (3500, 6.0, 7)]
IN_TRACT = [(560, 3.0, 8), (1780, 4.5, 14), (2850, 6.0, 12), (4300, 6.0, 9)]


def turbulence(rng: Rng, flow: Array, tract, shift: float, slope: float) -> Array:
    """Jet noise at the glottis and lips. Its level grows with about the cube of the flow, its brightness with the flow."""
    n = len(flow)
    noise = shape_noise(rng, n, [(60, -6), (180, 0), (450, 0), (1200, -6), (3000, slope * 0.7), (8000, slope * 1.5), (16000, slope * 2.6)])
    noise = noise * (1 + 0.18 * slow(rng, n, 55) + 0.12 * slow(rng, n, 9))
    dark = lp(noise, 1700, 1)
    mix = np.clip(flow, 0, 1) ** 0.8
    x = noise * mix + dark * (1 - mix)
    for f, q, g in tract:
        x = peak(x, f * shift, q, g)
    return x * np.clip(flow, 0, 1.3) ** 2.4


def breath(rng: Rng, kind: str, effort: float) -> Array:
    """kind 'in' or 'out'. effort 0 resting to 1 after a long sprint: shorter, faster flow, wetter and harder."""
    base = (1.35 - 0.93 * effort) if kind == "in" else (1.75 - 1.18 * effort)
    dur = base * rng.uniform(0.9, 1.12)
    n = secs(dur)
    shift = 1.03 * rng.uniform(0.96, 1.05)
    if kind == "in":
        flow = env([(0, 0), (dur * 0.22, 0.6), (dur * 0.62, 1), (dur * 0.86, 0.8), (dur * 0.95, 0.12), (dur, 0)], n)
        x = turbulence(rng, flow * (0.72 + 0.4 * effort), IN_TRACT, shift, -15 + 4 * effort)
    else:
        a = 0.10 - 0.055 * effort
        flow = env([(0, 0), (a, 1), (dur * 0.35, 0.72 + 0.1 * effort), (dur * 0.75, 0.33), (dur, 0)], n)
        x = turbulence(rng, flow * (0.72 + 0.4 * effort), OUT_TRACT, shift, -19 + 5 * effort)
        # A little of the throat: moist crackle, and a hint of unphonated chest pressure when working hard.
        x += 0.05 * effort * grains(rng, n / SR, ramp([(0, 0), (0.1, 1), (dur * 0.6, 0.3), (dur, 0)], dur) * 130, (0.0003, 0.001), 2.5)[:n]
        x += 0.35 * effort * bp(rng.standard_normal(n), 90, 260) * flow**2
    # Lung volume and flow both sway a little from breath to breath.
    return fade(x * (1 + 0.1 * slow(rng, n, 4)), 0.004, 0.03)


def effort(rng: Rng, hard: float) -> Array:
    """Air knocked out of the chest by a landing or a hard push: a short closed-throat release, no voice."""
    dur = rng.uniform(0.16, 0.24) + 0.08 * hard
    n = secs(dur)
    flow = env([(0, 0), (0.012, 1), (0.05, 0.75), (dur * 0.6, 0.3), (dur, 0)], n)
    x = turbulence(rng, flow * (0.9 + 0.2 * hard), OUT_TRACT, rng.uniform(0.92, 1.0), -12)
    chest = modal(hertz_pulse(0.012), dur, [118 * rng.uniform(0.9, 1.1), 240, 470], [0.045, 0.03, 0.018], [1, 0.5, 0.25])
    return fade(x + 0.8 * hard * chest, 0.002, 0.03)


def gasp(rng: Rng) -> Array:
    """Sharp inhale: something passed the head, or the ground was further down than expected."""
    dur = rng.uniform(0.22, 0.32)
    n = secs(dur)
    flow = env([(0, 0), (0.03, 0.7), (dur * 0.6, 1.1), (dur * 0.85, 0.7), (dur * 0.93, 0.05), (dur, 0)], n)
    return fade(turbulence(rng, flow, IN_TRACT, rng.uniform(1.0, 1.08), -5), 0.003, 0.012)


def heart(rng: Rng, hard: float) -> Array:
    """S1 and S2 as heard inside one's own head: valve closure low-passed by tissue."""
    out = silence(0.46)
    k = rng.uniform(0.95, 1.05)
    s1 = modal(hertz_pulse(0.022 - 0.006 * hard, 0.4), 0.25, [38 * k, 57 * k, 88 * k, 130 * k], [0.035, 0.030, 0.018, 0.010], [1, 0.9, 0.5, 0.2 + 0.3 * hard])
    s2 = modal(hertz_pulse(0.015, 0.4), 0.18, [52 * k, 78 * k, 120 * k, 165 * k], [0.022, 0.018, 0.012, 0.008], [0.7, 0.8, 0.5, 0.25])
    add(out, s1, 0.0)
    add(out, s2, 0.29 - 0.10 * hard, 0.62)
    return fade(lp(out, 420), 0.004, 0.03)
