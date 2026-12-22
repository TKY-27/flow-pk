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
| Radio | `pursuit/net.ts` | Reports arrive late. The dispatcher forecasts where a runner can be by the map, and gives orders: press, cut, cover, search. |
| Minds | `pursuit/mind.ts` | What one person does with what they know. |
| Director | `pursuit/director.ts` | Pace, people, story. It sees everything and tells nobody. |
| Contact | `combat/bodies.ts` | Slide, wall-kick, vault-kick, stomp, shoulder, shove, disarm, tackle. |

### Rules that must survive changes

1. Minds never read the runner. They read `Track`s. `tests/pursuit` proves it: the runner vanishes while unseen and nobody reacts.
2. The first rounds of a string go wide on purpose, about a second after the call. A marksman's first round from a new place lands beside the runner. One round never ends a healthy run.
3. People come out of doors, vehicles and the far sky, only where the runner has no line of sight at that moment.
4. A `speech` event states a fact. If you add a line, add the test of its truth.
5. All randomness comes from the hunt's `Rng`. No `Math.random`, no clock.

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
```

Rebuild the nav files whenever collision or the movement controller changes: links are proofs about both.
