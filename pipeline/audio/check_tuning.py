"""Pitch of every tuned note in the shipped score file against equal temperament. uv run python -m audio.check_tuning"""

import json

import numpy as np

from .bank import OUT
from .instruments import hz
from .measure import load


def main() -> None:
    clips = json.loads((OUT / "manifest.json").read_text())["clips"]
    x = load(OUT / "score.opus")
    worst: dict[str, list[tuple[float, str]]] = {}
    for name, c in clips.items():
        part = name.split(".")
        if c["file"] != "score" or len(part) != 3 or part[1] == "sub":
            continue
        a, d = c["at"][0]
        skip = 0.6 if part[1] in ("reed", "bowed") else 0.05
        y = x[int((a + skip) * 48000) : int((a + min(d, skip + 1.6)) * 48000)]
        n = 1 << 19
        spec, f = np.abs(np.fft.rfft(y * np.hanning(len(y)), n)), np.fft.rfftfreq(n, 1 / 48000)
        want = hz(int(part[2]))
        near = (f > want * 0.955) & (f < want * 1.047)
        got = f[near][np.argmax(spec[near])]
        worst.setdefault(part[1], []).append((1200 * np.log2(got / want), name))
    for instrument, errors in worst.items():
        cents = np.array([e for e, _ in errors])
        far = max(errors, key=lambda e: abs(e[0]))
        print(f"{instrument:7s} {len(errors):3d} notes, mean {cents.mean():+.1f} cents, worst {far[0]:+.1f} ({far[1]})")


if __name__ == "__main__":
    main()
