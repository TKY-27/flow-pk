"""Invent the cast. Each voice starts as a written description, never as a recording of a person.

  uv run python cast.py design [speaker ...]   many candidate reference clips per voice (under tools/gpu-lock.sh)
  uv run python cast.py score                  measure them, print a table, draw contact sheets
  uv run python cast.py choose <clip> ...      copy the chosen clips to pipeline/voice/cast/ and write cast.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "build/voice/cast"
CAST = HERE / "cast"

# speaker.mood -> (description, what they say in the reference clip). Clips are 5-9 s, in character, and not from the script.
VOICES = {
    "handler.calm": (
        "A woman of sixty-eight, low contralto, dry, slightly hoarse, southern English accent. Retired building inspector, "
        "speaking quietly and close to a small radio. Tired, exact, unhurried, flat falling sentences, no smile, no performance.",
        "The third floor was never finished. The permit lapsed in the spring. There's a slab and a handrail, and that's all there is. It'll hold."),
    "pilot.calm": (
        "A man of fifty-five, warm weathered baritone, soft Irish accent, a rescue helicopter pilot chatting on the radio while "
        "flying. Relaxed, economical, kind, a little gravel. Everyday conversation, not a narrator.",
        "Wind's gone round to the west, nothing much in it. I'll sit out over the water till you're ready. Take your time. Not too much of it."),
    "pilot.shout": (
        "A man of fifty-five, weathered baritone, soft Irish accent, leaning out of a helicopter and shouting to someone a few metres "
        "away over the engine. Urgent, full voice, throat open, not angry. Real shouting over loud noise.",
        "Come on! Over here! Watch your head! Keep low! That's it, keep coming!"),
    "controller.calm": (
        "A man of fifty-two, soft cultured light baritone, received pronunciation. A senior civil servant, exquisitely courteous, "
        "patient, intimate, unhurried, a slight smile in the voice. He never raises it. Natural, never theatrical or sinister.",
        "Thank you for waiting. I am sorry to have kept you. There is only the one form to complete, and I have taken the liberty of filling in most of it."),
    "net.calm": (
        "A woman of forty, clear neutral mezzo, English accent, an experienced police radio dispatcher. Quick, level, telegraphic, "
        "bored by emergencies. No emotion, no sing-song.",
        "Team four, the north stair, please. Team seven, hold at the corner. Nothing on the bridge. I'll come back to you."),
    "w1.near": (
        "A man of sixty, heavy tired bass-baritone, northern English accent, a foot patrol officer close to retirement, slightly "
        "short of breath, decent, talking to himself or a colleague outdoors.",
        "I've been up and down these stairs since ten this morning. My knees aren't what they were. Give me a minute, will you."),
    "w1.shout": (
        "A man of sixty, heavy hoarse voice, northern English accent, a patrol officer shouting across a wide street, out of "
        "breath, reluctant, pleading. Real full-volume outdoor shouting.",
        "Hey! You up there! Come down off the roof! You'll break your neck! Come down!"),
    "w2.near": (
        "A woman of thirty-five, firm alto, English accent, a patrol sergeant speaking briskly to colleagues outdoors. Clipped, "
        "procedural, impatient.",
        "Two on the door, one on the landing. Nobody goes in alone. If it's locked, write it down and move on."),
    "w2.shout": (
        "A woman of thirty-five, firm alto, English accent, a patrol sergeant shouting orders across a street. Hard, trained, "
        "full-volume projected shouting, not screaming.",
        "Get round the back! Two on the left! Watch the windows! Move! Move!"),
    "w3.near": (
        "A man of twenty-three, light nervous tenor, London accent, a new patrol officer whispering quickly to a colleague outdoors. "
        "Uneasy, talks too much.",
        "Are we meant to be up here? Nobody said anything about roofs. I mean, there isn't even a rail. Look at that."),
    "w3.shout": (
        "A man of twenty-three, light tenor, London accent, a new patrol officer shouting in panic across a rooftop, voice cracking, "
        "out of breath. Real outdoor shouting.",
        "Over here! They're over here! I don't know, I don't know, they just jumped!"),
    "i1.near": (
        "A man of thirty, lean dark baritone, slight southern European accent, a trained runner speaking in short phrases between "
        "hard breaths while running. Low, focused.",
        "Left side. Low roof. I've got the edge. Keep going, keep going. Two more and they're mine."),
    "i2.near": (
        "A woman of twenty-eight, husky low mezzo, slight southern European accent, a trained runner speaking in short phrases "
        "between hard breaths while running. Low, focused, dry.",
        "I see the gap. It's nothing. Stay wide of me. They're slowing down. Give it ten seconds."),
    "mk.calm": (
        "A man of forty-five, very quiet deep voice, almost whispering, close to the microphone, English accent. A police marksman "
        "lying still, slow breath, long pauses, no emotion.",
        "Wind is steady. I have the whole street. Nobody on it but a dog. I'll wait."),
    "kp.calm": (
        "A woman of twenty-six, bright nasal bored voice, Scottish accent, a drone operator sitting in a van with a headset. Casual, "
        "technical, slightly amused.",
        "Battery's at sixty. Picture's fine, bit of glare off the hotel. I'll take it round once more and bring it home."),
}
SHEET = ["mos", "wer", "sps", "f0_med", "f0_range", "f0_move", "en_range", "hnr", "hf", "tail"]


def design(only: list[str]) -> None:
    from synth import say

    OUT.mkdir(parents=True, exist_ok=True)
    for engine, seeds in (("voxcpm", range(1, 7)),):  # the audition also tried qwen-design; all chosen clips came from here
        for name, (desc, text) in VOICES.items():
            if only and name not in only and name.split(".")[0] not in only:
                continue
            for seed in seeds:
                path = OUT / f"{name}.{engine}.{seed}.wav"
                if path.exists():
                    continue
                audio, sr = say(engine, text, desc, None, seed)
                sf.write(path, audio, sr)
                print(path.name, f"{len(audio) / sr:.1f}s", flush=True)


def score() -> None:
    from measure import cached, figure

    table = {f.stem: cached(f, VOICES[".".join(f.stem.split(".")[:2])][1]) for f in sorted(OUT.glob("*.wav"))}
    print("clip".ljust(32), *[k.rjust(8) for k in SHEET], "    like-siblings")
    for name, m in table.items():
        same = [np.dot(m["emb"], o["emb"]) for k, o in table.items()
                if k != name and k.split(".")[0] == name.split(".")[0] and "emb" in o and "emb" in m]
        print(name.ljust(32), *[str(m.get(k, "-")).rjust(8) for k in SHEET], f"{np.mean(same) if same else 0:8.2f}",
              "" if m.get("wer") == 0 else m.get("asr", "EMPTY")[:80])
    for name in VOICES:
        figure([(f.stem, str(f)) for f in sorted(OUT.glob(f"{name}.*.wav"))], str(OUT / f"{name}.png"), cols=3)


def choose(clips: list[str]) -> None:
    CAST.mkdir(exist_ok=True)
    path = CAST / "cast.json"
    cast = json.loads(path.read_text()) if path.exists() else {}
    for clip in clips:
        name = ".".join(clip.split(".")[:2])
        audio, sr = sf.read(OUT / f"{clip}.wav")
        audio = audio / np.abs(audio).max() * 0.8
        sf.write(CAST / f"{name}.flac", audio, sr)
        cast[name] = {"from": clip, "description": VOICES[name][0], "text": VOICES[name][1]}
    path.write_text(json.dumps(dict(sorted(cast.items())), indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    {"design": lambda: design(sys.argv[2:]), "score": score, "choose": lambda: choose(sys.argv[2:])}[sys.argv[1]]()
