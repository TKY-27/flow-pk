"""Fetch every source the shipped characters are made from, and nothing else. No account is needed for any of them.

uv run --project pipeline python -I pipeline/characters/sources.py
Files land in vendor-eval/ (not committed) and are data only: nothing from an archive is executed.
Licences and credits: src/character/assets/CREDITS.md and docs/characters.md.
"""
import gzip
import io
import json
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

VENDOR = Path(__file__).resolve().parents[2] / "vendor-eval"
MHR = "https://github.com/facebookresearch/MHR/releases/download/v1.2.2/mhr-assets-v1-"
MH = "https://files.makehumancommunity.org/asset_packs/"
MPFB = "https://raw.githubusercontent.com/makehumancommunity/mpfb2/master/src/mpfb/data/3dobjs/base.obj"
OBJAVERSE = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/"
MEDIAPIPE = "https://storage.googleapis.com/mediapipe-models/"
# Folder name: Sketchfab id. The files come from the Objaverse mirror, which redistributes them under the authors' licences.
MODELS = {"hand800": "5c1724f394154062bd5a9af9538ef791", "shoe_suede": "a71caa1ee72843e7aa4f28db13575cbe",
          "ckit": "77da31c1350343f9ae2f9ef4cb228b8a", "milkit": "bf37b98b99534ed2b5eb4507f0564e1d"}
PACKS = ("makehuman_system_assets", "skins01", "skins02", "hair01")
DETECTORS = ("pose_landmarker/pose_landmarker_heavy", "hand_landmarker/hand_landmarker", "face_landmarker/face_landmarker")


def get(url):
    with urllib.request.urlopen(url) as r:
        return r.read()


def unpack(url, out):
    z = zipfile.ZipFile(io.BytesIO(get(url)))
    root = out.resolve()
    for name in z.namelist():
        if not (out / name).resolve().is_relative_to(root):
            raise ValueError(f"{url}: {name} leaves the target folder")
    z.extractall(out)


def mhr(part):
    out = VENDOR / "mhr" / part
    if out.exists():
        return
    unpack(f"{MHR}{part}.zip", out)
    f = out / f"{part}.npz"
    if f.exists():  # 2.7 GB of pose correctives that nothing here reads
        z = np.load(f, allow_pickle=False)
        kept = {k: z[k] for k in z.files if k != "corrective_blendshapes"}
        z.close()
        np.savez(f, **kept)


def pack(name):
    if not (VENDOR / "makehuman" / name).exists():
        unpack(f"{MH}{name}/{name}_cc0.zip", VENDOR / "makehuman" / name)


def save(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(url))


def main():
    index = VENDOR / "objaverse/paths.json.gz"
    save(OBJAVERSE + "object-paths.json.gz", index)
    paths = json.load(gzip.open(index))
    jobs = [(mhr, (p,)) for p in ("common", "lod0", "lod1")] + [(pack, (p,)) for p in PACKS] + [(save, (MPFB, VENDOR / "makehuman/base.obj"))]
    jobs += [(save, (OBJAVERSE + paths[u], VENDOR / "objaverse" / n / "model.glb")) for n, u in MODELS.items()]
    jobs += [(save, (f"{MEDIAPIPE}{d}/float16/latest/{d.split('/')[1]}.task", VENDOR / "mediapipe" / f"{d.split('/')[1]}.task")) for d in DETECTORS]
    with ThreadPoolExecutor(4) as pool:
        for job in [pool.submit(f, *a) for f, a in jobs]:
            job.result()
    print("all sources present in", VENDOR)


if __name__ == "__main__":
    main()
