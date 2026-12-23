# Voice: how the dialogue is made, and how to use it

Owner: narrative and voice. Code: `pipeline/voice/`. Shipped: `public/assets/voice/*.opus`, `src/game/story/lines.json`.

## Rebuild

```
cd pipeline/voice && uv run python build.py
```

That needs no speech model: it reads the script (`docs/story/lines/*.txt`), the committed dry masters (`masters/*.flac`) and
the word timings (`words.json`), then writes the audio and `lines.json`. It fails if a line has no master, a subtitle is too
wide or the audio passes 12 MB. `uv run python test_build.py` checks the timing logic.

To change or add a line:

```
uv run python lines.py                                        # checks the script
./session.sh --ids <id>                                       # new takes, measured and chosen; a changed line needs its old takes removed
GPU_PRIORITY=7 ../../tools/gpu-lock.sh uv run python build.py --align   # word timings, then the build
uv run python perform.py report                               # worst takes first
```

`session.sh` works in slices of under five minutes at lock priority 7 and can be stopped and started at will; `finish.sh`
runs every voice and two rounds of retakes. `--ids` takes ids, contexts or speakers. `styles.json` holds each voice's direction and what a good take should measure like; a
`lines` entry there overrides one line, and `"take"` pins a take by hand.

## Script format (`docs/story/lines/*.txt`)

| Mark | Meaning |
|------|---------|
| `# context key=value` | starts a pool or a scene. Keys: `speaker prio cd once act needs treat seq pair scene sets`; a line may also have `gap`, the least silence in seconds between its subtitles, enforced by the build |
| `@ text` | the trigger, in words, for whoever wires it |
| `- key speaker=x key=value  Direction.` | a line. Its id is `context.key`. The rest is direction for the performance |
| `en ja cn tw` | subtitles. ` \| ` starts a new subtitle, ` / ` breaks a row |
| `say` | what the speech model reads when spelling misleads it (Portuguese names) |
| `~ 1.2` / `! event` | scenes only: a wait in seconds after the previous item, or a cue for the cinema code |

## `lines.json`

- `lines[]`: `id`, `speaker`, `context`, `priority`, `cooldown` (seconds, per context), `treatment`, `audio`, `duration`,
  `text` (`en`, `ja`, `zh-Hans`, `zh-Hant`: one string per subtitle, `\n` between rows), `cues` (`[start, end]` per subtitle,
  valid for all languages; the last may outlast the audio), `words` (`[word, start, end]`, English), and when they apply `once`,
  `acts`, `needs`.
- `contexts{}`: the trigger in words, plus `seq` (play in order), `pair` (same letter plays as an exchange), `sets` (a flag raised
  afterwards; `handler_off` silences every handler pool).
- `scenes{}`: ordered steps, `{"line": id}`, `{"wait": s}` or `{"event": name}`. Waits run from the end of the previous audio.
- `treatments{}`: runtime parameters for the four dry treatments.

`needs` values: `fall>6`, `residential`, `net_lag>40m` (their last known position is that far from the truth), `unseen`,
`near_glass`, `north_of_viaduct`, `halfway_east`, `time<240`, `under_fire`, `visible`, `act>1`, `on_channel` (the
controller has joined the channel), `handler_on`, `handler_off`, `dist<6`, `district:x`, `heading:x`, `state:x`, `spawn:x`,
`escalate:x`, `mk:x`, `kp:x`. All must hold. They are statements about the simulation: if one cannot be evaluated, treat it as false.

Two lines state numbers the simulation must honour: the marksman needs about **2 s** of sight (`marksman.c`, and he fires 2 s after
"Settling"), and he is silent for **30 s** after "Moving". Setfoam crumbles after about **half a minute** (`foam.a`). If tuning changes these,
re-record the line; do not let it lie.

## Treatments

| id | Heard as | Baked or runtime |
|----|----------|------------------|
| `link` | handler: a small furnished room, then an analogue handheld. 290-3500 Hz, heavy compression, noise that ducks under speech, key thump, squelch tail | baked |
| `air` | pilot: boom microphone in a light twin, blade-pass thump and gear whine behind the voice, narrower and harder radio | baked |
| `intrude` | controller on the runner's channel: two short talk-permit tones, digital codec, no hiss at all | baked |
| `net` | Directorate net: 8 kbit/s narrowband codec round trip, hard mute, end chirp | baked |
| `clip` | controller on a warden's shoulder radio, close, small speaker | baked, then place it in the world |
| `cabin` | pilot beside you in the extraction: headset microphone, cabin noise only while he is keyed | baked |
| `guard` | controller in the pilot's headset: weak, narrow, noisy | baked |
| `pa`, `tannoy` | loudspeakers in the city, one speaker in a stairwell | dry; band, horn peaks, drive, slap-back, reverb and distances in `treatments` |
| `near`, `shout` | people in the world | dry; distances in `treatments` |

