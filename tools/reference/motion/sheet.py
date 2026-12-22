# /// script
# requires-python = ">=3.11"
# dependencies = ["opencv-python-headless", "numpy"]
# ///
"""Contact sheet with time and frame stamps.

uv run tools/reference/motion/sheet.py CLIP OUT.jpg --from S --to S (--n N | --every FRAMES) [--cols 6] [--w 320]
CLIP is a path or a clip id. With --every 1 the sheet shows every decoded frame.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np

MEDIA = Path(__file__).resolve().parents[3] / "reference/media/motion"


def find(clip: str) -> str:
    if Path(clip).exists():
        return clip
    return str(next(MEDIA.glob(f"*_{clip}.mp4")))


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("clip")
    a.add_argument("out")
    a.add_argument("--from", dest="t0", type=float, default=0)
    a.add_argument("--to", dest="t1", type=float)
    a.add_argument("--n", type=int)
    a.add_argument("--every", type=int)
    a.add_argument("--cols", type=int, default=6)
    a.add_argument("--w", type=int, default=320)
    a.add_argument("--crop", help="x0,y0,x1,y1 as fractions of the frame")
    a = a.parse_args()
    cap = cv2.VideoCapture(find(a.clip))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    f0 = int(round(a.t0 * fps))
    f1 = min(total - 1, int(round(a.t1 * fps))) if a.t1 else total - 1
    want = list(range(f0, f1 + 1, a.every)) if a.every else list(np.linspace(f0, f1, a.n or 30).astype(int))
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    tiles, i, need = [], f0, set(want)
    while i <= want[-1]:
        if not cap.grab():
            break
        if i in need:
            _, im = cap.retrieve()
            if a.crop:
                x0, y0, x1, y1 = map(float, a.crop.split(","))
                H, W = im.shape[:2]
                im = im[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
            im = cv2.resize(im, (a.w, round(a.w * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
            text = f"{i / fps:.2f}s f{i}"
            cv2.putText(im, text, (4, 14), 0, 0.45, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(im, text, (4, 14), 0, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
            tiles.append(im)
        i += 1
    while len(tiles) % a.cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[k:k + a.cols]) for k in range(0, len(tiles), a.cols)]
    cv2.imwrite(a.out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 82])
    print(a.out, f"{fps:.3f} fps", total, "frames", len(want), "tiles")


main()
