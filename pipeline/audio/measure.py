"""Measurements that stand in for ears: band profiles, envelopes, modulation, loudness, spectrogram sheets.

A synthesised class passes when its distance to the recordings is no larger than the recordings' distance to each other.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
from scipy import signal

from .dsp import SR, Array

ROOT = Path(__file__).resolve().parents[2]
REFS = ROOT / "reference/media/audio"
BANDS = 50.0 * 2 ** (np.arange(0, 26) / 3)  # third octaves, 50 Hz to 16 kHz


def load(path: Path) -> Array:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def band_profile(x: Array) -> Array:
    """Third-octave levels in dB relative to the total."""
    n = max(len(x), 8192)
    p = np.abs(np.fft.rfft(x, n)) ** 2
    f = np.fft.rfftfreq(n, 1 / SR)
    edges = BANDS * 2 ** (-1 / 6)
    out = np.array([p[(f >= lo) & (f < lo * 2 ** (1 / 3))].sum() for lo in edges])
    return 10 * np.log10(out / (out.sum() + 1e-20) + 1e-7)


def envelope(x: Array, win: float = 0.004) -> Array:
    n = max(1, int(win * SR))
    return np.sqrt(signal.fftconvolve(x**2, np.ones(n) / n, "same").clip(0))


def events(x: Array, length: float = 0.35, gap: float = 0.18, limit: int = 40) -> list[Array]:
    """Cuts a recording into impacts: envelope peaks at least 10 dB above the median floor."""
    e = envelope(x, 0.008)
    floor = np.median(e) + 1e-9
    peaks, _ = signal.find_peaks(e, height=max(floor * 3.2, e.max() * 0.12), distance=int(gap * SR))
    out = []
    for p in peaks[:limit]:
        a = max(0, p - int(0.02 * SR))
        cut = x[a : a + int(length * SR)]
        if len(cut) == int(length * SR):
            out.append(cut)
    return out


def shape(x: Array) -> dict[str, float]:
    e = envelope(x)
    p = int(np.argmax(e))
    top = e[p] + 1e-12
    rise = np.nonzero(e[: p + 1] > 0.1 * top)[0]
    fall = np.nonzero(e[p:] < 0.1 * top)[0]
    spec = np.abs(np.fft.rfft(x)) ** 2 + 1e-20
    f = np.fft.rfftfreq(len(x), 1 / SR)
    keep = f > 60
    return {
        "centroid": float((f[keep] * spec[keep]).sum() / spec[keep].sum()),
        "attack_ms": float((p - rise[0]) / SR * 1000) if len(rise) else 0.0,
        "t20_ms": float((fall[0] if len(fall) else len(x) - p) / SR * 1000),
        "crest_db": float(20 * np.log10(np.max(np.abs(x)) / np.sqrt(np.mean(x**2) + 1e-20))),
    }


def modulation(x: Array) -> Array:
    """Envelope modulation spectrum in octave bands 0.5 to 64 Hz, dB relative to the total. For continuous sounds."""
    e = envelope(x, 0.005)[:: SR // 400]
    e = e / (e.mean() + 1e-12) - 1
    f, p = signal.welch(e, 400, nperseg=min(len(e), 1600))
    lows = 0.5 * 2.0 ** np.arange(8)
    b = np.array([p[(f >= lo) & (f < 2 * lo)].sum() for lo in lows])
    return 10 * np.log10(b / (b.sum() + 1e-20) + 1e-6)


def compare(ours: list[Array], refs: list[list[Array]], fn=band_profile) -> dict[str, float]:
    """ours: buffers. refs: buffers grouped by recording.

    `dist` is the mean absolute dB difference from our mean to the reference mean, `spread` the mean distance of each
    single recording to the mean of the others. dist <= spread means we sit inside the family of real recordings.
    """
    per = np.array([np.mean([fn(x) for x in g], axis=0) for g in refs if g])
    mine = np.mean([fn(x) for x in ours], axis=0)
    spread = [np.abs(p - np.delete(per, i, axis=0).mean(0)).mean() for i, p in enumerate(per)] if len(per) > 1 else [np.nan]
    delta = mine - per.mean(0)
    return {"dist": float(np.abs(delta).mean()), "spread": float(np.mean(spread)), "delta": delta}


def loudness(path: Path) -> dict[str, float]:
    """EBU R128 from ffmpeg: integrated LUFS, range, true peak."""
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    tail = log[log.rindex("Summary:"):]
    pick = lambda key: float(tail.split(key, 1)[1].split()[0])  # noqa: E731
    return {"lufs": pick("I:"), "lra": pick("LRA:"), "peak_db": pick("Peak:")}


def spectrogram(x: Array, width: int = 460, height: int = 220, fmin: float = 40, fmax: float = 20000) -> Array:
    """Log-frequency spectrogram, 80 dB range, as a grey image with an envelope strip below."""
    hop = max(32, len(x) // width)
    f, _, s = signal.stft(x, SR, nperseg=1024, noverlap=1024 - min(hop, 1024), nfft=4096, boundary="zeros")
    mag = 20 * np.log10(np.abs(s) + 1e-9)
    rows = np.geomspace(fmax, fmin, height)
    img = np.array([np.interp(rows, f, mag[:, i]) for i in range(mag.shape[1])]).T
    img = np.clip((img - img.max() + 80) / 80, 0, 1)
    img = cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)
    strip = np.zeros((40, width))
    chunk = np.array_split(np.abs(x), width)
    top = max(np.abs(x).max(), 1e-9)
    for i, c in enumerate(chunk):
        strip[39 - int(39 * (c.max() / top if len(c) else 0)) :, i] = 0.8
    return np.vstack([img, strip])


def sheet(rows: list[list[tuple[str, Array]]], out: Path) -> None:
    """Grid of labelled spectrograms, one list per row."""
    cols = max(len(r) for r in rows)
    lines = []
    for r in rows:
        cells = []
        for label, x in r:
            img = cv2.applyColorMap((spectrogram(x) * 255).astype(np.uint8), cv2.COLORMAP_MAGMA)
            cv2.putText(img, f"{label} {len(x) / SR:.2f}s", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(cv2.copyMakeBorder(img, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(90, 90, 90)))
        while len(cells) < cols:
            cells.append(np.zeros_like(cells[0]))
        lines.append(np.hstack(cells))
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack(lines))


def reference(cls: str) -> dict[str, Array]:
    return {p.stem: load(p) for p in sorted((REFS / cls).glob("*.wav"))}
