"""Everything that is not the runner's body: weapons, impacts, glass, tether, setfoam, harbour, birds, flags, bells, rooms."""

from __future__ import annotations

import numpy as np

from .dsp import (ALU_RHO, Array, SR, add, bp, db, fade, friedlander, grains, hertz_pulse, hp, lp, modal, peak, plate_modes, sat, seamless,
                  secs, shape_noise, silence, slow, tube_modes)
from .foley import SURFACES, Rng, env, ramp, spread

# --- Weapons ----------------------------------------------------------------

SLIDE_F = np.array([1350.0, 2180.0, 3420.0, 4870.0, 6650.0, 9100.0])


def clack(rng: Rng, bright: float, decay: float = 0.006) -> Array:
    """Pistol slide or latch: small steel parts colliding inside a hand."""
    f = SLIDE_F * rng.uniform(0.94, 1.06, 6)
    x = modal(hertz_pulse(0.00035), 0.08, f, decay * (f / 2000) ** -0.6, np.array([0.8, 1, 0.9, 0.7, 0.5, 0.3]) * bright ** np.arange(6))
    return x + 0.10 * grains(rng, 0.08, ramp([(0, 1), (0.015, 0.2), (0.05, 0)], 0.08) * 2500, (0.00005, 0.0002), 1.8)


def muzzle(rng: Rng, tpos: float, gas: float, gas_band: tuple[float, float], gas_time: float, dur: float) -> Array:
    out = silence(dur)
    n = len(out)
    add(out, friedlander(tpos, min(dur, tpos * 9), 1.0))
    # Turbulent gas behind the shock, itself roughly exponential.
    noise = bp(rng.standard_normal(n), *gas_band) * np.exp(-np.arange(n) / SR / gas_time) * (1 + 0.4 * slow(rng, n, 200))
    return out + gas * noise


def gun_own(rng: Rng) -> Array:
    """The service pistol in one's own hands, no suppressor: 60 cm from the ears, the blast is all edge. The hearing gives
    in at once, which is why it is saturated and why the action behind it seems to come from under a blanket."""
    out = muzzle(rng, rng.uniform(0.00030, 0.00036), 0.60, (420, 11000), 0.007, 0.5)
    add(out, lp(muzzle(rng, 0.0005, 0.25, (300, 7000), 0.009, 0.3), 8000), 0.0046, 0.55)  # off the ground
    add(out, modal(hertz_pulse(0.005), 0.3, [64, 118, 190], [0.045, 0.03, 0.018], [1, 0.8, 0.5]), 0, 0.22)
    out = sat(out, 3.2)
    add(out, lp(clack(rng, 0.9, 0.007), 5200), rng.uniform(0.010, 0.013), 0.06)
    add(out, lp(clack(rng, 1.0, 0.009), 5200), rng.uniform(0.050, 0.060), 0.08)
    return fade(out, 0.00003, 0.05)


def gun_rifle(rng: Rng) -> Array:
    """The marksman's suppressed rifle at its muzzle: a flat cough of gas. The crack of the round is heard elsewhere, along its path."""
    out = lp(muzzle(rng, 0.0021, 0.24, (180, 3000), 0.019, 0.5), 2200)
    n = len(out)
    out += 0.12 * bp(rng.standard_normal(n), 1500, 7000) * env([(0, 0), (0.003, 1), (0.03, 0.4), (0.12, 0)], n)
    add(out, modal(hertz_pulse(0.008), 0.3, [58, 104], [0.05, 0.03], [1, 0.6]), 0, 0.2)
    return fade(sat(out, 1.4), 0.0001, 0.05)


def crack(rng: Rng) -> Array:
    """A supersonic round going by: the N of its shock, once direct and once off whatever is near, and hardly any wake."""
    out = silence(0.25)
    w = secs(0.00026)
    add(out, np.linspace(1, -1, w), 0.001)
    add(out, lp(np.linspace(1, -1, w), 7000), 0.001 + rng.uniform(0.002, 0.006), 0.45)
    n = len(out)
    out += 0.10 * bp(rng.standard_normal(n), 1200, 9000) * env([(0, 0), (0.0015, 1), (0.012, 0.3), (0.06, 0.05), (0.2, 0)], n)
    return fade(sat(out, 1.6), 0.00003, 0.05)


