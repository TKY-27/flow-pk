"""Cuts clips out of the SHIPPED Opus files, plus kernels and recordings, for ear.py. uv run python -m audio.export_ear"""

import json
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve

from . import rirs
from .bank import OUT
from .dsp import shape_noise
from .measure import ROOT, load, reference

DIR = ROOT / "build/audio/ear"
# class: (text for the listener, clips to string together or kernel glob, spacing in seconds, reference class)
CLASSES = {
    "gravel": ("footsteps running on gravel", ["strike.gravel.hard", "push.gravel"], 0.33, "step_gravel"),
    "concrete": ("footsteps running on concrete in sneakers", ["strike.concrete.hard", "push.concrete"], 0.33, "step_concrete"),
    "wood": ("footsteps on a wooden floor", ["strike.wood.hard", "push.wood"], 0.36, "step_wood"),
    "metal": ("footsteps on a metal roof", ["strike.sheet_metal.hard", "push.sheet_metal"], 0.36, "step_metal"),
    "breath": ("a person breathing heavily, out of breath", ["breath.in.3", "breath.out.3"], 0.56, "breath"),
    "heart": ("a heartbeat", ["heart"], 0.6, "heart"),
    "gun": ("a pistol gunshot", ["gun.near"], 1.0, "gun"),
    "suppressed": ("a silenced pistol firing", ["gun.own"], 0.7, "gun_suppressed"),
    "bullet_pass": ("a bullet whizzing past", ["bullet.pass"], 0.7, "bullet_pass"),
    "impact": ("a bullet hitting concrete", ["hit.concrete", "hit.steel"], 0.9, "bullet_impact"),
    "glass": ("a glass window shattering", ["glass.large"], 3.0, "glass"),
    "arc": ("an electric arc zapping", ["arc"], 0.8, "arc"),
    "gull": ("a seagull calling", ["gull.0", "gull.1"], 1.3, "gull"),
    "sea": ("water lapping and waves in a harbour", ["sea"], 0, "sea"),
    "traffic": ("distant city traffic", ["traffic"], 0, "traffic"),
    "tram": ("a tram bell ringing", ["tram"], 3.0, "tram"),
    "rail": ("a metal pipe being struck", ["ring.rail_large", "ring.pipe_long"], 1.2, "rail"),
    "flag": ("a flag flapping in the wind", ["flag"], 0, "flag"),
    "drone": ("a quadcopter drone flying", "drone__*", 0, "drone"),
    "heli": ("a helicopter", "heli__*", 0, "heli"),
    "wind": ("strong wind blowing into the ears", "wind_ear__*", 0, "wind_ear"),
    "slide": ("a shoe scraping and sliding on concrete", "slide__*", 0, "slide"),
    "cloth": ("clothes rustling", "cloth__*", 0, "cloth"),
    "hvac": ("an air conditioning unit humming", "hvac__*", 0, "hvac"),
}


# Where each class is heard in the game: the clip goes through that impulse response at its physical level.
SPACE = {"gravel": "roof", "concrete": "street", "wood": "room", "metal": "roof", "gun": "street", "suppressed": "lane", "bullet_pass": "street", "impact": "street",
         "slide": "lane", "cloth": "room", "rail": "roof", "tram": "street", "breath": "room"}


def save(name: str, x: np.ndarray) -> None:
    wavfile.write(DIR / f"{name}.wav", 48000, (0.8 * x / (np.abs(x).max() + 1e-9) * 32767).astype(np.int16))


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    for old in DIR.glob("*.wav"):
        old.unlink()
    manifest = json.loads((OUT / "manifest.json").read_text())
    pcm = {g: load(OUT / f["opus"]) for g, f in manifest["files"].items() if g in ("foley", "world", "beds")}
    delay = {g: int(np.argmax(np.abs(x[:9600]))) / 48000 - manifest["mark"] for g, x in pcm.items()}
    print("decoder delay ms", {g: round(d * 1000, 3) for g, d in delay.items()})
    rng = np.random.default_rng(2)

    ir = {k: rirs.render(k) for k in set(SPACE.values())}

    def place(cls: str, x: np.ndarray) -> np.ndarray:
        if cls not in SPACE or "dry" in sys.argv:
            return x
        # Never digital silence: the city is always there, about 40 dB under a footfall.
        air = 0.008 * np.abs(x).max() * shape_noise(rng, len(x) + 24000, [(40, 0), (200, -6), (1000, -16), (4000, -28), (16000, -45)])
        return air + 0.7 * np.pad(x, (0, 24000)) + np.mean([fftconvolve(np.pad(x, (0, 24000)), ir[SPACE[cls]][:, c])[: len(x) + 24000] for c in (0, 1)], axis=0)

    def take(name: str) -> np.ndarray:
        c = manifest["clips"][name]
        a, d = c["at"][rng.integers(len(c["at"]))]
        return pcm[c["file"]][int((a + delay[c["file"]]) * 48000) :][: int(d * 48000)]

    for cls, (_, clips, every, ref) in CLASSES.items():
        if isinstance(clips, str):
            for i, p in enumerate(sorted((ROOT / "build/audio/kernels").glob(clips + ".wav"))):
                save(f"{cls}__{i}", place(cls, load(p)[24000:]))
        elif not every:
            save(f"{cls}__0", take(clips[0])[: 48000 * 10])
        else:
            step = clips[-1].startswith("push")
            for n in range(4):
                out = np.zeros(48000 * 9)
                for k in range(int(5 / every)):
                    layers = [(clips[0], 0.0, 1.0), (clips[1], every * 0.55, 0.5)] if step else [(clips[k % len(clips)], 0.0, 1.0)]
                    for name, offset, gain in layers:
                        x, i = take(name), int((k * every + offset + rng.normal(0, 0.006) + 0.03) * 48000)
                        out[i : i + len(x)] += x * gain * rng.uniform(0.8, 1.1)
                save(f"{cls}__{n}", place(cls, out[: 48000 * 6]))
        for i, x in enumerate(list(reference(ref).values())[:6]):
            save(f"real_{cls}__{i}", x[: 48000 * 10])
    (ROOT / "build/audio/ear.json").write_text(json.dumps({k: v[0] for k, v in CLASSES.items()}))


if __name__ == "__main__":
    main()
