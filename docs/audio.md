# Audio

Owner: audio lead. Code in `src/audio/`, synthesis in `pipeline/audio/`, assets in `public/assets/audio/`, test bed at `?scene=audio`.

Every sound is computed by our own code. Recordings in `reference/media/audio/` were used to measure, and never ship.

## Use it

```ts
import { AudioEngine } from '../audio';

const audio = await AudioEngine.create();      // body and room are ready; audio.complete resolves when all files are in
button.onclick = () => audio.resume();          // browsers need a gesture
audio.setWorld(collisionWorld, citySources);    // any object with raycast(origin, direction, max)
audio.setMix(null);                             // null: the engine chooses between `play` and `exposed`

for (const e of sim.drainEvents()) audio.event(e);
audio.update({ dt, player: snapshot, timeScale });   // every displayed frame, dt in real seconds
```

`audio.state()` returns mix state, spaces, voices, score position and main-thread cost for overlays and bots.

| Who | What to call |
|-----|--------------|
| Movement | Nothing. `SimEvent` and `PlayerSnapshot` are enough. A new `SurfaceClass` fails the type check here and in `audio.test.ts` until it has sounds: add it to `foley.SURFACES`, `REFLECT`, `DRAG` and `HIT`, then run `audio.bank foley`. |
| City | `setWorld(world, { machines, thin, poles, water, tram })`. Each entry is an object that exists: a condenser, a scaffold, a flagpole. Only the four nearest machines and two thin things run at once, so list them all. |
| Pursuit and combat | `audio.city`: `shotOwn(ear, around)`, `shot(at, ear, around, weapon)`, `bulletPass(nearest, ear, weapon)`, `impact(at, surface, range, grazing)`, `glass`, `shards`, `tether`, `foam(at, stage)`, `baton`, `crash`, `door`, `radio`, `pistol('dry', 'out' or 'in')`, `footstep(at, surface, force)`, `bodyFall`, `addAircraft('drone' or 'helicopter', at)`. For aircraft keep the handle, write `at`, `spin`, `load` every frame and call `remove()`. `audio.hurt(amount)` is the runner in pain. `ear` is `audio.voices.ear`, `around` is `audio.around`. `src/game/senses.ts` wires all of it. |
| Voice | `audio.say(bufferOrUrl, { treatment, at?, db?, chime?, signal? })` resolves when the line ends. Deliver dry mono at -20 LUFS. `earpiece`, `radio`, `loudspeaker` and `world` are applied live, `none` is for treated files. `at` takes one place or a list: loudspeakers then answer each other, each late by its own distance, and `chime: true` opens them with the two-tone chime. Ducking is automatic. `audio.clicks('runner' or 'handler')` sends the two radio clicks, `audio.carrier(true or false)` opens the channel or drops it with its squelch tail. |
| Cinema | `audio.score.play('intro', 'turn' or 'extraction', now?)` resolves at the end; `length(cue)` gives seconds, `position` the bar. Pass `camera` to `update()` when the camera leaves the eyes. `audio.cut(delay)` stops everything on one sample, tails included, and `uncut()` opens it again; `setMix('silent')` is a 50 ms fade, not a cut. `audio.city.phones()` is every phone in Alvar for 7 s, ending inside a ring: call `audio.cut(7)` with it. `audio.city.prop(name, at?)` plays `can.film`, `can.lid`, `can.turn`, `zip`, `drawer`, `pushbar`, `door.wind`, `door.heli`; without a place they are in the runner's hands. The helicopter door seals 0.62 s after the call: ramp `Aircraft.cabin` from 0 to 1 over the 0.4 s around that and the rotor goes from open air to cabin. `CitySources.coaches` is a line of idling diesels. |
| Game state | `audio.score.setAct('act1' or 'act2' or 'act3' or null)`. Set the act while a cue plays and the act follows it without a gap. `setMix('menu')` with `score.play('menu')` in menus, `setMix('paused')`, `setMix('down')`. |
| Interface | `audio.configure({ master, music, effects, ambience, voice, ui, output, night, smallSpeaker })`. Levels are 0..1 with 0.8 as unity. Connect interface sounds to `audio.mixer.inputs.ui`. There are no interface sounds yet. |

