"""The runner's body against the city: shoes, palms, landings, rails, ducts.

A contact is built from what physically radiates:
  tread    dozens of rubber lugs landing within milliseconds of each other (granular, soft contact)
  slap     the flat of the sole or palm closing on the surface, exciting damped modes of the sole itself
  ring     the structure answering: plates, joists, tubes, pavers rocking on their pedestals
  grit     loose hard particles crushed and shoved (granular, hard contact)
  rub      rubber or skin sliding a few millimetres as load comes on and off
  thump    the mass of the body arriving in the structure
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from .dsp import (Array, SR, add, bp, db, fade, grains, hertz_pulse, hp, lp, modal, plate_modes, secs, shape_noise, silence, slow, trim,
                  tube_modes)

Rng = np.random.Generator
Modes = Callable[[Rng], tuple[Array, Array, Array]]

STEEL, ALU = (2.05e11, 7850.0), (7.0e10, 2700.0)


def no_modes(_: Rng) -> tuple[Array, Array, Array]:
    return np.array([400.0]), np.array([0.001]), np.array([0.0])


def spread(freqs: Array, decay_at_1k: float, slope: float, rng: Rng, detune: float = 0.03) -> tuple[Array, Array, Array]:
    """Mode bank with frequency-dependent damping and a random strike position (random participation)."""
    f = np.asarray(freqs, dtype=float) * (1 + detune * rng.standard_normal(len(freqs)))
    d = decay_at_1k * (np.maximum(f, 40) / 1000) ** -slope
    g = np.abs(np.sin(rng.uniform(0.15, 0.85) * np.pi * np.arange(1, len(f) + 1))) * rng.uniform(0.5, 1.0, len(f))
    g *= np.minimum(1.6, f / 420)  # a radiator smaller than the wavelength moves air sideways instead of away
    return f, d, g


def sheet(a: float, b: float, h: float, count: int, decay: float, mat=STEEL, slope: float = 0.7) -> Modes:
    base = plate_modes(a, b, h, *mat, count)
    return lambda rng: spread(base[base > 45], decay, slope, rng)


def struct(freqs: list[float], decay: float, slope: float = 0.8) -> Modes:
    return lambda rng: spread(np.array(freqs), decay, slope, rng, 0.05)


@dataclass(frozen=True)
class Surface:
    slap: float = 1.0
    slap_tc: float = 0.0022
    slap_hz: float = 1.0  # shifts the damped modes of the sole; a compliant floor lowers them
    tread: float = 1.0
    tread_tc: tuple[float, float] = (0.00022, 0.0009)
    grit: float = 0.2
    grit_rate: float = 900.0
    grit_tc: tuple[float, float] = (0.00006, 0.0002)
    grit_tail: float = 0.05  # seconds loose material keeps moving
    rub: float = 0.25
    rub_band: tuple[float, float] = (900.0, 5000.0)
    ring: float = 0.0
    modes: Modes = field(default=no_modes)
    thump: float = 0.35
    thump_hz: float = 95.0
    thump_decay: float = 0.018
    cutoff: float = 18000.0
    squeak: float = 0.0
    sole: float = 1.0  # how long the sole itself rings: foam and carcass, not the ground
    heel: float = 0.62  # share of the first contact
    gap: float = 1.0  # time from first contact to the flat of the foot
    late: float = 1.0  # how gradually the tread closes
    tap: float = 0.0  # above 0 the ground is hard: one short tap instead of a crunch, and this is the level of its scuff


SURFACES: dict[str, Surface] = {
    # Render over masonry: dead, dusty, a chalky top.
    "plaster": Surface(slap=0.65, slap_tc=0.0016, tread=1.2, grit=0.55, grit_rate=900, grit_tc=(0.00008, 0.0003), rub=0.315,
                       rub_band=(1200, 6000), ring=0.1, modes=struct([210, 340, 520, 830], 0.012), thump=0.24, slap_hz=1.25, sole=0.5, heel=0.69, gap=0.75, tap=1.2),
    "concrete": Surface(slap=0.79, slap_tc=0.0013, tread=1.03, grit=0.4, grit_rate=510, rub=0.19, thump=0.29, thump_hz=80, slap_hz=1.29, grit_tail=0.066, sole=0.48, heel=0.69, gap=0.72, tap=1.0),
    "asphalt": Surface(slap=0.7, slap_tc=0.0015, tread=1.35, grit=0.6, grit_rate=1100, grit_tc=(0.00007, 0.00028), rub=0.294, thump=0.22, thump_hz=75, slap_hz=1.25, sole=0.5, heel=0.69, gap=0.75, tap=1.3),
    "stone": Surface(slap=0.85, slap_tc=0.0012, tread=0.825, grit=0.28, grit_rate=350, grit_tc=(0.00005, 0.00016), rub=0.196, ring=0.12,
                     modes=struct([620, 1180, 2050, 3300], 0.006), thump=0.2, slap_hz=1.25, sole=0.5, heel=0.69, gap=0.75, tap=0.8),
    "brick": Surface(slap=0.475, tread=1.4, grit=0.85, grit_rate=1500, grit_tc=(0.00006, 0.00024), rub=0.35, rub_band=(1000, 6500), thump=0.2, slap_tc=0.0014, slap_hz=1.25, sole=0.5, heel=0.69, gap=0.75, tap=1.2),
    # 16-32 mm ballast: pebbles clack (acceleration noise), layers shear, very little sole.
    "gravel": Surface(slap=0.38, slap_tc=0.004, slap_hz=0.7, tread=1.3, grit=1.9, grit_rate=2600, grit_tc=(0.00009, 0.00055), grit_tail=0.14,
                      rub=0.25, rub_band=(500, 3500), thump=0.28, thump_hz=105, thump_decay=0.022),
    # PVC over insulation boards: a soft drum.
    "membrane": Surface(slap=1.3, slap_tc=0.0034, slap_hz=0.8, tread=0.85, grit=0.14, grit_rate=350, rub=0.35, rub_band=(700, 3600), ring=0.35,
                        modes=struct([88, 134, 205, 310, 470], 0.012, 0.6), thump=0.75, thump_hz=92, thump_decay=0.03, cutoff=11000, squeak=0.10),
    "bitumen": Surface(slap=0.85, slap_tc=0.0032, slap_hz=0.85, tread=1.5, grit=1.25, grit_rate=3400, grit_tc=(0.00006, 0.00022), rub=0.5,
                       rub_band=(1200, 6500), thump=0.45, thump_hz=98, thump_decay=0.024, cutoff=14000),
    "tile": Surface(slap=1.0, slap_tc=0.0011, slap_hz=1.15, tread=0.38, grit=0.08, grit_rate=300, grit_tc=(0.00005, 0.00012), rub=0.12, ring=0.7,
                    modes=struct([1450, 2300, 3150, 4600, 6100], 0.004, 0.5), thump=0.16, squeak=0.22, tap=0.6),
    "sheet_metal": Surface(slap=1.97, slap_tc=0.0014, tread=1.7, grit=0.51, grit_rate=1460, grit_tc=(0.00005, 0.00015), rub=0.29, ring=5.0,
                           modes=sheet(0.9, 0.55, 0.0012, 330, 0.16), thump=0.5, thump_hz=70, thump_decay=0.05, sole=0.88, heel=0.45, gap=0.66, late=2.6, tap=1.0),
    "steel": Surface(slap=1.1, slap_tc=0.0012, tread=0.8, grit=0.3, grit_rate=400, grit_tc=(0.00004, 0.00012), rub=0.24, ring=0.75,
                     modes=sheet(1.1, 0.6, 0.006, 34, 0.11, slope=0.6), thump=0.4, thump_hz=85, thump_decay=0.03, tap=0.8),
    "wood": Surface(slap=1.5, slap_tc=0.0017, tread=0.22, grit=0.06, grit_rate=300, rub=0.14, ring=1.15,
                    modes=struct([112, 178, 265, 392, 560, 815, 1160, 1650, 2350], 0.017, 0.62), thump=0.3, thump_hz=105, thump_decay=0.03, tap=0.9),
    "carpet": Surface(slap=0.72, slap_tc=0.0032, slap_hz=0.9, tread=1.0, tread_tc=(0.0005, 0.0018), grit=0.0, rub=1.0, rub_band=(500, 3200),
                      thump=0.2, thump_hz=88, thump_decay=0.026, cutoff=9500, tap=3.6),
    "rubber": Surface(slap=1.0, slap_tc=0.0040, slap_hz=0.8, tread=1.2, tread_tc=(0.0004, 0.0014), grit=0.05, grit_rate=200, rub=0.5,
                      rub_band=(600, 3500), thump=0.5, thump_hz=90, cutoff=8500, squeak=0.25),
    "glass": Surface(slap=1.2, slap_tc=0.0011, slap_hz=1.1, tread=0.7, grit=0.12, grit_rate=250, grit_tc=(0.00004, 0.0001), rub=0.2, ring=0.65,
                     modes=sheet(1.4, 1.0, 0.016, 26, 0.03, (7.0e10, 2500.0), 0.5), thump=0.35, thump_hz=100, squeak=0.25, tap=0.5),
    "fabric": Surface(slap=0.6, slap_tc=0.006, slap_hz=0.6, tread=0.6, tread_tc=(0.0005, 0.002), grit=0.0, rub=1.1, rub_band=(700, 5200), ring=0.4,
                      modes=struct([62, 98, 150], 0.03, 0.4), thump=0.6, thump_hz=65, thump_decay=0.05, cutoff=7000),
    "plastic": Surface(slap=1.2, slap_tc=0.0015, tread=0.8, grit=0.15, grit_rate=400, rub=0.3, ring=0.6,
                       modes=sheet(0.6, 0.45, 0.003, 40, 0.012, (2.4e9, 1050.0), 0.5), thump=0.5, thump_hz=110, thump_decay=0.03, cutoff=12000, tap=0.8),
    # Planting: leaves brush and snap over soil. Hardly any sole, all friction and small stems.
    "foliage": Surface(slap=0.3, slap_tc=0.006, slap_hz=0.6, tread=0.6, tread_tc=(0.0003, 0.0012), grit=0.9, grit_rate=1500, grit_tc=(0.00008, 0.0005), grit_tail=0.12,
                       rub=2.2, rub_band=(1800, 9000), thump=0.5, thump_hz=78, thump_decay=0.026, cutoff=15000),
    "soil": Surface(slap=0.5, slap_tc=0.006, slap_hz=0.6, tread=1.1, tread_tc=(0.0006, 0.0024), grit=0.8, grit_rate=2600, grit_tc=(0.00016, 0.0008),
                    grit_tail=0.09, rub=0.5, rub_band=(500, 3500), thump=0.7, thump_hz=80, thump_decay=0.026, cutoff=9000),
}

SOLE_HZ = np.array([165.0, 340.0, 640.0, 1150.0, 2100.0, 3600.0])
SOLE_DECAY = np.array([0.010, 0.0075, 0.0052, 0.0032, 0.0018, 0.0010])


def ramp(points: list[tuple[float, float]], dur: float, n: int = 200) -> Array:
    """Piecewise-linear density or level curve over `dur` seconds from (time, value) points."""
    t, v = zip(*points, strict=True)
    return np.interp(np.linspace(0, dur, n), t, v)


def env(points: list[tuple[float, float]], n: int) -> Array:
    t, v = zip(*points, strict=True)
    return np.interp(np.arange(n) / SR, t, v)


def squeak(rng: Rng, dur: float, f0: float) -> Array:
    """Stick-slip: rubber grabbing and releasing a smooth surface, a pitch-gliding relaxation oscillation."""
    n = secs(dur)
    glide = f0 * (1 + 0.25 * np.linspace(-1, 1, n) * rng.choice([-1, 1]) + slow(rng, n, 30, 0.05))
    ph = np.cumsum(glide) / SR + slow(rng, n, 200, 0.02)
    saw = 2 * (ph % 1) - 1
    e = np.sin(np.pi * np.linspace(0, 1, n)) ** 1.5 * (0.6 + 0.4 * np.abs(slow(rng, n, 60)))
    return bp(saw * e, 700, 7000)


def sole_contact(s: Surface, rng: Rng, force: float, dur: float, spread_ms: float, flat: float = 1.0) -> Array:
    """One part of the shoe closing on the surface. force 0..1 is effort relative to a full sprint strike."""
    out = silence(dur)
    n = len(out)
    hard = 1.45 - 0.6 * force  # faster contact is shorter (Hertz: t ~ v^-0.2) and the foam bottoms out
    pulse = hertz_pulse(s.slap_tc * hard, 0.42)
    lugs = int(rng.integers(16, 30))
    # The sole does not land at once: load sweeps across it.
    sweep = np.sort(rng.beta(1.3, 2.6, lugs)) * spread_ms / 1000
    drive = silence(spread_ms / 1000 + 0.02)
    for at in sweep:
        add(drive, pulse, at, rng.uniform(0.3, 1.0) / np.sqrt(lugs))
    f = SOLE_HZ * s.slap_hz * rng.uniform(0.9, 1.1, len(SOLE_HZ))
    g = np.array([0.42, 0.85, 1.15, 0.95, 0.62, 0.34]) * rng.uniform(0.7, 1.2, len(SOLE_HZ)) * (0.75 + 0.5 * force) ** np.arange(len(SOLE_HZ)) ** 0.5
    out += 0.35 * s.slap * flat * modal(drive, dur, f, SOLE_DECAY * s.sole, g)

    tread = ramp([(0, 0.2), (spread_ms / 3000, 1), (spread_ms / 1000, 0.45), (spread_ms / 1000 + 0.02, 0)], dur)
    out += 0.16 * s.tread * grains(rng, dur, tread * 5200 * (0.5 + force), s.tread_tc, 2.4)

    if s.grit:
        tail = s.grit_tail * (0.7 + 0.6 * force)
        d = ramp([(0, 0.35), (0.008, 1.0), (0.035, 0.6), (0.035 + tail, 0.05), (0.05 + 1.6 * tail, 0)], dur)
        out += 0.12 * s.grit * grains(rng, dur, d * s.grit_rate * (0.45 + force), s.grit_tc, 1.7)
    if s.ring:
        out += 0.16 * s.ring * modal(drive, dur, *s.modes(rng)) * (0.6 + 0.6 * force)
    if s.rub:
        e = env([(0, 0), (0.01, 1), (0.03, 0.5), (0.075, 0.12), (0.12, 0)], n)
        noise = bp(rng.standard_normal(n), *s.rub_band) * (0.6 + 0.4 * np.abs(slow(rng, n, 90)))
        out += 0.10 * s.rub * noise * e * (0.6 + 0.7 * force)
    out = hp(out, 120)  # contact sound is radiated acceleration, so it has no weight below the size of a shoe
    if s.thump:
        th = hertz_pulse(0.010 - 0.003 * force, 0.35)
        out += 0.13 * s.thump * (0.4 + force) * modal(th, dur, [s.thump_hz * rng.uniform(0.92, 1.08), s.thump_hz * 1.7], [s.thump_decay, s.thump_decay * 0.6], [1, 0.45])
    if s.squeak and rng.random() < s.squeak * force:
        add(out, squeak(rng, rng.uniform(0.03, 0.07), rng.uniform(1100, 2300)), rng.uniform(0.01, 0.03), 0.10)
    if s.cutoff < 15000:
        out = lp(out, s.cutoff)
    return out


TAP_DECAY = np.array([0.0085, 0.0062, 0.0034, 0.0023, 0.0017, 0.0012])


def tap(s: Surface, rng: Rng, force: float, dur: float) -> Array:
    """A shoe on hard ground, in the shape recordings have (check_shape.py): over 10 dB down after 4 ms and 20 dB after
    15, then a quiet scuff for a fifth of a second. Anything that stays loud for 20 ms is heard as a hand clap."""
    n = secs(dur)
    pulse = hertz_pulse(s.slap_tc * (1.3 - 0.45 * force), 0.3)
    drive = silence(0.02)
    lugs = int(rng.integers(4, 8))
    for k, at in enumerate(np.sort(rng.exponential(0.0007, lugs))):
        add(drive, pulse, at, (1.0 if k == 0 else rng.uniform(0.15, 0.55)))
    f = SOLE_HZ * s.slap_hz * rng.uniform(0.88, 1.12, len(SOLE_HZ))
    g = np.array([0.55, 0.95, 1.1, 0.85, 0.6, 0.38]) * rng.uniform(0.65, 1.25, len(SOLE_HZ)) * (0.7 + 0.6 * force) ** np.arange(len(SOLE_HZ)) ** 0.5
    out = modal(drive, dur, f, TAP_DECAY * rng.uniform(0.85, 1.2), g)
    out += (0.40 if s.cutoff > 10000 else 0.06) * grains(rng, dur, ramp([(0, 1), (0.0015, 0.5), (0.004, 0)], dur, 2000) * 6000, (0.00010, 0.0004), 2.6)
    if s.ring:
        out += 0.22 * s.ring * modal(drive, dur, *s.modes(rng))
    out /= np.max(np.abs(out))
    # The rest of the sole rolls on and lets go: rubber creeping, dust turning under it.
    roll = env([(0, 0), (0.006, 0.6), (0.016, 1), (0.05, 0.62), (0.13, 0.42), (0.21, 0.16), (0.30, 0)], n)
    creep = bp(rng.standard_normal(n), s.rub_band[0] * 0.6, s.rub_band[1] * 1.2)
    out += 0.034 * s.tap * roll * lp(creep, 2600, 1) * np.exp(0.5 * slow(rng, n, 45) - 0.15)
    if s.grit:
        out += 0.030 * s.tap * s.grit * grains(rng, dur, ramp([(0, 0.2), (0.012, 1), (0.05, 0.5), (0.2, 0.12), (0.3, 0)], dur, 600) * s.grit_rate, s.grit_tc, 1.6)
    out = hp(out, 110)
    if s.thump:
        out += 0.5 * s.thump * (0.4 + force) * modal(hertz_pulse(0.008, 0.35), dur, [s.thump_hz * rng.uniform(0.92, 1.08)], [s.thump_decay * 0.7], [1])
    if s.squeak and rng.random() < s.squeak * force:
        add(out, squeak(rng, rng.uniform(0.03, 0.07), rng.uniform(1100, 2300)), rng.uniform(0.02, 0.05), 0.16)
    return out


def hard_strike(s: Surface, rng: Rng, force: float) -> Array:
    """Running lands nearly flat, so the second contact is close and faint. Walking is heel, then ball, two separate taps."""
    dur = 0.44 + (0.3 if s.ring > 0.7 else 0)
    out = tap(s, rng, force, dur)
    walking = force < 0.5
    if walking or rng.random() < 0.6:
        at, g = (rng.uniform(0.055, 0.105), rng.uniform(0.3, 0.55)) if walking else (rng.uniform(0.018, 0.034), rng.uniform(0.12, 0.30))
        add(out, tap(s, rng, force * 0.7, dur), at, g)
    return trim(lp(out, s.cutoff) if s.cutoff < 15000 else out)


def strike(name: str, rng: Rng, force: float) -> Array:
    """Foot strike in running: outer heel or midfoot first, the ball slapping flat 12 to 28 ms later."""
    s = SURFACES[name]
    if s.tap:
        return hard_strike(s, rng, force)
    dur = 0.34 + s.grit_tail + (0.25 if s.ring > 0.7 else 0)
    out = sole_contact(s, rng, force * 0.75, dur, rng.uniform(5, 9) * s.late, 0.7) * s.heel
    ball = sole_contact(s, rng, force, dur, rng.uniform(9, 15) * s.late)
    return trim(add(out, ball, rng.uniform(0.008, 0.022) * s.gap * (1.5 - 0.7 * force)))


def push(name: str, rng: Rng) -> Array:
    """Toe-off: load leaves through the forefoot, tread peels, grit is thrown backwards. No impact."""
    s = SURFACES[name]
    dur = 0.24 + s.grit_tail
    n = secs(dur)
    e = env([(0, 0), (0.03, 0.4), (0.075, 1), (0.10, 0.35), (0.13 + s.grit_tail, 0)], n)
    out = 0.24 * (0.35 + s.rub) * bp(rng.standard_normal(n), s.rub_band[0] * 0.8, s.rub_band[1]) * e * (0.55 + 0.45 * np.abs(slow(rng, n, 70)))
    d = ramp([(0, 0.05), (0.05, 0.5), (0.085, 1), (0.11 + s.grit_tail, 0.12), (0.2 + s.grit_tail, 0)], dur)
    if s.grit:
        out += 0.15 * s.grit * grains(rng, dur, d * s.grit_rate, s.grit_tc, 1.6)
    out += 0.05 * s.tread * grains(rng, dur, d * 1500, s.tread_tc, 2.2)
    if s.ring:
        out += 0.10 * s.ring * modal(hertz_pulse(0.004), dur, *s.modes(rng))
    if s.squeak and rng.random() < s.squeak:
        add(out, squeak(rng, rng.uniform(0.04, 0.08), rng.uniform(1300, 2600)), 0.05, 0.12)
    return trim(lp(out, s.cutoff) if s.cutoff < 15000 else out)


def land(name: str, rng: Rng, force: float) -> Array:
    """Two feet from height: near-simultaneous strikes, the structure loaded with body weight, breath of clothing, settling grit."""
    s = SURFACES[name]
    dur = 0.75 + 2 * s.grit_tail
    out = silence(dur)
    lag = rng.uniform(0.006, 0.035)
    for i, at in enumerate((0.0, lag)):
        if s.tap:  # soles flat, then heels
            add(out, tap(s, rng, min(1.2, 0.8 + 0.4 * force), dur), at, 1.0 - 0.25 * i)
            add(out, tap(s, rng, 0.6, dur), at + rng.uniform(0.03, 0.06), 0.4)
            continue
        add(out, sole_contact(s, rng, min(1.35, 0.9 + 0.5 * force), dur, rng.uniform(5, 9)), at, 1.1 - 0.15 * i)
        add(out, sole_contact(s, rng, 0.6, dur, 14, 0.6), at + rng.uniform(0.02, 0.045), 0.6)
    mass = hertz_pulse(0.016, 0.3)
    body = modal(mass, dur, [62 * rng.uniform(0.95, 1.05), s.thump_hz * 0.9, s.thump_hz * 1.6], [0.05, max(0.04, s.thump_decay * 1.4), 0.02], [1.0, 0.8, 0.35])
    out += 0.4 * (0.5 + 0.8 * s.thump) * (0.6 + force) * body
    if s.ring:
        out += 0.5 * s.ring * modal(hertz_pulse(0.003), dur, *s.modes(rng)) * (0.7 + force)
    if s.grit > 0.3:
        d = ramp([(0, 0), (0.03, 1), (0.12, 0.4), (0.2 + 2 * s.grit_tail, 0.03), (dur, 0)], dur)
        out += 0.12 * s.grit * grains(rng, dur, d * s.grit_rate * 0.9, s.grit_tc, 1.5)
    n = len(out)
    cloth = bp(rng.standard_normal(n), 500, 4200) * env([(0, 0), (0.035, 1), (0.09, 0.35), (0.2, 0.1), (0.35, 0)], n) * (0.5 + 0.5 * np.abs(slow(rng, n, 40)))
    return trim(lp(out, s.cutoff) + 0.035 * (0.5 + force) * cloth)


# --- Hands -----------------------------------------------------------------


def slap(name: str, rng: Rng, force: float) -> Array:
    """Open palm on a surface: flesh is a slow soft hammer, skin closing the last air gap gives the bright edge."""
    s = SURFACES[name]
    dur = 0.30 + (0.35 if s.ring > 0.7 else 0)
    flesh = hertz_pulse((0.0042 - 0.0012 * force) * (1.2 if s.cutoff < 9000 else 1), 0.35)
    f = np.array([210, 430, 820, 1500, 2500, 3900]) * rng.uniform(0.88, 1.12, 6)
    out = 0.8 * modal(flesh, dur, f, [0.007, 0.006, 0.0042, 0.0026, 0.0016, 0.001], np.array([0.5, 0.9, 1.1, 1.1, 0.8, 0.4]) * rng.uniform(0.7, 1.2, 6))
    fingers = np.sort(rng.uniform(0.0, 0.012, 4))
    for at in fingers:
        add(out, modal(hertz_pulse(0.0018), 0.05, f[2:] * 1.25, [0.003, 0.002, 0.0013, 0.0009], [0.5, 0.6, 0.5, 0.3]), at, 0.35 * rng.uniform(0.6, 1.1))
    n = len(out)
    skin = bp(rng.standard_normal(n), 1800, 9000) * env([(0, 0), (0.0008, 1), (0.004, 0.25), (0.012, 0)], n)
    out += 0.13 * skin * (0.6 + 0.6 * force)
    if s.ring:
        out += 0.4 * s.ring * modal(flesh, dur, *s.modes(rng))
    if s.grit:
        out += 0.05 * s.grit * grains(rng, dur, ramp([(0, 1), (0.03, 0.4), (0.08 + s.grit_tail, 0)], dur) * s.grit_rate * 0.6, s.grit_tc, 1.7)
    out += 0.05 * s.rub * bp(rng.standard_normal(n), 900, 6000) * env([(0, 0), (0.02, 1), (0.09, 0)], n)
    out += 0.12 * s.thump * modal(hertz_pulse(0.007), dur, [130], [0.02], [1])
    return trim(lp(out, s.cutoff))


def grab(name: str, rng: Rng) -> Array:
    """Fingers hooking an edge: heel of hand, then four fingers closing, then skin and glove dust creeping under load."""
    s = SURFACES[name]
    dur = 0.36
    n = secs(dur)
    out = slap(name, rng, 0.35)
    out = np.pad(out, (0, max(0, n - len(out))))[:n] * 0.55
    # Fingers close as one movement. Spaced further apart they sound like applause.
    for at in np.cumsum(rng.uniform(0.0015, 0.006, 4)):
        add(out, modal(hertz_pulse(0.0028), 0.08, np.array([380, 900, 1900, 3200]) * rng.uniform(0.85, 1.2, 4), [0.006, 0.004, 0.002, 0.001], [1, 0.8, 0.5, 0.25]), at,
            0.16 * rng.uniform(0.6, 1.1))
    creep = bp(rng.standard_normal(n), 700, 5200) * env([(0, 0), (0.05, 0.3), (0.11, 1), (0.2, 0.35), (0.34, 0)], n) * np.abs(slow(rng, n, 120)) ** 1.4
    out += 0.09 * (0.4 + s.rub) * creep
    return trim(lp(out, s.cutoff))


# --- Things that ring according to size ------------------------------------

RINGS: dict[str, Modes] = {
    # Handrail tubes between posts; grip and paint keep them short.
    "rail_small": lambda rng: spread(tube_modes(1.1, 0.042, 0.0026, *STEEL, 9), 0.16, 0.55, rng, 0.01),
    "rail_large": lambda rng: spread(tube_modes(2.6, 0.060, 0.0030, *STEEL, 13), 0.22, 0.5, rng, 0.01),
    # A scaffold tube with free ends rings longest.
    "pipe_long": lambda rng: spread(tube_modes(5.2, 0.0483, 0.0032, *STEEL, 22), 0.34, 0.45, rng, 0.01),
    "duct_small": sheet(0.45, 0.7, 0.0008, 60, 0.055),
    "duct_large": sheet(1.5, 1.2, 0.0010, 110, 0.10, slope=0.85),
    "ladder": lambda rng: spread(tube_modes(0.42, 0.022, 0.0020, *STEEL, 7), 0.10, 0.5, rng, 0.015),
    "grating": lambda rng: spread(np.concatenate([tube_modes(0.9, 0.03, 0.0149, *STEEL, 8, "pinned") * k for k in (1.0, 1.07, 1.19)]), 0.07, 0.4, rng, 0.02),
    "mast": lambda rng: spread(tube_modes(6.0, 0.076, 0.0025, *ALU, 26), 0.40, 0.45, rng, 0.01),
    "cable": lambda rng: spread(38.0 * np.arange(1, 40) * np.sqrt(1 + 0.0009 * np.arange(1, 40) ** 2), 0.45, 0.35, rng, 0.002),
}


def ring(name: str, rng: Rng, force: float) -> Array:
    """The structure alone, without the hand or foot that struck it, so the engine can layer it under any contact."""
    f, d, g = RINGS[name](rng)
    sheet_like = name.startswith("duct")
    dur = float(min(2.4, np.max(d) * 5.5))
    # Struck off centre by something soft: higher modes roll off with the contact time.
    pulse = hertz_pulse(0.0016 if sheet_like else 0.0011 - 0.0004 * force, 0.4)
    out = modal(pulse, dur, f, d, g)
    # Doublets: a real tube is never perfectly round, so each mode beats slowly against its twin.
    out += 0.7 * modal(pulse, dur, f * (1 + rng.uniform(0.0008, 0.004, len(f))), d * 0.9, g * rng.uniform(0.5, 1, len(f)))
    if sheet_like:
        # Oil-canning: the panel buckles through and rebounds.
        for at in np.cumsum(rng.uniform(0.02, 0.07, 3)):
            add(out, modal(hertz_pulse(0.006), dur, f[:14] * rng.uniform(0.96, 1.04), d[:14] * 0.7, g[:14]), at, 0.5 * rng.uniform(0.3, 1.0))
    rattle = grains(rng, dur, ramp([(0, 1), (0.04, 0.5), (0.2, 0.05), (dur, 0)], dur) * 320, (0.00008, 0.0003), 1.8)
    out = out / (np.max(np.abs(out)) + 1e-9) + (0.10 if name in ("duct_large", "duct_small", "grating", "ladder") else 0.02) * rattle
    return trim(hp(out, 45), -52)


def fall_body(rng: Rng, force: float) -> Array:
    """A torso meeting a roof: shoulder, hip, forearm. For rolls, knockdowns and pursuers."""
    dur = 0.6
    out = silence(dur)
    for at, w in ((0.0, 1.0), (rng.uniform(0.04, 0.09), 0.8), (rng.uniform(0.11, 0.2), 0.5)):
        pulse = hertz_pulse(rng.uniform(0.011, 0.018), 0.35)
        add(out, modal(pulse, 0.3, np.array([68, 120, 190, 310, 480]) * rng.uniform(0.9, 1.1), [0.035, 0.022, 0.014, 0.009, 0.006], [1, 0.9, 0.6, 0.4, 0.25]), at, 0.9 * w * (0.5 + force))
    n = len(out)
    cloth = shape_noise(rng, n, [(100, -12), (400, 0), (1500, -3), (5000, -12), (12000, -28)])
    return trim(out + 0.06 * cloth * env([(0, 0), (0.02, 1), (0.1, 0.6), (0.2, 0.8), (0.45, 0)], n) * (0.4 + 0.6 * np.abs(slow(rng, n, 25))))


def level(x: Array, target_db: float) -> Array:
    """Levels one-shots by their loudest 50 ms, which tracks perceived impact better than the peak does."""
    k = secs(0.05)
    loud = np.sqrt(np.max(np.convolve(hp(x, 90) ** 2, np.ones(k) / k, "same")) + 1e-20)
    y = x * db(target_db) / loud
    top = np.max(np.abs(y))
    return fade(y * min(1.0, 0.97 / top) if top > 0.97 else y, 0.0002, 0.004)
