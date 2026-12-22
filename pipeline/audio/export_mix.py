"""Cuts the engine's own renders (render_bed.mjs) into clips for ear.py: the listening test on what the player hears."""

import json

import numpy as np
from scipy.io import wavfile

from .measure import ROOT

DIR = ROOT / "build/audio/ear_mix"
SURFACES = ["plaster", "concrete", "gravel", "membrane", "bitumen", "asphalt", "stone", "tile", "sheet_metal", "steel", "wood", "carpet", "rubber", "glass", "fabric", "plastic", "soil", "brick", "foliage"]
RUN = {"concrete": "footsteps running on concrete", "gravel": "footsteps running on gravel", "sheet_metal": "footsteps running on a metal roof", "wood": "footsteps running on wooden planks",
       "carpet": "footsteps running on carpet", "foliage": "running through leaves and bushes", "tile": "footsteps running on a tile floor"}
OTHER = {"drums": "epic orchestral percussion", "pad": "ambient synthesizer pad", "prepared": "prepared piano, sparse and percussive", "piano": "melancholic piano music", "techno": "electronic dance music",
         "clapping": "body percussion with claps and stomps", "film": "tense film score", "gunfire": "gunshots in a street", "glass": "a glass window shattering", "arc": "an electric arc zapping",
         "heli": "a helicopter flying overhead", "drone": "a quadcopter drone flying", "noise": "white noise", "rain": "rain falling", "wind": "wind blowing"}
CUTS = {"gunfire": ("combat", 2, 7), "glass": ("combat", 7, 10.5), "arc": ("combat", 12.4, 14), "heli": ("aircraft", 20, 30), "drone": ("aircraft", 39, 49),
        "music_intro": ("intro", 11, 31), "music_act1": ("act1", 20, 50), "music_act2": ("act2", 20, 50), "music_act3": ("act3", 20, 50)}


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    for old in DIR.glob("*.wav"):
        old.unlink()
    takes = {}

    def cut(take: str, a: float, b: float) -> np.ndarray:
        if take not in takes:
            takes[take] = wavfile.read(ROOT / f"build/audio/bed/{take}.wav")[1]
        return takes[take][int(a * 48000) : int(b * 48000)]

    for i, s in enumerate(SURFACES):
        wavfile.write(DIR / f"{s}__0.wav", 48000, cut("surfaces", 0.5 + 2.6 * i, 2.5 + 2.6 * i))
    for name, (take, a, b) in CUTS.items():
        for k, t in enumerate(np.arange(a, b - 1.5, 10)):
            wavfile.write(DIR / f"{name}__{k}.wav", 48000, cut(take, t, min(b, t + 10)))
    labels = RUN | OTHER | {s: f"footsteps on {s}" for s in SURFACES if s not in RUN} | {k: "film music" for k in CUTS if k.startswith("music")}
    (ROOT / "build/audio/ear_mix.json").write_text(json.dumps(labels))


if __name__ == "__main__":
    main()
