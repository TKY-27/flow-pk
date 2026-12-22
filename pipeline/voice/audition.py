"""Audition candidate speech models on the same demanding lines.

  uv run python audition.py synth <engine> <phase>   (under tools/gpu-lock.sh)
  uv run python audition.py score <phase>

phase "design": invent each voice from a description. phase "clone": re-perform new lines in a designed voice.
"""
import json
import sys
import time
from pathlib import Path

import soundfile as sf

OUT = Path(__file__).resolve().parents[2] / "build/voice/audition"

ROLES = {
    "handler": {
        "desc": "A woman in her late sixties, low contralto, dry and slightly hoarse, British accent. A retired building "
        "inspector speaking quietly and close to a microphone. Tired, precise, unhurried, no warmth on the surface.",
        "zh": "六十多岁的英国女性，低沉沙哑的女中音，疲惫、冷静、精确，近距离低声说话，语速从容，没有表演感。",
        "zonos": "savannah",
        "lines": ["Every stair in this city goes to the roof. I made sure of it.",
                  "The man downstairs asked if he needed a coat. They said yes."],
    },
    "pilot": {
        "desc": "A man of about fifty-five, warm weathered baritone with a light Irish accent, a rescue helicopter pilot "
        "talking into a headset. Relaxed, economical, kind, a little rough. Conversational, not a narrator.",
        "zh": "五十多岁的爱尔兰男性直升机救援飞行员，温暖粗粝的男中音，对着耳麦随意说话，放松、简短、亲切。",
        "zonos": "jett",
        "lines": ["She shut my hangar once, your inspector. I swore at her. Roof came down in March.",
                  "Four thousand, one hundred and fourteen."],
    },
    "controller": {
        "desc": "A man in his early fifties, soft cultured light baritone, received pronunciation. A senior civil servant, "
        "exquisitely courteous, patient and intimate, never raising his voice. Smiling slightly. Natural, not theatrical.",
        "zh": "五十岁出头的英国高级公务员，柔和有教养的男中音，标准英音，极其礼貌、耐心、亲切，从不提高音量，带一丝微笑，自然不做作。",
        "zonos": "jett",
        "lines": ["If a member of your household is called for, please do not hold dinner.",
                  "Would the colleague in Records please come down? You have left a drawer open."],
    },
    "warden": {
        "desc": "A man in his thirties, a foot patrol officer, shouting across a street, out of breath, urgent, raw "
        "projected voice with a working-class London accent. Real shouting, not acting.",
        "zh": "三十多岁的英国男性巡警，隔着街道大喊，气喘吁吁，急迫，真实的喊叫。",
        "zonos": "jett",
        "lines": ["I can't make that! Taking the stairs!", "Don't shoot! There are people in there!"],
    },
}
# New sentences for the clone phase: numbers, Portuguese names, hard consonants, a long courteous period, a shout.
CLONE = {
    "handler": ["Third. He never could read a plan.", "Four thousand, one hundred and twelve names. Keep it dry."],
    "pilot": ["Gaivota, lifting now. Hospital roof, east side of town. I can sit there ninety seconds."],
    "controller": ["Good afternoon. The scheduled maintenance has begun. Telephones will return at eighteen hundred. "
                   "Please remain at home. There is nothing you need to do."],
    "warden": ["Stairs! Go round by the stairs!"],
}
# "voxcpm+" is VoxCPM2 cloning with this short direction added.
HOW = {"handler": "tired, dry, quiet, flat falling tone, unhurried", "pilot": "relaxed, warm, on the radio, matter of fact",
       "controller": "gentle, courteous, unhurried, slight smile", "warden": "shouting loudly, out of breath, urgent"}


def synth(engine: str, phase: str) -> None:
    from synth import say

    out = OUT / phase
    out.mkdir(parents=True, exist_ok=True)
    refs = json.loads((OUT / "refs.json").read_text()) if phase == "clone" else {}
    for role, spec in ROLES.items():
        lines = CLONE[role] if phase == "clone" else spec["lines"]
        for li, text in enumerate(lines):
            for seed in (11, 12) if phase == "design" else (21, 22, 23):
                instruct = {"ming": spec["zh"], "zonos": spec["zonos"]}.get(engine, spec["desc"])
                if engine == "ming":
                    from mlx_audio.tts.models.bailingmm.bailingmm import ming3_instruction
                    instruct = ming3_instruction(style=spec["zh"])
                ref = tuple(refs[role]) if phase == "clone" else None
                if ref:
                    instruct = HOW[role] if engine.endswith("+") else None
                t = time.time()
                try:
                    audio, sr = say(engine.rstrip("+"), text, instruct, ref, seed)
                except Exception as e:  # an audition must report a broken candidate, not hide it
                    print("FAIL", engine, role, li, seed, repr(e)[:200], flush=True)
                    continue
                path = out / f"{engine}.{role}.{li}.{seed}.wav"
                sf.write(path, audio, sr)
                path.with_suffix(".txt").write_text(text)
                print(path.name, sr, f"{len(audio) / sr:.2f}s in {time.time() - t:.1f}s", flush=True)


def score(phase: str) -> None:
    import numpy as np
    from measure import cached, figure, measure

    rows, embs = {}, {}
    files = sorted((OUT / phase).glob("*.wav"))
    for f in files:
        m = cached(f, f.with_suffix(".txt").read_text())
        if "emb" in m:
            embs[f.stem] = m.pop("emb")
        rows[f.stem] = m
    if phase == "clone":
        refs = json.loads((OUT / "refs.json").read_text())
        ref_emb = {r: measure(p, t, with_mos=False)["emb"] for r, (p, t) in refs.items()}
        for k, e in embs.items():
            rows[k]["sim"] = round(float(e @ ref_emb[k.split(".")[1]]), 3)
    (OUT / f"{phase}.json").write_text(json.dumps(rows, indent=1))
    keys = ["mos", "wer", "sps", "f0_med", "f0_range", "f0_move", "en_range", "hnr", "hf", "clicks", "tail", "sim"]
    print("take".ljust(30), *[k.rjust(8) for k in keys])
    for k, m in rows.items():
        print(k.ljust(30), *[str(m.get(x, "-")).rjust(8) for x in keys], "" if m.get("wer", 1) == 0 else m.get("asr", "EMPTY"))
    print("\nengine means")
    for eng in sorted({k.split(".")[0] for k in rows}):
        sel = [m for k, m in rows.items() if k.startswith(eng + ".") and "mos" in m]
        print(eng.ljust(14), *[f"{x}={np.mean([m[x] for m in sel if x in m]):.2f}" for x in keys if any(x in m for m in sel)])
    for role in ROLES:
        pick = [f for f in files if f".{role}.0." in f.name]
        figure([(f.stem, str(f)) for f in pick], str(OUT / f"{phase}.{role}.png"), cols=3)


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth(sys.argv[2], sys.argv[3])
    else:
        score(sys.argv[2])
