# Movement

Owner: movement lead. Code: `src/sim/` except `combat/`, `nav/` and `pursuit/`, plus `src/core/input.ts` and `src/scenes/gym*.ts`. Contract: `src/sim/contract.ts`. Numbers: `src/sim/tuning.ts`, built to `docs/reference/motion-standard.md`.

## Using the simulation

```ts
const world = new CollisionWorld();
world.addChunk('gym', mesh, rods);            // any triangles, two-sided, one surface id per triangle
const player = new Player(world, { at: { x, y, z }, yaw, seed, assist: ASSIST.light, head: HEAD.comfortable });
player.step(input);                           // exactly 1/120 s
const snapshot = player.snapshot();           // plain data, safe to keep
const events = player.drain();                // everything since the last call
const twin = player.clone();                  // independent copy for prediction, about 15 us
```

Keep the last two snapshots and call `interpolate(a, b, alpha)` for display. Scale accumulated time for slow motion; never the step. `player.condition` (0..1) is the only health input: it scales speed, jump power, grip and steadiness.

### What each consumer should read

| Consumer | Fields |
|----------|--------|
| Animation, IK | `verb` + `phase` pick the pose; `contacts` say where hands and feet are. `eta >= 0` means the limb is on its way to `point`; start reaching. While `active && !sliding` the point does not move, so pin the limb to it. `com`, `torsoPitch`, `torsoRoll`, `stature`, `yaw` place the trunk. `eye` is where the eyes are. |
| Camera | `head.position` and `viewYaw`, `viewPitch` plus `head.yaw/pitch/roll`. The profile is already applied, and the position is already clear of walls. `head.yaw` is large while the body faces away from the view, as in a hang: a neck turns 115 degrees and no further. `eye` is the unscaled position. |
| First-person arms | `armSpread` 0..1: how far the arms are held out for balance, on narrow things, in flight and over the steps that catch a slightly wrong landing. A hand with a contact ignores it. |
| Audio | `footfall` (foot, surface, `force` in body weights, speed, kind), `hand`, `landing`, `scrape` (repeats about every 50 ms while it lasts), `near-miss`, `bump`; `exertion` for breath, `cadence` for its rhythm. |
| Pursuit, AI | `com`, `velocity`, `mode`, `altitude`, `surface`. The world's `raycast` and `clear` give line of sight. |
| Interface, tutorials | `offer` (what a jump press would do), `technique` (verb, quality, take-off error), `condition`. |

`phase` on the feet is the stride phase of the motion standard: 0 is the middle of the left stance, 0.5 the middle of the right one. For all other verbs it is progress from 0 to 1.

`position` is the point under the soles for shadows and AI. Never place a foot with it; use the contacts.

## How it works

1. **Feet, not velocity.** `stride.ts` plants a foot on a real foothold and pushes. Horizontal force is a share of the vertical load, limited by friction, leg angle and strength. Between stances the body is ballistic. A landing is the same step with more to absorb.
2. **Solve first, then move.** `actions.ts` reads the way ahead (`perceive.ts`), builds every manoeuvre the geometry allows, scores them against intent and runs the best. Each manoeuvre (`vault.ts`, `climb.ts`, `wall.ts`, `launch.ts`) is a chain of segments (`path.ts`): ballistic without contact, minimum-jerk with it, each checked against a force limit. No solution means no manoeuvre. Nothing is ever pulled into place.
3. **The last strides fit the take-off.** When a later step would be better, the option says where that foot should land, and `Stride.prepare` stretches or chops the steps. Chopping is free; stretching is limited by `assist.stride`.
4. **Contacts are honest.** A palm counts as down only while a 0.76 m arm reaches it (`BODY.arm`), a sole only while the leg does.

| File | Role |
|------|------|
| `collision.ts` | triangle BVH, capsule sweep, ray, overlap, closest point, rod lookup, chunk streaming |
| `perceive.ts` | footholds, ledges, obstacles, drops, ladders, flight prediction |
| `body.ts` | state, input buffers, posture springs, hull movement |
| `stride.ts`, `slide.ts`, `down.ts` | on the feet, on the hip, knocked down |
| `actions.ts`, `launch.ts`, `vault.ts`, `climb.ts`, `top.ts`, `wall.ts` | choosing and solving |
| `follow.ts`, `path.ts` | executing a solved path |
| `hang.ts`, `swing.ts`, `bars.ts`, `ladder.ts` | holds: edges, bars and slopes, underbar and hand over hand, rungs and single pipes |
| `head.ts` | camera profiles |
| `gym.ts`, `replay.ts`, `bot.ts` | test geometry, recordings, a bot that plans on clones of the player and can follow a course |
| `load.ts` | collision, rods and props of the exported city, or of one region of it |

