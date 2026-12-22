"""Synthesised contacts against recordings. uv run python -m audio.check_foley [surface ...]"""

from __future__ import annotations

import sys

import numpy as np

from . import foley
from .measure import BANDS, ROOT, compare, events, reference, shape, sheet

PAIRS = {"gravel": "step_gravel", "concrete": "step_concrete", "tile": "step_tile", "wood": "step_wood", "sheet_metal": "step_metal",
         "carpet": "step_carpet", "soil": "step_soil"}
KEYS = ("centroid", "attack_ms", "t20_ms", "crest_db")


def main() -> None:
    rows = []
    for name in sys.argv[1:] or PAIRS:
        rng = np.random.default_rng(7)
        ours = [foley.strike(name, rng, f) for f in np.linspace(0.45, 0.95, 10)]
        padded = [np.pad(x, (960, 0))[: 16800] for x in ours]
        padded = [np.pad(x, (0, 16800 - len(x))) for x in padded]
        groups = [g for g in (events(x) for x in reference(PAIRS[name]).values()) if len(g) >= 2]
        c = compare(padded, groups)
        flat = [e for g in groups for e in g]
        med = lambda xs: " ".join(f"{k}={np.median([shape(x)[k] for x in xs]):.0f}" for k in KEYS)  # noqa: E731, B023
        print(f"\n{name}: band distance {c['dist']:.1f} dB, recordings differ by {c['spread']:.1f} dB ({len(groups)} recordings, {len(flat)} steps)")
        print("  delta dB:", " ".join(f"{int(b)}:{d:+.0f}" for b, d in zip(BANDS[::2], c["delta"][::2], strict=True)))
        print("  ours", med(padded), "\n  real", med(flat))
        picks = [groups[i % len(groups)][len(groups[i % len(groups)]) // 2] for i in range(3)]
        rows.append([(f"ours {name}", padded[2]), ("ours", padded[6]), ("ours", padded[9])] + [("REAL", p) for p in picks])
    sheet(rows, ROOT / "build/audio/check_foley.png")


if __name__ == "__main__":
    main()
