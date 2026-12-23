# The game

Owner: integration lead. Code: `src/game/` (except `story/`), `src/world/`, `src/scenes/game.ts`, `tests/game/`, `tools/play/`.

```
pnpm dev --port 5188      then open http://127.0.0.1:5188/
```

## How it is put together

| File | Does | Runs in Node |
|------|------|--------------|
| `run.ts` | **One run, complete:** player, hunt, helicopter, the record of the way, the result. Seed and inputs decide everything. `step(input, action)` is one tick, `drain()` the events, `before`/`after` the bodies of the last two ticks | yes |
| `helicopter.ts` | Flies what the director decides (inbound, waved off, holding, landing, waiting, gone, lifting). Position, attitude, load, wash | yes |
| `course.ts` | Start, landing sites and leg times. Planned offline into `public/assets/world/course.json` | yes |
| `dialogue.ts` | Who speaks when: the rules of `docs/story/script.md`. Reads the run, never changes it | yes |
| `tutorial.ts` | Names a move the first time it is possible and slows the clock for a second | yes |
| `game.ts` | State machine, loading, settings, interface host, wiring. The only file that knows everybody | no |
| `stage.ts`, `plain.ts` | Entry point for the cinema track, and the plain scenes used until it delivers | no |
| `senses.ts` | Events to sound and particles | no |
| `controls.ts`, `options.ts` | Devices and settings turned into what the systems take | no |
| `view/people.ts`, `view/props.ts` | Bodies and things of the run in the renderer | no |
| `src/world/places.ts` | Names of places, street level, sound sources, all from the exported city | yes |

Order inside one tick: input, `Run.step`, events to sound, bodies, props, dialogue and interface, tutorial. Inside one frame:
interpolate, bodies, camera, things, sound, interface, draw. Nothing after `Run.step` writes to the simulation. Slow motion
is `Loop.timeScale` = hunt x tutorial; pause is 0.

A restart builds a new `Run` in the same world and gives the bodies back to their pool. No file is loaded again.

## For the cinema track

`src/game/stage.ts` is the whole contract. Put sequences into `SEQUENCES` by name; the game plays them at the right moment and
falls back to `plain.ts` where there is none.

```ts
import { SEQUENCES, type Sequence } from '../game/stage';

SEQUENCES.intro = (): Sequence => ({
  seconds: null,                       // a length, or null if the sequence calls set.end()
  live: true,                          // false holds the simulation still while it plays
  async start(set) { ... },            // load actors with set.actor(id), add objects with set.add(object), set.dialogue('intro')
  frame(t, dt, set) { ...; return true; },   // true: your camera. 'own': your camera and the runner's body. false: the runner's eyes
  cue(name, set) { ... },              // every `! event` of docs/story/lines/00-scenes.txt, for example `clicks.runner`, `control`
  finish(set, skipped) { ... },        // always called, also after a skip
});
```

| Name | Played | After it |
|------|--------|----------|
| `intro` | after "Run" on the title, never on a restart | control |
| `extraction` | when the run ends with `extracted`; the helicopter is already lifting (`set.run.after.helicopter`) | score |
| `failure` | first failed run of a session | "run again" |
| `turn` | not a sequence yet: it plays over live control. The hunt decides the moment (`story` event, beat `turn`), the helicopter breaks away by itself and the dialogue scene starts. Ask for more if a camera is needed | |

