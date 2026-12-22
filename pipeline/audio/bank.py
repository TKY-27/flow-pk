"""Renders every asset and packs it into public/assets/audio. From pipeline/:  uv run python -m audio.bank [group ...]

Each group becomes one Ogg Opus sprite file, listed in manifest.json. A click 50 ms into every file lets the engine measure
the decoder's delay, so offsets hold in any browser. No second codec: browsers with WebGPU decode Ogg Opus.
"""

from __future__ import annotations

import json
import subprocess
import sys
import zlib
from collections.abc import Callable
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from . import body, foley, props, rirs, voice, world
from .dsp import SR, Array, rms_norm, secs

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public/assets/audio"
MARK, START, GAP, WRAP = 0.05, 0.25, 0.04, 0.05
RATES = {"foley": (1, 72), "world": (1, 72), "beds": (2, 88), "ir": (2, 112), "score": (1, 72)}  # channels, kbit/s
HIT_SURFACES = ("plaster", "concrete", "gravel", "tile", "sheet_metal", "steel", "wood", "glass", "soil", "brick")

Job = tuple[str, str, Callable, tuple, float | None, bool]  # group, clip, function, arguments, level dB, loops


def shot(group: str, clip: str, count: int, fn: Callable, *args, level: float | None = -20.0) -> list[Job]:
    """`count` variations. An argument given as a (low, high) tuple is spread across them."""
    jobs = []
    for i in range(count):
        t = i / max(1, count - 1)
        jobs.append((group, clip, fn, tuple(a[0] + (a[1] - a[0]) * t if isinstance(a, tuple) else a for a in args), level, False))
    return jobs


def by_name(fn: Callable, name: str) -> Callable:
    return _Named(fn, name)


class _Named:
    """Puts a leading name argument in front of the generator, picklable for the worker pool."""

    def __init__(self, fn: Callable, name: str):
        self.fn, self.name = fn, name

    def __call__(self, rng, *args):
        return self.fn(self.name, rng, *args)


def _bullet(rng, name):
    return world.bullet_hit(rng, name)


def _ir(rng, name):
    return rirs.render(name)


def jobs() -> list[Job]:
    out: list[Job] = []
    for s in foley.SURFACES:
        out += shot("foley", f"strike.{s}.soft", 5, by_name(foley.strike, s), (0.2, 0.5))
        out += shot("foley", f"strike.{s}.hard", 8, by_name(foley.strike, s), (0.7, 1.0))
        out += shot("foley", f"push.{s}", 5, by_name(foley.push, s))
        out += shot("foley", f"land.{s}", 4, by_name(foley.land, s), (0.5, 1.2))
        out += shot("foley", f"slap.{s}", 4, by_name(foley.slap, s), (0.5, 1.0))
        out += shot("foley", f"grab.{s}", 4, by_name(foley.grab, s))
    for r in foley.RINGS:
        out += shot("foley", f"ring.{r}", 4, by_name(foley.ring, r), (0.4, 0.9))
    for i, e in enumerate((0.1, 0.4, 0.7, 1.0)):
        out += shot("foley", f"breath.in.{i}", 5, body.breath, "in", e) + shot("foley", f"breath.out.{i}", 5, body.breath, "out", e)
    out += shot("foley", "gasp", 4, body.gasp)
    for who in "fm":  # ordered from restrained to hard: the engine picks by exertion and impact
        for kind, count in (("jump", 8), ("land", 8), ("strain", 5), ("pain", 6), ("recover", 4)):
            out += shot("foley", f"voice.{who}.{kind}", count, voice.KINDS[kind], who, (0.0, 1.0))
    out += shot("foley", "heart", 4, body.heart, (0.4, 1.0)) + shot("foley", "fall", 4, foley.fall_body, (0.5, 1.0))
    out += shot("foley", "shards", 5, world.shards_step)
    out += shot("world", "gun.own", 6, world.gun_own) + shot("world", "gun.rifle", 3, world.gun_rifle) + shot("world", "crack", 4, world.crack) + shot("world", "gun.near", 6, world.gun_near) + shot("world", "gun.far", 4, world.gun_far)
    for k in ("dry", "out", "in"):
        out += shot("world", f"pistol.{k}", 3, world.handling, k)
    out += shot("world", "casing", 4, world.casing) + shot("world", "bullet.pass", 6, world.bullet_pass, (0.4, 1.0)) + shot("world", "ricochet", 4, world.ricochet)
    for s in HIT_SURFACES:
        out += shot("world", f"hit.{s}", 3, _bullet, s)
    out += shot("world", "glass.small", 3, world.glass_break, (0.2, 0.4)) + shot("world", "glass.large", 3, world.glass_break, (0.8, 1.0))
    out += shot("world", "arc", 4, world.arc, (0.35, 0.9))
    for s in ("splat", "swell", "set", "crumble"):
        out += shot("world", f"foam.{s}", 3, world.foam, s)
    for k in range(3):
        out += shot("world", f"gull.{k}", 3, world.gull, k)
    out += shot("world", "halyard", 4, world.halyard) + shot("world", "tram", 2, world.tram_bell)
    out += shot("world", "door.open", 2, world.door, True) + shot("world", "door.close", 2, world.door, False)
    out += shot("world", "baton.swing", 3, world.baton, False) + shot("world", "baton.hit", 3, world.baton, True) + shot("world", "radio", 3, world.radio_click) + shot("world", "ptt", 6, world.ptt)
    for name, fn in (("can.film", props.can_film), ("can.lid", props.can_lid), ("can.turn", props.can_turn), ("zip", props.zipper), ("drawer", props.drawer),
                     ("pushbar", props.push_bar), ("door.wind", props.door_wind), ("door.heli", props.door_heli), ("carrier.drop", props.carrier_drop)):
        out += shot("world", name, 2, fn)
    out += shot("world", "chime", 1, props.chime)
    out += [("world", "coaches", props.coaches, (), -22.0, True), ("world", "carrier", props.carrier, (), -24.0, True)]
    out += [("beds", "phones", props.phones, (), None, False), ("beds", "tone.cabin", props.cabin, (), -22.0, True)]
    out.append(("world", "flag", world.flag, (8.0,), -22.0, True))
    out += [("beds", "sea", world.sea, (26.0,), -24.0, True), ("beds", "traffic", world.traffic, (22.0,), -24.0, True)]
    out += [("beds", f"tone.{k}", world.room_tone, (k, 9.0), -24.0, True) for k in ("office", "stair", "corridor", "carpark")]
    out += [("ir", k, _ir, (k,), None, False) for k in rirs.SPACES]
    from . import instruments  # the score decides which notes exist

    return out + instruments.jobs()


