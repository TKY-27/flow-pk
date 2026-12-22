# Voice: how the dialogue is made, and how to use it

Owner: narrative and voice. Code: `pipeline/voice/`. Shipped: `public/assets/voice/*.opus`, `src/game/story/lines.json`.

## Rebuild

```
cd pipeline/voice && uv run python build.py
```

That needs no speech model: it reads the script (`docs/story/lines/*.txt`), the committed dry masters (`masters/*.flac`) and
the word timings (`words.json`), then writes the audio and `lines.json`. It fails if a line has no master, a subtitle is too
wide or the audio passes 12 MB.

To change or add a line:

```
uv run python lines.py                                               # checks the script
../../tools/gpu-lock.sh uv run python perform.py record --ids <id>   # new takes; a changed line needs its old takes removed
../../tools/gpu-lock.sh uv run python perform.py judge --ids <id>    # measures, chooses, writes the master
../../tools/gpu-lock.sh uv run python build.py --align               # word timings, then the build
uv run python perform.py report                                      # worst takes first
```

`--ids` takes ids, contexts or speakers. `styles.json` holds each voice's direction and what a good take should measure like; a
`lines` entry there overrides one line, and `"take"` pins a take by hand.

## Script format (`docs/story/lines/*.txt`)

| Mark | Meaning |
|------|---------|
| `# context key=value` | starts a pool or a scene. Keys: `speaker prio cd once act needs treat seq pair scene sets` |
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
`near_glass`, `north_of_viaduct`, `halfway_east`, `time<240`, `time_known`, `under_fire`, `visible`, `act>1`, `on_channel` (the
controller has joined the channel), `handler_on`, `handler_off`, `dist<6`, `district:x`, `heading:x`, `state:x`, `spawn:x`,
`escalate:x`, `mk:x`, `kp:x`. All must hold. They are statements about the simulation: if one cannot be evaluated, treat it as false.

Two lines state numbers the simulation must honour: the marksman needs about **2 s** of sight (`marksman.c`, and he fires 2 s after
"Settling"), and he is silent for **30 s** after "Moving". Setfoam crumbles after about **a minute**. If tuning changes these,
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
