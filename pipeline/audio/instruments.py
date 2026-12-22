"""The few close, physical sources the score is played on. Each function models the object, not a genre preset."""

from __future__ import annotations

import json

import numpy as np

from . import score, voice
from .dsp import Array, SR, add, bp, fade, grains, hertz_pulse, hp, lp, modal, peak, secs, shape_noise, silence, slow
from .foley import Rng, env, ramp


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def string(rng: Rng, f0: float, dur: float, force: float, *, strike: float, stiff: float, decay: float, damp: float, detune: float = 0.6) -> Array:
    """Two slightly mistuned stiff strings hit by felt. `damp` shortens high partials, `strike` is the hammer's position."""
    n = secs(dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    count = int(min(60, 14000 / f0))
    k = np.arange(1, count + 1)
    f = f0 * k * np.sqrt(1 + stiff * k**2)
    # Felt is a soft spring: harder playing shortens contact, so brightness rises with force.
    corner = (900 + 3400 * force**1.5) * (f0 / 220) ** 0.25
    amp = np.abs(np.sin(np.pi * k * strike)) / k**0.55 / (1 + (f / corner) ** 2.2)
    tau = decay * (f0 / 220) ** -0.45 / (1 + damp * (f / 1000) ** 1.1)
    for s in (0, 1):
        cents = 2 ** (rng.normal(0, detune) / 1200)
        for j in range(count):
            # Prompt sound decays fast through the bridge, aftersound slowly.
            e = 0.78 * np.exp(-t / (0.32 * tau[j])) + 0.22 * np.exp(-t / tau[j])
            out += amp[j] * rng.uniform(0.75, 1.1) * e * np.sin(2 * np.pi * f[j] * cents * t + rng.uniform(0, 0.6) + s)
    return out


def case(rng: Rng, force: float) -> Array:
    """The knock of key, hammer and soundboard: what tells you the microphone is inside the piano."""
    x = modal(hertz_pulse(0.0035), 0.35, np.array([92, 148, 231, 372, 590, 910]) * rng.uniform(0.97, 1.03, 6), [0.06, 0.05, 0.035, 0.02, 0.012, 0.008], [1, 0.9, 0.8, 0.6, 0.4, 0.25])
    return x * (0.25 + 0.5 * force)


def piano(rng: Rng, midi: int, need: float) -> Array:
    """Upright with a felt strip half engaged: intimate, short of brilliance."""
    f0 = hz(midi)
    dur = min(4.6, max(2.2, need * 1.25))
    x = string(rng, f0, dur, 0.5, strike=0.121, stiff=0.00032 * (f0 / 262) ** 1.2, decay=2.4, damp=0.55)
    x /= np.max(np.abs(x))
    add(x, case(rng, 0.5), 0, 0.42)
    x[: secs(0.03)] += 0.012 * hp(rng.standard_normal(secs(0.03)), 1500) * np.linspace(1, 0, secs(0.03))
    return fade(x, 0.0008, 0.5)


def bolt(rng: Rng, midi: int, need: float) -> Array:
    """A steel bolt wedged between the strings: the pitch survives inside a small gong, and the thread buzzes."""
    f0 = hz(midi)
    dur = min(3.4, max(1.5, need * 1.6))
    x = 0.8 * string(rng, f0, dur, 0.62, strike=0.115, stiff=0.0011, decay=1.05, damp=1.1, detune=3)
    n = len(x)
    # The added mass splits the string into segments that no longer divide evenly.
    gong = f0 * np.array([1.0, 1.47, 2.09, 2.56, 3.39, 4.08, 5.43, 6.71]) * rng.uniform(0.992, 1.008, 8)
    x = x / np.max(np.abs(x)) + 0.55 * modal(hertz_pulse(0.0016), dur, gong, 0.75 * (gong / 200) ** -0.5, [0.8, 0.7, 1.0, 0.7, 0.6, 0.45, 0.3, 0.2])
    # Thread chatter: contact opens and closes once per vibration while the amplitude is large.
    t = np.arange(n) / SR
    gate = np.clip(np.sin(2 * np.pi * f0 * t) - 0.55, 0, None) * np.exp(-t / 0.16)
    x += 0.75 * bp(rng.standard_normal(n) * gate, 1400, 6500)
    add(x, case(rng, 0.7), 0, 0.5)
    return fade(x, 0.0005, 0.35)


def rubber(rng: Rng, midi: int, need: float) -> Array:
    """Rubber on the string: a dry, wooden note that is over at once."""
    f0 = hz(midi)
    x = string(rng, f0, 0.55, 0.5, strike=0.14, stiff=0.0006, decay=0.16, damp=0.5, detune=2)
    x /= np.max(np.abs(x))
    add(x, case(rng, 0.8), 0, 0.7)
    return fade(x, 0.0005, 0.1)


def reed(rng: Rng, midi: int, need: float) -> Array:
    """A free reed blown by lungs: air first, then the tongue catches, sagging sharp as pressure falls. Odd-heavy and breathy."""
    f0 = hz(midi)
    dur = min(9.0, max(3.0, need + 1.2))
    n = secs(dur)
    t = np.arange(n) / SR
    rise = rng.uniform(0.35, 0.6)
    press = env([(0, 0), (rise * 0.5, 0.35), (rise * 1.7, 1.0), (dur * 0.45, 0.74), (dur * 0.75, 0.44), (dur, 0)], n) * (1 + 0.05 * slow(rng, n, 3))
    speak = np.clip((press - 0.22) / 0.5, 0, 1) ** 1.3  # below threshold only air moves
    cents = -22 * (1 - speak) + 5 * slow(rng, n, 1.1) + 3 * np.sin(2 * np.pi * 4.6 * t) * np.clip(t / 2 - 0.5, 0, 1)
    ph = np.cumsum(f0 * 2 ** (cents / 1200)) / SR
    tone = np.zeros(n)
    for k in range(1, int(min(26, 7500 / f0)) + 1):
        level = (1.0 if k % 2 else 0.42) / k**0.95
        # Upper partials arrive late and leave early.
        tone += level * np.sin(2 * np.pi * k * ph + 0.3 * k) * np.clip(press, 0, None) ** (0.5 + 0.13 * k)
    air = shape_noise(rng, n, [(150, -22), (500, -6), (1400, 0), (3500, -5), (9000, -17), (18000, -40)])
    chop = 0.55 + 0.45 * np.clip(np.sin(2 * np.pi * ph), 0, None)
    x = speak * tone / 1.5 + 0.13 * air * press * (1 - 0.55 * speak * (1 - chop))
    for f, q, g in ((480, 2, 5), (1150, 3, 4), (2600, 3, -3)):
        x = peak(x, f, q, g)
    return fade(lp(x, 6500, 1), 0.02, 0.4)


def bowed(rng: Rng, midi: int, need: float) -> Array:
    """A steel bar under a bow. Energy enters slowly, the free-bar partials bloom one after another, hair rasps throughout."""
    f0 = hz(midi)
    dur = min(10.0, need + 2.4)
    n = secs(dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    hold = need * 0.72
    for k, (ratio, level) in enumerate(((1.0, 1.0), (2.756, 0.32), (4.0, 0.16), (5.404, 0.14), (8.93, 0.05))):
        f = f0 * ratio
        if f > 15000:
            continue
        start = 0.12 * k
        grow = 1 - np.exp(-np.clip(t - start, 0, None) / (0.55 + 0.25 * k))
        die = np.where(t > hold, np.exp(-(t - hold) / (1.5 / (1 + 0.8 * k))), 1)
        wander = 1 + 0.0007 * slow(rng, n, 1.4)
        beat = 1 + 0.22 * np.sin(2 * np.pi * rng.uniform(0.5, 1.6) * t + rng.uniform(0, 6)) + 0.10 * slow(rng, n, 7)
        out += level * grow * die * beat * np.sin(2 * np.pi * np.cumsum(f * wander) / SR)
    rasp = bp(rng.standard_normal(n), min(f0 * 1.8, 9000), 13000) * (0.5 + 0.5 * np.abs(slow(rng, n, 45)))
    out += 0.030 * rasp * (1 - np.exp(-t / 0.3)) * np.where(t > hold, np.exp(-(t - hold) / 0.08), 1)
    return fade(out, 0.05, 0.6)


def sub(rng: Rng, midi: int, need: float) -> Array:
    """The pulse in the chest. A membrane more than a synthesiser: pitch falls as it relaxes."""
    f0 = hz(midi)
    n = secs(0.95)
    t = np.arange(n) / SR
    ph = 2 * np.pi * np.cumsum(f0 * (1 + 0.55 * np.exp(-t / 0.018))) / SR
    x = np.sin(ph) * (1 - np.exp(-t / 0.003)) * (0.6 * np.exp(-t / 0.13) + 0.4 * np.exp(-t / 0.34))
    return fade(np.tanh(1.7 * x) + 0.05 * lp(rng.standard_normal(n), 900) * np.exp(-t / 0.006), 0.001, 0.2)


# --- Body percussion: played on a person ----------------------------------------


def chest(rng: Rng) -> Array:
    x = modal(hertz_pulse(0.010, 0.35), 0.5, np.array([74, 118, 176, 262, 410]) * rng.uniform(0.96, 1.04), [0.07, 0.05, 0.028, 0.016, 0.009], [1, 0.9, 0.6, 0.35, 0.2])
    return add(x, bp(rng.standard_normal(700), 300, 2600) * np.exp(-np.arange(700) / 160), 0, 0.035)


def thigh(rng: Rng) -> Array:
    x = modal(hertz_pulse(0.0042, 0.35), 0.3, np.array([165, 310, 560, 980, 1750, 2900]) * rng.uniform(0.93, 1.07, 6), [0.02, 0.014, 0.008, 0.005, 0.003, 0.0018], [0.8, 1, 0.9, 0.7, 0.5, 0.3])
    return x + 0.10 * bp(rng.standard_normal(len(x)), 1200, 7000) * np.exp(-np.arange(len(x)) / 170)


def clap(rng: Rng) -> Array:
    """Cupped hands: a small Helmholtz cavity, never perfectly together."""
    out = silence(0.3)
    cavity = rng.uniform(820, 1080)
    for at in (0, rng.uniform(0.001, 0.004)):
        add(out, modal(hertz_pulse(0.0011), 0.2, [cavity, cavity * 1.9, 2900, 4600], [0.006, 0.004, 0.003, 0.002], [1, 0.7, 0.6, 0.4]), at)
        add(out, hp(rng.standard_normal(900), 900) * np.exp(-np.arange(900) / 130), at, 0.28)
    return out


def finger(rng: Rng) -> Array:
    x = modal(hertz_pulse(0.0012), 0.08, np.array([1350, 2300, 3700]) * rng.uniform(0.9, 1.1, 3), [0.005, 0.003, 0.002], [1, 0.8, 0.5])
    return x + 0.08 * grains(rng, 0.08, ramp([(0, 1), (0.02, 0)], 0.08) * 2500, (0.0002, 0.0007), 2.5)


def stomp(rng: Rng) -> Array:
    x = modal(hertz_pulse(0.007, 0.35), 0.45, np.array([58, 96, 150, 238, 380, 620]) * rng.uniform(0.97, 1.03), [0.09, 0.06, 0.035, 0.02, 0.012, 0.007], [1, 1, 0.7, 0.5, 0.35, 0.2])
    return add(x, bp(rng.standard_normal(1500), 250, 3200) * np.exp(-np.arange(1500) / 260), 0, 0.05)


def hah(rng: Rng) -> Array:
    return voice.jump(rng, "m", 0.2)


PITCHED = {"piano": piano, "bolt": bolt, "rubber": rubber, "reed": reed, "bowed": bowed, "sub": sub}
LEVEL = {"piano": -19.0, "bolt": -19.0, "rubber": -20.0, "reed": -21.0, "bowed": -25.0, "sub": -15.0}
HANDS = {"chest": (chest, -17.0), "thigh": (thigh, -20.0), "clap": (clap, -21.0), "finger": (finger, -27.0), "stomp": (stomp, -17.0), "hah": (hah, -26.0)}


def render(rng: Rng, instrument: str, midi: int, need: float) -> Array:
    return PITCHED[instrument](rng, midi, need)


def jobs():
    out = [("score", f"note.{i}.{p}", render, (i, p, need), LEVEL[i], False) for (i, p), need in sorted(score.used().items()) if i in PITCHED]
    for name, (fn, level) in HANDS.items():
        out += [("score", f"note.{name}", fn, (), level, False)] * 5
    return out


def write_score(path) -> None:
    path.write_text(json.dumps(score.export(), separators=(",", ":")))
