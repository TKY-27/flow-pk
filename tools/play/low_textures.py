"""A small first tier of every texture, a quarter of the size, so that a slow line gets to the title before the full set.

  uv run --project pipeline python tools/play/low_textures.py     after pipeline/bake/pack_textures.py
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

SRC = Path(__file__).resolve().parents[2] / "public/assets/textures"
OUT = SRC / "low"


def shrink(path: Path) -> int:
    out = OUT / path.name
    if not out.exists() or out.stat().st_mtime < path.stat().st_mtime:
        im = Image.open(path)
        # Channel by channel: reduce() multiplies colour by alpha, and our alpha is a mask of bare metal, so paint would turn black.
        Image.merge(im.mode, [c.reduce(4) for c in im.split()]).save(out, quality=62, subsampling="4:2:0" if im.mode != "RGBA" else "4:4:4", speed=7)
    return out.stat().st_size


OUT.mkdir(exist_ok=True)
names = sorted(SRC.glob("*.avif"))
for old in set(p.name for p in OUT.glob("*.avif")) - {p.name for p in names}:
    (OUT / old).unlink()
with ThreadPoolExecutor(3) as pool:
    sizes = list(pool.map(shrink, names))
print(f"{len(sizes)} files, {sum(sizes) / 1e6:.1f} MB")