Rods (bars, cables, rungs) come from `rods.json`; everything else comes from triangles alone.

### Tops, walls and drops

`topOf` measures how much room a top has and how deep the far side is. `finishes` in `climb.ts` then orders three endings by what the player asks for, and the first one the body can do is done:

| Ending | When |
|--------|------|
| run on | more than 1.6 m of room, or the far side is less than a step down |
| pass over | pushing on, with sprint or jump held, and the far side is a drop that does no harm |
| stop on top | everything else |

- **Heed.** When a climb or landing ends within 3 m of a deep edge, the push that led there does not carry the body over it (`Body.heed`). A fresh press, a released stick or another direction does. That is the line between the controller overshooting and the player choosing.
- **Over a wall the runner refuses to jump to death; over an open edge the player may.** A held button never asks for a harmful landing. A press that was promised to one manoeuvre is not spent on a much worse one.
- **Spring** (`top.ts`): one foot on a parapet of up to 1.15 m and off again across the lane. Verb `step-vault`, then `jump`. This is what keeps roof lines flowing.
- **Edges are seen early.** `Stride.regulate` fits the last five steps to an edge ahead, up to 12 % each, so a foot falls about 10 cm short of it whenever the press comes.
- **Reflexes:** ducking under anything 1.1 to 1.75 m high, shorter steps on stairs, half a step aside for a pole (light and full assistance), slipping along a wall instead of stopping at it.

## Controls and assistance

Keyboard: WASD, Space (up), C or Ctrl (down), Shift (sprint), Alt (walk). Gamepad: A up, B down, left stick click or right trigger sprint. All remappable in `ControlState.bindings`. Sticks use a radial dead zone (0.14 move, 0.10 look) and a power curve (1.15 and 1.9).

Up is one intent: vault, jump, climb, wall run, kick off, let go of a bar, whichever the geometry offers. Down is slide, crouch, roll before a landing, let go, and at an edge lowering into a hang. V, the middle mouse button or the right stick button looks over the shoulder without steering (`InputFrame.glance`).

| | buffer | coyote | turn at take-off | stretch or speed-up | air | other |
|---|---|---|---|---|---|---|
| off | 100 ms | 50 ms | 2 deg | 4 % | 0.3 m/s² | nothing else |
| light (default) | 150 ms, or until the step it was promised to (at most 650 ms) | 100 ms | 8 deg | 10 % | 0.8 m/s² | holding jump keeps asking, pushing on climbs out of a hang, stops joggers at drops over 1.5 m, catches a ledge when the fall would hurt, a crouch pressed anywhere in the air is a roll |
| full | 250 ms | 140 ms | 17 deg | 18 % | 1.6 m/s² | also vaults without a press while sprinting |

Skill shows in `technique`: distance of the take-off from the ideal costs up to 14 % speed in a vault, and distance in a jump. Rolls keep more speed when pressed just before the impact. A steep wall-run approach carries higher, a flat one further. Letting go of a bar at about 35 degrees carries furthest.

## Measured envelope

`node tests/sim/measure.mjs`, 2026-12-22. Standard: typical value and range.

