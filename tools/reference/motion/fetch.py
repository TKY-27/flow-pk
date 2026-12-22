"""Download the clips in clips.json to reference/media/motion/ and record them in sources.json.

Usage: python3 tools/reference/motion/fetch.py [kind]
Existing files are kept. The media is for local analysis only and is never committed.
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "reference/media/motion"
OUT.mkdir(parents=True, exist_ok=True)


def fetch(c: dict) -> dict:
    out = OUT / f"{c['kind']}_{c['id']}.mp4"
    url = f"https://www.youtube.com/watch?v={c['id']}"
    err = ""
    if not out.exists():
        cmd = ["yt-dlp", "-q", "--no-warnings", "-f", "bv*[height<=1080][ext=mp4]/bv*[height<=1080]",
               "-S", "fps,res,vcodec:h264", "--remux-video", "mp4", "-o", str(out), "--write-info-json"]
        if "from" in c:
            cmd += ["--download-sections", f"*{c['from']}-{c['to']}"]
        err = subprocess.run(cmd + [url], capture_output=True, text=True).stderr[-300:]
    rec = {**c, "url": url, "file": out.name, "ok": out.exists()}
    if not out.exists():
        return {**rec, "error": err}
    info = OUT / f"{c['kind']}_{c['id']}.info.json"
    if info.exists():
        d = json.loads(info.read_text())
        rec |= {k: d.get(k) for k in ("title", "channel", "upload_date", "duration", "license")}
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                        "stream=width,height,avg_frame_rate", "-of", "json", str(out)],
                       capture_output=True, text=True)
    rec |= json.loads(p.stdout)["streams"][0]
    return rec


clips = json.loads((HERE / "clips.json").read_text())
want = [c for c in clips if len(sys.argv) < 2 or c["kind"] == sys.argv[1]]
with ThreadPoolExecutor(4) as pool:
    new = {r["id"]: r for r in pool.map(fetch, want)}
path = OUT / "sources.json"
old = {r["id"]: r for r in json.loads(path.read_text())} if path.exists() else {}
path.write_text(json.dumps(list((old | new).values()), indent=1, ensure_ascii=False))
for r in new.values():
    print(r["id"], r["kind"], r["ok"], r.get("width"), r.get("height"), r.get("avg_frame_rate"), r["note"], r.get("error", ""))
