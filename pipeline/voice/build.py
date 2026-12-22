"""Build the shipped dialogue from the script and the committed dry masters. No speech model needed.

  uv run python build.py            masters + script -> public/assets/voice/*.opus and src/game/story/lines.json
  uv run python build.py --align    first refresh word timings for new masters (under tools/gpu-lock.sh)
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

import treat
from lines import LANGS, ROOT, SPEED, all_lines, check, load, width

HERE = Path(__file__).resolve().parent
MASTERS, WORDS = HERE / "masters", HERE / "words.json"
AUDIO, DATA = ROOT / "public/assets/voice", ROOT / "src/game/story/lines.json"
DEFAULT_TREAT = {"handler": "link", "pilot": "air", "controller": "intrude", "net": "net", "mk": "net", "kp": "net",
                 "i1": "near", "i2": "near", "w1": "near", "w2": "near", "w3": "near"}
KBPS = {"near": 48, "shout": 48, "pa": 48, "tannoy": 48, "cabin": 40}
LIMIT_MB = 12


def treatment(line: dict) -> str:
    """'near' for the controller means his voice on a warden's shoulder radio; radios on wardens in ambient pairs are net."""
    t = line["attrs"].get("treat") or DEFAULT_TREAT[line["attrs"]["speaker"]]
    return "clip" if t == "near" and line["attrs"]["speaker"] == "controller" else t


def display(line: dict) -> list[str]:
    return " ".join(line["text"]["en"]).split()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def align(lines: list[dict]) -> None:
    from mlx_audio.stt.utils import load_model

    done = json.loads(WORDS.read_text()) if WORDS.exists() else {}
    model = None
    for line in lines:
        path = MASTERS / f"{line['id']}.flac"
        key = digest(path)
        if done.get(line["id"], {}).get("master") == key and len(done[line["id"]]["times"]) == len(display(line)):
            continue
        model = model or load_model("mlx-community/Qwen3-ForcedAligner-0.6B-8bit")
        audio, sr = sf.read(path)
        a16 = librosa.resample(audio, orig_sr=sr, target_sr=16000).astype(np.float32)
        words = display(line)
        items = model.generate(a16, text=" ".join(words), language="English").items
        times = [[round(i.start_time, 2), round(i.end_time, 2)] for i in items]
        if len(times) != len(words):  # hyphens and numbers can split differently; spread by length instead of guessing
            print(f"{line['id']}: aligner gave {len(times)} spans for {len(words)} words, spreading evenly")
            a, b = (times[0][0], times[-1][1]) if times else (0.0, len(a16) / 16000)
            edge = a + (b - a) * np.insert(np.cumsum([len(w) + 1 for w in words]), 0, 0) / sum(len(w) + 1 for w in words)
            times = [[round(float(x), 2), round(float(y), 2)] for x, y in zip(edge, edge[1:])]
        done[line["id"]] = {"master": key, "times": times}
    ids = {x["id"] for x in lines}
    WORDS.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(done[k])}" for k in sorted(done) if k in ids) + "\n}\n")


def hold(line: dict, x: np.ndarray, times: list) -> tuple[np.ndarray, list]:
    """gap=N in the script: at least N seconds of silence between this line's subtitles, cut in where the speaker is quiet."""
    want = float(line["attrs"].get("gap", 0))
    n, times = 0, [list(t) for t in times]
    for cue in line["text"]["en"][:-1] if want else []:
        n += len(cue.split())
        end, start = times[n - 1][1], times[n][0]
        a, b = int(end * treat.SR), max(int(start * treat.SR), int(end * treat.SR) + 480)
        quiet = a + int(np.argmin(np.convolve(x[a:b] ** 2, np.ones(240), "same")))
        more = want - (start - end)
        if more > 0:
            fade = np.linspace(1, 0, 240)
            x = np.concatenate([x[:quiet - 240], x[quiet - 240:quiet] * fade, np.zeros(int(more * treat.SR)),
                                x[quiet:quiet + 240] * fade[::-1], x[quiet + 240:]])
            times[n:] = [[t + more for t in w] for w in times[n:]]
    return x, times


def cue_times(line: dict, words: list, total: float) -> list:
    """One window per subtitle: starts with its first word, stays for the slowest reader, ends before the next."""
    starts, n = [], 0
    for cue in line["text"]["en"]:
        starts.append((words[n][1], words[n + len(cue.split()) - 1][2]))
        n += len(cue.split())
    out = []
    for i, (a, b) in enumerate(starts):
        read = max(width(line["text"][lang][i].replace("\n", ""), lang) / SPEED[lang] for lang in LANGS)
        end = max(b + 0.35, a + read, a + 0.9)
        if i + 1 < len(starts):
            end = min(end, starts[i + 1][0] - 0.05)
        out.append([round(a, 2), round(max(end, b), 2)])
    return out


