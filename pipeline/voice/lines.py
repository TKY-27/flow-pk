"""Parser and checks for docs/story/lines/*.txt, the only place dialogue is written.

  uv run python lines.py          list problems and counts
"""
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs/story/lines"
LANGS = {"en": "en", "ja": "ja", "cn": "zh-Hans", "tw": "zh-Hant"}
# Full-width units per subtitle line (half-width counts 0.5) and reading speed in units per second.
WIDTH = {"en": 42, "ja": 16, "cn": 16, "tw": 16}
SPEED = {"en": 20, "ja": 7, "cn": 9, "tw": 9}
SPEAKERS = {"handler", "pilot", "controller", "net", "w1", "w2", "w3", "i1", "i2", "mk", "kp"}


def width(text: str, lang: str) -> float:
    if lang == "en":
        return len(text)
    return sum(1 if unicodedata.east_asian_width(c) in "WFA" else 0.5 for c in text)


def _attrs(tokens: str) -> tuple[dict, str]:
    out, rest = {}, []
    for tok in tokens.split():
        m = re.fullmatch(r"(speaker|treat|prio|cd|once|act|needs|seq|pair|scene|sets|gap)=(\S+)", tok)
        if m and not rest:
            out[m[1]] = m[2]
        else:
            rest.append(tok)
    return out, " ".join(rest)


def load() -> list[dict]:
    """Return pools: {context, attrs, trigger, items: [{line}|{wait}|{event}]}."""
    pools = []
    for path in sorted(SRC.glob("*.txt")):
        item = None
        for n, raw in enumerate(path.read_text().splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("//"):
                continue
            head, _, rest = line.partition(" ")
            if head == "#":
                name, _, attrs = rest.partition(" ")
                pools.append({"context": name, "attrs": _attrs(attrs)[0], "trigger": "", "items": []})
            elif head == "@":
                pools[-1]["trigger"] = rest
            elif head == "~":
                pools[-1]["items"].append({"wait": float(rest)})
            elif head == "!":
                pools[-1]["items"].append({"event": rest})
            elif head == "-":
                key, _, attrs = rest.partition(" ")
                if attrs.split(" ")[0] in SPEAKERS:
                    attrs = "speaker=" + attrs
                a, direction = _attrs(attrs)
                a = pools[-1]["attrs"] | a
                item = {"key": key, "id": f"{pools[-1]['context']}.{key}", "attrs": a, "direction": direction,
                        "text": {}, "where": f"{path.name}:{n}"}
                pools[-1]["items"].append(item)
            elif head in LANGS or head == "say":
                target = item if head == "say" else item["text"]
                target[head] = rest if head == "say" else [
                    "\n".join(x.strip() for x in cue.split(" / ")) for cue in rest.split(" | ")]
            else:
                raise SystemExit(f"{path.name}:{n}: cannot parse {line!r}")
    return pools


def all_lines(pools=None) -> list[dict]:
    return [i for p in (pools or load()) for i in p["items"] if "id" in i]


def plain(line: dict) -> str:
    return line.get("say") or " ".join(line["text"]["en"]).replace("\n", " ")


def check(lines: list[dict]) -> list[str]:
    bad, seen = [], set()
    for ln in lines:
        w = f"{ln['where']} {ln['id']}"
        if ln["id"] in seen:
            bad.append(f"{w}: duplicate id")
        seen.add(ln["id"])
        if ln["attrs"].get("speaker") not in SPEAKERS:
            bad.append(f"{w}: no speaker")
        if set(ln["text"]) != set(LANGS):
            bad.append(f"{w}: languages {sorted(ln['text'])}")
            continue
        for lang, cues in ln["text"].items():
            if len(cues) != len(ln["text"]["en"]):
                bad.append(f"{w}: {lang} has {len(cues)} cues, en has {len(ln['text']['en'])}")
            for cue in cues:
                rows = cue.split("\n")
                if len(rows) > 2:
                    bad.append(f"{w}: {lang} cue has {len(rows)} rows")
                for row in rows:
                    if width(row, lang) > WIDTH[lang]:
                        bad.append(f"{w}: {lang} row too wide ({width(row, lang)}): {row}")
                if lang != "en" and re.search(r"[。、]", cue):
                    bad.append(f"{w}: {lang} subtitle punctuation: {cue}")
                if lang == "cn" and "，" in cue:
                    bad.append(f"{w}: cn uses spaces, not commas: {cue}")
    return bad


if __name__ == "__main__":
    lines = all_lines()
    problems = check(lines)
    print("\n".join(problems))
    words = sum(len(plain(x).split()) for x in lines)
    by = {s: sum(x["attrs"].get("speaker") == s for x in lines) for s in sorted(SPEAKERS)}
    print(f"{len(lines)} lines, {words} words, {len(problems)} problems, {by}")
    sys.exit(bool(problems))
