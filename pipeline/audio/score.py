"""The score of FlowPK, as code. `sections()` returns every note; instruments.py renders exactly the notes used here.

Identity. The list has 4,112 names. The theme climbs 4 scale steps, then 1, back 1, and falls 2, in lengths of 4, 1, 1 and
2 eighths: one bar of 4/4 that is the number itself. The same cell drives the percussion and the piano ostinato.

Plan.
  Act 1, leave: D minor over a D pedal that never moves. The theme is only ever begun.
  Act 2, cross: the bass starts walking down, the theme is completed, in minor.
  Turn: the theme upside down, over the flattened second.
  Act 3, into the light: the same theme with raised thirds over a bass that starts on G. One bar of B flat remembers.
  Extraction: theme complete, then the instruments leave one at a time.

Time is in eighths from the start of the section, pitch is MIDI. A note is (time, instrument, pitch, length, velocity).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

Note = tuple[float, str, int, float, float]
BAR = 8
CELL = ((0, 4), (4, 1), (5, 1), (6, 2))  # start and length: 4 1 1 2


@dataclass
class Section:
    bars: int
    bpm: float
    layers: dict[str, list[Note]] = field(default_factory=dict)

    def put(self, layer: str, notes: list[Note]) -> Section:
        self.layers.setdefault(layer, []).extend(notes)
        return self


# --- Harmony: bass, then voices from low to high -----------------------------

ACT1 = [(38, (50, 57, 64, 65))] * 2 + [(38, (50, 58, 65, 69))] * 2 + [(38, (50, 58, 64, 67))] * 2 + [(38, (50, 57, 64, 67)), (38, (50, 57, 58, 64))]
ACT2 = [(38, (50, 57, 62, 65)), (36, (48, 57, 62, 65)), (34, (46, 57, 62, 65)), (31, (43, 58, 62, 69)),
        (39, (51, 58, 62, 67)), (38, (50, 58, 62, 65)), (31, (43, 58, 64, 67)), (33, (45, 57, 62, 64))]
ACT2_B = [(41, (53, 60, 63, 68)), (41, (53, 60, 63, 68)), (39, (51, 58, 63, 67)), (39, (51, 58, 63, 67)),
          (37, (49, 56, 60, 65)), (37, (49, 56, 60, 65)), (33, (45, 57, 58, 64)), (33, (45, 57, 61, 64))]
ACT3 = [(31, (43, 59, 62, 66)), (30, (42, 57, 62, 66)), (28, (40, 59, 62, 67)), (35, (47, 57, 62, 66)),
        (31, (43, 59, 62, 66)), (33, (45, 57, 62, 66)), (34, (46, 57, 62, 64)), (33, (45, 57, 62, 64))]
ACT3_B = [(38, (50, 57, 64, 66)), (38, (50, 57, 64, 66)), (35, (47, 57, 62, 64)), (35, (47, 57, 62, 66)),
          (31, (43, 57, 59, 66)), (28, (40, 55, 59, 66)), (34, (46, 57, 62, 64)), (33, (45, 57, 61, 64))]


def cell(pitches: tuple[int, ...], bar: int, instrument: str, vel: float = 0.7, only: int = 4) -> list[Note]:
    """The number, once. `only` leaves it unfinished."""
    accent = (1.0, 0.72, 0.8, 0.9)
    return [(bar * BAR + at, instrument, p, length + 0.8, vel * a) for (at, length), p, a in list(zip(CELL, pitches, accent, strict=True))[:only]]


THEME_MINOR = [cell((62, 69, 70, 69), 0, "piano"), cell((65, 72, 74, 72), 1, "piano"), cell((69, 76, 77, 76), 2, "piano"),
               [(24, "piano", 74, 6, 0.7), (30, "piano", 72, 2.5, 0.5)],
               cell((67, 74, 75, 74), 4, "piano"), cell((70, 77, 79, 77), 5, "piano", 0.78),
               [(48, "piano", 76, 3, 0.8), (51, "piano", 74, 1.5, 0.6), (52, "piano", 72, 2, 0.62), (54, "piano", 70, 2.5, 0.55)], [(56, "piano", 69, 8, 0.66)]]
THEME_MAJOR = [cell((62, 69, 71, 69), 0, "piano"), cell((66, 73, 74, 73), 1, "piano"), cell((69, 76, 78, 76), 2, "piano"),
               [(24, "piano", 74, 6, 0.72), (30, "piano", 73, 2.5, 0.52)],
               cell((71, 78, 79, 78), 4, "piano", 0.76), cell((69, 76, 78, 76), 5, "piano", 0.74),
               [(48, "piano", 74, 3, 0.74), (51, "piano", 76, 1.5, 0.6), (52, "piano", 77, 2, 0.78), (54, "piano", 74, 2.5, 0.6)], [(56, "piano", 76, 4, 0.68), (60, "piano", 74, 5, 0.6)]]


def flat(parts: list[list[Note]], shift: int = 0, octave: int = 0, gain: float = 1.0, instrument: str | None = None) -> list[Note]:
    return [(t + shift * BAR, instrument or i, p + 12 * octave, d, v * gain) for part in parts for t, i, p, d, v in part]


# --- Accompaniment -------------------------------------------------------------


def ostinato(chords, rng: np.random.Generator, density: float, accent: float = 0.62, instrument: str = "bolt", wide: bool = False) -> list[Note]:
    """Prepared strings. The cell is always there; the other eighths fill in with density."""
    out: list[Note] = []
    for b, (_, v) in enumerate(chords):
        lead = (v[0], v[2], v[3], v[1]) if b % 2 == 0 else (v[0], v[3], v[2], v[1])
        for (at, length), p, g in zip(CELL, lead, (1.0, 0.8, 0.86, 0.74), strict=True):
            out.append((b * BAR + at, instrument, p, length, accent * g))
        order = [2, 1, 3, 7] if not wide else [1, 2, 3, 7]
        for k, at in enumerate(order[: int(round(density * 4))]):
            p = v[(k + b) % 3 + (1 if wide else 0)]
            out.append((b * BAR + at, "rubber" if not wide else instrument, p, 1, accent * rng.uniform(0.42, 0.6)))
    return out


def sub(chords, pattern: tuple[tuple[int, float], ...]) -> list[Note]:
    fold = lambda p: p + 12 if p < 31 else p  # below G1 even headphones give up  # noqa: E731
    return [(b * BAR + at, "sub", fold(bass), 2, v) for b, (bass, _) in enumerate(chords) for at, v in pattern]


def reeds(chords, vel: float, voices: tuple[int, ...], every: int = 2, octave: int = 0) -> list[Note]:
    """Sighs, not chords: players take turns, one breath of at most ten eighths each, and between breaths there is air."""
    out: list[Note] = []
    for i, b in enumerate(range(0, len(chords), every)):
        lead = voices[i % len(voices)]
        out.append((b * BAR + 0.2, "reed", chords[b][1][lead] + 12 * octave, 9.5, vel))
        if len(voices) > 1 and i % 2 == 1:
            answer = voices[(i + 1) % len(voices)]
            out.append((b * BAR + 6, "reed", chords[min(b + 1, len(chords) - 1)][1][answer] + 12 * octave, 6.5, vel * 0.8))
    return out


def skin(bars: int, rng: np.random.Generator, level: int) -> list[Note]:
    """Body percussion on the cell. level 1: chest and breath. 2: thighs and hands. 3: the gaps fill with fingers."""
    out: list[Note] = []
    for b in range(bars):
        o = b * BAR
        turn = b % 4 == 3
        if level == 1:
            out += [(o, "chest", 0, 1, 0.8), (o + 4, "chest", 0, 1, 0.5)] + ([(o + 6, "hah", 0, 1, 0.45)] if b % 2 else [])
        elif level == 2:
            out += [(o + 4, "thigh", 0, 1, 0.75), (o + 5, "thigh", 0, 1, 0.5), (o + 6, "clap", 0, 1, 0.62 if turn else 0.42), (o, "stomp", 0, 1, 0.7)]
            if turn:
                out += [(o + 7, "thigh", 0, 1, 0.6), (o + 7.5, "thigh", 0, 1, 0.45)]
        else:
            out += [(o + t, "finger", 0, 1, rng.uniform(0.22, 0.42) * (1.35 if t in (4, 5, 6) else 1)) for t in np.arange(0, 8, 0.5) if t not in (0, 4) and rng.random() < 0.72]
            out += [(o + 2, "clap", 0, 1, 0.5), (o + 6, "clap", 0, 1, 0.8)]
            if turn:
                out += [(o + 7 + k / 3, "thigh", 0, 1, 0.5 + 0.15 * k) for k in range(3)]
    return out


def metal(points: list[tuple[int, int, float, float]]) -> list[Note]:
    """Bowed bars, (bar, pitch, bars held, velocity)."""
    return [(b * BAR, "bowed", p, n * BAR, v) for b, p, n, v in points]


PULSE_SOFT = ((0, 0.75), (4, 0.4))
PULSE_CELL = ((0, 0.9), (4, 0.5), (5, 0.42), (6, 0.6))
PULSE_DRIVE = ((0, 0.95), (2, 0.35), (4, 0.6), (5, 0.45), (6, 0.7))


def act(chords, theme, rng, bpm: float, *, density: float, pulse, reed_voices, metals, wide=False, reed_vel=0.5, answer=None) -> Section:
    s = Section(len(chords), bpm)
    s.put("sub", sub(chords, pulse)).put("keys", ostinato(chords, rng, 0.0, 0.62, wide=wide))
    s.put("fill", [n for n in ostinato(chords, rng, density, 0.56, wide=wide) if n[0] % BAR not in (0, 4, 5, 6)])
    s.put("skin", skin(len(chords), rng, 1)).put("drive", skin(len(chords), rng, 2)).put("rush", skin(len(chords), rng, 3))
    s.put("reed", reeds(chords, reed_vel, reed_voices)).put("metal", metal(metals))
    if theme:
        s.put("theme", theme)
    if answer:
        s.put("theme", answer)
    return s


def sections() -> dict[str, Section]:
    r = np.random.default_rng(4112)
    out: dict[str, Section] = {}
    # Act 1. Begun and dropped: first two notes, then three, then the whole cell once with nobody answering.
    begun = cell((62, 69, 70, 69), 0, "piano", 0.6, 2) + cell((62, 69, 70, 69), 4, "piano", 0.62, 3)
    stated = cell((62, 69, 70, 69), 1, "piano", 0.64) + [(24, "piano", 65, 6, 0.5)] + cell((62, 69, 70, 69), 5, "piano", 0.66, 3) + [(56, "piano", 64, 8, 0.45)]
    out["act1.a"] = act(ACT1, None, r, 84, density=0.25, pulse=PULSE_SOFT, reed_voices=(1,), metals=[(4, 81, 3, 0.4)], reed_vel=0.38)
    out["act1.b"] = act(ACT1, begun, r, 84, density=0.5, pulse=PULSE_SOFT, reed_voices=(1, 2), metals=[(6, 76, 2, 0.4)], reed_vel=0.42)
    out["act1.c"] = act(ACT1[4:] + ACT1[:4], stated, r, 84, density=0.75, pulse=PULSE_CELL, reed_voices=(1, 3), metals=[(0, 81, 2, 0.35), (4, 77, 3, 0.45)], reed_vel=0.46)
    # Act 2.
    out["act2.a"] = act(ACT2, None, r, 90, density=0.75, pulse=PULSE_CELL, reed_voices=(1, 2), metals=[(3, 81, 2, 0.45), (7, 88, 1, 0.4)])
    out["act2.b"] = act(ACT2, flat(THEME_MINOR), r, 90, density=0.75, pulse=PULSE_DRIVE, reed_voices=(0, 1, 2), metals=[(4, 82, 3, 0.4)], reed_vel=0.54)
    out["act2.c"] = act(ACT2_B, None, r, 90, density=1.0, pulse=PULSE_DRIVE, reed_voices=(1, 3), metals=[(0, 84, 2, 0.45), (4, 80, 2, 0.5), (6, 81, 2, 0.6)],
                        answer=cell((65, 72, 73, 72), 1, "piano", 0.7) + cell((63, 70, 72, 70), 3, "piano", 0.7) + cell((61, 68, 70, 68), 5, "piano", 0.72) + [(56, "piano", 69, 8, 0.7)])
    # The theme low, in the bolts, with the reed holding above it: for when the ground is winning.
    out["act2.d"] = act(ACT2, flat(THEME_MINOR, octave=-1, gain=0.95, instrument="bolt"), r, 90, density=0.5, pulse=PULSE_CELL, reed_voices=(3,), metals=[(0, 81, 4, 0.35)], reed_vel=0.6)
    # Act 3.
    out["act3.a"] = act(ACT3, None, r, 96, density=1.0, pulse=PULSE_CELL, reed_voices=(1, 2, 3), metals=[(6, 88, 2, 0.4)], wide=True)
    out["act3.b"] = act(ACT3, flat(THEME_MAJOR), r, 96, density=1.0, pulse=PULSE_DRIVE, reed_voices=(1, 2, 3), metals=[(0, 86, 2, 0.35), (6, 88, 2, 0.45)], wide=True, reed_vel=0.58)
    out["act3.c"] = act(ACT3_B, cell((66, 73, 74, 73), 1, "piano", 0.66) + cell((69, 76, 78, 76), 3, "piano", 0.7) + cell((71, 78, 79, 78), 5, "piano", 0.76) + [(48, "piano", 77, 6, 0.8), (56, "piano", 76, 7, 0.66)],
                        r, 96, density=0.75, pulse=PULSE_CELL, reed_voices=(1, 2), metals=[(0, 81, 4, 0.4), (6, 82, 2, 0.5)], wide=True)

    # Intro, 21 bars at 84 = 60 s. The rhythm of the number on one string, then its pitches, then the body joins.
    # The last bar stops after 4, 1, 1: the player's first downbeat in Act 1 is the missing 2.
    i = Section(21, 84)
    i.put("reed", [(0, "reed", 50, 14, 0.42), (18, "reed", 57, 12, 0.34)] + reeds(ACT1, 0.4, (1, 2)) [0:0])
    i.put("theme", cell((62,) * 4, 4, "rubber", 0.6) + cell((62,) * 4, 6, "rubber", 0.66) + cell((62, 69, 70, 69), 8, "piano", 0.55, 2) + cell((62, 69, 70, 69), 10, "piano", 0.6, 3))
    i.put("reed", [(n[0] + 12 * BAR, *n[1:]) for n in reeds(ACT1, 0.42, (1, 2))])
    i.put("metal", metal([(7, 81, 3, 0.35), (11, 76, 2, 0.4), (17, 82, 3, 0.5)]))
    i.put("skin", [(b * BAR + t, "chest", 0, 1, v) for b in range(11, 20) for t, v in ((0, 0.7), (4, 0.45))])
    i.put("sub", [(n[0] + 12 * BAR, *n[1:]) for n in sub(ACT1, PULSE_SOFT)])
    i.put("keys", [(n[0] + 14 * BAR, *n[1:4], n[4] * (0.6 + 0.4 * n[0] / 48)) for n in ostinato(ACT1[2:] , r, 0.5, 0.56)])
    i.put("theme", cell((62, 69, 70, 69), 20, "piano", 0.7, 3) + cell((50, 57, 58, 57), 20, "bolt", 0.7, 3))
    out["intro"] = i

    # Turn, 10 bars at 88 = 27 s. Everything stops; the theme falls instead of climbing; the bass finds A and pushes.
    t = Section(10, 88)
    t.put("keys", [(0, "bolt", p, 8, 0.95) for p in (38, 39, 45, 50)] + [(0, "bolt", 56, 8, 0.7)])
    t.put("sub", [(0, "sub", 39, 4, 1.0)] + [(b * BAR + at, "sub", 33, 2, 0.5 + 0.08 * (b - 6) + 0.1 * (at == 0)) for b in range(6, 10) for at in ((0, 4) if b < 8 else (0, 2, 4, 5, 6))])
    t.put("metal", metal([(0, 82, 3, 0.6), (3, 81, 3, 0.45), (6, 88, 4, 0.55)]))
    t.put("theme", cell((74, 67, 66, 67), 3, "piano", 0.6) + cell((72, 65, 63, 65), 4, "piano", 0.6) + [(40, "piano", 61, 7, 0.6)] + cell((69, 62, 61, 62), 6, "piano", 0.66, 3))
    t.put("reed", [(17, "reed", 51, 14, 0.5), (32, "reed", 49, 12, 0.5), (48, "reed", 57, 30, 0.55), (49, "reed", 62, 14, 0.45), (64, "reed", 61, 14, 0.5)])
    t.put("drive", [(b * BAR + at, "thigh", 0, 1, 0.4 + 0.1 * (b - 7)) for b in range(7, 10) for at in (4, 5, 6)] + [(76, "stomp", 0, 1, 0.7), (78, "clap", 0, 1, 0.8), (79, "clap", 0, 1, 0.9)])
    out["turn"] = t

    # Extraction, 30 bars at 92 = 78 s.
    e = Section(30, 92)
    full = act(ACT3, flat(THEME_MAJOR, gain=1.05), r, 92, density=1.0, pulse=PULSE_DRIVE, reed_voices=(1, 2, 3), metals=[(0, 86, 4, 0.45), (4, 83, 4, 0.45)], wide=True, reed_vel=0.6)
    for name, notes in full.layers.items():
        e.put(name, notes)
    e.put("theme", [(n[0], n[1], n[2] + 12, n[3], n[4] * 0.42) for n in flat(THEME_MAJOR)])
    e.put("reed", [(n[0] + 64, *n[1:4], n[4] * 0.85) for n in reeds(ACT3, 0.55, (1, 2, 3))])
    e.put("keys", [(n[0] + 64, *n[1:4], n[4] * (1 - n[0] / 90)) for n in ostinato(ACT3, r, 0.25, 0.5, wide=True)])
    e.put("sub", [(n[0] + 64, *n[1:4], n[4] * 0.7) for n in sub(ACT3[:6], PULSE_SOFT)])
    e.put("theme", [(t0 * 2 + 128, i0, p, d * 2, v * 0.8) for t0, i0, p, d, v in cell((62, 69, 71, 69), 0, "piano") + cell((66, 73, 74, 73), 1, "piano")])
    e.put("reed", [(130, "reed", 55, 26, 0.42), (161, "reed", 50, 26, 0.45), (162, "reed", 57, 26, 0.4)])
    e.put("metal", metal([(20, 78, 4, 0.35), (24, 81, 4, 0.35)]))
    # Alone, complete, for the first and last time.
    e.put("theme", cell((62, 69, 71, 69), 26, "piano", 0.5) + [(224, "piano", 62, 14, 0.42), (224.1, "piano", 50, 14, 0.4)])
    out["extraction"] = e

    # Menu, 32 bars at 63 = 122 s, then round again. A room, one player, long gaps.
    m = Section(32, 63)
    m.put("theme", cell((62, 69, 70, 69), 1, "piano", 0.42) + [(24, "piano", 57, 8, 0.32), (24.1, "piano", 50, 8, 0.34)]
          + cell((65, 72, 74, 72), 8, "piano", 0.42) + [(80, "piano", 65, 8, 0.32), (80.1, "piano", 46, 8, 0.36)]
          + cell((62, 69, 70, 69), 14, "piano", 0.4, 3) + [(152, "piano", 67, 7, 0.36), (152.1, "piano", 43, 8, 0.34)]
          + cell((62, 69, 71, 69), 21, "piano", 0.44) + [(184, "piano", 66, 8, 0.36), (184.1, "piano", 42, 8, 0.34), (200, "piano", 64, 8, 0.32), (200.1, "piano", 45, 8, 0.32)])
    m.put("reed", [(b * BAR, "reed", p, 13, 0.32) for b, p in ((4, 50), (6, 57), (11, 58), (17, 55), (18, 50), (24, 57), (26, 50))])
    m.put("metal", metal([(12, 81, 3, 0.25), (20, 78, 3, 0.25), (28, 81, 3, 0.22)]))
    m.put("keys", cell((38, 45, 46, 45), 28, "bolt", 0.4, 1) + [(5 * BAR + 4, "rubber", 62, 1, 0.3), (5 * BAR + 5, "rubber", 62, 1, 0.3), (5 * BAR + 6, "rubber", 62, 2, 0.32)])
    out["menu"] = m
    return out


# Order of the eight-bar sections within an act. The engine walks this list and starts again after the last one.
FORMS = {"act1": ["act1.a", "act1.b", "act1.a", "act1.c"], "act2": ["act2.a", "act2.b", "act2.c", "act2.d", "act2.b"], "act3": ["act3.a", "act3.b", "act3.c", "act3.b"]}


def used() -> dict[tuple[str, int], float]:
    """Every (instrument, pitch) in the score with the longest time it must sound, seconds."""
    need: dict[tuple[str, int], float] = {}
    for s in sections().values():
        for notes in s.layers.values():
            for _, i, p, d, _ in notes:
                need[(i, p)] = max(need.get((i, p), 0.0), d * 30 / s.bpm)
    return need


def export() -> dict:
    return {
        "forms": FORMS,
        "sections": {
            k: {"bars": s.bars, "bpm": s.bpm, "layers": {n: [[round(t, 3), f"note.{i}.{p}" if p else f"note.{i}", round(d, 2), round(min(1.0, v), 3)] for t, i, p, d, v in sorted(notes)] for n, notes in s.layers.items()}}
            for k, s in sections().items()
        },
    }
