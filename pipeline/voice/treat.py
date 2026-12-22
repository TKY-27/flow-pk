"""Signal chains for each place a voice is heard from. Input and output: mono float at 48 kHz.

Baked here: link, air, cabin, intrude, net, guard, and the colour of the officer's shoulder radio ("clip").
Left dry for the runtime, with parameters in RUNTIME: pa, tannoy, near, shout.
"""
import subprocess

import numpy as np
from scipy import signal

SR = 48000

# Loudness target (LUFS, integrated) per treatment, chosen so that a mix at unity gain is already balanced.
LUFS = {"link": -19, "air": -19, "cabin": -19, "intrude": -20, "net": -23, "guard": -24, "clip": -21,
        "pa": -20, "tannoy": -20, "near": -22, "shout": -17}

RUNTIME = {
    "pa": {
        "kind": "city loudspeakers, horn arrays on poles and corners",
        "highpassHz": 320, "lowpassHz": 5200, "drive": 0.25,
        "peaks": [{"hz": 950, "q": 2.5, "db": 5}, {"hz": 2300, "q": 3, "db": 4}],
        "sources": "play from the 4 nearest horns; delay each by distance / 343 m/s, gain by distance",
        "slapback": {"delaysMs": [170, 290, 460], "gainsDb": [-8, -13, -19], "lowpassHz": [3000, 2200, 1500]},
        "reverb": {"decayS": 1.6, "wetDb": -14}, "refDistanceM": 12, "maxDistanceM": 600,
    },
    "tannoy": {
        "kind": "one small speaker in a concrete stairwell",
        "highpassHz": 420, "lowpassHz": 4200, "drive": 0.35,
        "peaks": [{"hz": 1200, "q": 3, "db": 6}],
        "slapback": {"delaysMs": [38, 71], "gainsDb": [-9, -12], "lowpassHz": [3500, 2800]},
        "reverb": {"decayS": 2.2, "wetDb": -9}, "refDistanceM": 1.5, "maxDistanceM": 40,
    },
    "near": {"kind": "a person in the world, speaking level", "refDistanceM": 1.5, "maxDistanceM": 30},
    "shout": {"kind": "a person in the world, shouting", "refDistanceM": 4, "maxDistanceM": 140},
}


def band(x, lo, hi, order=4):
    return signal.sosfilt(signal.butter(order, [lo, hi], "bandpass", fs=SR, output="sos"), x)


def peak(x, hz, db, q):
    a, w = 10 ** (db / 40), 2 * np.pi * hz / SR
    al = np.sin(w) / (2 * q)
    b = [1 + al * a, -2 * np.cos(w), 1 - al * a]
    d = [1 + al / a, -2 * np.cos(w), 1 - al / a]
    return signal.lfilter(np.array(b) / d[0], np.array(d) / d[0], x)


def compress(x, threshold_db, ratio, attack=0.004, release=0.12):
    """Feed-forward compressor on a 1 ms envelope. Operates relative to the clip's own RMS so level does not matter."""
    n = SR // 1000
    env = np.sqrt(np.convolve(x**2, np.ones(n * 4) / (n * 4), "same")[::n] + 1e-10)
    level = 20 * np.log10(env / (np.sqrt(np.mean(x**2)) + 1e-9))
    over = np.maximum(0, level - threshold_db) * (1 - 1 / ratio)
    g, out = 0.0, np.empty_like(over)
    ka, kr = np.exp(-0.001 / attack), np.exp(-0.001 / release)
    for i, o in enumerate(over):
        k = ka if o > g else kr
        g = k * g + (1 - k) * o
        out[i] = g
    gain = np.interp(np.arange(len(x)), np.arange(len(out)) * n, 10 ** (-out / 20))
    return x * gain


def limit(x, drive):
    """Soft clipping that touches only the peaks: speech at unit RMS passes, +9 dB and above is rounded off."""
    knee = 2.8 / drive
    return np.tanh(x / knee) * knee


def unit(x):
    return x / (np.sqrt(np.mean(x**2)) + 1e-9)


def room(x, rng, rt=0.28, wet_db=-19, lowpass=5000):
    """A small furnished room: early reflections and a short tail, enough to say the speaker is indoors."""
    n = int(rt * SR)
    ir = rng.standard_normal(n) * np.exp(-6.9 * np.arange(n) / n)
    ir[: int(0.004 * SR)] = 0
    for t, g in ((0.0043, 7), (0.0079, 6), (0.0131, 5), (0.0212, 4)):
        ir[int(t * SR)] += g
    ir = signal.sosfilt(signal.butter(2, lowpass, fs=SR, output="sos"), ir)
    tail = signal.fftconvolve(x, ir)[: len(x)]
    return x + tail * 10 ** (wet_db / 20) * np.sqrt(np.mean(x**2)) / (np.sqrt(np.mean(tail**2)) + 1e-9)


