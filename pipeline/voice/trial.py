"""Render a few finished masters through their treatment and draw them: uv run python trial.py <id> ..."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

import build
from lines import all_lines
from measure import figure

build.AUDIO = build.ROOT / "build/voice/trial"
build.AUDIO.mkdir(parents=True, exist_ok=True)
byid, items = {x["id"]: x for x in all_lines()}, []
for i in sys.argv[1:]:
    audio, sr = sf.read(build.MASTERS / f"{i}.flac")
    edge = np.linspace(0.05, len(audio) / sr - 0.05, len(build.display(byid[i])) + 1)
    r = build.render(byid[i], [[float(a), float(b)] for a, b in zip(edge, edge[1:])])
    wav = build.AUDIO / f"{i}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(build.AUDIO / Path(r["audio"]).name), str(wav)], check=True)
    items.append((f"{i} [{r['treatment']}] {r['duration']}s", str(wav)))
figure(items, str(build.AUDIO / "trial.png"))
