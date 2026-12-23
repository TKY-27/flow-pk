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
| Links | `nav/links.ts` | Finds drops, climbs, vaults, jumps and ladders from geometry. Nothing is trusted yet. `gap` is the width of the hole from lip to lip, parapets not counted. Left out: falls no roll survives (over 5.1 m from the top of the parapet), gaps without the run-up for them, boxes that a body vaults instead of standing on. |
| Verification | `nav/verify.ts` | Runner, interceptor and warden each try every link three times with the real controller, once coming round a corner. Two of three must work. Trials stop at the first way that works between two tiles; up to eight are tried, spread along the edge. Time and risk are measured, not assumed. A failed `Trial` says why. |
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
7. A follower of ways (`nav/driver.ts`) never presses jump out of a standstill in front of a gap wider than a standing jump carries (about 2.3 m level, 3.7 m onto a roof 2.7 m lower), and never steps back with a jump.
8. All randomness comes from the hunt's `Rng`. No `Math.random`, no clock.

### Difficulty

Differences in kind, see `rules.ts`. **Easy**: they chase what they see, do not predict, call out, one gun at a time, no foam. **Normal**: they forecast, one unit cuts off, one goes in while others hold the exits, foam. **Hard**: silent until they have you, three cut off, two marksmen, fresh people while you are hurt, long patience.

## Commands