def rotor(n, rng):
    """What a boom microphone hears of a light twin: blade-pass thump, gear whine, turbulence."""
    t = np.arange(n) / SR
    bpf = 26.5
    pulse = (0.5 + 0.5 * np.cos(2 * np.pi * bpf * t + 0.6 * np.sin(2 * np.pi * 0.7 * t))) ** 3
    noise = rng.standard_normal(n)
    low = signal.sosfilt(signal.butter(2, [70, 900], "bandpass", fs=SR, output="sos"), noise)
    wash = signal.sosfilt(signal.butter(2, [500, 3500], "bandpass", fs=SR, output="sos"), rng.standard_normal(n))
    whine = sum(np.sin(2 * np.pi * f * t + p) * g for f, p, g in ((617, 0, 0.5), (1234, 1, 0.3), (2290, 2, 0.2)))
    return unit(unit(low) * (0.35 + pulse) + 0.45 * unit(wash) * (0.6 + 0.4 * pulse) + 0.10 * whine)


def codec(x, kbps):
    """Round trip through a very low rate narrowband speech codec: the sound of a digital trunked radio."""
    raw = (np.clip(x / (np.abs(x).max() + 1e-9) * 0.8, -1, 1) * 32767).astype("<i2").tobytes()
    fmt = ["-f", "s16le", "-ar", str(SR), "-ac", "1"]
    enc = subprocess.run(["ffmpeg", "-v", "error", *fmt, "-i", "-", "-ar", "8000", "-c:a", "libopus", "-application",
                          "voip", "-vbr", "off", "-b:a", f"{kbps}k", "-f", "ogg", "-"], input=raw, capture_output=True, check=True)
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", *fmt, "-"], input=enc.stdout, capture_output=True, check=True)
    y = np.frombuffer(dec.stdout, "<i2").astype(np.float64) / 32768
    y = np.pad(y, (0, max(0, len(x) - len(y))))[: len(x)]
    return y


def tone(freqs, ms, gain, gap_ms=0):
    out = []
    for f in freqs:
        n = int(ms / 1000 * SR)
        t = np.arange(n) / SR
        win = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.003 * SR))
        out += [np.sin(2 * np.pi * f * t) * win * gain, np.zeros(int(gap_ms / 1000 * SR))]
    return np.concatenate(out)