| Quantity | Runner | Standard |
|----------|--------|----------|
| Top speed; after 1 s; after 2.8 s | 7.9; 4.9; 7.8 m/s | 8.0 (7 to 9); 4.5; 7.2 |
| Sprint: steps/s, contact, flight, bounce | 3.83, 133 ms, 122 ms, 4.8 cm | 3.9, 132, 127, 5.3 (interpolated) |
| Jog 4.2 m/s: same | 2.66, 217 ms, 131 ms, 7.5 cm | 2.8, 220, 137, 8.6 (interpolated) |
| Foot sweep, sprint | 0.99 m | 1.01 to 1.06 m |
| Standing long jump | 3.09 m | 2.83 (2.6 to 3.1) |
| Level gap, sprint | **6 m** | 4.5 (3.5 to 5.5) |
| Level gap, jog | 3.5 m | none |
| Wall run, first to last foot | 3.6 m in 0.52 s | 3.49 is the record |
| Highest ledge from a run | 3.6 m | 3.0 (2.6 to 3.5) |
| Slide from sprint | 4.7 m | 3.4 to 5 |
| Stop from sprint | 4.3 m, 1.2 s | none |
| Drop: legs / roll / fatal | 2.4 / 5.5 / 9 m | 2.3 seen in the laboratory / 2.5 seen, 6.1 reported / none |
| Jump press to toe-off, moving | median 142, worst 233 ms | 120 ms of that is the plant itself |
| Jump press to toe-off, standing | 225 ms | none |
| Take-off before the edge, sprint, tap 400 to 30 ms before it | median 5 to 9 cm, 90 % within 22 cm, worst 42 cm; speed changes by at most 0.33 m/s per step, as without an edge | none |
| The same before 2026-12-22 evening | median 11 cm to 2.3 m, worst 2.8 m | |
| Palm on the wall, speed vault at 5 m/s | 225 to 242 ms, 1.17 m of travel | 240 ms, 1.2 m |
| Palms after a 2.1 m drop | down 158 ms after the feet, for 90 ms | 170 to 210 ms, for 130 to 200 ms |

**Deliberate excess.** The level gap goes 0.5 m past the standard's upper end, because lanes in Alvar reach 6 m. It is ordinary ballistics from a full sprint with 3.2 m/s of rise; timing and gravity are untouched. The wall run sits at the human record. Rolls save up to 5.5 m, far more than the 2.5 m seen in footage.

**Head.** Tracked from rendered video with the standard's own tool (jog, authentic profile, two windows): cadence 2.9, bob 6.7 and 7.1 cm, sway 6.6 and 5.7 cm, nod 2.5 to 2.7 deg per step with phase 357 deg, pan 2.2 to 2.6, roll 1.8 deg, rates 21 to 23 (pitch), 14 to 16 (pan) and 18 to 20 deg/s (roll). All inside the raw-footage ranges. The standard gives no measured phase for pan and roll; roll leans over the stance foot by our choice.

## Verification

| Command | What it shows |
|---------|---------------|
| `node_modules/.bin/vitest run tests/sim` | 93 tests, 20 to 60 s depending on the load of the machine |
| `node tests/sim/fuzz-run.mjs --seconds 2600 --from 400000` | erratic input on unseen random gyms; every tick checks displacement, tunnelling, embedding, contact slip, contact on a real surface, limb reach, force, energy, stuck states |
| `node tests/sim/trace.mjs kong --every 2 --why` | one situation in numbers, with every refused manoeuvre and its reason |
| `node tests/sim/tops-run.mjs --deep 14,4` | what happens at walls of every height and thickness with a drop behind them, for three ways of asking |
| `node tests/sim/measure.mjs` | the table above |
| `python3 -I tests/sim/freeze.py`, then `node tests/sim/lines-run.mjs --tag now` | lines across the real block with the bot, and their flow. `--code build/base` runs the same lines with an older controller |
| `node tests/sim/replay-line.mjs build/lines/now/line-7.json --from 20 --to 25 --why` | one of those lines again, tick by tick |
| `node tests/sim/section.mjs 419.8,29,-321.1 -1.57` | heights along a line through the block |
| `node tools/play-sim.mjs --moves build/play/moves.json --port 5172` | plays the block by hand: write the next half second, look at the frames, go on |
| `node tools/shot.mjs --scene gym --param sit=kong --param cam=side --param hud=1 --video 3` | a gym situation on video; `cam=fp`, `seed=7&bot=1` for a random yard |
| `?scene=slice-run` | the block with keyboard and mouse, drawn from its collision mesh; `take=/build/lines/now/take-worst.json` plays a recorded line |

Gate G2, 2026-12-22, evening:

| Point | State | Evidence |
|-------|-------|----------|
| Every verb on arbitrary geometry | 34 hand-built situations pass, among them the new ones | `player.test.ts` |
| Position never jumps, no tunnelling, not stuck over 1 s | 0 violations in 1,000 fuzzed seconds on the final controller and in 4,200 on the versions just before it, on gyms not used before. **The 10,000 s the gate asks for have not been run on the final controller.** The stuck check needs 4 s of trying | `fuzz-run.mjs --seconds 500 --from 1600000` and `1700000` |
| Same result at 30, 60, 120, 144 Hz | identical, for recordings with one input per tick | `determinism.test.ts` |
| Planted feet under 2 cm, hands within 2 cm | 0 violations in the same runs | `fuzz.ts` |
| Head motion and timing inside the footage ranges | yes, see Head above | video tracking |

## Collision backend

`collision.ts` is our own code: about 1 us per query on 100,000 triangles (0.4 ray, 0.9 capsule sweep, 0.5 overlap), no WASM, checked against brute force on meshes with random winding, overlaps and broken vertices. **It has not been compared with Jolt.** The comparison was stopped because it ran Jolt from an unpacked archive, which the project forbids. Decision 5 therefore stays provisional for ragdolls and debris; Jolt can load the same triangles later.

Replays are exact within one engine. Between Node 26 and Chrome 159, three 4 s runs ended at the same position to the last digit, but in one of them a posture angle differed in the 17th decimal, because the engines round `Math.exp` and `sin` differently. Such a difference can grow over a long run, so do not compare long recordings across engines bit by bit.

## On the real block

90 lines of 30 s each over roofs, lanes, the viaduct and the unfinished house, the same bot and the same ways for both controllers (`tests/sim/ways.ts` picks crossings a trained person would expect, not those the controller can do). A third of the lines each goes to a precise, an average and a clumsy bot.

| | Controller of this morning | Now |
|---|---|---|
| Time above 4 m/s | 64.1 % | 64.6 % |
| Way gained | 4.33 m/s | 4.23 m/s |
| Presses without an answer | 3.96 per minute | 2.67 per minute |
| Hard or fatal landings | 0.21 per line | 0.17 per line |
| Stuck for more than 1 s | 7.1 % of time | 5.1 % of time |
| Ways given up | 85 | 80 |

Measured before the last three commits (posts, clipped rolls, tilt of the roll). The differences in the first two rows are noise. Traps and refusals became rarer; the speed of the bot did not change. The worst line runs bent double under a scaffold (CI-1), the median sprints, vaults and rolls and then loses 4 s in a corner. Cost: 33 us per tick against 30 before, side by side on a loaded machine; 7 to 8 us on a quiet one.

**Read this honestly.** The bot plans 1.5 s ahead and does not understand buildings; it loses most of its time at stair cores and corners. It shows refusals and traps well, and it does not show how the game feels.

### What playing it by hand turned up

About 40 s of play in four sessions, half a second to two seconds at a time, looking at the frames. What a player would have cursed at, all fixed:

- A full sprint at a low parapet with jump held sailed over it to death.
- A roll asked for early in the air was ignored, and the runner lay flat for 1.4 s.
- Pressed against a wall with the torso leaning, the camera saw the inside of the building.
- While lowering into a hang the camera looked at the runner's own back.
- Facing a railing after slipping along it, a tap gave a hop on the spot.
- A thin mast cost 0.7 s of sprint.
- Rolls tumbled straight over. In footage the horizon tips over one shoulder.

## Known weak spots

- **Nobody has played this with a mouse or a pad.** All judgement comes from scripts, bots and frames. Balance sway, the look back and the 0.42 m sidestep need a person first.
- Two presses early (0.5 s before the edge at a sprint) still takes off from the step before, up to 3.4 m early, when that step clears the gap.
- Springing off a parapet onto a roof 2.5 to 5 m lower hurts unless the player adds a roll. At a jog the runner stops on the parapet instead.
- With a wall less than about 2.5 m ahead there is no room for a roll, and a deep landing is a hard one.
- Hands slap down for only 90 ms after a deep drop at a run; footage shows 130 to 200 ms. At 3 to 4 m/s the arms do not reach longer.
- Underbar, pipes and hand over hand are proven in the gym and rare in fuzzing (1 to 9 each per 700 s). The bot used an underbar and a pipe once each in 90 lines on the block.
- Swinging on a handrail by accident is possible after a fall past it. Jump or crouch lets go.
- The step-aside for poles is off with assistance `off`.
- Hands do not swing in view while running, and the gym figure is crude. The character specialist owns both.
- The bot is a local planner. Use `src/sim/nav` for routes.