def run(job: tuple[int, Job]) -> Array:
    index, (_, clip, fn, args, level, loops) = job
    x = fn(np.random.default_rng([zlib.crc32(clip.encode()), index]), *args)
    if loops:
        x = rms_norm(x, level)
    elif level is not None and x.ndim == 1:
        x = foley.level(x, level)
    if not np.all(np.isfinite(x)):
        raise ValueError(f"{clip}: not finite")
    return x.astype(np.float32)


def pack(group: str, items: list[tuple[Job, Array]], manifest: dict) -> None:
    channels, rate = RATES[group]
    parts, at = [np.zeros((secs(START), channels), np.float32)], START
    mark = secs(MARK)
    parts[0][mark - 1 : mark + 2] = np.array([0.45, 0.9, 0.45])[:, None]
    scale = 1.0
    if group == "ir":  # keep relative levels, avoid clipping; the engine multiplies back
        scale = 0.9 / max(np.max(np.abs(x)) for _, x in items)
    for (_, clip, _, _, _, loops), x in items:
        x = x if x.ndim == 2 else np.repeat(x[:, None], channels, 1)
        if loops:  # codecs smear edges, so continue the loop on both sides
            k = secs(WRAP)
            parts.append(np.concatenate([x[-k:], x, x[:k]]))
            entry = [round(at + WRAP, 6), round(len(x) / SR, 6)]
            at += len(x) / SR + 2 * WRAP
        else:
            parts.append(x)
            entry = [round(at, 6), round(len(x) / SR, 6)]
            at += len(x) / SR
        manifest["clips"].setdefault(clip, {"file": group, "at": [], **({"loop": True} if loops else {})})["at"].append(entry)
        parts.append(np.zeros((secs(GAP), channels), np.float32))
        at = sum(len(p) for p in parts) / SR
    pcm = np.clip(np.concatenate(parts) * scale, -1, 1).astype("<f4").tobytes()
    common = ["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(channels), "-i", "pipe:0", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags", "+bitexact"]
    subprocess.run([*common, "-c:a", "libopus", "-b:a", f"{rate}k", "-vbr", "on", "-compression_level", "10", str(OUT / f"{group}.opus")], input=pcm, check=True)
    manifest["files"][group] = {"seconds": round(at, 3), "channels": channels, "gain": round(float(1 / scale), 5), "opus": f"{group}.opus"}
    size = (OUT / f"{group}.opus").stat().st_size / 1e6
    print(f"{group:6s} {len(items):4d} clips {at:7.1f} s  {size:.2f} MB", flush=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[1:] or list(RATES)
    index = OUT / "manifest.json"
    manifest = json.loads(index.read_text()) if index.exists() else {}
    manifest = {"mark": MARK, "files": manifest.get("files", {}), "clips": {k: v for k, v in manifest.get("clips", {}).items() if v["file"] not in wanted}}
    todo = [j for j in jobs() if j[0] in wanted]
    counts: dict[str, int] = {}
    numbered = []
    for j in todo:
        numbered.append((counts.get(j[1], 0), j))
        counts[j[1]] = counts.get(j[1], 0) + 1
    solo = [n for n in numbered if n[1][0] == "ir"]  # already multi-threaded
    pooled = [n for n in numbered if n[1][0] != "ir"]
    with Pool(4) as pool:
        rendered = list(zip(pooled, pool.imap(run, pooled, 8), strict=True))
    rendered += [(n, run(n)) for n in solo]
    for group in wanted:
        pack(group, [(j, x) for (_, j), x in rendered if j[0] == group], manifest)
    if "score" in wanted:
        from . import instruments

        instruments.write_score(OUT / "score.json")
    manifest["clips"] = dict(sorted(manifest["clips"].items()))
    index.write_text(json.dumps(manifest, separators=(",", ":")))
    total = sum(p.stat().st_size for p in OUT.iterdir()) / 1e6
    print(f"total {total:.2f} MB of 25")
    if total > 25:
        raise SystemExit("over budget")


if __name__ == "__main__":
    main()