The difference between the analogue handler and the digital Directorate is deliberate: the channel itself
should tell a player who is about to speak.

## Models and licences

| Use | Model (revision) | Licence |
|-----|------------------|---------|
| Voices designed, handler and all in-world voices performed | VoxCPM2 2B, `mlx-community/VoxCPM2-bf16` (a7fb80d9), 48 kHz | Apache-2.0, "free for commercial use" on the card |
| Controller and pilot performed, extra takes for the rest | Qwen3-TTS 1.7B Base, `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16` (a6eb4f68), 24 kHz | Apache-2.0 |
| Word timings | Qwen3-ForcedAligner 0.6B (0e1a68e9) | Apache-2.0 |
| Judges only, nothing of theirs ships | Whisper large-v3-turbo (MIT upstream), DistillMOS (MIT), SpeechBrain ECAPA (Apache-2.0), Praat via parselmouth (GPL-3, a tool we run), Ming-3.0-audio-tiny (MIT) | as listed |

The VoxCPM2 card forbids impersonation and asks that generated audio be labelled. **Credits should say that all voices are
synthetic.** No recording of a real person was used anywhere: each voice began as a written description in `cast.py`, the model
invented a speaker, and that invented clip (`cast/*.flac`) is the only thing ever cloned.

Not used because of licence: Voxtral TTS and Phonon (CC BY-NC), Higgs Audio v3, Fish Audio, IndexTTS-2.5 and Dramabox (custom
"other" licences). Not auditioned: dots.tts and MOSS-TTS, Apache-2.0 and serious, but five families were enough to decide.

## Audition

Five families, two rounds, the same difficult lines: a dry statement of fact, a story in three short sentences, the number
4,114, a 24-word public notice, a call sign in Portuguese, a shout. Numbers are means over takes, measured by `measure.py`.
All takes: `docs/evidence/voice/audition-*.json`; pictures: `docs/evidence/voice/audition-*.jpg`.

Round 1, invent the voice from a description:

| | Handler MOS / WER | Pilot | Controller | Shout | Remark |
|---|---|---|---|---|---|
| VoxCPM2 | 4.41 / .02 | 3.16 / .07 | 4.41 / .02 | 3.38 / .07 | flattest, huskiest handler; listener model hears the English accents asked for |
| Qwen3-TTS VoiceDesign | 4.42 / .02 | 4.32 / .02 | 4.50 / .00 | 3.53 / .00 | clean, but a different person on every seed; accents drift American |
| Ming-3.0-tts 0.5B | 3.88 / .04 | 4.42 / .03 | 4.46 / .00 | 3.53 / .00 | shouts at 390-480 Hz, shrill; one take ran on for 20 s |
| ZONOS3-Mini (its own voices) | 4.41 / .05 | 4.27 / .52 | 4.45 / .00 | 4.22 / .07 | wrong ages; garbled "4,114" in both takes |

Round 2, perform new lines in the chosen invented voice (MOS / WER / similarity to the cast clip):

| | Handler | Pilot | Controller | Shout |
|---|---|---|---|---|
| **VoxCPM2** | **4.39 / .00 / .69** | 4.25 / .10 / .78 | 3.92 / .00 / .84 | **4.20 / .08 / .68** |
| VoxCPM2 with a written direction | 4.42 / .00 / .62 | 4.32 / .10 / .78 | 3.79 / .00 / .78 | 4.16 / .08 / .63 |
| **Qwen3-TTS Base** | 4.10 / .00 / .70 | **4.62 / .00 / .80** | **4.47 / .00 / .83** | 3.71 / .17 / .59 |
| ZONOS3-Mini | 4.28 / .15 / .64 | 4.50 / .13 / .80 | 4.65 / .00 / .73 | 4.03 / .00 / .57 |
| Ming-3.0-tts | 4.14 / .00 / .68 | 4.25 / .10 / .80 | 4.01 / .00 / .82 | 3.47 / .00 / .66 |
| Chatterbox | 3.95 / .34 / .77 | 4.08 / .10 / .75 | 4.44 / .00 / .83 | 3.80 / .17 / .61 |