def handling(rng: Rng, what: str) -> Array:
    """Pistol in the hands: 'dry' the hammer on nothing, 'out' the magazine leaving, 'in' a full one seated and the slide let go."""
    out = silence(0.75)
    n = len(out)
    if what == "dry":
        add(out, clack(rng, 0.7, 0.004), 0.002, 0.8)
        return fade(out[: secs(0.12)], 0.0003, 0.03)
    if what == "out":
        add(out, clack(rng, 0.7, 0.003), 0.0, 0.5)
        out += 0.10 * bp(rng.standard_normal(n), 900, 5200) * env([(0, 0), (0.05, 0.3), (0.10, 1), (0.20, 0.3), (0.22, 0)], n) * np.abs(slow(rng, n, 60))
        return fade(add(out, modal(hertz_pulse(0.0016), 0.1, [420, 980, 1900], [0.012, 0.007, 0.004], [1, 0.7, 0.5]), 0.19, 0.3), 0.001, 0.05)
    out += 0.09 * bp(rng.standard_normal(n), 900, 5200) * env([(0, 0), (0.03, 0.6), (0.10, 1), (0.115, 0)], n)
    add(out, clack(rng, 0.75, 0.006), 0.115, 0.8)
    add(out, modal(hertz_pulse(0.003), 0.15, [230, 520, 1100], [0.016, 0.009, 0.005], [1, 0.8, 0.5]), 0.115, 0.7)
    add(out, clack(rng, 0.95, 0.009), 0.46, 1.0)
    return fade(out, 0.001, 0.08)


def gun_near(rng: Rng) -> Array:
    """Unsuppressed service pistol a few metres off. The street supplies the echo at run time."""
    out = muzzle(rng, rng.uniform(0.00042, 0.00055), 0.55, (320, 5000), 0.013, 0.6)
    bounce = lp(muzzle(rng, 0.0006, 0.2, (300, 6000), 0.010, 0.4), 7000)
    add(out, bounce, rng.uniform(0.003, 0.008), 0.62)
    add(out, modal(hertz_pulse(0.004), 0.3, [58, 96, 150], [0.05, 0.035, 0.02], [1, 0.8, 0.5]), 0, 0.08)
    add(out, clack(rng, 0.9), 0.045, 0.05)
    return fade(sat(out, 2.6), 0.00003, 0.05)


def gun_far(rng: Rng) -> Array:
    """The same shot after hundreds of metres of roofs: many late arrivals and no edge left."""
    out = silence(1.5)
    shot = lp(muzzle(rng, 0.0009, 0.2, (200, 3000), 0.012, 0.3), 1500)
    n_paths = 60
    late = np.sort(rng.exponential(0.16, n_paths))
    late[0] = 0
    for i, t in enumerate(late):
        add(out, lp(shot, 1500 / (1 + 3.0 * t)), t, (1.0 if i == 0 else 0.42 * rng.uniform(0.4, 1)) * np.exp(-t / 0.25) * rng.choice([1, 1, -1]))
    return fade(sat(out, 1.3), 0.0005, 0.3)


def casing(rng: Rng) -> Array:
    """9 mm brass bouncing on something hard."""
    out = silence(0.9)
    f = np.array([3900.0, 5600.0, 8200.0, 11800.0]) * rng.uniform(0.95, 1.05)
    t, gap, g = 0.0, rng.uniform(0.10, 0.15), 1.0
    while t < 0.8 and g > 0.04:
        add(out, modal(hertz_pulse(0.00012), 0.12, f * rng.uniform(0.985, 1.015, 4), [0.030, 0.022, 0.014, 0.008], rng.uniform(0.3, 1, 4)), t, g)
        t, gap, g = t + gap, gap * rng.uniform(0.55, 0.75), g * rng.uniform(0.5, 0.7)
    return fade(out, 0.0001, 0.05)


