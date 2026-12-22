"""Fetches real recordings into reference/media/audio/ for ANALYSIS ONLY. Nothing here is ever shipped.

Run from pipeline/:  uv run python -m audio.refs [class ...]
Sources: ESC-50 clips on GitHub and public Freesound previews. Source URLs land in sources.json beside the media.
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reference/media/audio"
AGENT = {"User-Agent": "audio-analysis/1.0"}
ESC = "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/"

# class: (freesound queries, ESC-50 category or None)
CLASSES: dict[str, tuple[list[str], str | None]] = {
    "step_gravel": (["footsteps gravel running", "single footstep gravel"], None),
    "step_concrete": (["running footsteps concrete sneakers", "footstep concrete sneaker"], "footsteps"),
    "step_tile": (["footsteps tile floor sneakers"], None),
    "step_wood": (["footsteps wood floor running", "footstep wooden deck"], None),
    "step_metal": (["footsteps metal roof", "footsteps metal grate running"], None),
    "step_carpet": (["footsteps carpet"], None),
    "step_soil": (["footsteps dirt running"], None),
    "land": (["jump landing concrete shoes", "body fall roof"], None),
    "slap": (["hand slap wall", "palm hit wall"], None),
    "slide": (["shoe slide concrete scrape", "foot drag gravel"], None),
    "rail": (["metal railing hit", "metal pipe hit resonance"], None),
    "cloth": (["cloth movement jacket foley", "clothing rustle running"], None),
    "wind_ear": (["wind noise microphone buffeting"], "wind"),
    "wind_whistle": (["wind whistling window", "wind howling cable"], None),
    "breath": (["heavy breathing running out of breath"], "breathing"),
    "heart": (["heartbeat stethoscope real"], None),
    "gun": (["pistol 9mm gunshot outdoor recording", "handgun shot distant echo"], None),
    "gun_suppressed": (["suppressed pistol shot", "silenced pistol"], None),
    "bullet_pass": (["bullet flyby", "bullet whizz by"], None),
    "bullet_impact": (["bullet impact concrete", "bullet ricochet metal"], None),
    "glass": (["window glass break large"], "glass_breaking"),
    "drone": (["quadcopter drone flying"], None),
    "heli": (["helicopter landing close", "helicopter distant flyby"], "helicopter"),
    "arc": (["electric arc zap taser"], None),
    "foam": (["spray foam", "styrofoam"], None),
    "sea": (["harbour water lapping quay"], "sea_waves"),
    "gull": (["seagull call single"], None),
    "flag": (["flag flapping", "flag wind"], None),
    "hvac": (["rooftop air conditioner unit hum", "ventilation fan exterior"], None),
    "traffic": (["city distant traffic rooftop ambience"], None),
    "tram": (["tram bell ding"], None),
    "room": (["empty office room tone", "stairwell ambience"], None),
    "effort_f": (["female grunt", "woman effort"], None),
    "effort_m": (["male grunt", "man effort grunt"], None),
    "pain_f": (["female pain", "woman hurt"], None),
    "pain_m": (["male pain", "man hurt"], None),
    "strain": (["strain effort", "lifting grunt"], None),
    "prepared_piano": (["prepared piano note", "piano string muted"], None),
    "bowed_metal": (["bowed cymbal", "bowed vibraphone"], None),
}


def get(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(url)
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=40) as r:
        return r.read()


def freesound(query: str, count: int) -> list[tuple[str, str]]:
    html = get("https://freesound.org/search/?" + urllib.parse.urlencode({"q": query})).decode("utf8", "replace")
    ids = re.findall(r'data-sound-id="(\d+)"', html)
    urls = re.findall(r'data-mp3="(https://cdn\.freesound\.org/previews/[^"]+)-lq\.mp3"', html)
    durations = [float(d) for d in re.findall(r'data-duration="([\d.]+)"', html)]
    picks = [(i, u + "-hq.mp3") for i, u, d in zip(ids, urls, durations, strict=False) if 0.1 < d < 120]
    return picks[:count]


def store(cls: str, name: str, url: str, sources: dict[str, str]) -> None:
    """Decodes to 48 kHz mono, at most 30 s."""
    target = OUT / cls / f"{name}.wav"
    key = f"{cls}/{name}"
    if target.exists():
        sources[key] = url
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", "pipe:0", "-t", "30", "-ac", "1", "-ar", "48000", str(target)],
        input=get(url), check=True)
    sources[key] = url
    time.sleep(0.3)


def main() -> None:
    wanted = sys.argv[1:] or list(CLASSES)
    index = OUT / "sources.json"
    sources: dict[str, str] = json.loads(index.read_text()) if index.exists() else {}
    esc = list(csv.DictReader(io.StringIO(get(ESC + "meta/esc50.csv").decode())))
    for cls in wanted:
        queries, category = CLASSES[cls]
        picks = [p for q in queries for p in freesound(q, 4)]
        if category:
            picks += [(Path(r["filename"]).stem, ESC + "audio/" + r["filename"]) for r in esc if r["category"] == category][:5]
        for name, url in picks:
            try:
                store(cls, name, url, sources)
            except Exception as error:  # noqa: BLE001 - one dead link must not stop the sweep
                print(f"skip {cls}/{name}: {error}")
        print(f"{cls}: {len(list((OUT / cls).glob('*.wav')))} clips", flush=True)
        index.write_text(json.dumps(sources, indent=1))


if __name__ == "__main__":
    main()
