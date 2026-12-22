# /// script
# dependencies = ["pillow"]
# ///
"""Collect, triage and catalogue local reference photographs.

  library.py fetch QUERIES.txt        search and download candidates into _inbox/
  library.py video CATEGORY URL T,T   extract frames from a video at the given seconds
  library.py sheet CATEGORY [--kept]  write contact sheets (numbered) to build/reference/
  library.py keep CATEGORY PICKS.txt  move picked candidates into the library, delete the rest

QUERIES.txt lines:  category | commons|openverse | count | search text
PICKS.txt lines:    NNN why it matters
Media stays in reference/media/visual/, which git ignores.
"""
import html
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "reference/media/visual"
INBOX = LIB / "_inbox"
SHEETS = ROOT / "build/reference"
UA = "ReferenceResearchBot/1.0 (generic research client)"
MIN_WIDTH = 1000
API_PAUSE = {"commons": 7, "openverse": 4}  # seconds; Wikimedia allows anonymous clients 10 calls a minute


def get(url):
    for wait in (5, 20, 60):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            wait = int(e.headers.get("Retry-After") or wait)
            if wait > 120:
                raise RuntimeError(f"quota used up, retry in {wait} s")
            time.sleep(wait)
    raise RuntimeError(f"rate limited: {url}")