## How it works

**Assets** (`pipeline/audio`). `dsp.py` holds contact pulses, modal banks and granular micro-impacts. `foley.py` builds shoes, hands, landings and ringing objects for every surface from tread, slap, ring, grit, rub and thump. `body.py` is breath and heart, `world.py` weapons, glass, tether, setfoam, harbour, gulls, flags, bells and rooms. `rirs.py` traces energy through boxes and turns it into impulse responses at a physical level: 0 dB is the direct sound at 1 m. `instruments.py` models the instruments and `score.py` is the composition. `bank.py` packs everything into sprites with a marker click, so offsets survive any decoder's delay.

**Live kernels** (`src/audio/dsp/kernels.ts`). Wind at the ears, singing cables and scaffolds, dragging, clothing, rotating machines and the master stage run in AudioWorklets, driven only by AudioParams from the simulation. They also run in Node, which is how they are tested and measured.

**Space** (`acoustics.ts`). Each frame casts 12 rays of a sphere of 64 plus one straight up. From these come the share of each of eight spaces, open sky, and up to six nearby walls. Spaces crossfade between traced responses, two at a time, and unused convolvers are unplugged. The nearby walls drive delay taps, so a wall beside you answers your own feet. Placed sounds that are blocked look for a way over or around, and lose level by Maekawa's formula.

**Effort** (`voice.py`). Jump, landing, strain, pain and recovery for a woman and a man, blown through a waveguide tract of the runner's own length. Restraint is the rule: most jumps are silent, kinds have rest times, and light landings are air without voice. `audio.runnerBody = null` drops them all and keeps the breath.

**Body** (`runner.ts`). Footfalls, toe-offs, hands, landings and drags follow simulation contacts. Struck metal is probed with rays and rings by its size. Breath follows `exertion`, waits for the stride, stops in flight and on beams, and the heart is heard when effort meets stillness or height. A step also sends a pulse that only the runner hears, for weight.

**Mix** (`mixer.ts`). Buses for body, world, bed, music, voice and interface. States: `silent`, `menu`, `play`, `exposed`, `combat`, `down`, `cinematic`, `paused`. Slow motion lowers pitch by the square root of the time scale and closes the top. Target: -20 LUFS integrated in play, ceiling -1.9 dBFS so that peaks between samples stay under -1 dBTP.

## Score

The list holds 4,112 names. The theme climbs four scale steps, then one, falls one, then two, in lengths of 4, 1, 1 and 2 eighths. That is one bar, and it is the number. The percussion and the piano ostinato use the same cell. Instruments: a felted upright, a string with a bolt in it, a string with rubber on it, a free reed that needs breath, a bowed steel bar, a pulse, and a person's chest, thighs and hands.

- **Act 1**: D minor over a pedal that never moves. The theme is begun and dropped.
- **Act 2**: the bass starts to walk and the theme is completed, in minor.
- **Turn**: everything stops, then the theme falls instead of climbing.
- **Act 3**: the same theme with raised thirds. One bar of B flat remembers.
- **Extraction**: the instruments leave one at a time. The piano ends alone.
- The **intro** stops after 4, 1, 1. The first downbeat of play is the missing 2.

`src/audio/score.ts` performs it note by note, so density, tempo (3% either way) and form follow momentum, exposure and height, never combat. Layers enter and leave on bars. Above a long drop with little underfoot one bowed note stays for two bars, then nothing. After about two minutes the music rests.

## Evidence

I cannot hear. These are the tests that stand in for ears, what they said on 2026-12-22, and where they are weak.

