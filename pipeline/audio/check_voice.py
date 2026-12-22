"""Do the effort sounds pass for a person? CLAP names them and compares them with recorded people.

GPU_PRIORITY=3 ../tools/gpu-lock.sh uv run --with torch --with transformers python -m audio.check_voice

Both sides get the same room tone. A kind passes when its best label is a human one and it is as close to recorded people
as recorded people are to each other, less 0.08.
"""

import numpy as np
import torch
from transformers import ClapModel, ClapProcessor

from . import voice
from .check_ear import NAME
from .dsp import SR, shape_noise
from .measure import events, reference

HUMAN = ["a man grunting with effort", "a woman grunting with effort", "a man crying out in pain", "a woman crying out in pain", "a person breathing heavily", "a person exhaling sharply", "a person sighing"]
OTHER = ["an animal growling", "a pig grunting", "a dog barking", "a robot voice", "a synthesizer", "a zombie", "a frog croaking", "an engine", "wind noise", "a cough"]
REAL = {"jump": "effort_", "land": "effort_", "strain": "strain", "pain": "pain_", "recover": "breath"}


def frame(x, rng, length=1.6) -> np.ndarray:
    n = int(length * SR)
    y = np.zeros(n)
    x = x[: n - 4800]
    y[2400 : 2400 + len(x)] = x / (np.abs(x).max() + 1e-9)
    y += 0.006 * shape_noise(rng, n, [(60, 0), (200, -4), (800, -10), (3000, -18), (12000, -30)])
    return (np.tile(y, 3) * 0.8).astype(np.float32)


def main() -> None:
    torch.set_num_threads(4)
    model, proc = ClapModel.from_pretrained(NAME).eval(), ClapProcessor.from_pretrained(NAME)
    unit = lambda t: torch.nn.functional.normalize(getattr(t, "pooler_output", t), dim=-1).numpy()  # noqa: E731
    with torch.no_grad():
        text = unit(model.get_text_features(**proc(text=HUMAN + OTHER, return_tensors="pt", padding=True)))
        hear = lambda xs: unit(model.get_audio_features(**proc(audio=xs, sampling_rate=SR, return_tensors="pt")))  # noqa: E731

        def report(label, e, real):
            s = (e @ text.T).mean(0)
            order = np.argsort(-s)[:3]
            like = (e @ real.T).mean() if real is not None and len(real) else float("nan")
            print(f"{label:22s} like people {like:.2f}  " + ", ".join(f"{(HUMAN + OTHER)[i]} {s[i]:.2f}" for i in order), flush=True)

        for kind, cls in REAL.items():
            for who in "fm":
                rng = np.random.default_rng(2)
                name = cls + who if cls.endswith("_") else cls
                clips = [e for x in reference(name).values() for e in events(x, 1.0, 0.6, 3)]
                real = hear([frame(x, rng) for x in clips[:16]]) if len(clips) > 2 else None
                if real is not None:
                    near = (real @ real.T)[~np.eye(len(real), dtype=bool)].mean()
                    report(f"{kind} {who} RECORDED {len(real)}", real, None)
                    print(f"{'':22s} people among themselves {near:.2f}")
                report(f"{kind} {who} ours", hear([frame(voice.KINDS[kind](rng, who, h), rng) for h in np.linspace(0.2, 1, 6)]), real)


if __name__ == "__main__":
    main()