def bullet_pass(rng: Rng, close: float) -> Array:
    """A round going by. Near sonic: a weak bow shock, its bounce, and a wake whose pitch collapses as it recedes."""
    dur = 0.36
    out = silence(dur)
    n = len(out)
    at = 0.07
    w = secs(0.00022 + 0.0002 * (1 - close))
    shock = np.linspace(1, -1, w)
    add(out, shock, at, 0.9 * close)
    add(out, lp(shock, 5000), at + rng.uniform(0.002, 0.007), 0.4 * close)
    t = np.arange(n) / SR - at
    miss, v = 0.6 + 5 * (1 - close), 330.0
    r = np.sqrt(miss**2 + (v * t) ** 2)
    doppler = 1 / (1 - np.clip(-v * v * t / r, -v * 0.93, v * 0.93) / 343.0)
    centre = 2300 * np.clip(doppler, 0.5, 3.2)
    # Swept band noise: ring modulation of low-passed noise by a gliding carrier.
    ph = 2 * np.pi * np.cumsum(centre) / SR
    whiz = lp(rng.standard_normal(n), 900) * np.cos(ph) + lp(rng.standard_normal(n), 900) * np.sin(ph)
    out += 0.5 * whiz * (miss / r) ** 0.8 * np.where(t < 0, np.exp(t / 0.012), 1.0)
    return fade(sat(out, 1.4), 0.001, 0.06)


def ricochet(rng: Rng) -> Array:
    """A deformed slug tumbling away: tone at its spin rate, dropping as it slows, chopped by the tumble."""
    dur = rng.uniform(0.55, 0.9)
    n = secs(dur)
    t = np.arange(n) / SR
    f = rng.uniform(2600, 3600) * np.exp(-t / dur * rng.uniform(0.7, 1.1)) * (1 + 0.012 * slow(rng, n, 25))
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(ph) + 0.4 * np.sin(2 * ph + 1) + 0.6 * lp(rng.standard_normal(n), 260) * np.cos(ph)
    tumble = 1 + 0.5 * np.sin(2 * np.pi * np.cumsum(rng.uniform(28, 45) * np.exp(-t)) / SR)
    x = tone * tumble * np.exp(-t / (dur * 0.33)) * env([(0, 0), (0.004, 1), (dur, 1)], n)
    return fade(0.3 * x, 0.001, 0.08)


def bullet_hit(rng: Rng, name: str) -> Array:
    """A 9 mm round into a surface: crater or dent, the structure's answer, then what falls off."""
    s = SURFACES[name]
    metal, brittle, soft = name in ("sheet_metal", "steel"), name in ("concrete", "stone", "brick", "tile", "plaster", "asphalt"), name in ("soil", "carpet", "fabric", "wood", "gravel")
    dur = 1.1 if metal or brittle else 0.6
    out = silence(dur)
    n = len(out)
    out += (0.9 if not soft else 0.4) * bp(rng.standard_normal(n), 700 if not soft else 200, 12000 if not soft else 3200) * np.exp(-np.arange(n) / SR / 0.0035)
    f, d, g = s.modes(rng)
    if s.ring:
        out += (0.22 if metal else 0.10) * modal(hertz_pulse(0.00018 if not soft else 0.0009), dur, f, d * (1.6 if metal else 1), g)
    add(out, modal(hertz_pulse(0.002), 0.2, [140, 260, 520], [0.02, 0.012, 0.007], [1, 0.8, 0.5]), 0, 0.22)
    if brittle:
        rain = ramp([(0, 0.2), (0.05, 0.7), (0.25, 1.0), (0.5, 0.35), (1.0, 0)], dur)
        out += 0.09 * grains(rng, dur, rain * 420, (0.00007, 0.00035), 1.5)
        out += 0.12 * hp(rng.standard_normal(n), 2500) * env([(0, 1), (0.03, 0.3), (0.12, 0.05), (0.3, 0)], n)
    return fade(sat(out, 1.8), 0.00005, 0.05)


