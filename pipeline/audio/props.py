"""Sounds the cinematics ask for: phones nobody answers, things handled close and dry, coaches, the helicopter's inside."""

from __future__ import annotations

import numpy as np
from scipy.signal import fftconvolve

from .dsp import ALU_RHO, Array, SR, add, bp, fade, grains, hertz_pulse, hp, lp, modal, plate_modes, sat, seamless, secs, shape_noise, silence, slow
from .foley import Rng, env, ramp, spread
from .rirs import C, render
from .world import clack, squeal, widen

# --- The failure ending -------------------------------------------------------------------------------------------


def ringer(rng: Rng, kind: int) -> Array:
    """Two seconds of one phone ringing, as its own small loudspeaker or bell gives it."""
    n = secs(2.0)
    t = np.arange(n) / SR
    if kind == 0:  # electronic warble
        f, rate = rng.uniform(850, 1250), rng.uniform(14, 24)
        ph = 2 * np.pi * np.cumsum(np.where((t * rate) % 1 < 0.5, f, f * rng.choice([1.2, 1.25, 1.335]))) / SR
        return bp(np.tanh(2.2 * np.sin(ph)), 600, 5200)
    if kind == 1:  # a real bell with a clapper between two gongs
        out = np.zeros(n)
        f = rng.uniform(950, 1500)
        for k, at in enumerate(np.arange(0, 1.9, 1 / rng.uniform(21, 27))):
            g = f * (1.0 if k % 2 else 1.19) * np.array([1, 2.41, 3.9, 5.6])
            add(out, modal(hertz_pulse(0.0002), 0.22, g, [0.16, 0.10, 0.06, 0.03], [1, 0.7, 0.45, 0.25]), at, rng.uniform(0.8, 1))
        return out / 3
    if kind == 2:  # trill
        f = rng.uniform(1900, 2900)
        return np.sin(2 * np.pi * f * t + 1.5 * np.sin(2 * np.pi * 27 * t)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * rng.uniform(9, 15) * t)))
    if kind == 3:  # four soft notes, over and over
        out, base = np.zeros(n), rng.uniform(480, 720)
        for k, at in enumerate(np.arange(0, 1.9, 0.17)):
            add(out, modal(hertz_pulse(0.0008), 0.5, base * np.array([1, 1.5, 1.25, 2.0])[k % 4] * np.array([1, 3.98]), [0.16, 0.04], [1, 0.4]), at)
        return bp(out, 380, 6000)
    # silent mode on a wooden table
    motor = np.tanh(3 * np.sin(2 * np.pi * rng.uniform(150, 185) * t)) * (0.7 + 0.3 * np.abs(slow(rng, n, 30)))
    return modal(motor * 0.02, 2.0, [170, 340, 690, 1210], [0.02, 0.012, 0.006, 0.004], [1, 0.8, 0.6, 0.4]) + 0.05 * grains(rng, 2.0, np.full(4, 700.0), (0.0002, 0.0008), 2)


def phones(rng: Rng, dur: float = 7.0) -> Array:
    """One phone in one flat, then the next flat, then hundreds. Ends inside a ring: there is no fade, and there must not be."""
    n = secs(dur)
    out = np.zeros((n + SR, 2))
    bank = [ringer(rng, k % 5) for k in range(25)]
    count = 330
    # Three that can be told apart, then the street, then the city.
    start = np.concatenate([[0.12, 1.55, 2.35], np.sort(2.8 + 3.7 * rng.beta(2.6, 1.1, count - 3))])
    metres = np.concatenate([[5, 9, 13], np.exp(rng.uniform(np.log(12), np.log(60), count - 3) + 1.35 * np.linspace(0, 1, count - 3))])
    for i in range(count):
        ring = bank[int(rng.integers(25))] if i > 2 else bank[(1, 0, 3)[i]]
        rate = rng.uniform(0.86, 1.18)
        ring = np.interp(np.arange(0, len(ring) - 1, rate), np.arange(len(ring)), ring)
        on, off = ((1.0, 1.1), (0.75, 0.5), (1.6, 1.4), (0.4, 0.22))[int(rng.integers(4))] if i > 2 else ((1.05, 1.2), (0.8, 0.55), (1.3, 0.9))[i]
        # The nearest dozen are caught mid-ring by the cut.
        t = start[i]
        if i < 12:
            t += (dur - 0.5 * on - t) % (on + off)
        track = np.zeros(n)
        while t < dur:
            add(track, fade(ring[: secs(on)], 0.002, 0.004), t + metres[i] / C)
            t += on + off
        # Through a closed window or an open one, then through the air.
        x = lp(track, min(9000, (rng.uniform(1500, 6500)) * (30 / max(30, metres[i])) ** 0.5), 1) / metres[i] ** 0.85
        side = rng.uniform(-1, 1) if i > 2 else (-0.35, 0.55, -0.7)[i]
        lag = int(abs(side) * 0.00062 * SR)
        near, far = x, np.pad(lp(x, 7000 - 5200 * abs(side), 1), (lag, 0))[:n] * (1 - 0.4 * abs(side))
        out[:n, 0] += near if side < 0 else far
        out[:n, 1] += far if side < 0 else near
    space = render("street")
    wet = np.stack([fftconvolve(out[:, c], space[:, c])[: len(out)] for c in (0, 1)], 1)
    x = (out + 2.2 * wet)[:n]
    return 0.75 * x / np.abs(x).max()


