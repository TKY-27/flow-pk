"""Contact sheet: python sheet.py OUT.jpg COLUMNS WIDTH FILE... Each picture is labelled with its file name."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def sheet(out, cols, width, files):
    cells = []
    for f in files:
        im = Image.open(f).convert("RGB")
        im.thumbnail((width, width * 3 // 4))
        ImageDraw.Draw(im).text((4, 3), Path(f).stem, fill=(255, 40, 40))
        cells.append(im)
    rows = [cells[i:i + cols] for i in range(0, len(cells), cols)]
    canvas = Image.new("RGB", (cols * width, sum(max(c.height for c in r) for r in rows)))
    y = 0
    for r in rows:
        for i, c in enumerate(r):
            canvas.paste(c, (i * width, y))
        y += max(c.height for c in r)
    canvas.save(out, quality=88)


if __name__ == "__main__":
    sheet(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