def fm_link(x, rng, lo, hi, noise_db, tail_ms, wear):
    """Analogue push-to-talk: key thump, carrier noise only while keyed, squelch crash on release."""
    pre, post = int(0.11 * SR), int(0.10 * SR)
    x = np.concatenate([np.zeros(pre), x, np.zeros(post)])
    x = band(x, lo, hi)
    x = peak(peak(x, 1900, 4, 0.9), 750, -2, 1.0)
    x = unit(compress(x, -6, 4.0))
    x = band(limit(x, wear), lo, hi)  # transmitters filter after the limiter, or they would splatter
    n = len(x)
    # Received noise is louder in the gaps and pushed down under speech, as a limiter-discriminator receiver does.
    env = np.sqrt(np.convolve(x**2, np.ones(2400) / 2400, "same"))
    hiss = band(rng.standard_normal(n), lo, hi + 300)
    flutter = 1 + 0.25 * np.interp(np.arange(n), np.linspace(0, n, max(4, n // 9000)), rng.standard_normal(max(4, n // 9000)))
    y = band(x + unit(hiss) * 10 ** (noise_db / 20) * flutter / (1 + 2.0 * env), lo * 0.8, hi)
    ramp = int(0.006 * SR)
    y[:ramp] *= np.linspace(0, 1, ramp)
    thump = np.exp(-np.arange(1400) / 260) * np.sin(2 * np.pi * 190 * np.arange(1400) / SR) * 0.35
    y[:1400] += band(np.pad(thump, (0, 200)), 150, hi, 2)[:1400]
    tail = band(rng.standard_normal(int(tail_ms / 1000 * SR)), 500, hi + 300)
    tail = unit(tail) * 0.42 * np.exp(-np.arange(len(tail)) / (len(tail) * 0.75))
    tail[-240:] *= np.linspace(1, 0, 240)
    tail = band(np.pad(tail, 480), lo * 0.8, hi)[480:-480]
    return np.concatenate([y, tail]), pre / SR


def digital(x, rng, kbps, lo, hi, chirp, end):
    pre = int(0.05 * SR)
    x = band(np.concatenate([np.zeros(pre), x, np.zeros(int(0.06 * SR))]), lo, hi)
    x = unit(compress(peak(x, 2100, 3, 1), -5, 3.5))
    y = unit(codec(x, kbps))
    head = tone(*chirp) if chirp else np.zeros(0)
    foot = tone(*end) if end else np.zeros(0)
    return np.concatenate([head, y, foot]), (len(head) + pre) / SR


def clicks(received: bool, seed: int) -> np.ndarray:
    """The runner's word for yes: a radio key pressed twice, as felt in your own hand or as heard from the other end."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int(0.62 * SR))
    for at, open_s in ((0.02, 0.085), (0.31, 0.10)):
        n = int(open_s * SR)
        thump = np.exp(-np.arange(n) / 240) * np.sin(2 * np.pi * 210 * np.arange(n) / SR)
        if received:
            carrier = 0.16 * unit(rng.standard_normal(n)) + 0.9 * thump
            tail = unit(rng.standard_normal(int(0.07 * SR))) * 0.5 * np.exp(-np.arange(int(0.07 * SR)) / 2600)
            sound = np.concatenate([carrier, tail])
        else:  # plastic and spring: two tiny contacts, press and release
            sound = np.zeros(n + 1200)
            for t, f, g in ((0, 2600, 1.0), (n, 3400, 0.6)):
                k = np.arange(1200)
                sound[t:t + 1200] += g * np.exp(-k / 90) * np.sin(2 * np.pi * f * k / SR + 1)
            sound[:n] += 0.35 * thump
        i = int(at * SR)
        out[i:i + len(sound)] += sound[: len(out) - i]
    return band(out, 230, 3500) if received else band(out, 120, 9000, 2)


def apply(x: np.ndarray, treat: str, seed: int) -> tuple[np.ndarray, float]:
    """Return the treated signal and how many seconds the speech was moved later."""
    rng = np.random.default_rng(seed)
    x = unit(x)
    if treat == "link":
        return fm_link(room(x, rng), rng, 290, 3500, noise_db=-29, tail_ms=85, wear=1.15)
    if treat == "air":
        x = compress(band(x, 120, 7000, 2), -8, 2.5)
        x = unit(x) + rotor(len(x), rng) * 10 ** (-17 / 20)
        return fm_link(x, rng, 330, 2900, noise_db=-27, tail_ms=60, wear=1.5)
    if treat == "cabin":
        pre, post = int(0.05 * SR), int(0.12 * SR)
        x = np.concatenate([np.zeros(pre), unit(compress(band(x, 170, 6500, 2), -8, 2.5)), np.zeros(post)])
        y = x + rotor(len(x), rng) * 10 ** (-19 / 20)
        fade = int(0.04 * SR)
        y[:fade] *= np.linspace(0, 1, fade)
        y[-fade:] *= np.linspace(1, 0, fade)
        return limit(y, 1.0), pre / SR
    if treat == "intrude":
        return digital(room(x, rng, rt=0.35, wet_db=-24), rng, 12, 180, 3900, ([1180, 1180], 32, 0.16, 26), None)
    if treat == "net":
        return digital(x, rng, 8, 340, 3300, None, ([910], 45, 0.13))
    if treat == "clip":
        y, d = digital(room(x, rng, rt=0.35, wet_db=-24), rng, 8, 420, 3600, None, ([910], 45, 0.10))
        return band(limit(peak(y, 1500, 5, 1.5), 1.5), 380, 5200, 2), d
    if treat == "guard":
        return fm_link(x, rng, 380, 2600, noise_db=-22, tail_ms=70, wear=1.8)
    if treat in RUNTIME:
        return x, 0.0
    raise ValueError(treat)


def loudness(x: np.ndarray, target: float, ceiling_db: float = -1.5) -> np.ndarray:
    """Gate-free short-clip loudness: BS.1770 weighting over the active part, then a look-ahead peak limiter."""
    import pyloudnorm

    clip = np.tile(x, int(np.ceil(0.6 * SR / len(x)))) if len(x) < 0.6 * SR else x
    x = x * 10 ** ((target - pyloudnorm.Meter(SR).integrated_loudness(clip)) / 20)
    top = 10 ** (ceiling_db / 20)
    n = int(0.003 * SR)
    peaks = np.maximum.reduceat(np.abs(x), np.arange(0, len(x), n))
    need = np.minimum(1, top / np.maximum(peaks, 1e-9))
    need = np.minimum(need, np.minimum(np.append(need[1:], 1), np.insert(need[:-1], 0, 1)))
    smooth = np.convolve(np.pad(need, 4, mode="edge"), np.ones(5) / 5, "same")[4:-4]
    gain = np.interp(np.arange(len(x)), np.arange(len(need)) * n + n / 2, np.minimum(smooth, need))
    return np.clip(x * gain, -top, top)


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    t = np.arange(SR * 2) / SR
    test = sum(np.sin(2 * np.pi * 130 * k * t) / k for k in range(1, 40)) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t))
    for name in LUFS:
        y, d = apply(test, name, 1)
        y = loudness(y, LUFS[name])
        assert np.isfinite(y).all() and np.abs(y).max() <= 10 ** (-1.5 / 20) + 1e-6, name
        f, p = signal.welch(y, SR, nperseg=4096)
        print(f"{name:8s} shift {d:.3f}s len {len(y) / SR:.2f}s energy above 5 kHz {10 * np.log10(p[f > 5000].sum() / p.sum()):6.1f} dB")