def plain(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()[:160]


def commons(text, count):
    if text.startswith("cat:"):  # category listings also work when anonymous full-text search is refused
        listing = {"generator": "categorymembers", "gcmtitle": "Category:" + text[4:], "gcmtype": "file", "gcmlimit": count}
    else:
        listing = {"generator": "search", "gsrnamespace": 6, "gsrlimit": count, "gsrsearch": text + " filetype:bitmap"}
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", **listing, "prop": "imageinfo", "iiurlwidth": 1920,
        "iiprop": "url|size|extmetadata", "iiextmetadatafilter": "Artist|LicenseShortName|DateTimeOriginal",
    })
    reply = json.loads(get("https://commons.wikimedia.org/w/api.php?" + query))
    if "error" in reply:
        raise RuntimeError(reply["error"])
    for page in sorted(reply.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        info = page.get("imageinfo", [{"width": 0}])[0]
        if not page["title"].lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        if info["width"] <= 1920:  # no scaled copy exists, and originals are rate limited harder
            continue
        meta = {k: plain(v.get("value")) for k, v in info.get("extmetadata", {}).items()}
        yield {"title": page["title"][5:], "url": info["descriptionurl"], "image_url": info["thumburl"].split("?")[0],
               "author": meta.get("Artist"), "licence": meta.get("LicenseShortName"),
               "taken": meta.get("DateTimeOriginal"), "width": info["width"]}


def openverse(text, count):
    query = urllib.parse.urlencode({"q": text, "page_size": min(count, 20), "size": "large"})
    for r in json.loads(get("https://api.openverse.org/v1/images/?" + query))["results"]:
        yield {"title": r["title"], "url": r["foreign_landing_url"], "image_url": r["url"], "author": r["creator"],
               "licence": f"{r['license']} {r['license_version'] or ''}".strip(), "width": r["width"] or MIN_WIDTH}


def known_urls():
    kept = [row for f in LIB.glob("*/sources.json") for row in json.loads(f.read_text())]
    return {row["url"] for row in kept + [json.loads(f.read_text()) for f in INBOX.glob("*/*.json") if f.stat().st_size]}


def store(category, row, suffix, write):
    """Claim a free id, write the image and its record. Kept ids are never reused, so documents can cite them."""
    folder = INBOX / category
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        used = [int(p.name[:3]) for d in (LIB, INBOX) for p in (d / category).glob("[0-9][0-9][0-9]*")]
        record = folder / f"{max(used, default=0) + 1:03d}.json"
        try:
            record.open("x").close()
            break
        except FileExistsError:
            continue
    image = record.with_suffix(suffix)
    try:
        write(image)
        with Image.open(image) as im:
            im.verify()
        record.write_text(json.dumps({"file": image.name, **row}, ensure_ascii=False))
        return 1
    except Exception as e:
        image.unlink(missing_ok=True)
        record.unlink()
        print("  skip", row["title"][:60], e, flush=True)
        return 0


def fetch(queries):
    seen = known_urls()
    jobs = {"commons": [], "openverse": []}
    for line in Path(queries).read_text().splitlines():
        if line.strip():
            category, source, count, text = [p.strip() for p in line.split("|")]
            jobs[source].append((category, int(count), text))

    def run(source):
        search = {"commons": commons, "openverse": openverse}[source]
        with ThreadPoolExecutor(3) as pool:
            for category, count, text in jobs[source]:
                started = time.time()
                try:
                    rows = [r for r in search(text, count) if r["url"] not in seen and r["width"] >= MIN_WIDTH]
                except Exception as e:
                    print("FAILED", text, e, flush=True)
                    continue
                seen.update(r["url"] for r in rows)
                got = sum(pool.map(lambda r: store(category, {**r, "query": text}, ".jpg",
                                                   lambda path: path.write_bytes(get(r["image_url"]))), rows))
                print(f"{category}: {got:2d}  {text}", flush=True)
                time.sleep(max(0, API_PAUSE[source] - (time.time() - started)))

    threads = [threading.Thread(target=run, args=(source,)) for source in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def video(category, url, times):
    """Extract single frames without keeping the video."""
    info = json.loads(subprocess.check_output(
        ["yt-dlp", "-J", "--no-playlist", "-f", "bv*[height<=1080][vcodec^=avc1]/bv*[height<=1080]/b", url]))
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "clip"
        subprocess.run(["yt-dlp", "-q", "--no-playlist", "-f", info["format_id"], "-o", str(clip), url], check=True)
        for t in times.split(","):
            row = {"title": f"{info['title']} @ {t}s", "url": f"{info['webpage_url']}&t={t}", "author": info.get("uploader"),
                   "licence": info.get("license") or "all rights reserved (analysis only)", "width": info.get("width")}
            command = ["ffmpeg", "-v", "error", "-ss", t, "-i", str(clip), "-frames:v", "1"]
            store(category, row, ".png", lambda path: subprocess.run([*command, str(path)], check=True))
    print(f"{category}: {info['title']}")


def sheet(category, kept):
    folder = (LIB if kept else INBOX) / category
    files = sorted(p for p in folder.glob("[0-9][0-9][0-9]*") if p.suffix != ".json")
    SHEETS.mkdir(parents=True, exist_ok=True)
    cols, rows, w, h = 4, 3, 480, 340
    font = ImageFont.load_default(26)
    for n in range(0, len(files), cols * rows):
        canvas = Image.new("RGB", (cols * w, rows * h), "black")
        draw = ImageDraw.Draw(canvas)
        for i, path in enumerate(files[n:n + cols * rows]):
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((w - 4, h - 4))
            x, y = i % cols * w, i // cols * h
            canvas.paste(im, (x, y))
            draw.rectangle((x, y, x + 52, y + 30), fill="black")
            draw.text((x + 4, y), path.stem, fill="yellow", font=font)
        out = SHEETS / f"{category}-{'kept' if kept else 'inbox'}-{n // (cols * rows) + 1:02d}.jpg"
        canvas.save(out, quality=88)
        print(out)


def keep(category, picks):
    src, dst = INBOX / category, LIB / category
    dst.mkdir(parents=True, exist_ok=True)
    rows = {f.stem: json.loads(f.read_text()) for f in src.glob("*.json") if f.stat().st_size}
    chosen = []
    for line in Path(picks).read_text().splitlines():
        if line.strip():
            number, why = line.split(None, 1)
            row = rows[number]
            (src / row["file"]).rename(dst / row["file"])
            chosen.append({**row, "why": why})
    catalogue = dst / "sources.json"
    old = json.loads(catalogue.read_text()) if catalogue.exists() else []
    catalogue.write_text(json.dumps(old + chosen, indent=1, ensure_ascii=False))
    for leftover in src.iterdir():
        leftover.unlink()
    src.rmdir()
    print(f"{category}: kept {len(chosen)} of {len(rows)}")


if __name__ == "__main__":
    command, *rest = sys.argv[1:] or ["help"]
    if command == "fetch":
        fetch(*rest)
    elif command == "video":
        video(*rest)
    elif command == "sheet":
        sheet(rest[0], "--kept" in rest)
    elif command == "keep":
        keep(*rest)
    else:
        print(__doc__)