# --- Glass, tether, setfoam -------------------------------------------------


def glass_break(rng: Rng, size: float) -> Array:
    """A pane fails: crack front, the pane's own modes cut short, then shards of every size ringing, falling and settling."""
    dur = 1.5 + 1.5 * size
    out = silence(dur)
    n = len(out)
    out += 0.9 * hp(rng.standard_normal(n), 900) * np.exp(-np.arange(n) / SR / 0.004)
    pane = plate_modes(0.6 + 0.9 * size, 1.0, 0.006 + 0.004 * size, 7.0e10, 2500, 40)
    add(out, modal(hertz_pulse(0.0004), 0.3, *spread(pane, 0.02, 0.5, rng)), 0, 0.07)
    fall = 0.12 + 0.30 * size
    shards = int(110 + 260 * size)
    when = np.where(rng.random(shards) < 0.35, rng.exponential(0.03, shards), fall + rng.gamma(1.6, 0.11 + 0.08 * size, shards))
    for t in when[when < dur - 0.05]:
        edge = 0.006 * (1 - rng.random()) ** (-1 / 1.7)  # power-law fragment size, metres
        edge = min(edge, 0.14)
        f0 = 0.9 * 5400 * 0.006 / edge**2 / 2.6
        if f0 > 21000:
            f0 = rng.uniform(9000, 19000)
        f = f0 * np.array([1, 1.63, 2.41, 3.3]) * rng.uniform(0.95, 1.05, 4)
        g = 0.30 * (edge / 0.03) ** 0.6 * rng.uniform(0.2, 1.0)
        q = rng.uniform(0.006, 0.030)
        hits = 1 + rng.poisson(1.2)
        for h in range(hits):
            add(out, modal(hertz_pulse(0.00007), min(0.16, q * 6), f, q * (f / f0) ** -0.7, [1, 0.7, 0.5, 0.3]), t + h * rng.uniform(0.02, 0.07), g * 0.55**h)
    out += 0.05 * grains(rng, dur, ramp([(0, 1), (0.1, 0.4), (fall + 0.1, 1.0), (fall + 0.6, 0.25), (dur, 0)], dur) * 2600, (0.00004, 0.00016), 1.7)
    return fade(sat(out, 1.3), 0.00005, 0.15)


def shards_step(rng: Rng) -> Array:
    """Walking through broken glass, layered under a normal footfall."""
    out = 0.12 * grains(rng, 0.3, ramp([(0, 0.4), (0.02, 1), (0.08, 0.5), (0.2, 0)], 0.3) * 1500, (0.00004, 0.0002), 1.5)
    for t in rng.uniform(0, 0.12, 14):
        add(out, modal(hertz_pulse(0.00007), 0.06, rng.uniform(4200, 13000, 3), 0.007, [1, 0.6, 0.4]), t, rng.uniform(0.05, 0.3))
    return fade(out, 0.0003, 0.04)


def arc(rng: Rng, dur: float) -> Array:
    """Shock tether: a chain of sparks. Each spark is a tiny N-wave plus ionised crackle, at an unstable rate."""
    out = silence(dur + 0.1)
    t = 0.0
    rate = rng.uniform(75, 110)
    while t < dur:
        w = secs(rng.uniform(0.00008, 0.00022))
        add(out, np.linspace(1, -1, w), t, rng.uniform(0.4, 1.0))
        add(out, bp(rng.standard_normal(240), 2500, 14000) * np.exp(-np.arange(240) / 60), t, 0.35 * rng.uniform(0.3, 1))
        t += (1 / rate) * rng.uniform(0.6, 1.3) * (1 if rng.random() > 0.06 else 3.5)
    n = len(out)
    # The supply behind it buzzes, but a spark gap is far too small to radiate bass.
    buzz = sum(np.sin(2 * np.pi * rate * k * np.arange(n) / SR + k) / k for k in range(4, 14))
    return fade(sat(hp(out + 0.05 * buzz, 350), 1.5), 0.0005, 0.05)


