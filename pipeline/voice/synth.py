"""One call per speech model, all with the same shape: say(engine, text, instruct, ref, seed) -> (audio, rate).

ref is (wav path, transcript) of a voice we designed ourselves. No recording of a real person is ever used.
"""
from functools import lru_cache

import mlx.core as mx
import numpy as np

REPOS = {
    "qwen-design": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16",
    "qwen-clone": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16",
    "voxcpm": "mlx-community/VoxCPM2-bf16",
    "ming": "mlx-community/Ming-3.0-tts-0.5B-bf16",
    "zonos": "mlx-community/ZONOS3-Mini",
    "chatterbox": "mlx-community/chatterbox-fp16",
}


@lru_cache(1)
def _model(engine: str):
    from mlx_audio.tts.utils import load_model

    return load_model(REPOS[engine])


def say(engine: str, text: str, instruct: str | None = None, ref: tuple[str, str] | None = None, seed: int = 0, **opt):
    mx.random.seed(seed)
    np.random.seed(seed)
    model = _model(engine)
    if engine == "qwen-design":
        out = model.generate_voice_design(text=text, language="English", instruct=instruct, **opt)
    elif engine == "qwen-clone":
        out = model.generate(text=text, ref_audio=ref[0], ref_text=ref[1], lang_code="english", **opt)
    elif engine == "voxcpm":
        opt = {"inference_timesteps": 12} | opt  # warm-up patches would cut the first word
        if ref:
            opt["ref_audio"] = ref[0]
        out = model.generate(text=text, instruct=instruct, **opt)
    elif engine == "ming":
        kw = {"ref_audio": ref[0], "ref_text": ref[1]} if ref else {"use_zero_spk_emb": True}
        out = model.generate(text=text, instruct=instruct, **kw, **opt)
    elif engine == "zonos":
        out = model.generate(text=text, ref_audio=ref[0], **opt) if ref else model.generate(text=text, voice=instruct, **opt)
    elif engine == "chatterbox":
        out = model.generate(text=text, ref_audio=ref[0], **opt)
    else:
        raise ValueError(engine)
    parts = list(out)
    audio = np.concatenate([np.asarray(p.audio, dtype=np.float32).reshape(-1) for p in parts])
    return audio, parts[0].sample_rate
