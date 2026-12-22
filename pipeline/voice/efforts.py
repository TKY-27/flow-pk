"""Audition of runner breathing and effort sounds, for the female and the male runner, using the speech models we already have.

  uv run python efforts.py synth       (under tools/gpu-lock.sh)
  uv run python efforts.py score
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

OUT = Path(__file__).resolve().parents[2] / "build/voice/efforts"
WHO = {"f": "A fit woman in her late twenties", "m": "A fit man in his early thirties"}
ACTS = {  # name: (text, direction, Ming tag text)
    "jump": ("Hup!", "one very short breathy effort sound while jumping, not a word, not loud", None),
    "land": ("Hngh.", "a short low grunt as the breath is knocked out on landing", None),
    "strain": ("Nnnngh... hah.", "straining to pull up a heavy weight, held breath then release", None),
    "pain": ("Agh! Ssss.", "a short real gasp of pain through clenched teeth, not a scream", None),
    "recover": ("Hah... hah... hah... hhh.", "heavy breathing after a sprint, only breath, no words", "[Breathing] [Breathing] [Sigh]"),
}


def synth() -> None:
    from synth import say

    OUT.mkdir(parents=True, exist_ok=True)
    for engine in ("voxcpm", "qwen-design", "ming"):
        for act, (text, how, tags) in ACTS.items():
            for who, person in WHO.items():
                for seed in (1, 2, 3):
                    if engine == "ming" and not tags:
                        continue
                    opt = {"max_tokens": 60} if engine != "ming" else {"max_tokens": 150, "raw_text": True}
                    try:
                        a, sr = say(engine, tags if engine == "ming" else text, f"{person}, {how}.", None, seed, **opt)
                    except Exception as e:  # report a route that cannot do it, do not hide it
                        print("FAIL", engine, who, act, seed, repr(e)[:160], flush=True)
                        continue
                    sf.write(OUT / f"{engine}.{who}.{act}.{seed}.wav", a, sr)
                    print(engine, who, act, seed, f"{len(a) / sr:.1f}s", flush=True)


def score() -> None:
    import librosa

    from measure import figure, transcribe

    files = sorted(OUT.glob("*.wav"))
    for f in files:
        a, sr = sf.read(f, always_2d=True)
        a16 = librosa.resample(a.mean(1), orig_sr=sr, target_sr=16000)
        rms = librosa.feature.rms(y=a16, frame_length=400, hop_length=160)[0]
        db = 20 * np.log10(rms / (rms.max() + 1e-9) + 1e-6)
        flat = float(np.median(librosa.feature.spectral_flatness(y=a16)[0]))
        print(f"{f.stem:28s} {len(a) / sr:5.1f}s active {float((db > -25).mean()):.2f} floor {np.percentile(db, 5):6.1f} dB "
              f"flatness {flat:.3f} heard as {transcribe(a16)[:70]!r}")
    for engine in ("voxcpm", "qwen-design", "ming"):
        pick = [(f.stem, str(f)) for f in files if f.stem.startswith(engine) and f.stem.endswith(".1")]
        if pick:
            figure(pick, str(OUT / f"{engine}.png"), cols=4)


if __name__ == "__main__":
    {"synth": synth, "score": score}[sys.argv[1]]()
