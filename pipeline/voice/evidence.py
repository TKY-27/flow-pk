"""Evidence for the finished dialogue: numbers per voice and pictures of what shipped.

  uv run python evidence.py            tables to stdout, figures to docs/evidence/voice/
  uv run python evidence.py --asr      also transcribe the shipped, treated files (under tools/gpu-lock.sh)
"""
import json
import subprocess
import sys

import numpy as np

from lines import ROOT, all_lines, plain
from treat import SR

DATA = ROOT / "src/game/story/lines.json"
OUT = ROOT / "docs/evidence/voice"


def decode(rel: str) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ROOT / "public") + rel, "-f", "s16le", "-ar", str(SR), "-ac", "1", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<i2").astype(np.float64) / 32768


def main() -> None:
    import librosa
    import pyloudnorm

    from measure import figure, normalise, transcribe
    import jiwer
    import soundfile as sf

    data = json.loads(DATA.read_text())
    takes = json.loads((ROOT / "pipeline/voice/takes.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    text = {x["id"]: plain(x) for x in all_lines()}
    rows, by_treat = {}, {}
    for e in data["lines"]:
        a = decode(e["audio"])
        clip = np.tile(a, int(np.ceil(0.6 * SR / len(a)))) if len(a) < 0.6 * SR else a
        r = {"lufs": pyloudnorm.Meter(SR).integrated_loudness(clip), "peak": 20 * np.log10(np.abs(a).max()),
             "cps": max(len(c.replace("\n", "")) / (t[1] - t[0]) for c, t in zip(e["text"]["ja"], e["cues"]))}
        if "--asr" in sys.argv:
            r["heard"] = transcribe(librosa.resample(a, orig_sr=SR, target_sr=16000))
            r["wer"] = jiwer.wer(normalise(text[e["id"]]), normalise(r["heard"]) or "<empty>")
        rows[e["id"]] = r
        by_treat.setdefault(e["treatment"], []).append(e)
    print("treatment  files  LUFS mean (spread)  true-ish peak dB" + ("  WER after treatment" if "--asr" in sys.argv else ""))
    for t, es in sorted(by_treat.items()):
        l = [rows[e["id"]]["lufs"] for e in es]
        line = f"{t:9s} {len(es):6d}  {np.mean(l):6.1f} ({np.ptp(l):.1f})      {max(rows[e['id']]['peak'] for e in es):6.1f}"
        if "--asr" in sys.argv:
            line += f"        {np.mean([rows[e['id']]['wer'] for e in es]):.3f}"
        print(line)
    print("\nvoice       lines  MOS   exact  sim   syl/s  f0 Hz  range st")
    for spk in sorted({e["speaker"] for e in data["lines"]}):
        t = [takes[e["id"]] for e in data["lines"] if e["speaker"] == spk]
        print(f"{spk:11s} {len(t):4d}  {np.mean([x['mos'] for x in t]):.2f}  {np.mean([x['wer'] == 0 for x in t]):5.0%}  "
              f"{np.mean([x['sim'] for x in t]):.2f}  {np.mean([x['sps'] for x in t]):5.2f}  {np.median([x['f0_med'] or 0 for x in t]):5.0f}  "
              f"{np.mean([x['f0_range'] or 0 for x in t]):5.1f}")
    if "--asr" in sys.argv:
        print("\nmisheard after treatment")
        for k, r in sorted(rows.items(), key=lambda kv: -kv[1]["wer"]):
            if r["wer"] > 0:
                print(f"{r['wer']:.2f} {k:24s} {text[k][:60]!r} -> {r['heard'][:60]!r}")
        (OUT / "shipped.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    tmp = ROOT / "build/voice/shipped"
    tmp.mkdir(parents=True, exist_ok=True)
    for t, es in by_treat.items():
        items = []
        for e in es[:: max(1, len(es) // 6)][:6]:
            sf.write(tmp / f"{e['id']}.wav", decode(e["audio"]), SR)
            items.append((f"{e['id']}  [{t}]", str(tmp / f"{e['id']}.wav")))
        figure(items, str(OUT / f"shipped-{t}.png"), cols=3)


if __name__ == "__main__":
    main()
