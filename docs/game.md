# The game

Owner: integration lead. Code: `src/game/` (except `story/`), `src/world/`, `src/scenes/game.ts`, `tests/game/`, `tools/play/`.

```
pnpm dev --port 5187      then open http://127.0.0.1:5187/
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

## Commands

```sh
node src/sim/nav/bake.mjs --city --jobs 3        # after every change of collision or movement, about 7 min
node tools/play/course.mjs                       # after every nav bake: plans start and landing sites
node tools/play/headless.mjs --seeds 6 --difficulty easy,normal,hard --skill novice,average,expert --jobs 3
node tools/play/full.mjs --port 5187 --runs 3 --shots build/play/full     # whole runs in Chrome, restarts, errors, memory
python3 -I tools/play/draft_lines.py             # silent stand-in for lines.json
```

Scene parameters are listed at the top of `src/scenes/game.ts`.