What decided it: Chatterbox reads 4,112 as "4,000. 112". ZONOS3 does it once in two. A written direction makes VoxCPM2 lose the
person (the controller's pitch rises by a third), so directions are used only where a line needs another state of mind.
Qwen3-TTS keeps the controller's pitch line clean across a long sentence, where VoxCPM2 jumps (see `audition-clone.controller.jpg`).

## Choosing takes

Nobody here can listen. Every take is measured and every departure from its direction costs points (`badness` in `perform.py`):
wrong words, low predicted quality, drift from the cast voice, pace, pitch level and range outside the voice's window, a rising
end on a statement, a missing breath between thoughts, clicks, clipping, and buzz. The lowest score wins; `takes.json` records
the winner, its numbers and its reasons. Lines that still cost too much are recorded again with a different direction.

These measures reward clarity and penalise strangeness. They cannot tell a truthful reading from a merely correct one.

## Runner's breath and effort

Breath is the audio lead's and is synthesised (`docs/audio.md`). Voiced efforts are **not delivered**. `efforts.py` asked VoxCPM2,
Qwen3-TTS and Ming for a jump effort, a landing grunt, a strain, pain and recovery, for both runners, three takes each. The
recogniser hears words: "Hup!", "Huff, huff, huff", "Ha! Ha! Ha!", and several takes hold one vowel for eight seconds. A
sound-effect model (MOSS-SoundEffect v2, Apache-2.0) might do better; its Mac port is a small third-party package, and the
session's permission check refused to install it. That needs the user's decision.

## In the game

`src/game/dialogue.ts` chooses lines, `src/game/game.ts` (`speak`) plays them, `AudioEngine.say` places and ducks them. Radio
files are played as they are. `pa` and `tannoy` go to the `loudspeaker` treatment of the audio engine, which has its own horn band and
delays; the values in `treatments` are what the voice was made for and are not read at runtime. Check after any change:

```
GPU_PRIORITY=3 tools/gpu-lock.sh node tools/play/voice.mjs            # level, ducking, cut and subtitles in Chrome
node tools/play/headless.mjs --seeds 8 --lines                        # what is said in whole runs, and its share
```

## Results of the shipped set

234 lines, 12.6 minutes, 3.4 MB of Opus. Measured on the dry takes, then on the shipped files after treatment and encoding.

| Voice | Lines | Predicted MOS | Likeness to cast clip | Syllables/s | Median pitch |
|---|---|---|---|---|---|
| controller | 32 | 4.48 | 0.81 | 4.5 | 100 Hz |
| handler | 77 | 4.37 | 0.70 | 4.1 | 135 Hz |
| pilot | 31 | 4.23 | 0.72 | 4.6 | 107 Hz |
| dispatcher | 26 | 4.23 | 0.67 | 4.2 | 198 Hz |
| Kestrel pilot, marksman | 11 | 4.2 | 0.68 | 4.1 | 199, 82 Hz |
| wardens 1, 2, 3 | 40 | 4.0 | 0.63 | 4.2 | 356, 380, 260 Hz (mostly shouting) |
| interceptors 1, 2 | 17 | 3.9 | 0.66 | 3.8 | 123, 171 Hz |

- **Words.** The recogniser hears 233 of 234 chosen dry takes exactly, after allowing for spelling and homophones; the other is "Rua das
  Amoras". After treatment the word error
  rate is 0 to 2 % on every channel except the four cabin lines (12 %, all from "Alvar" and "Gaivota").
- **Loudness.** Within 1.0 LU inside every treatment; no sample above -1.2 dBFS.
- **Pictures.** `docs/evidence/voice/shipped-*.jpg`. Opening them found: two loudspeaker lines sent down the radio, limiter harmonics up to
  16 kHz on every radio, interceptors at speaking level treated as shouts, and a rescue line that was not shouted. All fixed.
- **In Chrome** (`tools/play/voice.mjs`): heard 25 to 340 ms after the request from a local server, slowest on a busy machine (a deployed
  site adds its network delay; preloading the urgent pools would remove both), music down 7.5 dB, silent within 200 ms of a cut.

Takes to distrust, all in `takes.json`:

- **Very short lines.** The models have nothing to act in one or two words: `waiting.c` "Sixty.", `intro.09` "One. Right.", `turn.07`,
  `chase.i2a`. They are clear but neutral. `intro.08`, `chase.i1a` and `extraction.04` were lengthened for this reason.
- **Interceptor 2** (`i2`) drifts furthest from her cast clip (`chase.i2a`, `gap.i2a`, similarity 0.5). In play she is heard one line at a
  time, over footsteps.
- **Shouts in general** score low because the predictors were trained on read speech. The pictures show real shouting (pitch 300-450 Hz,
  strong upper harmonics), but whether they sound desperate or merely loud is not known.
- **Portuguese names** in the dispatcher's lines are plausible, not checked by a speaker.
- **Subtext.** Nothing here measures whether "They said yes" chills. One listener with good ears and an hour should go through
  `perform.py report` and pin better takes with `"take"` in `styles.json`. Unchosen takes are not kept; `session.sh` records new ones and
  downloads the models again.
