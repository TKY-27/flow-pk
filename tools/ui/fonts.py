"""Subsets the interface typefaces to the characters the game really shows.

uv run --project pipeline --with brotli python tools/ui/fonts.py [--sources DIR]
Sources are the variable fonts of the google/fonts repository (SIL Open Font License 1.1), see docs/interface.md.
Run again after any change to src/ui/i18n, docs/story/lines or src/game/story/world.json. A test compares the result.
"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public/assets/fonts"
SOURCES = Path(sys.argv[sys.argv.index("--sources") + 1]) if "--sources" in sys.argv else ROOT / "vendor-eval/ui-fonts"
UPSTREAM = "https://raw.githubusercontent.com/google/fonts/main/ofl/"

LATIN = "".join(map(chr, range(0x20, 0x7F))) + "ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝàáâãäåçèéêëìíîïñòóôõöùúûüýªº°±²³·×−–—‘’“”…•→←↑↓"
KANA = "".join(map(chr, [*range(0x3041, 0x3097), *range(0x30A1, 0x30FB), 0x30FC]))
WIDE = "　、。・「」『』（）！？：；，．…—～％＋－／０１２３４５６７８９"
#: file, upstream path, language tag, prefix of that language in the line lists
CJK = [("NotoSansJP", "notosansjp/NotoSansJP%5Bwght%5D.ttf", "ja", "ja"),
       ("NotoSansSC", "notosanssc/NotoSansSC%5Bwght%5D.ttf", "zh-Hans", "cn"),
       ("NotoSansTC", "notosanstc/NotoSansTC%5Bwght%5D.ttf", "zh-Hant", "tw")]
NAMES = {"ja": "日本語", "zh-Hans": "简体中文", "zh-Hant": "繁體中文"}


def characters(lang: str, prefix: str) -> set[str]:
    text = (ROOT / f"src/ui/i18n/{lang}.ts").read_text()
    for f in (ROOT / "docs/story/lines").glob("*.txt"):
        text += "".join(l[len(prefix):] for l in f.read_text().splitlines() if l.startswith(prefix + " "))

    def walk(node):
        if isinstance(node, dict):
            return "".join(v if k == lang and isinstance(v, str) else walk(v) for k, v in node.items())
        return "".join(map(walk, node)) if isinstance(node, list) else ""

    text += walk(json.loads((ROOT / "src/game/story/world.json").read_text()))
    return {c for c in text if ord(c) > 0x2E7F} | set(WIDE) | (set(KANA) if lang == "ja" else set())


def build(job):
    source, path, out, chars, limits, features = job
    src = SOURCES / f"{source}.ttf"
    if not src.exists():
        SOURCES.mkdir(parents=True, exist_ok=True)
        src.write_bytes(urllib.request.urlopen(UPSTREAM + path, timeout=300).read())
    font = TTFont(src)
    missing = sorted(c for c in chars if ord(c) not in font.getBestCmap() and c.strip())
    o = subset.Options(layout_features=features, name_IDs=[0, 1, 2, 5, 6, 13, 14], notdef_outline=True, hinting=False)
    s = subset.Subsetter(o)
    s.populate(unicodes=map(ord, chars))
    s.subset(font)
    font = instancer.instantiateVariableFont(font, limits)
    font.flavor = "woff2"
    font.save(OUT / out)
    return out, len(chars), (OUT / out).stat().st_size, "".join(missing)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [("Archivo", "archivo/Archivo%5Bwdth,wght%5D.ttf", "archivo.woff2", LATIN, {"wght": (400, 700), "wdth": (88, 100)}, ["kern", "liga", "tnum", "ccmp", "locl", "case"])]
    for source, path, lang, prefix in CJK:
        jobs.append((source, path, f"noto-{lang}.woff2", "".join(sorted(characters(lang, prefix))), {"wght": (400, 700)}, ["kern", "palt", "ccmp", "locl"]))
        jobs.append((source, path, f"name-{lang}.woff2", NAMES[lang], {"wght": 500}, []))
    bad = False
    with ProcessPoolExecutor(4) as pool:
        for out, n, size, missing in pool.map(build, jobs):
            print(f"{out:22} {n:5} characters {size / 1024:7.1f} KB{'  MISSING ' + missing if missing else ''}")
            bad |= bool(missing)
    sys.exit(bad)