Registration: `game.ts` loads `src/cinema/index.ts` if it exists. Assign with `=`; `plain.ts` only fills what is empty.
`set` also has `me` (the runner's Actor), `flow` (optics, `resetHistory()` at cuts; optics go back to the settings at the end),
`audio`, and `say(id)` for one line. `live` is read every tick. While it is false the hunt stands still and the dialogue goes on.
`dt` is the clamped loop time. `course.json` may carry `restart: { at, yaw }`: runs without the intro start there.

**Hand-over without a cut.** The run exists and is simulated during the intro. `set.drive(() => input)` gives the runner's body a
recorded or invented `InputFrame` per tick. Return `false` from `frame` from shot 6 on, and the picture is the runner's eyes on
the real body. End the sequence on the cue `control`; `drive(null)` in `finish` blends the player's stick in over 0.4 s. The view
direction needs no blend: the driven yaw and pitch are written into the player's controls all the time, so the mouse goes on from
where the scene looked. A player who moves early takes over at once, and line 12 still plays.

**Skip** calls `finish(set, true)` and stops the dialogue. `set.playFov` is the angle of view of play, in the units of
`camera.fov`. During a sequence the sound listens from your camera when `frame` returns true.

## Loading and streaming

`src/world/stream.ts` brings the city in. A **stack** is a chunk, or all copies of one prop on a chunk, with its levels. Workers
fetch and pack them (`pack.worker.ts`); the renderer's pools grow. A coarse level is drawn from 0 m until its finer one has
arrived, and finer ones are asked for 60 m ahead, by the same distance the renderer chooses levels with (middle of the chunk, times
`flow.lodScale` for long lenses). `state().stream.late` counts levels that came while the camera already stood where they were due.

Three workers build the collision (`src/world/collision.ts`), from the same parts as `loadWorld` in Node, so replays agree. The order
of everything, and what a release does to the files, is in `docs/release.md`. Full textures replace the small ones all at once, after
`flow.finishTextures()` has compressed them a strip per frame.

Films load ahead: `stage.prepare('intro')` behind the title, `'failure'` after 15 s of a first run, `'extraction'` when the pilot lands.

## Free run and the ghost

`free` is a fourth difficulty: `RULES.free.alone` leaves the director nothing but the story of the two landings, nobody appears, the
pilot has all day, and there is no dialogue and no film. The score leaves evasion out.

`src/game/ghost.ts` records the body of every run at 20 samples a second and keeps the best finished one per difficulty in IndexedDB,
with the course it was run on. `view/ghost.ts` shows it as a pale runner when the setting is on. It is not a replay from inputs: the
hunt of that run would bring its own foam and broken glass into the world of the live one.

## The same run everywhere

The simulation, and `run`, `helicopter`, `course`, `dialogue`, `tutorial`, use `src/core/exact.ts` instead of `Math.sin` and its
relatives, because Node and Chrome round those differently. A test looks for them. `tools/play/same.mjs` compares both.

## Commands

```sh
node src/sim/nav/bake.mjs --city --jobs 6        # after every change of movement, about 45 min; after an export alone add --since COMMIT, about 4 min
node tools/play/course.mjs                       # after every nav bake: plans start and landing sites
node tools/play/headless.mjs --seeds 6 --difficulty easy,normal,hard --skill novice,average,expert --jobs 3
#   --roofs: bots that keep off the street and the railway deck wherever there is another way; --world FOLDER: an export that is not live yet
node tools/play/full.mjs --port 5188 --runs 3 --shots build/play/full     # whole runs in Chrome, restarts, errors, memory
node tools/play/person.mjs --port 5188           # title, intro, run, pause, focus loss, death, score with real keys
node tools/play/hands.mjs --port 5188 --moves build/play/moves.json       # play by hand from pictures
node tools/play/same.mjs --port 5188             # Node against the browser
GPU_PRIORITY=3 tools/gpu-lock.sh node tools/play/moments.mjs --port 5188  # frame times at chosen moments
node tools/play/dist.mjs --build                 # production build; then --measure for a cold start on a slow line
node tools/play/browsers.mjs --url URL           # WebKit, Firefox, Chrome, Edge against a served build
node tools/play/arms.mjs --port 5188             # guns, drones, foam and radio in play, as pictures
node tools/play/profile.mjs --port 5188          # what holds the main thread up at the start
node tests/pursuit/armour.mjs --seeds 8          # does speed protect, is there quiet (docs/FUN.md, rules 3 and 5)
uv run --project pipeline python tools/play/low_textures.py               # after pack_textures.py
python3 -I tools/play/draft_lines.py             # silent stand-in for lines.json
```

Scene parameters are listed at the top of `src/scenes/game.ts`.

## Measured

2026-12-22, M5, commit 36e3add unless noted. The course is a stand-in of 360 m (`course.json`, `planned: false`). Nothing here
says anything about a run of 10 to 15 minutes.

| What | Result | Command |
|------|--------|---------|
| Runs completed by bots | 40 of 63: Easy 71 %, Normal 67 %, Hard 52 % (7 seeds, three skills) | `headless.mjs`; every run: `docs/evidence/game/bots-2026-12-22.json` |
| Length of a finished run | medians of 74 to 98 s | same |
| Node and Chrome | identical in the four comparisons made, one after a restart | `same.mjs` |
| GPU, 1080p High, six moments of runs | p95 7 to 11 ms in five, 16.7 in the sixth; worst 9 to 13, and 32 | `moments.mjs` under the lock, before the last render commits |
| CPU, same moments, up to 4 people near | p95 2.7 to 8.3 ms, worst 13 | same |
| Restart, from the command to the first tick | 136 to 162 ms, about 130 of them the wall closing | `full.mjs` |
| Memory over 8 runs in one page | heap 37 to 40 MB, flattening; GPU pools about 670 MB | `full.mjs`, `moments.mjs` |
| Cold start at 100 Mbit/s, 20 ms | title 12.8 s; in control 18.5 s, through the difficulty screen and with the intro skipped; 81 MB by then. One run, without the lock | `dist.mjs --measure` |
| Whole build | 229 MB with both sound codecs; the budget is 220 | `dist.mjs --build` |

## Open

- The planned course needs collision, the mole and a new `nav.bin`. After an export: nav bake, `course.mjs`, `headless.mjs`. The
  city lead announces it.
- `nav.bin` is not in git (20 MB): bake it on a fresh checkout, then `course.mjs`. Both belong to one export and one controller.
- Voices: the game takes `src/game/story/lines.json` as soon as it exists; `lines-draft.json` stands in. Loudspeaker lines are
  played with the plain `world` treatment; the slap-back of `treatments` in lines.json is not wired.
- Interface sounds are a radio click. The city draws its own washing; `layoutOf` only tells the hunt where it hangs.
- `turn` plays over live play without a camera.
- Not tried: a real gamepad, a person, headphones, Safari, Edge, another machine, the looks of Low and Medium.
