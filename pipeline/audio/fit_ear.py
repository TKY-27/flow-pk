"""Searches physical contact parameters for the steps an independent listener takes for real ones.

../tools/gpu-lock.sh uv run --with torch --with transformers python -m audio.fit_ear concrete [wood ...]

The objective is CLAP similarity to recorded steps on the same surface plus the margin of the right description over
"claps and stomps", minus a penalty once the third-octave profile leaves the recordings' own spread. Only parameters with a
physical meaning move, and only within a factor of about four.
"""

import sys
from dataclasses import replace

import numpy as np
import torch
from scipy.signal import fftconvolve
from transformers import ClapModel, ClapProcessor

from . import foley, rirs
from .check_foley import PAIRS
from .dsp import shape_noise
from .measure import band_profile, events, reference

NAME = "laion/clap-htsat-unfused"
FIELDS = ("slap", "slap_tc", "slap_hz", "tread", "grit", "grit_rate", "grit_tail", "rub", "ring", "thump", "sole", "heel", "gap", "late")
TEXT = {"concrete": "footsteps running on concrete", "wood": "footsteps running on wooden planks", "sheet_metal": "footsteps running on a metal roof", "tile": "footsteps running on a tile floor",
        "carpet": "footsteps running on carpet", "gravel": "footsteps running on gravel", "soil": "footsteps running on dirt"}
ROOM = {"wood": "room", "carpet": "corridor", "tile": "hall"}
ROUNDS, POOL = 7, 28


def sequence(rng, strike, pushes, ir) -> np.ndarray:
    out = np.zeros(48000 * 5)
    for k in range(13):
        i = int((k * 0.36 + rng.normal(0, 0.008) + 0.03) * 48000)
        for x, at in ((strike(rng), i), (0.45 * pushes(rng), i + 9600)):
            m = min(len(x), len(out) - at)
            out[at : at + m] += x[:m]
    if ir is not None:
        out = 0.62 * out + fftconvolve(out, ir)[: len(out)]
        out = out / np.abs(out).max() + 0.008 * shape_noise(rng, len(out), [(40, 0), (200, -6), (1000, -16), (4000, -28), (16000, -45)])
    return (out / np.abs(out).max()).astype(np.float32)


def main() -> None:
    torch.set_num_threads(4)
    model, proc = ClapModel.from_pretrained(NAME).eval(), ClapProcessor.from_pretrained(NAME)
    unit = lambda t: torch.nn.functional.normalize(getattr(t, "pooler_output", t), dim=-1).numpy()  # noqa: E731

    @torch.no_grad()
    def hear(xs):
        return np.concatenate([unit(model.get_audio_features(**proc(audio=xs[i : i + 14], sampling_rate=48000, return_tensors="pt"))) for i in range(0, len(xs), 14)])

    for name in sys.argv[1:]:
        with torch.no_grad():
            right, wrong = unit(model.get_text_features(**proc(text=[TEXT[name], "body percussion with claps and stomps"], return_tensors="pt", padding=True)))
        groups = [g for g in (events(x, 0.3) for x in reference(PAIRS[name]).values()) if len(g) >= 4]
        window = np.interp(np.arange(14400) / 48000, [0, 0.02, 0.2, 0.3], [0, 1, 1, 0])
        rng = np.random.default_rng(0)
        real = hear([sequence(rng, lambda r, g=g: g[r.integers(len(g))] * window, lambda r: np.zeros(10), None) for g in groups])
        target = np.mean([np.mean([band_profile(x) for x in g], axis=0) for g in groups], axis=0)
        spread = np.mean([np.abs(np.mean([band_profile(x) for x in g], axis=0) - target).mean() for g in groups])
        ir = rirs.render(ROOM.get(name, "street"))[:, 0]
        base = foley.SURFACES[name]
        start = np.log([max(getattr(base, f), 0.0008 if f == "slap_tc" else 0.01) for f in FIELDS])

        def score(g, seeds=(1, 2), base=base, ir=ir, real=real, target=target, spread=spread, right=right, wrong=wrong):
            s = replace(base, squeak=0.0, **dict(zip(FIELDS, np.exp(g).tolist(), strict=True)))
            foley.SURFACES["_"] = s
            xs = [sequence(np.random.default_rng(k), lambda r: foley.strike("_", r, r.uniform(0.6, 1)), lambda r: foley.push("_", r), ir) for k in seeds]
            r = np.random.default_rng(5)
            off = np.abs(np.mean([band_profile(foley.strike("_", r, f)) for f in np.linspace(0.6, 1, 6)], axis=0) - target)[3:].mean()
            return xs, off

        def rate(gs, seeds=(1, 2)):
            made = [score(g, seeds) for g in gs]
            e = hear([x for xs, _ in made for x in xs]).reshape(len(gs), len(seeds), -1).mean(1)
            like, text, stomp = (e @ real.T).mean(1), e @ right, e @ wrong
            off = np.array([o for _, o in made])
            return like + 0.6 * text - 0.5 * stomp - 0.02 * np.clip(off - spread, 0, None), like, text, stomp, off

        rng = np.random.default_rng(1)
        mean, width = start.copy(), np.full(len(FIELDS), 0.5)
        first = rate([start])
        for _ in range(ROUNDS):
            pool = [mean] + [np.clip(mean + rng.normal(0, width), start - 1.4, start + 1.4) for _ in range(POOL - 1)]
            order = np.argsort(-rate(pool)[0])[:7]
            best = np.array(pool)[order]
            mean, width = best.mean(0), best.std(0) * 0.9 + 0.06
        last, check = rate([mean]), rate([mean], (11, 12, 13))
        show = lambda r: f"like real {r[1][0]:.2f}, right words {r[2][0]:.2f}, claps {r[3][0]:.2f}, spectrum off {r[4][0]:.1f} dB"  # noqa: E731
        ref = f"real steps: like each other {np.mean((real @ real.T)[~np.eye(len(real), dtype=bool)]):.2f}, right words {(real @ right).mean():.2f}, claps {(real @ wrong).mean():.2f}, spread {spread:.1f} dB"
        print(f"{name}\n  before {show(first)}\n  after  {show(last)}\n  unseen seeds {show(check)}\n  {ref}")
        print("  " + ", ".join(f"{f}={v:.4g}" for f, v in zip(FIELDS, np.exp(mean), strict=True)), flush=True)


if __name__ == "__main__":
    main()
