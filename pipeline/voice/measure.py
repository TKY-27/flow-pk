"""Objective measures for one speech take. We cannot listen, so every take is judged by these numbers.

measure(path, text) returns a flat dict:
  wer        word error rate of a Whisper round trip against the text
  mos        DistillMOS prediction (1-5)
  dur, lead, tail, speech   seconds
  sps        syllables per second over speech, pauses excluded
  pauses     internal silences longer than 0.18 s, as [start, length]
  f0_med, f0_range (semitones, 5th-95th percentile), f0_move (semitones/s), f0_final (last voiced slope)
  en_range   dB between 10th and 95th percentile of voiced energy
  clicks     sample jumps far above the local level
  clip       fraction of samples at full scale
  hnr        harmonics-to-noise ratio, dB
  hf         share of energy above 8 kHz, dB relative to the rest
  emb        speaker embedding (ECAPA, 192 values), not serialised by default
"""
import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

ASR_MODEL = "mlx-community/whisper-large-v3-turbo-asr-fp16"
NUMBERS = {
    "14": "fourteen", "17": "seventeen", "18": "eighteen", "19": "nineteen", "20": "twenty", "80": "eighty", "90": "ninety",
    "84": "eighty four", "49": "forty nine", "800": "eight hundred", "650": "six hundred and fifty",
    "260": "two hundred and sixty", "4112": "four thousand one hundred and twelve",
    "4114": "four thousand one hundred and fourteen", "1800": "eighteen hundred", "210": "two ten",
    "2": "two", "3": "three", "4": "four", "6": "six", "8": "eight", "9": "nine", "10": "ten", "15": "fifteen",
    "30": "thirty", "40": "forty", "60": "sixty", "5": "five", "11": "eleven", "1": "one",
}


# A recogniser cannot tell these apart by ear, or spells them the American way, so they must not count against a take.
HOMOPHONES = {"stare": "stair", "hanger": "hangar", "won": "one", "clothes": "close", "around": "round",
              "tons": "tonnes", "ton": "tonne", "meters": "metres", "harbor": "harbour", "apologize": "apologise", "set foam": "setfoam", "for ever": "forever", "alright": "all right",
              "westside": "west side", "last scene": "last seen", "prasa": "praca", "prassa": "praca"}


def normalise(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = text.lower().replace("’", "").replace("'", "").replace("-", " ")
    text = re.sub(r"(\d),(\d)", r"\1\2", text).replace("18:00", "1800")
    text = re.sub(r"\d+", lambda m: NUMBERS.get(m.group(), m.group()), text)
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)
    text = re.sub(r"[^\w' ]", " ", text)
    text = re.sub(r"\b(guy|gai) ?vo[td]a\b", "gaivota", text)
    text = re.sub(r"\b(" + "|".join(HOMOPHONES) + r")\b", lambda m: HOMOPHONES[m.group()], text)
    return re.sub(r"\s+", " ", text).strip()


def syllables(text: str) -> int:
    n = 0
    for word in normalise(text).split():
        groups = len(re.findall(r"[aeiouyàáâãéêíóôõú]+", word))
        if word.endswith("e") and not word.endswith("le") and groups > 1:
            groups -= 1
        n += max(1, groups)
    return n


@lru_cache(1)
def _asr():
    from mlx_audio.stt.utils import load_model

    return load_model(ASR_MODEL)


@lru_cache(1)
def _mos():
    import distillmos

    return distillmos.ConvTransformerSQAModel().eval()


@lru_cache(1)
def _spk():
    from speechbrain.inference.speaker import EncoderClassifier

    return EncoderClassifier.from_hparams("speechbrain/spkrec-ecapa-voxceleb", savedir="/tmp/fpk-voice/ecapa")


def transcribe(audio16: np.ndarray) -> str:
    out = _asr().generate(audio16.astype(np.float32), language="en", temperature=0.0)
    return out.text.strip()


def embed(audio16: np.ndarray) -> np.ndarray:
    import torch

    with torch.no_grad():
        e = _spk().encode_batch(torch.tensor(audio16, dtype=torch.float32)[None]).squeeze().cpu().numpy()
    return e / np.linalg.norm(e)


def predict_mos(audio16: np.ndarray) -> float:
    import torch

    with torch.no_grad():
        return float(_mos()(torch.tensor(audio16, dtype=torch.float32)[None]).item())


def pitch(audio16: np.ndarray):
    """Praat autocorrelation pitch at 10 ms steps: (f0 with nan where unvoiced, voiced mask)."""
    import parselmouth

    snd = parselmouth.Sound(audio16.astype(np.float64), 16000)
    f0 = snd.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=560).selected_array["frequency"]
    voiced = f0 > 0
    return np.where(voiced, f0, np.nan), voiced


def harmonicity(audio16: np.ndarray) -> float:
    """Median harmonics-to-noise ratio of voiced frames, dB. Buzzy or metallic synthesis sits high and flat."""
    import parselmouth

    v = parselmouth.Sound(audio16.astype(np.float64), 16000).to_harmonicity(minimum_pitch=70).values
    v = v[v > -100]
    return float(np.median(v)) if len(v) else 0.0


