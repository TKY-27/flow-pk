# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["torch", "transformers", "numpy", "scipy"]
# ///
"""An independent listener: CLAP (audio-text embedding model, run locally) says what a WAV sounds like.

../tools/gpu-lock.sh uv run audio/ear.py DIR LABELS.json
Files are named <class>__<anything>.wav. LABELS maps class to its text label. For each class prints how often the
correct label wins against all others, the mean rank, and the cosine similarity to recordings when DIR/real_<class>__* exist.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from scipy.io import wavfile
from transformers import ClapModel, ClapProcessor

NAME = "laion/clap-htsat-unfused"


def main() -> None:
    folder, labels = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
    torch.set_num_threads(4)
    model, proc = ClapModel.from_pretrained(NAME).eval(), ClapProcessor.from_pretrained(NAME)
    unit = lambda t: torch.nn.functional.normalize(getattr(t, "pooler_output", t), dim=-1).numpy()  # noqa: E731
    keys = list(labels)
    with torch.no_grad():
        text = unit(model.get_text_features(**proc(text=[labels[k] for k in keys], return_tensors="pt", padding=True)))
        emb = defaultdict(list)
        files = sorted(folder.glob("*.wav"))
        for i in range(0, len(files), 16):
            batch = []
            for f in files[i : i + 16]:
                sr, x = wavfile.read(f)
                x = x.astype(np.float32) / (32768 if x.dtype == np.int16 else 1)
                x = x.mean(1) if x.ndim == 2 else x
                assert sr == 48000, f
                batch.append(x / (np.abs(x).max() + 1e-9))
            out = unit(model.get_audio_features(**proc(audio=batch, sampling_rate=48000, return_tensors="pt")))
            for f, e in zip(files[i : i + 16], out, strict=True):
                emb[f.stem.split("__")[0]].append(e)
    for k in keys:
        row = []
        for prefix in ("", "real_"):
            if prefix + k not in emb:
                row.append("-")
                continue
            sims = np.array(emb[prefix + k]) @ text.T
            rank = (sims > sims[:, [keys.index(k)]]).sum(1) + 1
            top = keys[int(np.bincount(sims.argmax(1)).argmax())]
            row.append(f"top1 {np.mean(rank == 1):4.0%} rank {np.mean(rank):4.1f} hears '{top}'")
        if "--top" in sys.argv and k in emb:
            best = np.argsort(-(np.array(emb[k]) @ text.T).mean(0))[:4]
            print(f"{k:14s} " + ", ".join(f"{labels[keys[i]]} {(np.array(emb[k]) @ text.T).mean(0)[i]:.2f}" for i in best))
            continue
        near = ""
        if k in emb and "real_" + k in emb:
            a, b = np.array(emb[k]), np.array(emb["real_" + k])
            same = b @ b.T
            other = np.concatenate([emb[o] for o in emb if o.startswith("real_") and o != "real_" + k])
            near = f"| to own class {np.mean(a @ b.T):.2f}, real-real {np.mean(same[~np.eye(len(b), dtype=bool)]):.2f}, to other classes {np.mean(a @ other.T):.2f}"
        print(f"{k:14s} OURS {row[0]:42s} REAL {row[1]:42s} {near}")


if __name__ == "__main__":
    main()