```sh
node src/sim/nav/bake.mjs --yard 1                  # test quarter, build/yard-1.nav.bin, about 1 min
node src/sim/nav/bake.mjs --city --slice            # finished block, build/slice.nav.bin
node src/sim/nav/bake.mjs --city --since COMMIT     # only what lies within 12 m of a change since COMMIT, the export the present file was built from; 4 to 12 min
#   --world FOLDER on any of these tools works on an export that is not live yet; its nav.bin and course.json go there too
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

### How the autopilot moves (`nav/driver.ts`, tests in `tests/pursuit/driver.test.ts`)

| Way | What it does |
|-----|--------------|
| drop the legs take (2.3 m for the runner, 1.8 m for a warden) | walks off at a pace that ends on the ground there is, down to 0.65 m/s for a ledge half a metre deep |
| deeper, with 8 m of room | runs off and presses crouch 1.4 m above the ground: a roll |
| deeper, without room | creeps to the rim, crouches there, hangs, lets go. If a parapet is in the way, first up onto it from a stand |
| gap with a run-up | full pace, press at 0.4 m + 0.3 s before the last cell. The body picks the foot |
| gap without one | stands on the rim and leaps with both feet |
| parapet on which the body stops | leaps from there with a fresh press |
| after any landing | lets go of the stick for one tick: that ends the body's heeding of the rim |
| parapet from which no leap reaches | gives up at once ("up on the parapet") and takes another run-up |
| stair | corners in the middle of the flight, down at 1.9 m/s: whoever runs flies over the landing |
| a rail the hands have caught in passing | crouch: lets go |

A tile of the map is 8 m wide and at most 1.7 m above or below its first cell, so that a stair is many tiles and costs what it takes (steep tiles count at a quarter of the pace).
Planned against real, three seeds each: pilot station up 23 s and 27 s, hospital stair F6 up 42 s and 44 to 60 s, F5 down 28 s and 54 s.

`driver.why` holds the reason when a way is given up.

Node and Chrome agree until the first rounding difference in `Math.exp` or `sin`, then a hunt drifts apart. Replays are exact within one engine only. `node tests/pursuit/engines.mjs` shows the tick where it starts.

## Measured

`presence.mjs --seeds 6`, 2026-12-23, 18 bot runs per setting and version (six seeds, three skills). Same base for both: the
stand-in world of `HEAD`, the controller of 4a7828b, navigation and course made for exactly these two. "Before" is the hunt of
05ff9eb. The targets were written down before the tuning; a star marks a miss.

| | Target | Easy | Normal | Hard |
|---|---|---|---|---|
| Somebody readable in the picture (nearer than 35 m, 37 of 1080 lines tall) | 15-25, 25-35, 30-45 % | 1 -> 19 % | 4 -> 37 % * | 4 -> 41 % |
| In the picture within 15 m | 4-8, 10-18, 15-25 % | 0 -> 9 % * | 0 -> 18 % | 0 -> 18 % |
| Near catches per minute (3 m or a hand, and away again) | 0.7-1.5, 1.5-3, 2-4 | 0 -> 2.0 * | 0.04 -> 2.5 | 0 -> 2.4 |
| Hands closed per minute | | 0 -> 0.6 | 0.08 -> 1.2 | 0 -> 1.6 |
| Quiet spells of 8 s or more per minute | 0.5, 0.35, 0.25 | 0.57 -> 0.75 | 0.50 -> 0.52 | 0.41 -> 0.19 * |
| Length of a quiet spell, mean | | 24 s | 15 s | 12 s |
| Dangers seen or heard 0.8 s before | 90 % | 98 % | 98 % | 91 % |
| Ended by hands, by rounds | | 0, 0 | 11, 0 % | 44, 6 % |
| Ended by a fall | | 17 -> 11 % | 17 -> 22 % | 39 -> 6 % |
| Reached the helicopter | | 78 -> 89 % | 72 -> 67 % | 44 -> 44 % |

- On Hard hands or rounds end 4 of 6 novice runs, 3 of 6 average and 2 of 6 expert ones. On Normal it is 0, 1 and
  1 of 6: too few to say that skill pays there.
- Nobody came into being in the runner's sight: 0 of 124 arrivals in 12 runs, nearest 18 m. Closest two standing bodies: 0.68 m.
- Nobody fell within 1.5 s of being held, in the same 12 runs.
- Wardens on the street of the test quarter turn back 0.9 times per minute, before 2.3, and spend 3.2 instead of 5.7 minutes there.
- Cost: mean 0.25 ms per tick, p99.9 3.8, from one run on Hard with little else running. Measure again under the lock.
- "Quiet" is what a runner can tell: nobody readable in the picture, no running steps within 18 m, no round, no laser, no drone.
- What the numbers hide: the meter once said 20 % when the sheet showed nobody. Watch `film.mjs` before you believe `presence.mjs`.

Pictures: `docs/evidence/pursuit/people/`. `run-*.jpg` are six whole runs through the runner's eyes, `hold-by-hand.jpg` a hold torn
loose by hand, `handgun-by-hand.jpg` raise, miss, duck, hit, empty, throw away.

## What a runner feels

- **First steps.** Somebody stands on a roof against the sky and talks into his radio about a dog. Then he points.
- **A hand.** The world swings round and there is a face. It takes a second or two to get off, and one knows how it was done.
- **Down a stair with voices above.** "You take the roof. I'll take the landing." Nobody is in the picture, and it is the best part.
- **Out into the light, and they are there already**, one balancing on a rail, one waiting where the bridge ends.
- **Caught.** Three of them, close, polite. One understands it: there were two pairs of hands.

## What is weak

1. **Nobody has played it.** About a minute of play by hand from pictures, the rest is bots. Mouse, stick, sound, fear and fun are unjudged.
   How it feels when the view is pulled round needs a person with a mouse first of all.
2. **Hard hardly ever lets go**: a quiet spell in 3 of 18 runs. On open roofs there is nowhere to hide, so the rest is a stand-off.
3. **Running alongside is rare**, 1 to 4 % of a run. The stand-in has few parallel roofs. `Net.beside` finds them where they exist.
4. **Length.** Waves of about 75 s have been seen once or twice per run. Judge them on 10 to 15 minutes.
5. Doors do not open: people walk in from a door that is out of sight. With leaves as props (CN-2) they could come out in view.
6. The open stair shaft of Obra 17 has no rail, and most of the falls that are left on Normal happen there (DEFECTS, G-21).
7. Interceptors know no hang drop and no bar. A lookout on a stair house cannot come down.
8. A route search takes about a millisecond and lands in one tick.

## Waiting for the full city

- Nav for the whole city: 20 MB raw. It has to be shipped compressed (one file may not exceed 25 MiB). A whole build takes about an hour on an idle machine with 6 jobs, two on a busy one; `--since` 4 to 12.
- Door positions. Stair cores come from the plan tables; the exporter should list roof doors and street doors in `world.json`, so that people come out of real ones.
- After every bake `course.mjs` too: with a stale pair bots stand on the first roof, or jump at links that are not there any more.
- `layout` (laundry lines and breakable panes) from `world.json`. Panes must then be left out of the static collision.
- `district(p)` for the dispatcher's place names, with the keys of the `last_seen` pool, and `streetY(p)`, because streets there are not level.