def measure(path: str, text: str, with_mos: bool = True) -> dict:
    audio, sr = sf.read(path, always_2d=True)
    audio = audio.mean(1)
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    if peak < 1e-4 or len(audio) < sr * 0.15:
        return {"empty": True, "dur": len(audio) / sr}
    a16 = librosa.resample(audio, orig_sr=sr, target_sr=16000)
    a16 = a16 / np.abs(a16).max() * 0.9

    hop = 160
    rms = librosa.feature.rms(y=a16, frame_length=640, hop_length=hop)[0]
    db = 20 * np.log10(rms + 1e-6)
    active = db > max(db.max() - 38, -55)
    idx = np.flatnonzero(active)
    start, end = idx[0], idx[-1] + 1
    pauses, run = [], 0
    for i in range(start, end):
        if active[i]:
            if run * hop / 16000 > 0.18:
                pauses.append([round((i - run) * hop / 16000, 2), round(run * hop / 16000, 2)])
            run = 0
        else:
            run += 1
    speech = (end - start) * hop / 16000 - sum(p[1] for p in pauses)

    f0, voiced = pitch(a16)
    v = f0[voiced & ~np.isnan(f0)]
    out = {
        "dur": round(len(audio) / sr, 2), "lead": round(start * hop / 16000, 2),
        "tail": round(len(a16) / 16000 - end * hop / 16000, 2), "speech": round(speech, 2),
        "pauses": pauses, "sps": round(syllables(text) / max(speech, 0.1), 2),
        "clip": round(float((np.abs(audio) > 0.995).mean()), 5),
    }
    if len(v) > 8:
        st = 12 * np.log2(v / np.median(v))
        steps = np.abs(np.diff(st))
        out |= {
            "f0_med": round(float(np.median(v)), 1),
            "f0_range": round(float(np.percentile(st, 95) - np.percentile(st, 5)), 1),
            "f0_move": round(float(steps[steps < 3].sum() / (len(v) * 0.01)), 1),
            "f0_final": round(float(np.mean(st[-8:]) - np.mean(st[-24:-8])) if len(st) > 24 else 0.0, 1),
        }
    vdb = db[active]
    out["hnr"] = round(harmonicity(a16), 1)
    out["en_range"] = round(float(np.percentile(vdb, 95) - np.percentile(vdb, 10)), 1)

    d = np.abs(np.diff(audio))
    local = np.sqrt(np.convolve(audio**2, np.ones(256) / 256, "same"))[1:] + 1e-3
    out["clicks"] = int(((d > 0.25) & (d > 6 * local)).sum())
    spec = np.abs(np.fft.rfft(audio)) ** 2
    freq = np.fft.rfftfreq(len(audio), 1 / sr)
    out["hf"] = round(float(10 * np.log10(spec[freq > 8000].sum() / spec.sum() + 1e-9)), 1)

    out["asr"] = transcribe(a16)
    import jiwer

    ref, hyp = normalise(text), normalise(out["asr"])
    out["wer"] = round(jiwer.wer(ref, hyp or "<empty>"), 3)
    if with_mos:
        out["mos"] = round(predict_mos(a16), 2)
    out["emb"] = embed(a16)
    return out


def cached(path, text: str) -> dict:
    """measure() with a .json beside the audio. The embedding comes back as an array."""
    path = Path(path)
    side = path.with_suffix(".json")
    if side.exists() and side.stat().st_mtime > path.stat().st_mtime:
        m = json.loads(side.read_text())
        if m.get("_text") == text:
            return m | ({"emb": np.array(m["emb"])} if "emb" in m else {})
    m = measure(str(path), text)
    side.write_text(json.dumps({k: v.tolist() if hasattr(v, "tolist") else v for k, v in m.items()} | {"_text": text}))
    return m


def figure(items: list[tuple[str, str]], out_path: str, cols: int = 3) -> None:
    """Contact sheet of spectrograms with pitch overlaid. items: (title, path)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = int(np.ceil(len(items) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(6.2 * cols, 2.6 * rows), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for ax, (title, path) in zip(axes.flat, items):
        ax.axis("on")
        audio, sr = sf.read(path, always_2d=True)
        audio = audio.mean(1)
        s = librosa.amplitude_to_db(np.abs(librosa.stft(audio, n_fft=1024, hop_length=256)), ref=np.max)
        t = len(audio) / sr
        ax.imshow(s, origin="lower", aspect="auto", extent=[0, t, 0, sr / 2000], vmin=-75, vmax=0, cmap="magma")
        a16 = librosa.resample(audio, orig_sr=sr, target_sr=16000)
        f0, voiced = pitch(a16)
        ax2 = ax.twinx()
        ax2.plot(np.arange(len(f0)) * 0.01, np.where(voiced, f0, np.nan), color="#5ad1ff", lw=1.4)
        ax2.set_ylim(50, 520)
        ax2.tick_params(labelsize=6)
        ax.set_ylim(0, min(sr / 2000, 16))
        ax.set_title(title, fontsize=8)
        ax.tick_params(labelsize=6)
    fig.tight_layout()
    fig.savefig(out_path, dpi=80)
    plt.close(fig)


if __name__ == "__main__":
    # Self-check: a synthetic vowel must measure as voiced at its pitch, and the text helpers must agree.
    assert normalise("Four thousand, one hundred and twelve.") == normalise("4,112")
    assert syllables("harbour") == 2
    t = np.arange(16000) / 16000
    f0, voiced = pitch(sum(np.sin(2 * np.pi * 140 * k * t) / k for k in range(1, 8)) * 0.2)
    assert abs(np.nanmedian(f0[voiced]) - 140) < 4, np.nanmedian(f0[voiced])
    print("ok", file=sys.stderr)