def bubbles(rng: Rng, dur: float, rate: Array, radius: tuple[float, float]) -> Array:
    """Minnaert bubbles: f = 3.26 / r. Foam is millions of them; we hear the big ones."""
    n = secs(dur)
    out = np.zeros(n)
    p = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(rate)), rate) / SR
    for i in np.nonzero(rng.random(n) < p)[0]:
        r = np.exp(rng.uniform(np.log(radius[0]), np.log(radius[1])))
        f = 3.26 / r
        m = secs(min(0.05, 14 / f))
        t = np.arange(m) / SR
        rise = 1 + rng.uniform(0.0, 0.5) * t / t[-1]
        add(out, np.sin(2 * np.pi * f * rise * t) * np.exp(-t * f / 5) * (r / radius[1]) ** 0.7, i / SR, rng.uniform(0.2, 1))
    return out


def foam(rng: Rng, stage: str) -> Array:
    """Setfoam: launch splat and hiss, swell, exothermic set, crumble."""
    if stage == "splat":
        out = silence(0.7)
        n = len(out)
        out += 0.8 * modal(hertz_pulse(0.014, 0.3), 0.7, [85, 160, 290, 520], [0.035, 0.025, 0.012, 0.007], [1, 0.9, 0.7, 0.4])
        out += 0.35 * bp(rng.standard_normal(n), 400, 5200) * env([(0, 0), (0.006, 1), (0.05, 0.4), (0.3, 0.15), (0.7, 0)], n)
        return fade(out + 0.5 * bubbles(rng, 0.7, np.array([800, 500, 200, 60]), (0.0008, 0.005)), 0.001, 0.1)
    if stage == "swell":
        n = secs(2.4)
        e = env([(0, 0), (0.15, 1), (1.4, 0.7), (2.4, 0)], n)
        hiss = shape_noise(rng, n, [(200, -18), (900, -4), (3000, 0), (7000, -5), (16000, -20)]) * (0.75 + 0.25 * np.abs(slow(rng, n, 14)))
        creak = sum(squeal(rng, 0.25, rng.uniform(220, 420), n, rng.uniform(0.3, 2.0)) for _ in range(4))
        return fade(0.25 * hiss * e + 0.8 * bubbles(rng, 2.4, np.array([1100, 1300, 900, 300, 60]), (0.0006, 0.0045)) + 0.12 * creak, 0.02, 0.2)
    if stage == "set":
        out = 0.22 * grains(rng, 1.8, np.geomspace(260, 14, 30), (0.00010, 0.0006), 1.5)
        for k, t in enumerate(np.cumsum(rng.uniform(0.08, 0.3, 7))):
            add(out, modal(hertz_pulse(0.0007), 0.08, np.array([640, 1180, 2100, 3600]) * (1 + 0.09 * k), [0.012, 0.008, 0.004, 0.002], [1, 0.8, 0.5, 0.3]), t, rng.uniform(0.15, 0.5))
        return fade(out, 0.002, 0.2)
    # Crumble: brittle low-density lumps. Light, dry, squeaky.
    out = 0.20 * grains(rng, 1.3, ramp([(0, 0.6), (0.05, 1), (0.4, 0.6), (1.0, 0.08), (1.3, 0)], 1.3) * 1500, (0.00014, 0.0009), 1.6)
    n = len(out)
    for _ in range(7):
        out += 0.07 * squeal(rng, rng.uniform(0.03, 0.09), rng.uniform(900, 2400), n, rng.uniform(0.0, 0.6))
    return fade(out + 0.4 * modal(hertz_pulse(0.009), 1.3, [110, 210, 380], [0.03, 0.02, 0.01], [1, 0.8, 0.5]), 0.001, 0.2)


