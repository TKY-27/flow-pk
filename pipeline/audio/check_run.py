"""Studies whole runs rendered as stems: loudness over time, masking of speech, repetition, silence, score, spaces.

pipeline/audio/runs.sh bot:1:normal:average:ines ...   renders the stems, then calls this with the same names
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

import cv2
import numpy as np
from scipy.io import wavfile

from .dsp import SR, bp
from .measure import ROOT, loudness

RUNS = ROOT / "build/audio/runs"
STEP = 0.1


def curve(x: np.ndarray, window: float = 0.4) -> np.ndarray:
    """Level every 100 ms over `window`, dB, after a crude K-weighting."""
    y = bp(x, 90, 14000) ** 2
    k = int(window * SR)
    c = np.cumsum(np.concatenate([np.zeros(k), y]))
    return 10 * np.log10((c[k:] - c[:-k])[:: int(STEP * SR)] / k + 1e-9)


def speech_band(x: np.ndarray) -> np.ndarray:
    return bp(x, 500, 4000)


def main() -> None:
    clips = json.loads((ROOT / "public/assets/audio/manifest.json").read_text())["clips"]
    for name in sys.argv[1:]:
        file = name.replace(":", "-")
        read = lambda stem: wavfile.read(RUNS / stem / f"{file}.wav")[1].astype(float).mean(1) / 32768  # noqa: E731, B023
        full, voice, music = read("full"), read("voice"), read("music")
        rest = full - voice  # the graph is linear below the limiter, and all stems are the same run
        log = json.loads((RUNS / "full" / f"{file}.json").read_text())
        says, state = [e for e in log if "say" in e], [e for e in log if "mix" in e]
        end = next((e["t"] for e in state if e["outcome"]), state[-1]["t"])
        l = loudness(RUNS / "full" / f"{file}.wav")
        n = int(end / STEP)
        lf, lm = curve(full)[:n], curve(music)[:n]
        print(f"\n== {name}: {end:.0f} s, {state[-1]['outcome']}, {l['lufs']:.1f} LUFS, range {l['lra']:.1f} LU, true peak {l['peak_db']:.1f}")
        print(f"   level: 10th {np.percentile(lf, 10):.0f}, median {np.median(lf):.0f}, 95th {np.percentile(lf, 95):.0f} dB; loudest 3 s at {np.argmax(np.convolve(lf, np.ones(30), 'valid')) * STEP:.0f} s")

        # Speech against everything else in the band that carries consonants, ducking included.
        ratios = []
        for s in says:
            a, b = int((s["t"] + 0.05) * SR), int(min(s["t"] + s["seconds"], len(full) / SR) * SR)
            v, r = speech_band(voice[a:b]), speech_band(rest[a:b])
            if len(v) < SR // 5:
                continue
            frames = len(v) // 960
            ev, er = (np.mean(q[: frames * 960].reshape(frames, 960) ** 2, 1) + 1e-10 for q in (v, r))
            on = ev > ev.max() * 0.01
            ratios.append((10 * np.log10(ev[on].sum() / er[on].sum()), s["say"], s["channel"]))
        by = defaultdict(list)
        for q, _, channel in ratios:
            by[channel].append(q)
        print("   speech over the rest, dB:", "; ".join(f"{c} {np.median(q):.0f} (worst {min(q):.0f}, {len(q)} lines)" for c, q in by.items()))
        print("   hardest to hear:", ", ".join(f"{w} {q:.0f}" for q, w, _ in sorted(ratios)[:5]))

        played = Counter(c for e in state for c, _ in e["played"])
        gaps = defaultdict(list)
        last: dict[str, float] = {}
        for e in state:
            for c, _ in e["played"]:
                if c in last:
                    gaps[c].append(e["t"] - last[c])
                last[c] = e["t"]
        print("   most played (times / variations):", ", ".join(f"{c} {k}/{len(clips[c]['at'])}" for c, k in played.most_common(9)))
        vocal = {c: k for c, k in played.items() if c.startswith(("voice.", "gasp"))}
        print(f"   effort sounds: {sum(vocal.values())} in {end:.0f} s", vocal)
        print(f"   voices in use: median {np.median([e['voices'] for e in state]):.0f}, at the limit {np.mean([e['voices'] >= 40 for e in state]) * 100:.0f}% of the time")

        silent = np.array([e["music"]["silent"] for e in state])
        layers = np.array([len(e["music"]["layers"]) for e in state])
        momentum = np.array([e["momentum"] for e in state])
        print(f"   score: silent {silent.mean() * 100:.0f}% of the run, layers {layers.min()} to {layers.max()}, follows momentum r={np.corrcoef(layers, momentum)[0, 1]:.2f}, {np.median(lm - lf):.0f} dB under the mix; sections",
              " ".join(dict.fromkeys(e["music"]["section"] or "-" for e in state)))
        mixes = Counter(e["mix"] for e in state)
        print("   mix states:", ", ".join(f"{m} {k / len(state) * 100:.0f}%" for m, k in mixes.most_common()), "| changes", sum(a["mix"] != b["mix"] for a, b in zip(state, state[1:], strict=False)))
        share = Counter()
        flips = 0
        main_ = None
        for e in state:
            top = max(e["spaces"], key=e["spaces"].get) if e["spaces"] else None
            share[top] += 1
            flips += top != main_ and main_ is not None
            main_ = top
        jumps = [max(abs(a["spaces"].get(k, 0) - b["spaces"].get(k, 0)) for k in {*a["spaces"], *b["spaces"]}) for a, b in zip(state, state[1:], strict=False)]
        print("   spaces:", ", ".join(f"{s} {k / len(state) * 100:.0f}%" for s, k in share.most_common()), f"| dominant space changes {flips}x, largest step in 0.25 s {max(jumps):.2f}")

        # One small picture: mix (white), music (red), speech (blocks), mix state (strip), exposure and momentum.
        w, h = 1400, 200
        img = np.full((h + 40, w, 3), 18, np.uint8)
        px = lambda t: int(t / end * (w - 1))  # noqa: E731, B023
        y = lambda db: int(np.clip((-6 - db) / 54, 0, 1) * (h - 1))  # noqa: E731
        for s in says:
            cv2.rectangle(img, (px(s["t"]), 0), (px(min(end, s["t"] + s["seconds"])), h), (52, 40, 26), -1)
        for level, colour in ((lm, (70, 70, 230)), (lf, (235, 235, 235))):
            cv2.polylines(img, [np.array([(px(i * STEP), y(v)) for i, v in enumerate(level)], np.int32)], False, colour, 1, cv2.LINE_AA)
        colours = {"play": (90, 90, 90), "exposed": (200, 160, 60), "combat": (60, 90, 220), "down": (160, 60, 160), "cinematic": (90, 160, 90)}
        for a in state:
            cv2.rectangle(img, (px(a["t"]), h + 4), (px(a["t"] + 0.3), h + 16), colours.get(a["mix"], (30, 30, 30)), -1)
            cv2.circle(img, (px(a["t"]), h + 38 - int(16 * a["momentum"])), 1, (120, 220, 120), -1)
        cv2.imwrite(str(RUNS / f"{file}.png"), img)


if __name__ == "__main__":
    main()
