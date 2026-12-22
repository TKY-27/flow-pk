# Pursuit and combat

Owner: pursuit and combat lead. Code: `src/sim/nav/`, `src/sim/pursuit/`, `src/sim/combat/`. Contract: `src/sim/pursuit/contract.ts`. Settings: `src/sim/pursuit/rules.ts`. Scene: `?scene=pursuit`.

## Use it

```ts
const { world } = await loadWorld(read);                       // src/sim/load.ts
const { map } = loadNav(await read('nav.bin'));                // src/sim/nav/file.ts
const player = new Player(world, { at, yaw, seed });
const hunt = new Hunt({ world, player, map, seed, difficulty, sites, layout, district, streetY });
hunt.step(inputFrame, actionFrame);                            // instead of player.step, once per tick
const snapshot = hunt.snapshot();
const events = hunt.drain();                                   // the player's events too, in one ordered stream
loop.timeScale = hunt.timeScale;                               // slow motion
hunt.dispose();                                                // before the next hunt in the same world
```

The hunt owns `player.condition`. Nothing else may set it. `player.drain()` is called by the hunt; read `hunt.drain()`.

### What each consumer reads

| Consumer | Fields |
|----------|--------|
| Animation | `units[].body` is a complete `PlayerSnapshot`: use the player's animation code. `gesture` + `gestureTime` play on the upper body, `target` says where the hands point, `impulse` leans it. `ragdoll.weight` 1 means physics owns the pose; it falls to 0 while the unit gets up. |
| Audio | `unit-body` wraps a unit's own footfalls and landings. `shot.path`, `impact`, `whiz`, `loose`, `glass`, `birds`, `foam`, `kestrel`. Breath: `units[].breath`. |
| Narrative | `speech`: pool, voice and the line ids that are true now. Drop it when `speech-void` with the same id arrives before it plays. `lines: ['any']` leaves the choice to the narrative runtime. |
| Interface | `runner`, `helicopter`, `goal`, `score`, `stats`, `alarm`. Prompts and exposure only if a setting asks for them. |
| Camera | `runner.kick`, `runner.aimOffset`, `runner.holds[].at`, `timeScale`. |
| Cinema | `story` beats, `outcome`. |

## How it works

**Every human pursuer is a `Player`.** The same controller, physics, contacts and verbs, driven by an `InputFrame` that `nav/driver.ts` produces. That is why they stumble, clip walls, land badly and get tired in the right places, and why one figure can draw everybody. Kinds differ in strength (`FITNESS`), nerve, breath and equipment, not in rules.

| Part | File | Does |
|------|------|------|
| Walkable cells | `nav/grid.ts` | Every place a body can stand, on a 0.5 m grid with storeys. Cells can be closed at runtime (glass, foam). |
| Links | `nav/links.ts` | Finds drops, climbs, vaults, jumps and ladders from geometry. Nothing is trusted yet. |
| Verification | `nav/verify.ts` | Runner, interceptor and warden each try every link three times with the real controller, once coming round a corner. Two of three must work. Time and risk are measured, not assumed. |
| Stairs | `nav/build.ts` | Stair cores inside buildings from `pipeline/city/*.tbl`. Used by the Directorate only, travelled out of sight. |
| Ways | `nav/graph.ts` | Coarse route over 8 m tiles, then cells for the next 45 m. `flood` gives travel times. |
| Senses | `pursuit/senses.ts` | The only place where the runner's position becomes knowledge. Sight with occlusion, angle, distance, light, glare and motion. Hearing from the runner's own events. |
| Radio | `pursuit/net.ts` | Reports arrive late. The dispatcher forecasts where a runner can be by the map, and gives orders: press, flank, cut, cover, watch, hide, search (table below). |
| Minds | `pursuit/mind.ts` | What one person does with what they know. |
| Director | `pursuit/director.ts` | Pace, people, story. It sees everything and tells nobody. |
| Contact | `combat/bodies.ts` | Slide, wall-kick, vault-kick, stomp, shoulder, shove, disarm, tackle, and the room between two bodies. |
| Hold | `combat/runner.ts` (`Hold`), `pursuit/grasp.ts` | How hands hold on, how they are torn loose, and how they pull the runner's view round. |

