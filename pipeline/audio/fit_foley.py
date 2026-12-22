"""Fits the level of each contact component to recordings. Prints Surface fields to copy into foley.SURFACES.

uv run python -m audio.fit_foley [surface ...]
"""

import sys
from dataclasses import replace

import numpy as np
from scipy.optimize import minimize

from . import foley
from .check_foley import PAIRS
from .measure import BANDS, band_profile, events, reference

PARTS = ("slap", "tread", "grit", "rub", "ring", "thump")
USE = (BANDS > 95) & (BANDS < 13000)  # below and above, recordings show microphone and codec, not shoe


def main() -> None:
    for name in sys.argv[1:] or PAIRS:
        s = foley.SURFACES[name]
        groups = [g for g in (events(x) for x in reference(PAIRS[name]).values()) if len(g) >= 2]
        target = np.mean([np.mean([band_profile(x) for x in g], axis=0) for g in groups], axis=0)
        power = []
        for part in PARTS:
            foley.SURFACES["_"] = replace(s, squeak=0.0, **{p: (1.0 if p == part else 0.0) for p in PARTS})
            rng = np.random.default_rng(3)
            xs = [np.pad(foley.strike("_", rng, f), (0, 24000))[:16800] for f in np.linspace(0.5, 0.95, 8)]
            f = np.fft.rfftfreq(16800, 1 / 48000)
            p = np.mean([np.abs(np.fft.rfft(x)) ** 2 for x in xs], axis=0)
            power.append([p[(f >= b * 2 ** (-1 / 6)) & (f < b * 2 ** (1 / 6))].sum() for b in BANDS])
        m = np.array(power)
        prior = np.log([max(getattr(s, p), 0.02) for p in PARTS])

        def error(g, m=m, target=target, prior=prior):
            y = 10 * np.log10((np.exp(2 * g[:-1]) @ m) + 1e-12) + g[-1]
            d = (y - target)[USE]
            return np.sum(np.sqrt(d**2 + 1)) + 0.9 * np.sum((g[:-1] - prior) ** 2)

        r = minimize(error, np.append(prior, 0.0), method="Powell", options={"maxiter": 20000})
        gain = np.exp(r.x[:-1])
        y = 10 * np.log10(np.exp(2 * r.x[:-1]) @ m + 1e-12) + r.x[-1]
        print(name, ", ".join(f"{p}={g:.2f}" for p, g in zip(PARTS, gain / gain.max() * 1.6, strict=True)),
              f"| residual {np.abs((y - target)[USE]).mean():.1f} dB |", " ".join(f"{int(b)}:{d:+.0f}" for b, d in zip(BANDS[USE][::2], (y - target)[USE][::2], strict=True)))


if __name__ == "__main__":
    main()