def squeal(rng: Rng, dur: float, f0: float, n: int, at: float) -> Array:
    """Stick-slip creak placed in a buffer of n samples."""
    m = secs(dur)
    f = f0 * (1 + 0.3 * np.linspace(0, 1, m) * rng.choice([-1, 1]) + slow(rng, m, 40, 0.08))
    saw = 2 * ((np.cumsum(f) / SR) % 1) - 1
    return add(np.zeros(n), bp(saw, f0 * 0.8, f0 * 9) * np.hanning(m), at)


# --- Alvar with the network down --------------------------------------------


def widen(rng: Rng, mid: Array, make, cross: float = 350.0) -> Array:
    """Stereo pair whose low end is common to both ears and whose top is independent, as a distant field really is."""
    side = make(rng)
    return np.stack([mid + hp(side, cross), mid - hp(side, cross)], 1) / 1.35


def sea(rng: Rng, dur: float) -> Array:
    """Harbour water: long swell against stone, slap in the gaps, wash draining away."""
    n = secs(dur + 2)

    def layer(r: Rng) -> Array:
        body = shape_noise(r, n, [(40, -16), (120, -6), (350, 0), (900, -4), (2500, -11), (7000, -22), (16000, -40)])
        top = shape_noise(r, n, [(300, -30), (1200, -6), (3500, 0), (8000, -8), (16000, -20)])
        waves = np.zeros(n)
        t = r.uniform(0, 3)
        while t < dur + 2:
            rise, drop = r.uniform(0.5, 1.4), r.uniform(1.6, 3.6)
            k = secs(rise + drop)
            shape = np.interp(np.arange(k) / SR, [0, rise, rise + 0.35 * drop, rise + drop], [0, 1, 0.42, 0])
            add(waves, shape**1.6, t, r.uniform(0.35, 1.0))
            t += r.gamma(6, 0.75)
        return body * (0.22 + 0.55 * waves) + 0.34 * top * np.clip(waves - 0.1, 0, None) ** 1.8

    x = widen(rng, layer(rng), layer)
    slaps = bubbles(rng, dur + 2, np.array([14.0]), (0.004, 0.02))
    return seamless(x + 0.05 * slaps[: len(x), None], 2.0)


def traffic(rng: Rng, dur: float) -> Array:
    """Vehicles a kilometre away: only tyre roar and engine lows survive the air, passing slowly. No horns, few cars."""
    n = secs(dur + 2)

    def layer(r: Rng) -> Array:
        base = shape_noise(r, n, [(30, -10), (60, 0), (120, -3), (300, -10), (700, -12), (1200, -17), (3000, -36), (8000, -70)])
        roar = shape_noise(r, n, [(80, -20), (400, -4), (800, 0), (1300, -6), (3000, -26), (8000, -60)])
        cars = np.zeros(n)
        for _ in range(int(dur / 5)):
            w = r.uniform(4, 9)
            add(cars, np.hanning(secs(w)) ** 1.5, r.uniform(-2, dur), r.uniform(0.2, 1))
        return base * (1 + 0.15 * slow(r, n, 0.2)) + 0.45 * roar * cars

    return seamless(widen(rng, layer(rng), layer, 200), 2.0)