def encode(y: np.ndarray, stem: str, kbps: int) -> str:
    pcm = (y * 32767).astype("<i2").tobytes()
    name = f"{stem}.{hashlib.sha256(pcm).hexdigest()[:8]}.opus"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(treat.SR), "-ac", "1", "-i", "-", "-c:a", "libopus",
                    "-b:a", f"{kbps}k", "-vbr", "on", "-application", "audio", "-map_metadata", "-1", str(AUDIO / name)],
                   input=pcm, check=True)
    return f"/assets/voice/{name}"


def render(line: dict, times: list) -> dict:
    path = MASTERS / f"{line['id']}.flac"
    audio, sr = sf.read(path)
    x = librosa.resample(audio, orig_sr=sr, target_sr=treat.SR) if sr != treat.SR else audio
    x = np.concatenate([x, np.zeros(int(0.02 * treat.SR))])
    x[: 240] *= np.linspace(0, 1, 240)
    x[-960:] *= np.linspace(1, 0, 960)
    x, times = hold(line, x, times)
    t = treatment(line)
    y, shift = treat.apply(x, t, seed=int(hashlib.sha256(line["id"].encode()).hexdigest()[:8], 16))
    y = treat.loudness(y, treat.LUFS[t])
    url = encode(y, line["id"], KBPS.get(t, 32))
    words = [[w, round(a + shift, 2), round(b + shift, 2)] for w, (a, b) in zip(display(line), times)]
    total = round(len(y) / treat.SR, 3)
    at = line["attrs"]
    entry = {"id": line["id"], "speaker": at["speaker"], "context": line["id"].split(".")[0], "priority": int(at.get("prio", 40)),
             "cooldown": float(at.get("cd", 0)), "treatment": t, "audio": url, "duration": total,
             "cues": cue_times(line, words, total), "words": words,
             "text": {LANGS[k]: v for k, v in line["text"].items()}}
    if "once" in at:
        entry["once"] = True
    if "act" in at:
        entry["acts"] = [int(a) for a in at["act"].split(",")]
    if "needs" in at:
        entry["needs"] = at["needs"].split(",")
    return entry


def main() -> None:
    pools = load()
    lines = all_lines(pools)
    problems = check(lines)
    missing = [x["id"] for x in lines if not (MASTERS / f"{x['id']}.flac").exists()]
    if problems or missing:
        sys.exit("\n".join(problems + [f"no master for {m}" for m in missing]))
    if "--align" in sys.argv:
        align(lines)
    timing = json.loads(WORDS.read_text())
    AUDIO.mkdir(parents=True, exist_ok=True)
    for old in AUDIO.glob("*.opus"):
        old.unlink()
    with ThreadPoolExecutor(4) as pool:
        entries = list(pool.map(lambda x: render(x, timing[x["id"]]["times"]), lines))
    events = {}
    for name, received in (("clicks.runner", False), ("clicks.handler", True)):
        y = treat.clicks(received, seed=7)
        events[name] = {"audio": encode(y / np.abs(y).max() * 0.35, name, 48), "duration": round(len(y) / treat.SR, 2)}
    scenes, contexts = {}, {}
    for p in pools:
        name = p["context"]
        contexts[name] = {"trigger": p["trigger"]} | {k: v for k, v in p["attrs"].items() if k in ("seq", "pair", "sets")}
        if "scene" in p["attrs"]:
            scenes[name] = [i if "id" not in i else {"line": i["id"]} for i in p["items"]]
    head = {"about": "Generated by pipeline/voice/build.py from docs/story/lines. Do not edit. Schema: docs/story/voice.md.",
            "treatments": treat.RUNTIME, "events": events, "contexts": contexts, "scenes": scenes}
    body = ",\n".join("    " + json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries)
    DATA.write_text(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "lines": [\n' + body + "\n ]\n}\n")
    size = sum(f.stat().st_size for f in AUDIO.glob("*.opus")) / 1e6
    spoken = sum(e["duration"] for e in entries)
    print(f"{len(entries)} files, {spoken / 60:.1f} min, {size:.2f} MB, lines.json {DATA.stat().st_size / 1e3:.0f} kB")
    assert size < LIMIT_MB, "over the delivery budget"


if __name__ == "__main__":
    main()
