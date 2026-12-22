"""A second opinion from an audio-language model (Ming-3.0-audio-tiny, MIT): it describes a take without being told the brief.

  uv run python listener.py out.json file.wav ...      (under tools/gpu-lock.sh)

It is a weak judge. Use it to catch gross misses (wrong sex, wrong age, narrator tone, robot), never to rank close takes.
"""
import json
import sys

ASK = ("Listen to this voice. Answer in one line of JSON with these keys: sex, age (a number), accent, emotion, "
       "delivery (three words), setting (reading aloud, conversation, announcement, or shouting), "
       "human (0-10, how much it sounds like a real person speaking spontaneously rather than text to speech).")


def main(out: str, files: list[str]) -> None:
    from mlx_audio.sts import load

    model = load("mlx-community/Ming-3.0-audio-tiny-8bit", strict=True)
    notes = {}
    for f in files:
        r = model.generate(f, task="audio_understanding", text=ASK, seed=1, max_new_tokens=160)
        notes[f.rsplit("/", 1)[-1]] = r.text.strip()
        print(f.rsplit("/", 1)[-1].ljust(32), r.text.strip().replace("\n", " ")[:260], flush=True)
    json.dump(notes, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