### Orders

| Order | Who | What it looks like |
|-------|-----|--------------------|
| press | nearest, 1 in build, as many as may fire in a peak | on the runner's heels |
| flank | interceptors | runs along on the next roof, a little ahead, in full view |
| cut | interceptors, not on Easy | waits at a place where the runner will come past |
| cover | anybody near a stair door | stands at a way off the roofs |
| watch | whoever cannot follow | takes a place ahead with a view of the way, points, reports |
| hide | everybody but one, in a rest | goes out of the runner's sight, ahead if possible |

### Being hunted, as a sequence

1. **Lookout.** From the first tick one warden stands 24 to 70 m ahead with sky behind head and chest (`Director.lookout`).
2. **Along the way.** Every two seconds the director works out the way that a runner would take from here (`way`) and makes sure
   that people stand near its next half minute (`garrison`): out of sight now, 35 m away or more, visible from the way about four
   seconds before the runner gets there. They know only what the radio says.
3. **Help.** Between those, people come on foot from a real door. The walk is not simulated but its time is paid (`approach`), and the
   door is heard first (`door` event).
4. **Build, peak, rest.** Build: alongside, one pair of hands, no guns except on Hard. Peak: they close in. Rest: whoever sprinted is out
   of breath, one may stay on, the others hide, nobody new comes and nobody is placed on the piece of the way that belongs to the
   rest. The first wave is 0.6 as long as the others.
5. **Near catch.** An arm goes out 0.27 s before the hand closes. It closes by relative speed: certain on somebody who stands,
   hardly ever at a sprint, a slide or a roll. A hand that misses a fast runner takes its owner off balance.
6. **Hold.** The view is pulled round to the holder's face (`grasped`, slower with reduced motion). Stepping back, blows and turns
   wear the grip down, at best in 0.8 s. A blow jars the holder, the last one sends them reeling. `Rules.secure` seconds end the run,
   twice as fast with two holders, and colleagues within five seconds come to help. Nobody who is held can leave the roof: the holder braces
   at a rim and a jump is only a jerk. The same for the cable of a drone.

### Rules that must survive changes

1. Minds never read the runner. They read `Track`s. `tests/pursuit` proves it: the runner vanishes while unseen and nobody reacts.
2. The first rounds of a string go wide on purpose, about a second after the call. A marksman's first round from a new place lands beside the runner. One round never ends a healthy run.
3. People come out of doors, vehicles and the far sky, only where the runner has no line of sight at that moment. People at their posts are
   placed only out of sight and at least 35 m away. The lookout alone is in view, because he is there before the runner is.
4. A `speech` event states a fact. If you add a line, add the test of its truth.
5. Two bodies keep `ROOM` (0.92 m) between their middles, a holder `ARM` (0.85 m). Closer than that a face fills the picture.
6. `UnitSnapshot.gaze` is a point in the world, not a direction. The picture depends on it.
7. A follower of ways (`nav/driver.ts`) never presses jump out of a standstill in front of a gap, and never steps back with a jump.
8. All randomness comes from the hunt's `Rng`. No `Math.random`, no clock.

### Difficulty

Differences in kind, see `rules.ts`. **Easy**: they chase what they see, do not predict, call out, one gun at a time, no foam. **Normal**: they forecast, one unit cuts off, one goes in while others hold the exits, foam. **Hard**: silent until they have you, three cut off, two marksmen, fresh people while you are hurt, long patience.

## Commands