def gull(rng: Rng, kind: int) -> Array:
    """Yellow-legged gull: a hard syrinx tone, rich in harmonics, whose pitch arches and breaks."""
    calls = [1, 3, 6][kind % 3]
    out = silence(0.4 + 0.42 * calls)
    t = 0.02
    for i in range(calls):
        d = (rng.uniform(0.45, 0.62) if calls == 1 else rng.uniform(0.16, 0.24) if calls == 6 else rng.uniform(0.26, 0.36))
        m = secs(d)
        u = np.linspace(0, 1, m)
        top = rng.uniform(1020, 1180) * (1 + 0.04 * np.sin(i))
        f = top * np.interp(u, [0, 0.12, 0.35, 0.8, 1], [0.62, 0.97, 1.0, 0.84, 0.60]) * (1 + 0.012 * slow(rng, m, 60))
        ph = 2 * np.pi * np.cumsum(f) / SR
        # Asymmetric pulse train, with a brief subharmonic break at the onset.
        x = sum(a * np.sin(k * ph + k) for k, a in ((1, 0.55), (2, 1.0), (3, 0.8), (4, 0.45), (5, 0.28), (6, 0.16), (7, 0.08)))
        rough = 1 + 0.35 * np.sin(ph / 2) * np.interp(u, [0, 0.2, 0.7, 1], [1, 0.2, 0.2, 0.9])
        x = peak(peak(x * rough + 0.10 * hp(rng.standard_normal(m), 1500), 2300, 2.5, 7), 3600, 4, 4)
        add(out, x * np.interp(u, [0, 0.06, 0.5, 0.85, 1], [0, 1, 0.85, 0.5, 0]), t, 0.9 if calls == 1 else rng.uniform(0.6, 1))
        t += d + rng.uniform(0.04, 0.10)
    return fade(out, 0.002, 0.05)


def flag(rng: Rng, dur: float) -> Array:
    """A municipal flag: travelling waves reach the free edge and crack at an irregular few hertz."""
    n = secs(dur + 0.5)
    out = 0.05 * shape_noise(rng, n, [(100, -10), (300, 0), (1500, -8), (5000, -18), (16000, -40)]) * (1 + 0.5 * slow(rng, n, 5))
    t = 0.0
    while t < dur + 0.4:
        w = secs(rng.uniform(0.012, 0.045))
        g = rng.uniform(0.15, 1.0) ** 1.6
        snap = bp(rng.standard_normal(w * 3), 180, 5200) * np.interp(np.arange(w * 3) / w, [0, 0.12, 1, 3], [0, 1, 0.3, 0])
        add(out, snap, t, 0.6 * g)
        add(out, modal(hertz_pulse(0.004), 0.08, [130, 270, 560], [0.012, 0.008, 0.005], [1, 0.8, 0.5]), t, 0.3 * g)
        t += rng.gamma(5, 0.045)
    return seamless(out, 0.4)


def halyard(rng: Rng) -> Array:
    """Rope and shackle against a hollow aluminium pole."""
    f = tube_modes(7.5, 0.09, 0.003, 7.0e10, ALU_RHO, 30)
    out = silence(2.2)
    t = 0.0
    for i in range(int(rng.integers(1, 5))):
        add(out, modal(hertz_pulse(0.0006), 2.0, *spread(f, 0.28, 0.45, rng, 0.004)), t, 0.8 * rng.uniform(0.4, 1))
        t += rng.uniform(0.12, 0.5)
    return fade(hp(out, 200), 0.0005, 0.3)


def tram_bell(rng: Rng) -> Array:
    """A foot gong on a tram: two strokes on a small cast bell, partials split into beating doublets."""
    ratios = np.array([1.0, 2.02, 2.74, 3.76, 5.10, 6.9])
    out = silence(3.2)
    f0 = 742.0
    for t, g in ((0.0, 1.0), (0.24, 0.85)):
        f = f0 * ratios
        d = np.array([1.1, 0.8, 0.55, 0.35, 0.2, 0.12])
        a = np.array([0.7, 1.0, 0.7, 0.55, 0.35, 0.2])
        hit = hertz_pulse(0.0003)
        add(out, modal(hit, 2.9, f, d, a) + modal(hit, 2.9, f * 1.0021, d, a * 0.7), t + rng.uniform(0, 0.01), g * 0.4)
    return fade(out, 0.0005, 0.6)


