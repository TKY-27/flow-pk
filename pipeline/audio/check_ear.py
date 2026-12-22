"""Are our steps as close to real steps as real steps are to each other? Judged by CLAP embeddings, run locally.

GPU_PRIORITY=3 ../tools/gpu-lock.sh uv run --with torch --with transformers python -m audio.check_ear [surface ...]

Conditions must match or the answer is worthless: recordings carry room tone under every event and synthesis does not, so
ours get the same floor, the same sequence and, in the second column, the same space and bed. Hand claps are the control.
"""

import sys

import numpy as np
import torch
from scipy.signal import fftconvolve
from transformers import ClapModel, ClapProcessor

from . import foley, instruments, rirs
from .check_foley import PAIRS
from .dsp import shape_noise
from .measure import events, reference

NAME = "laion/clap-htsat-unfused"
SPACE = {"wood": "room", "tile": "hall", "carpet": "corridor"}
WINDOW = np.interp(np.arange(14400) / 48000, [0, 0.02, 0.2, 0.3], [0, 1, 1, 0])


def sequence(rng, strike, ir) -> np.ndarray:
    out = np.zeros(48000 * 5)
    for k in range(13):
        i = int((k * 0.36 + rng.normal(0, 0.008) + 0.03) * 48000)
        x = strike(rng)[: len(out) - i]
        out[i : i + len(x)] += x
    if ir is not None:
        out = 0.62 * out + fftconvolve(out, ir)[: len(out)]
        out = out / np.abs(out).max() + 0.008 * shape_noise(rng, len(out), [(40, 0), (200, -6), (1000, -16), (4000, -28), (16000, -45)])
    return (out / np.abs(out).max()).astype(np.float32)


def with_room_tone(x, rng) -> np.ndarray:
    y = np.pad(x, (960, 14400))[:14400]
    tone = shape_noise(rng, 14400, [(60, 0), (200, -4), (800, -10), (3000, -18), (12000, -30)])
    return (y + 0.02 * np.abs(x).max() * tone) * WINDOW


def main() -> None:
    torch.set_num_threads(4)
    model, proc = ClapModel.from_pretrained(NAME).eval(), ClapProcessor.from_pretrained(NAME)

    @torch.no_grad()
    def hear(xs):
        t = model.get_audio_features(**proc(audio=xs, sampling_rate=48000, return_tensors="pt"))
        return torch.nn.functional.normalize(getattr(t, "pooler_output", t), dim=-1).numpy()

    print("likeness to real steps: dry with room tone | in its space with the city bed")
    for name in sys.argv[1:] or PAIRS:
        groups = [g for g in (events(x, 0.3) for x in reference(PAIRS[name]).values()) if len(g) >= 4]
        if len(groups) < 2:
            groups = [g[k::2] for g in groups for k in (0, 1)]
        ir = rirs.render(SPACE.get(name, "street"))[:, 0]
        makers = {"ours": lambda r, n=name: with_room_tone(foley.strike(n, r, r.uniform(0.6, 1)), r), "hand claps": lambda r: with_room_tone(instruments.clap(r), r)}
        line = f"{name:12s}"
        real = []
        for space in (None, ir):
            e = hear([sequence(np.random.default_rng(k), lambda r, g=g: g[r.integers(len(g))] * WINDOW, space) for k, g in enumerate(groups)])
            real.append(e)
        line += "real " + " | ".join(f"{(e @ e.T)[~np.eye(len(e), dtype=bool)].mean():.2f}" for e in real)
        for label, make in makers.items():
            line += f"   {label} " + " | ".join(f"{(hear([sequence(np.random.default_rng(k), make, space) for k in range(6)]) @ e.T).mean():.2f}" for space, e in zip((None, ir), real, strict=True))
        print(line, flush=True)


if __name__ == "__main__":
    main()
