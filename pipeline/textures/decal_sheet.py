"""Contact sheet of decals, signs or foliage over the surface they are meant for, sunlit from the upper left.

    uv run python -m textures.decal_sheet decals [names...]   -> build/textures/_sheets/decals.png
"""
import json
import sys

import cv2
import numpy as np

from .core import OUT
from .preview import agx, load

UNDER = {"wall": "render_white", "floor": "concrete_screed", "any": "concrete_raw", "road": "asphalt", "membrane": "membrane_white", "metal": "galvanised"}


def cell(folder, box=300):
    meta = json.loads((folder / "meta.json").read_text())
    a = load(folder / "albedo.png", True)
    raw = cv2.imread(str(folder / "albedo.png"), cv2.IMREAD_UNCHANGED)
    alpha = raw[..., 3].astype(np.float32) / 255 if raw.shape[2] == 4 else np.ones(a.shape[:2], np.float32)
    w, h = meta["size_m"]
    k = box / max(w, h)
    size = (max(int(w * k), 8), max(int(h * k), 8))
    shrink = lambda m: cv2.resize(m, size, interpolation=cv2.INTER_AREA)
    pre = shrink(a[..., :3] * alpha[..., None])
    alpha = shrink(alpha)
    nrm = shrink(load(folder / "normal.png")) * 2 - 1
    base = UNDER[meta.get("surface", "any")]
    tile = json.loads((OUT / base / "meta.json").read_text())["tile_m"]
    n = max(int(tile * k), 16)
    ground = cv2.resize(load(OUT / base / "albedo.png", True), (n, n), interpolation=cv2.INTER_AREA)
    ground = np.tile(ground, (size[1] // n + 1, size[0] // n + 1, 1))[:size[1], :size[0]]
    c = ground * (1 - alpha[..., None]) + pre
    sun = np.array([-0.55, 0.45, 0.70])
    n_ = np.dstack([nrm[..., 0] * alpha, nrm[..., 1] * alpha, np.maximum(nrm[..., 2], 0.2)])
    n_ /= np.linalg.norm(n_, axis=-1, keepdims=True)
    lit = c * (np.maximum(n_ @ sun, 0) * 1.25 + 0.28)[..., None]
    out = np.full((box, box, 3), 1.0)
    y, x = (box - size[1]) // 2, (box - size[0]) // 2
    out[y:y + size[1], x:x + size[0]] = agx(lit)
    return out


def main(kind, names, cols=7, box=300):
    folders = [OUT / kind / n for n in names] if names else sorted(p.parent for p in (OUT / kind).glob("*/meta.json"))
    rows = -(-len(folders) // cols)
    sheet = np.full((rows * (box + 18), cols * (box + 6), 3), 255, np.uint8)
    for i, f in enumerate(folders):
        y, x = i // cols * (box + 18), i % cols * (box + 6)
        sheet[y + 16:y + 16 + box, x:x + box] = (cell(f, box)[..., ::-1] * 255).astype(np.uint8)
        cv2.putText(sheet, f.name, (x + 2, y + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1, cv2.LINE_AA)
    path = OUT / "_sheets" / f"{kind}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), sheet)
    print(path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