# --- Handled close and dry ----------------------------------------------------------------------------------------

CAN = np.array([2850.0, 4420.0, 6350.0, 8900.0, 11900.0])


def can_film(rng: Rng) -> Array:
    """A roll of film dropped into an aluminium can: plastic on thin metal, three bounces, the can damped by fingers."""
    out = silence(0.5)
    for at, g in ((0.01, 1.0), (0.062, 0.5), (0.093, 0.26), (0.112, 0.12)):
        add(out, modal(hertz_pulse(0.0004), 0.2, CAN * rng.uniform(0.97, 1.03), [0.022, 0.017, 0.011, 0.007, 0.004], rng.uniform(0.4, 1, 5)), at, 0.6 * g)
        add(out, modal(hertz_pulse(0.0011), 0.1, [620, 1150, 1900], [0.008, 0.005, 0.003], [1, 0.8, 0.5]), at, 0.8 * g)
    return fade(out, 0.001, 0.05)


def can_lid(rng: Rng) -> Array:
    """The lid pressed on: rim scraping round, then a small pop as the air gives way."""
    out = silence(0.42)
    n = len(out)
    out += 0.10 * bp(rng.standard_normal(n), 2200, 9000) * env([(0, 0), (0.05, 0.7), (0.15, 1), (0.17, 0), (0.42, 0)], n) * np.abs(slow(rng, n, 90))
    add(out, modal(hertz_pulse(0.0012), 0.2, np.append(CAN * 0.93, 760), [0.012, 0.009, 0.006, 0.004, 0.003, 0.010], [0.7, 0.6, 0.4, 0.3, 0.2, 1.2]), 0.165, 1.0)
    add(out, modal(hertz_pulse(0.0005), 0.1, CAN, 0.006, 0.5), 0.205, 0.35)
    return fade(out, 0.002, 0.05)


def can_turn(rng: Rng) -> Array:
    """The can turned over in the fingers, film shifting inside."""
    out = silence(1.1)
    n = len(out)
    out += 0.05 * bp(rng.standard_normal(n), 900, 6500) * env([(0, 0), (0.2, 1), (0.6, 0.5), (0.8, 1), (1.05, 0), (1.1, 0)], n) * np.abs(slow(rng, n, 28)) ** 1.5
    for at in np.sort(rng.uniform(0.15, 0.95, 7)):
        add(out, modal(hertz_pulse(0.0006), 0.1, CAN * rng.uniform(0.95, 1.05), 0.007, rng.uniform(0.2, 1, 5)), at, rng.uniform(0.06, 0.3))
        add(out, modal(hertz_pulse(0.0014), 0.08, [540, 1020], [0.007, 0.004], [1, 0.6]), at, rng.uniform(0.1, 0.35))
    return fade(out, 0.01, 0.08)


def zipper(rng: Rng) -> Array:
    """Each tooth is a click; the hand accelerates, so the clicks become a rising note, and stop dead."""
    out = silence(0.75)
    t = 0.03
    while t < 0.56:
        u = (t - 0.03) / 0.53
        rate = 150 + 520 * np.sin(np.pi * min(1, u * 0.62 + 0.05)) ** 1.3
        add(out, modal(hertz_pulse(0.00022), 0.02, np.array([2300, 3900, 6100, 8800]) * rng.uniform(0.95, 1.05), 0.0011, [0.7, 1, 0.8, 0.5]), t, rng.uniform(0.55, 1))
        t += rng.uniform(0.93, 1.07) / rate
    n = len(out)
    out += 0.05 * bp(rng.standard_normal(n), 400, 3000) * env([(0, 0), (0.05, 1), (0.5, 1), (0.57, 0), (0.75, 0)], n)
    return fade(add(out, clack(rng, 0.8, 0.003), 0.565, 0.6), 0.002, 0.05)


