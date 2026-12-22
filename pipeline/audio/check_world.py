"""Synthesised body and world sounds against recordings, in the measure that fits each: events or continuous.

uv run python -m audio.check_world [name ...]
"""

import sys

import numpy as np

from . import body, world
from .foley import RINGS, ring, slap
from .measure import BANDS, ROOT, compare, events, load, modulation, reference, shape, sheet

R = np.random.default_rng
mono = lambda x: x.mean(1) if x.ndim == 2 else x  # noqa: E731

# name: (our renders, reference class, event length in seconds or None for continuous)
CASES = {
    "breath": (lambda r: [np.concatenate([np.concatenate([body.breath(r, "in", e), np.zeros(1500), body.breath(r, "out", e), np.zeros(3000)]) for _ in range(5)]) for e in (0.5, 0.8, 1.0)], "breath", None),
    "heart": (lambda r: [body.heart(r, h) for h in (0.2, 0.6, 1.0)], "heart", 0.45),
    "gun_near": (lambda r: [world.gun_near(r) for _ in range(4)], "gun", 0.6),
    "gun_own": (lambda r: [world.gun_own(r) for _ in range(4)], "gun_suppressed", 0.4),
    "bullet_pass": (lambda r: [world.bullet_pass(r, c) for c in (0.4, 0.7, 1.0)], "bullet_pass", 0.35),
    "bullet_hit": (lambda r: [world.bullet_hit(r, s) for s in ("concrete", "steel", "sheet_metal")], "bullet_impact", 0.5),
    "glass": (lambda r: [world.glass_break(r, s) for s in (0.3, 0.6, 1.0)], "glass", 1.8),
    "arc": (lambda r: [world.arc(r, 0.8) for _ in range(3)], "arc", None),
    "foam": (lambda r: [world.foam(r, s) for s in ("splat", "swell", "crumble")], "foam", None),
    "sea": (lambda r: [mono(world.sea(r, 12)) for _ in range(2)], "sea", None),
    "traffic": (lambda r: [mono(world.traffic(r, 12)) for _ in range(2)], "traffic", None),
    "gull": (lambda r: [world.gull(r, k) for k in range(3)], "gull", 0.6),
    "flag": (lambda r: [world.flag(r, 6) for _ in range(2)], "flag", None),
    "tram": (lambda r: [world.tram_bell(r)], "tram", 1.5),
    "room": (lambda r: [mono(world.room_tone(r, k, 6)) for k in ("office", "stair", "corridor")], "room", None),
    "rail": (lambda r: [ring(k, r, 0.6) for k in list(RINGS)[:4]], "rail", 0.8),
    "slap": (lambda r: [slap(k, r, 0.7) for k in ("plaster", "concrete", "brick")], "slap", 0.25),
}

# Live kernels, rendered beforehand by render_kernels.mjs.
for cls in ("wind_ear", "wind_whistle", "slide", "cloth", "drone", "heli", "hvac"):
    CASES[cls] = (lambda r, c=cls: [load(p)[24000:] for p in sorted((ROOT / "build/audio/kernels").glob(f"{c}__*.wav"))], cls, None)


def main() -> None:
    rows = []
    for name in sys.argv[1:] or CASES:
        make, cls, length = CASES[name]
        ours, refs = make(R(11)), reference(cls)
        if not refs:
            print(f"{name}: no recordings yet")
            continue
        if length:
            fit = lambda x: np.pad(x, (960, int(length * 48000)))[: int(length * 48000)]  # noqa: E731, B023
            ours = [fit(x) for x in ours]
            groups = [g for g in (events(x, length, max(0.18, length * 0.8), 8) for x in refs.values()) if g]
        else:
            groups = [[x] for x in refs.values() if len(x) > 24000]
        c = compare(ours, groups)
        flat = [e for g in groups for e in g]
        print(f"{name:12s} band {c['dist']:.1f} (spread {c['spread']:.1f}, {len(groups)} rec)", end="")
        if length:
            m = lambda xs, k: np.median([shape(x)[k] for x in xs])  # noqa: E731
            print("".join(f" | {k} {m(ours, k):.0f}/{m(flat, k):.0f}" for k in ("centroid", "attack_ms", "t20_ms", "crest_db")))
        else:
            d = compare(ours, groups, modulation)
            print(f" | modulation {d['dist']:.1f} (spread {d['spread']:.1f})")
        print("   ", " ".join(f"{int(b)}:{d:+.0f}" for b, d in zip(BANDS[::2], c["delta"][::2], strict=True)))
        reals = [groups[i % len(groups)][0] for i in range(3)]
        cut = lambda x: x[: 48000 * 6]  # noqa: E731
        rows.append([(f"ours {name}", cut(ours[i % len(ours)])) for i in range(3)] + [("REAL", cut(x)) for x in reals])
    if rows:
        sheet(rows, ROOT / "build/audio/check_world.png")


if __name__ == "__main__":
    main()