def room_tone(rng: Rng, kind: str, dur: float) -> Array:
    """What a building sounds like with nobody speaking in it. Mains is 50 Hz here."""
    n = secs(dur + 1)
    pts = {
        "office": [(30, -8), (60, 0), (125, -4), (250, -9), (500, -15), (1000, -22), (2500, -30), (8000, -46)],
        "stair": [(30, 0), (70, -2), (125, -9), (250, -17), (600, -25), (2000, -36), (8000, -55)],
        "corridor": [(30, -10), (80, -3), (160, 0), (320, -7), (800, -16), (2500, -28), (8000, -48)],
        "carpark": [(25, 0), (50, 0), (110, -7), (300, -15), (900, -22), (2500, -34), (8000, -55)],
    }[kind]
    make = lambda r: shape_noise(r, n, pts) * (1 + 0.10 * slow(r, n, 0.4))  # noqa: E731
    x = widen(rng, make(rng), make, 160)
    t = np.arange(n) / SR
    hum = {"office": 0.07, "stair": 0.10, "corridor": 0.16, "carpark": 0.12}[kind]
    buzz = sum(a * np.sin(2 * np.pi * 50 * k * t + k) for k, a in ((1, 0.3), (2, 1.0), (4, 0.45), (6, 0.3), (8, 0.14), (12, 0.08), (18, 0.05)))
    return seamless(x + hum * buzz[:, None], 1.0)


def door(rng: Rng, open_: bool) -> Array:
    """Steel stair door: panic bar and latch, or closer, frame and latch."""
    out = silence(1.3)
    f = plate_modes(0.9, 2.1, 0.0015, 2.05e11, 7850, 120)
    slam = 0.5 if open_ else 1.0
    add(out, clack(rng, 0.85, 0.010), 0.0, 0.5)
    add(out, clack(rng, 0.7, 0.012), 0.05, 0.35)
    at = 0.09
    add(out, modal(hertz_pulse(0.004), 1.0, *spread(f, 0.05, 0.75, rng)), at, 0.9 * slam)
    add(out, modal(hertz_pulse(0.012), 0.6, [48, 79, 126], [0.07, 0.05, 0.03], [1, 0.8, 0.5]), at, 0.9 * slam)
    add(out, clack(rng, 0.8, 0.008), at + 0.03, 0.3)
    return fade(sat(out, 1.2), 0.0005, 0.2)


def baton(rng: Rng, metal: bool) -> Array:
    """Interceptor baton: swing through air, and a hit on kit or rail."""
    n = secs(0.35)
    if not metal:
        u = np.linspace(0, 1, n)
        ph = 2 * np.pi * np.cumsum(260 + 620 * np.sin(np.pi * u) ** 2) / SR
        x = lp(rng.standard_normal(n), 160) * np.cos(ph) + lp(rng.standard_normal(n), 160) * np.sin(ph)
        return fade(x * np.sin(np.pi * u) ** 3, 0.01, 0.05)
    f = tube_modes(0.52, 0.022, 0.004, 2.05e11, 7850, 7, "pinned") * 1.3
    return fade(modal(hertz_pulse(0.0006), 0.35, f, 0.03, np.linspace(1, 0.3, 7)) + 0.5 * modal(hertz_pulse(0.006), 0.35, [150, 310], [0.02, 0.012], [1, 0.6]), 0.0003, 0.05)


def ptt(rng: Rng) -> Array:
    """The transmit key of a small handset: press, a breath of open carrier, release. The runner's whole vocabulary."""
    out = silence(0.16)
    n = len(out)
    out += 0.16 * bp(rng.standard_normal(n), 500, 3000) * env([(0, 0), (0.012, 0), (0.014, 1), (0.07, 0.8), (0.072, 0), (0.16, 0)], n)
    add(out, clack(rng, 0.75, 0.0016), 0.006, 0.9)
    add(out, clack(rng, 0.6, 0.0012), 0.076 + rng.uniform(0, 0.006), 0.5)
    return fade(hp(out, 350), 0.0003, 0.03)


def radio_click(rng: Rng) -> Array:
    """Squelch opening on a warden's handset."""
    n = secs(0.11)
    x = bp(rng.standard_normal(n), 500, 3200) * env([(0, 0), (0.002, 1), (0.06, 0.7), (0.07, 0), (0.11, 0)], n) * 0.5
    return add(x, clack(rng, 0.8, 0.002), 0.0, db(-6))