def rolling(rng: Rng, n: int, speed: Array, band: tuple[float, float], bumps: float) -> Array:
    """Rollers in a track: rumble that rises with speed, and the joints and dents they pass."""
    x = bp(rng.standard_normal(n), *band) * speed**1.3 * (0.7 + 0.5 * np.abs(slow(rng, n, 22)))
    hits = grains(rng, n / SR, np.interp(np.linspace(0, n - 1, 200), np.arange(n), speed) * bumps, (0.0004, 0.002), 2.2)[:n]
    return 0.35 * x + 0.10 * hits


def drawer(rng: Rng) -> Array:
    """A steel plan drawer on worn runners, full of paper, to its stop."""
    out = silence(1.35)
    n = len(out)
    out += rolling(rng, n, env([(0, 0), (0.12, 0.6), (0.5, 1), (0.8, 0.7), (0.84, 0), (1.35, 0)], n), (140, 1900), 150)
    plate = plate_modes(0.8, 0.45, 0.001, 2.05e11, 7850, 90)
    add(out, clack(rng, 0.7, 0.006), 0.02, 0.35)
    add(out, modal(hertz_pulse(0.0022), 0.5, *spread(plate, 0.05, 0.7, rng)), 0.84, 0.55)
    add(out, modal(hertz_pulse(0.008), 0.3, [88, 160, 290], [0.04, 0.028, 0.015], [1, 0.8, 0.5]), 0.84, 0.6)
    return fade(sat(out, 1.2), 0.003, 0.15)


def push_bar(rng: Rng) -> Array:
    """Panic hardware: the bar travels, the rods drop, the latch lets go. The door itself has not moved yet."""
    out = silence(0.55)
    add(out, clack(rng, 0.7, 0.012), 0.01, 0.4)
    add(out, clack(rng, 0.9, 0.016), 0.075, 1.0)
    add(out, modal(hertz_pulse(0.0012), 0.4, [310, 540, 905, 1420, 2260], [0.07, 0.05, 0.035, 0.02, 0.012], [0.7, 1, 0.8, 0.6, 0.4]), 0.078, 0.5)
    add(out, clack(rng, 0.6, 0.008), 0.15, 0.4)
    return fade(out, 0.001, 0.1)


def door_wind(rng: Rng) -> Array:
    """The fire door taken by the wind: hinges, air through the widening gap, and a soft stop."""
    out = silence(3.0)
    n = len(out)
    gap = env([(0, 0), (0.4, 0.3), (1.6, 1), (3, 0.75)], n)
    air = shape_noise(rng, n, [(60, -6), (200, 0), (700, -5), (2500, -16), (8000, -32)]) * (1 + 0.35 * slow(rng, n, 2.5))
    out += 0.10 * air * gap
    for at, f in ((0.15, 310), (0.62, 270), (1.1, 345)):
        out += 0.10 * squeal(rng, rng.uniform(0.25, 0.42), f, n, at)
    add(out, modal(hertz_pulse(0.010), 0.8, [54, 92, 150, 260], [0.09, 0.06, 0.04, 0.02], [1, 0.9, 0.6, 0.3]), 1.72, 0.8)
    add(out, modal(hertz_pulse(0.004), 0.6, *spread(plate_modes(0.9, 2.1, 0.0015, 2.05e11, 7850, 60), 0.05, 0.75, rng)), 1.72, 0.10)
    return fade(out, 0.02, 0.6)


# --- Extraction and the coaches -----------------------------------------------------------------------------------


def door_heli(rng: Rng) -> Array:
    """A cabin door sliding shut: rollers, the seal taking up, the handle. The seal closes at 0.62 s."""
    out = silence(1.2)
    n = len(out)
    out += 1.3 * rolling(rng, n, env([(0, 0), (0.1, 0.5), (0.5, 1), (0.61, 0.9), (0.62, 0), (1.2, 0)], n), (110, 1500), 90)
    add(out, modal(hertz_pulse(0.007), 0.5, [66, 118, 205, 370, 640], [0.06, 0.045, 0.03, 0.015, 0.008], [1, 0.9, 0.7, 0.4, 0.25]), 0.62, 1.1)
    add(out, modal(hertz_pulse(0.0015), 0.4, *spread(plate_modes(1.2, 1.1, 0.0012, 7.0e10, ALU_RHO, 60), 0.03, 0.7, rng)), 0.62, 0.35)
    add(out, clack(rng, 0.8, 0.010), 0.80, 0.5)
    add(out, clack(rng, 0.7, 0.012), 0.87, 0.4)
    return fade(sat(out, 1.2), 0.003, 0.15)


