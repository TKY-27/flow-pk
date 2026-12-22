"""Record every line many times and keep the take that measures best against its direction.

  uv run python perform.py record [--ids a,b] [--takes N]     synthesise missing takes (under tools/gpu-lock.sh)
  uv run python perform.py judge  [--ids a,b]                 measure takes and choose (under tools/gpu-lock.sh)
  uv run python perform.py report                             table of chosen takes, worst first

Takes live in build/voice/takes/<line id>/. The choice, with its numbers, is committed in pipeline/voice/takes.json and the
chosen dry audio in pipeline/voice/masters/, so the game audio can be rebuilt without any model.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from lines import all_lines, plain

HERE = Path(__file__).resolve().parent
TAKES = HERE.parents[1] / "build/voice/takes"
MASTERS = HERE / "masters"
CHOICE = HERE / "takes.json"
CAST = HERE / "cast"
STYLES = json.loads((HERE / "styles.json").read_text())


def mood(line: dict) -> str:
    spk, treat = line["attrs"]["speaker"], line["attrs"].get("treat")
    if spk in ("w1", "w2", "w3"):
        return f"{spk}.shout" if treat == "shout" else f"{spk}.near"
    return f"{spk}.near" if spk in ("i1", "i2") else f"{spk}.calm"


def style(line: dict) -> dict:
    """Default, voice, treatment, context, line: later layers win."""
    m = mood(line)
    ctx = STYLES["contexts"]
    return (STYLES["default"] | STYLES["voices"].get(m, {}) | ctx.get(line["attrs"].get("treat"), {})
            | ctx.get(line["id"].split(".")[0], {}) | STYLES["lines"].get(line["id"], {}))


def spoken(line: dict, engine: str, st: dict) -> str:
    """Qwen3-TTS reads the Portuguese names from their spelling; VoxCPM2 needs the respelling."""
    return st.get("say") or (" ".join(line["text"]["en"]).replace("\n", " ") if engine.startswith("qwen") else plain(line))


def record(lines: list[dict], takes: int | None, minutes: float) -> bool:
    """Returns False if it stopped at the time limit, so that the GPU lock is never held for long."""
    from synth import say

    cast = json.loads((CAST / "cast.json").read_text())
    jobs = []
    for line in lines:
        st = style(line)
        for cfg in st["engines"]:
            for seed in range(1, (takes or cfg.get("takes", 4)) + 1):
                jobs.append((cfg["engine"], line, st, cfg, seed))
    jobs.sort(key=lambda j: j[0])  # one model load per engine
    t0, made = time.time(), 0
    for engine, line, st, cfg, seed in jobs:
        ref_name = st.get("ref", mood(line))
        how = cfg.get("how", st.get("how")) if engine in ("voxcpm", "qwen-design") else None
        if engine == "qwen-design":
            how = " ".join(x for x in (cast[ref_name]["description"], how) if x)
        tag = f"{engine}.{ref_name}.{cfg.get('tag', 'a')}.{seed}"
        path = TAKES / line["id"] / f"{tag}.flac"
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        ref = None if engine == "qwen-design" else (str(CAST / f"{ref_name}.flac"), cast[ref_name]["text"])
        if time.time() - t0 > minutes * 60:
            print(f"pausing after {made} takes", flush=True)
            return False
        audio, sr = say(engine, spoken(line, engine, st), how, ref, 1000 + seed, **cfg.get("opt", {}))
        sf.write(path, np.clip(audio, -1, 1), sr)
        made += 1
        if made % 20 == 0:
            print(f"{made} takes, {time.time() - t0:.0f}s, now {line['id']} {tag}", flush=True)
    print(f"done: {made} new takes in {time.time() - t0:.0f}s", flush=True)
    return True


def badness(m: dict, st: dict, home: np.ndarray, line: dict) -> tuple[float, dict]:
    """Lower is better. Every term is in 'points'; one point is a flaw a listener would notice."""
    if "mos" not in m:
        return 99.0, {"empty": 99}
    out = {}

    def miss(value, lo, hi, scale):
        return max(0.0, lo - value, value - hi) / scale

    out["words"] = 6 * m["wer"]
    trust = min(1.0, m["speech"] / 1.2)  # both predictors were trained on longer clips and undervalue a single word
    out["mos"] = max(0.0, st["mos"] - m["mos"]) * 2.5 * trust
    out["voice"] = max(0.0, st["sim"] - float(np.dot(m["emb"], home))) * 8 * trust
    out["pace"] = miss(m["sps"], *st["sps"], 0.8)
    out["range"] = miss(m.get("f0_range", 0), *st["range"], 4)
    out["pitch"] = miss(m.get("f0_med", 0), *st["f0"], 25)
    if st.get("fall", True) and "?" not in line["text"]["en"][-1]:
        out["ending"] = max(0.0, m.get("f0_final", 0) - 1.0) * 0.4
    # The direction asks for a breath between thoughts: one pause for each subtitle boundary, none much longer than 1.4 s.
    want = len(line["text"]["en"]) - 1
    out["pauses"] = 0.5 * max(0, want - len(m["pauses"])) + sum(max(0, p[1] - 1.4) for p in m["pauses"])
    out["artefacts"] = 0.15 * min(m["clicks"], 10) + 200 * m["clip"] + max(0.0, m["hnr"] - 21) * 0.2
    # Several takes are often free of faults. Between those, prefer predicted quality and closeness to the cast voice.
    taste = 0.2 * (5 - m["mos"]) + 0.5 * (1 - float(np.dot(m["emb"], home)))
    return round(sum(out.values()) + taste, 2), {k: round(v, 2) for k, v in out.items() if v > 0.02}


def judge(lines: list[dict], minutes: float) -> bool:
    """Returns False if it ran out of time. Measurements are cached beside the takes, so the next call carries on."""
    import jiwer

    from measure import cached, normalise

    t0 = time.time()
    cast = json.loads((CAST / "cast.json").read_text())
    home = {n: cached(CAST / f"{n}.flac", c["text"])["emb"] for n, c in cast.items()}
    for line in lines:
        for f in sorted((TAKES / line["id"]).glob("*.flac")):
            if time.time() - t0 > minutes * 60:
                print("pausing the judging", flush=True)
                return False
            cached(f, plain(line))
    chosen = json.loads(CHOICE.read_text()) if CHOICE.exists() else {}
    MASTERS.mkdir(exist_ok=True)
    for line in lines:
        st, rows = style(line), []
        for f in sorted((TAKES / line["id"]).glob("*.flac")):
            m = cached(f, plain(line))
            if "asr" in m:  # accept either spelling of a respelled name
                refs = {normalise(plain(line)), normalise(" ".join(line["text"]["en"]))}
                m["wer"] = round(min(jiwer.wer(r, normalise(m["asr"]) or "<empty>") for r in refs), 3)
            total, why = badness(m, st, home[st.get("ref", mood(line))], line)
            rows.append((total, f, m, why))
        if not rows:
            print("NO TAKES", line["id"])
            continue
        rows.sort(key=lambda r: r[0])
        pick = next((r for r in rows if r[1].stem == st.get("take")), rows[0])
        total, f, m, why = pick
        audio, sr = sf.read(f)
        a, b = max(0, int((m["lead"] - 0.06) * sr)), len(audio) - int(max(0, m["tail"] - 0.10) * sr)
        sf.write(MASTERS / f"{line['id']}.flac", audio[a:b], sr)
        chosen[line["id"]] = {
            "take": f.stem, "of": len(rows), "points": total, "why": why, "text": plain(line),
            "sim": round(float(np.dot(m["emb"], home[st.get("ref", mood(line))])), 3),
            **{k: m.get(k) for k in ("mos", "wer", "asr", "sps", "f0_med", "f0_range", "f0_final", "en_range", "hnr", "pauses", "speech")},
        }
    ids = {x["id"] for x in all_lines()}
    CHOICE.write_text(json.dumps({k: chosen[k] for k in sorted(chosen) if k in ids}, indent=1, ensure_ascii=False) + "\n")
    print(f"judged {len(lines)} lines")
    return True


def report() -> None:
    chosen = json.loads(CHOICE.read_text())
    for k, c in sorted(chosen.items(), key=lambda kv: -kv[1]["points"]):
        print(f"{c['points']:6.2f} {k:26s} {c['take']:34s} mos {c['mos']} wer {c['wer']} sim {c['sim']} sps {c['sps']} "
              f"f0 {c['f0_med']}/{c['f0_range']}  {c['why']} {'' if c['wer'] == 0 else c['asr'][:60]}")
    v = list(chosen.values())
    print(f"{len(v)} lines: mean MOS {np.mean([c['mos'] for c in v]):.2f}, exact words {np.mean([c['wer'] == 0 for c in v]):.0%}, "
          f"mean voice similarity {np.mean([c['sim'] for c in v]):.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["record", "judge", "report"])
    ap.add_argument("--ids", help="comma-separated ids, contexts or speakers")
    ap.add_argument("--takes", type=int, help="takes per engine setup, instead of the number in styles.json")
    ap.add_argument("--worse-than", type=float, help="only lines whose chosen take costs more points than this")
    ap.add_argument("--minutes", type=float, default=4, help="stop after this long; exit code 3 means there is more. With loading, a slice stays under 5 minutes")
    a = ap.parse_args()
    if a.cmd == "report":
        sys.exit(report())
    want = set(a.ids.split(",")) if a.ids else None
    lines = [x for x in all_lines()
             if not want or {x["id"], x["id"].split(".")[0], x["attrs"]["speaker"]} & want]
    if a.worse_than is not None:
        now = json.loads(CHOICE.read_text())
        lines = [x for x in lines if now.get(x["id"], {"points": 99})["points"] > a.worse_than]
        print("retaking:", ", ".join(x["id"] for x in lines), flush=True)
    finished = judge(lines, a.minutes) if a.cmd == "judge" else record(lines, a.takes, a.minutes)
    sys.exit(0 if finished else 3)
