"""Looks at rendered takes: loudness, clipping, silence, stereo, and an annotated spectrogram per take.

uv run python -m audio.check_bed [take ...]   (after render_bed.mjs)
"""

from __future__ import annotations

import json
import sys

import cv2
import numpy as np
from scipy.io import wavfile

from .dsp import bp
from .measure import ROOT, loudness, spectrogram

BED = ROOT / "build/audio/bed"


def main() -> None:
    for name in sys.argv[1:] or sorted(p.stem for p in BED.glob("*.wav")):
        _, pcm = wavfile.read(BED / f"{name}.wav")
        x = pcm.astype(np.float64) / 32768
        log = json.loads((BED / f"{name}.json").read_text())
        level = loudness(BED / f"{name}.wav")
        rms = lambda v: 10 * np.log10(np.mean(v**2) + 1e-12)  # noqa: E731
        side = rms(x[:, 0] - x[:, 1]) - rms(x[:, 0] + x[:, 1])
        print(f"{name:10s} {level['lufs']:6.1f} LUFS  range {level['lra']:4.1f} LU  peak {level['peak_db']:5.1f} dBTP  side/mid {side:5.1f} dB  "
              f"clipped {np.mean(np.abs(x) > 0.99) * 100:.3f}%  dc {x.mean():+.4f}")
        # How far events stand above the bed, per band: 95th against 40th percentile of 12 ms levels.
        parts = []
        for lo, hi in ((60, 250), (250, 1200), (1200, 7000)):
            y = bp(x.mean(1), lo, hi)
            e = 10 * np.log10(np.mean(y[: len(y) // 576 * 576].reshape(-1, 576) ** 2, axis=1) + 1e-10)
            parts.append(f"{lo}-{hi} Hz {np.percentile(e, 40):.0f}+{np.percentile(e, 95) - np.percentile(e, 40):.0f}")
        print("           bed+events dB:", ", ".join(parts))
        seconds = len(x) / 48000
        width = int(min(1900, max(700, seconds * 22)))
        img = cv2.applyColorMap((spectrogram(x.mean(1), width, 300) * 255).astype(np.uint8), cv2.COLORMAP_MAGMA)
        band = np.zeros((64, width, 3), np.uint8)
        for t in range(0, int(seconds) + 1, 5):
            cv2.putText(band, f"{t}s", (int(t / seconds * width) + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (160, 160, 160), 1, cv2.LINE_AA)
        last = {}
        for e in log:
            px = int(e["t"] / seconds * width)
            space = max(e["spaces"], key=e["spaces"].get) if e["spaces"] else "?"
            for row, value in ((28, f"{e['zone']}/{space}"), (44, e["mix"]), (60, e["music"]["section"] + (" -" if e["music"]["silent"] else ""))):
                if last.get(row) != value:
                    cv2.putText(band, value, (px + 2, row), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
                    last[row] = value
        cv2.imwrite(str(BED / f"{name}.png"), np.vstack([img, band]))


if __name__ == "__main__":
    main()
