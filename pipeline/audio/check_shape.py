"""Average envelope of real steps and ours, aligned at the onset, per band. uv run python -m audio.check_shape [surface ...]"""

import sys

import numpy as np

from . import foley
from .check_foley import PAIRS
from .dsp import SR, bp
from .measure import events, reference

BANDS = ((120, 500), (500, 2000), (2000, 9000))
MS = np.array([-8, -4, 0, 2, 4, 7, 11, 16, 22, 30, 40, 55, 75, 100, 140, 190, 260])


def profile(x: np.ndarray) -> np.ndarray:
    """dB below the event's own peak at the times above; the onset is where the 1 ms envelope first passes a third of it."""
    out = []
    k = np.ones(SR // 1000) / (SR // 1000)
    full = np.sqrt(np.convolve(bp(x, 300, 9000) ** 2, k, "same"))
    p = int(np.argmax(full))
    on = np.nonzero(full[max(0, p - 2400) : p + 1] > full[p] / 3)[0][0] + max(0, p - 2400)
    for lo, hi in BANDS:
        e = np.sqrt(np.convolve(bp(x, lo, hi) ** 2, np.ones(96) / 96, "same"))
        at = np.clip(on + MS * SR // 1000, 0, len(x) - 1)
        out.append(20 * np.log10(e[at] / e.max() + 1e-4))
    return np.array(out)


def main() -> None:
    print("ms".ljust(18), " ".join(f"{m:4d}" for m in MS))
    for name in sys.argv[1:] or PAIRS:
        rec = [g for g in (events(x, 0.34) for x in reference(PAIRS[name]).values()) if len(g) >= 3]
        rng = np.random.default_rng(3)
        ours = [np.pad(foley.strike(name, rng, f), (1200, SR))[: int(0.36 * SR)] for f in np.linspace(0.6, 1, 16)]
        real = np.median([np.median([profile(e) for e in g], axis=0) for g in rec], axis=0)
        mine = np.median([profile(x) for x in ours], axis=0)
        for b, (lo, _) in enumerate(BANDS):
            print(f"{name[:9]:9s} {lo:4d} real", " ".join(f"{v:4.0f}" for v in real[b]))
            print(f"{'':14s} ours", " ".join(f"{v:4.0f}" for v in mine[b]))


if __name__ == "__main__":
    main()