```sh
node src/sim/nav/bake.mjs --yard 1                  # test quarter, build/yard-1.nav.bin, about 1 min
node src/sim/nav/bake.mjs --city --slice            # finished block, build/slice.nav.bin
node src/sim/nav/bake.mjs --city                    # whole export, public/assets/world/nav.bin
node tests/pursuit/travel.mjs --mover 1             # people on random ways: arrivals, falls, why lost
node tests/pursuit/run.mjs --seeds 2 --log          # one hunt as a log
node tests/pursuit/matrix.mjs --seeds 6             # difficulty x skill, about 1 min
node tests/pursuit/replay.mjs --seed 3              # one hunt from above as SVG and PNG
node tests/pursuit/cross.mjs --from x,y,z --to x,y,z --kind jump   # one crossing, step by step
npx vitest run tests/pursuit
node tests/pursuit/presence.mjs --seeds 4 --jobs 3   # what a runner sees of the hunt, over whole runs in the city
node tests/pursuit/presence.mjs --laps 300 --each    # five minutes from roof to roof, for the rhythm
node tests/pursuit/trace.mjs --task hard,expert,2    # second by second: who does what near the runner, and why
node tests/pursuit/film.mjs --task hard,expert,2 --from 20 --to 60 --step 1.5 --cols 6   # the same run through the runner's eyes
node tools/play/hands.mjs --moves moves.json         # by hand: `to`, `face` and `gun` help
```

Rebuild the nav files whenever collision or the movement controller changes: links are proofs about both.

Node and Chrome agree until the first rounding difference in `Math.exp` or `sin`, then a hunt drifts apart. Replays are exact within one engine only. `node tests/pursuit/engines.mjs` shows the tick where it starts.

## Measured

`matrix.mjs --seeds 10`, test quarter, 2026-12-22: 90 runs, 12,759 simulated seconds. The runner is `pursuit/bot.ts`, not a person.

| | Easy | Normal | Hard |
|---|---|---|---|
| Runs that end in the helicopter | 77 % | 53 % | 27 % |
| Seen by somebody, share of the run | 14-25 % | 36-44 % | 43-51 % |
| Seen by somebody within 25 m | 1-3 % | 10-20 % | 13-23 % |
| Rounds per minute, share that hits | 0.1-0.5 | 1.5-2.0, 17-27 % | 3.2-6.1, 14-25 % |

- Fairness: 436 rounds, no string without a call, no hit by somebody who had seen the runner for under half a second.
- Plausibility: 1,310 arrivals, none in the runner's line of sight, nearest 23 m.
- Ways: 0 of 48,838 unit seconds stuck, 30 hard landings, 30 refusals, 33 collisions, 7 out of breath.
- Cost with 14 active people, `cost.mjs`: mean 0.47 ms, p95 1.0, p99 3.7 per tick, on a machine at load 20. In ordinary runs with up to 16 people the mean is 0.10 to 0.31 ms.
- Pictures: `docs/evidence/pursuit/`.

## What is weak

1. **The bots are not players.** Within a setting, better bots do not do better: faster ones fall and get shot more. Difficulty separates the settings, not yet the skills. Balance needs people.
2. **Capture is rare**, 1 in 90 runs. Runs end by falling or by gunfire. One pair of hands is always shaken off; a second pair seldom arrives in time. Try `Hold` in `combat/runner.ts` and `Net.pressers`.
3. **Pace is untested at full length.** The quarter takes a bot 2 to 3 minutes. Rests of 14 to 60 s and peaks of 35 to 80 s are set for 10 to 15 minutes and have never been played at that length.
4. **Falls while held or tethered** feel unfair near edges. The cable was made weaker once already.
5. A route search takes about a millisecond and lands in one tick. Spread it if p99 matters on slower machines.
6. Wardens on the street run to and fro under a runner on the roofs before they take a stair.
7. Interceptors know no hang drop and no bar.

## Waiting for the full city

- Nav for the whole district: run `bake.mjs --city`. Extrapolated from the slice it is about 33 MB raw and 3 MB with Brotli, so it must be shipped compressed (one file may not exceed 25 MiB) and unpacked in `loadNav`'s caller.
- Door positions. Stair cores come from the plan tables; the exporter should list roof doors and street doors in `world.json`, so that people come out of real ones.
- `layout` (laundry lines and breakable panes) from `world.json`. Panes must then be left out of the static collision.
- `district(p)` for the dispatcher's place names, with the keys of the `last_seen` pool, and `streetY(p)`, because streets there are not level.
