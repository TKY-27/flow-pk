"""Ranks what flickers in the frames of tools/flicker.mjs: change between frames that is not a drift.

  uv run --project pipeline python tools/flicker.py FOLDER [TOP]
"""
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

folder = Path(sys.argv[1])
top = int(sys.argv[2]) if len(sys.argv) > 2 else 12
CELL = 24
groups = defaultdict(list)
for f in sorted(folder.glob("*-[0-9][0-9].png")):
    groups[f.name[:-7]].append(f)
rows = []
for name, files in groups.items():
    frames = np.stack([np.asarray(Image.open(f).convert("L"), np.float32) for f in files])
    # Second difference: a slow drift has none, two surfaces taking turns have nothing else.
    change = np.abs(frames[:-2] - 2 * frames[1:-1] + frames[2:]).mean(0) / 4
    h, w = (s // CELL * CELL for s in change.shape)
    cells = change[:h, :w].reshape(h // CELL, CELL, w // CELL, CELL).mean((1, 3))
    picture = Image.open(files[-1]).convert("RGB")
    draw = ImageDraw.Draw(picture)
    for i in np.argsort(cells, None)[::-1][:6]:
        y, x = divmod(int(i), cells.shape[1])
        rows.append((float(cells[y, x]), name, x * CELL, y * CELL))
        draw.rectangle([x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL], outline=(255, 0, 0), width=2)
    picture.save(folder / f"{name}-map.jpg", quality=88)
    print(f"{name}: mean {change.mean():.3f}, share of cells over 1 level {np.mean(cells > 1):.4f}")
for v, name, x, y in sorted(rows, reverse=True)[:top]:
    print(f"{v:6.2f}  {name}  at {x},{y}")