def cabin(rng: Rng, dur: float = 9.0) -> Array:
    """Inside, with the door shut: the blade rate felt through the frame, gearbox, and air from the vents."""
    n = secs(dur + 1)
    t = np.arange(n) / SR
    blade = np.exp(-3 * (1 - np.cos(2 * np.pi * 25.52 * t)))
    make = lambda r: shape_noise(r, n, [(30, -4), (90, 0), (240, -5), (700, -14), (2000, -22), (5000, -30), (12000, -45)]) * (0.65 + 0.55 * blade) * (1 + 0.08 * slow(r, n, 1))  # noqa: E731
    x = widen(rng, make(rng), make, 180)
    gear = sum(a * np.sin(2 * np.pi * f * t + f) for f, a in ((51.04, 0.5), (76.6, 0.25), (612, 0.045), (1224, 0.03), (1890, 0.02)))
    return seamless(x + (0.7 * (blade - blade.mean()) + gear)[:, None], 1.0)


def diesel(rng: Rng, n: int) -> Array:
    """A six-cylinder coach engine at idle. No two cylinders fire alike, which is the lope one hears."""
    out = np.zeros(n)
    rate = rng.uniform(560, 670) / 60 * 3
    weight = rng.uniform(0.7, 1.25, 6)
    at = rng.uniform(0, 0.05)
    k = 0
    while at < n / SR:
        out[min(n - 1, int(at * SR))] += weight[k % 6] * rng.uniform(0.9, 1.1)
        at += rng.normal(1, 0.018) / rate
        k += 1
    block = modal(hertz_pulse(0.004), 0.16, np.array([58, 94, 162, 305, 590]) * rng.uniform(0.92, 1.08), [0.03, 0.026, 0.016, 0.008, 0.004], [1, 0.9, 0.6, 0.35, 0.2])
    knock = bp(rng.standard_normal(600), 900, 3200) * np.exp(-np.arange(600) / 110) * 0.05
    return fftconvolve(out, add(block, knock, 0.001))[:n]


def coaches(rng: Rng, dur: float = 9.0) -> Array:
    """Twenty-six coaches idling in a line, heard from above: a floor of sound that beats slowly and never quite repeats."""
    n = secs(dur + 1.5)
    out = sum(np.roll(lp(diesel(rng, n), rng.uniform(700, 2600), 1), int(rng.integers(0, 2000))) * rng.uniform(0.25, 1) for _ in range(26))
    out = out / np.sqrt(np.mean(out**2)) + 0.25 * shape_noise(rng, n, [(50, -6), (150, 0), (500, -6), (1500, -14), (6000, -34)])
    return seamless(hp(out, 32), 1.5)


# --- Public address and radio -------------------------------------------------------------------------------------


def chime(rng: Rng) -> Array:
    """Two falling notes before the Directorate speaks. Pleasant is the point."""
    out = silence(2.0)
    for at, f in ((0.0, 784.0), (0.62, 622.3)):
        add(out, modal(hertz_pulse(0.0012), 1.35, f * np.array([1, 2.0, 3.01, 4.17]), [0.42, 0.26, 0.12, 0.05], [1, 0.32, 0.14, 0.06]), at)
    return fade(out, 0.002, 0.3)


def carrier(rng: Rng, dur: float = 5.0) -> Array:
    """An open channel with nobody on it."""
    n = secs(dur + 0.5)
    x = bp(rng.standard_normal(n), 420, 3100) * (1 + 0.12 * slow(rng, n, 9)) + 0.5 * grains(rng, n / SR, np.full(4, 26.0), (0.0001, 0.0006), 1.6)[:n]
    return seamless(x + 0.10 * np.sin(2 * np.pi * 400 * np.arange(n) / SR), 0.5)


def carrier_drop(rng: Rng) -> Array:
    """The other side lets go: the squelch tail, a click, nothing."""
    out = silence(0.26)
    n = len(out)
    out += bp(rng.standard_normal(n), 380, 4200) * env([(0, 0), (0.002, 1), (0.13, 1), (0.133, 0), (0.26, 0)], n)
    return fade(add(out, clack(rng, 0.6, 0.0015), 0.134, 0.8), 0.0005, 0.04)