1. **Against recordings** (`check_foley`, `check_world`). Third-octave profile, envelope and modulation of each class, compared with the spread of recordings among themselves. Within or near that spread: gravel, concrete, wood, tile, carpet, soil, breath, handgun, suppressed handgun, bullet pass and impact, glass, sea, traffic, room tone, struck rails, slaps, ear wind, singing wires, slides, helicopter, plant. Outside: cloth, drone, tram bell, and heart, which is filtered on purpose to what one hears of oneself.
2. **An independent listener** (`check_ear.py`, `check_voice.py`, CLAP run locally, equal conditions on both sides). Steps on concrete, tile, wood, sheet metal and soil are as close to real steps as real steps are to each other; gravel is a little further, carpet clearly (AU-4). Hand claps, the control, are far off. Effort sounds get the same labels as recorded people and none of animals or machines; male jump and landing are the weakest.
3. **Against theory**. Closed rooms from the tracer match Eyring decay within 6% (stair, hall, car park) and diffuse level within 1.2 dB (corridor 3 dB). Small dead rooms decay about 25% longer than Eyring. Tuned notes sit within 3 cents, except the bolts and rubbers, which are bent on purpose, and one reed at 9 cents.
4. **In the engine** (`render_bed.mjs`, `check_bed`). Play measures -20.8 LUFS with a true peak of -1.7 dBTP, nothing clips in any take. The movement simulation's own gym drives 200 footfalls, hands, drags and landings through the engine, with steps 16 to 18 dB above the bed.
5. **Tests** (`src/audio/audio.test.ts`). Every surface and every note has sounds, eight spaces are recognised from rays alone, sound bends over walls and not through them, wind grows 50 dB per decade, the limiter holds, night and small-speaker modes do what they say.

What this cannot show: whether it is beautiful, whether the theme moves anyone, whether HRTF placement convinces on headphones, and whether repetition tires over fifteen minutes. A person has to listen (AU-2).

## Cost

Convolution dominates, so at most two spaces and one music room run at once. Decoded assets hold about 165 MB (computed from lengths, not measured). The download is 12.3 MB of Ogg Opus. There is no second codec: browsers with WebGPU decode it, and if sound fails to start the game runs on with subtitles.

## Rebuild and check

| Command | Does |
|---------|------|
| `pipeline/audio/build.sh` | Rebuilds every asset, checks tuning and room theory, runs the tests |
| `cd pipeline && uv run python -m audio.bank foley` | Rebuilds one group: `foley`, `world`, `beds`, `ir`, `score` |
| `uv run python -m audio.refs` | Fetches recordings for analysis (slow, only for a new machine) |
| `uv run python -m audio.check_foley`, `audio.check_world` | Band profile, envelope and modulation against recordings, with spectrogram sheets in `build/audio/` |
| `pipeline/audio/serve.sh` | Dev server on 5176 with its own cache and no hot reload, so other agents' edits do not restart a render |
| `node pipeline/audio/render_bed.mjs --port 5176 --takes run,spaces` | Renders takes through the real engine to `build/audio/bed/*.wav` |
| `uv run python -m audio.check_bed` | Loudness, peaks, event contrast and annotated spectrograms of those takes |
| `cd pipeline && uv run python -m audio.check_shape` | Envelope of steps against recordings at 17 moments in three bands: the test that found AU-1 |
| `GPU_PRIORITY=3 ../tools/gpu-lock.sh uv run --with torch --with transformers python -m audio.check_ear` (or `check_voice`) | CLAP: are our steps, or effort sounds, as close to recordings as recordings are to each other, under equal conditions |
| `pipeline/audio/runs.sh bot:1:normal:average:ines` | A whole bot run through the real mix as stems, then loudness, masking of speech, repetition, silence, score and spaces |

## Next

1. Someone with headphones plays the takes `run`, `exposure`, `combat` and `act2` in `?scene=audio` and writes down what is wrong.
2. AU-5: run `runs.sh` on three complete runs and read the report before changing the mix.
3. The city lead supplies the source list for `setWorld`. Without it the roofs have wind and gulls but no plant.
4. Interface sounds do not exist yet.
