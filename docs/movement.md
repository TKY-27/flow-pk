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
| Camera | `head.position` and the view angles plus `head.yaw/pitch/roll`. The profile is already applied. `eye` is the unscaled position. |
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
| `actions.ts`, `launch.ts`, `vault.ts`, `climb.ts`, `wall.ts` | choosing and solving |
| `follow.ts`, `path.ts` | executing a solved path |
| `hang.ts`, `swing.ts`, `ladder.ts` | holds |
| `head.ts` | camera profiles |
| `gym.ts`, `replay.ts`, `bot.ts` | test geometry, recordings, a bot that plans on clones of the player |

Rods (bars, cables, rungs) come from `rods.json`; everything else comes from triangles alone.

## Controls and assistance

Keyboard: WASD, Space (up), C or Ctrl (down), Shift (sprint), Alt (walk). Gamepad: A up, B down, left stick click or right trigger sprint. All remappable in `ControlState.bindings`. Sticks use a radial dead zone (0.14 move, 0.10 look) and a power curve (1.15 and 1.9).

Up is one intent: vault, jump, climb, wall run, kick off, let go of a bar, whichever the geometry offers. Down is slide, crouch, roll before a landing, let go.

| | buffer | coyote | turn at take-off | stretch or speed-up | air | other |
|---|---|---|---|---|---|---|
| off | 100 ms | 50 ms | 2 deg | 4 % | 0.3 m/s² | nothing else |
| light (default) | 150 ms | 100 ms | 8 deg | 10 % | 0.8 m/s² | holding jump keeps asking, stops joggers at drops, catches ledges |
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
| Level gap, sprint | **6.25 m** | 4.5 (3.5 to 5.5) |
| Level gap, jog | 3.25 m | none |
| Wall run, first to last foot | 3.6 m in 0.52 s | 3.49 is the record |
| Highest ledge from a run | 3.5 m | 3.0 (2.6 to 3.5) |
| Slide from sprint | 4.7 m | 3.4 to 5 |
| Stop from sprint | 4.3 m, 1.2 s | none |
| Drop: legs / roll / fatal | 2.4 / 5.5 / 9 m | 2.3 seen in the laboratory / 2.5 seen, 6.1 reported / none |
| Jump press to toe-off, moving | median 142, worst 233 ms | 120 ms of that is the plant itself |
| Jump press to toe-off, standing | 225 ms | none |

**Deliberate excess.** The level gap goes 0.75 m past the standard's upper end, because lanes in Alvar reach 6 m. It is ordinary ballistics from a full sprint with 3.2 m/s of rise; timing and gravity are untouched. The wall run sits at the human record. Rolls save up to 5.5 m, far more than the 2.5 m seen in footage.

**Head.** Tracked from rendered video with the standard's own tool (jog, authentic profile): cadence 2.90, bob 6.9 cm, sway 3.5 cm, nod 2.6 deg per step with phase 358 deg, pan 2.5, roll 1.6 deg, pitch rate 22 deg/s. All inside the raw-footage ranges except sway (4 to 10 cm), pan rate (11.7 against 12 to 73) and roll rate (12.5 against 17 to 82), which are slightly calm. The standard gives no measured phase for pan and roll; roll leans over the stance foot by our choice.

## Verification

| Command | What it shows |
|---------|---------------|
| `node_modules/.bin/vitest run tests/sim` | 61 tests, about 20 s |
| `node tests/sim/fuzz-run.mjs --seconds 2600 --from 400000` | erratic input on unseen random gyms; every tick checks displacement, tunnelling, embedding, contact slip, contact on a real surface, limb reach, force, energy, stuck states |
| `node tests/sim/trace.mjs kong --every 2 --why` | one situation in numbers, with every refused manoeuvre and its reason |
| `node tests/sim/measure.mjs` | the table above |
| `node tools/shot.mjs --scene gym --param sit=kong --param cam=side --param hud=1 --video 3` | the same situation on video; `cam=fp`, `seed=7&bot=1` for a random yard |

Gate G2, 2026-12-22:

| Point | State | Evidence |
|-------|-------|----------|
| Every verb on arbitrary geometry | 28 hand-built situations pass. The random gyms produced every verb except the dash vault, which is **unproven there**; vaults and ladders were rare (3 to 11 each) | `player.test.ts`, fuzz verb counts |
| Position never jumps, no tunnelling, not stuck over 1 s | 0 violations in 10,400 s over 260 gyms. The stuck check needs 4 s of trying in several directions, so shorter hang-ups are **not proven absent** | `fuzz-run.mjs --from 401000 .. 404000` |
| Same result at 30, 60, 120, 144 Hz | identical, for recordings with one input per tick | `determinism.test.ts` |
| Planted feet under 2 cm, hands within 2 cm | 0 violations in the same runs | `fuzz.ts` |
| Head motion and timing inside the footage ranges | mostly, see Head above | video tracking |

## Collision backend

`collision.ts` is our own code: about 1 us per query on 100,000 triangles (0.4 ray, 0.9 capsule sweep, 0.5 overlap), no WASM, checked against brute force on meshes with random winding, overlaps and broken vertices. **It has not been compared with Jolt.** The comparison was stopped because it ran Jolt from an unpacked archive, which the project forbids. Decision 5 therefore stays provisional for ragdolls and debris; Jolt can load the same triangles later.

Replays are exact within one engine. Between Node 26 and Chrome 159, three 4 s runs ended at the same position to the last digit, but in one of them a posture angle differed in the 17th decimal, because the engines round `Math.exp` and `sin` differently. Such a difference can grow over a long run, so do not compare long recordings across engines bit by bit.

## Known weak spots

- Hands do not swing in view while running, and arms in the gym figure are crude. The character specialist owns both.
- Hand contact in a speed vault lasts 180 ms at 4.9 m/s; the standard derives 240 ms.
- The hard landing is one fall and one way of getting up.
- There is no hand-over-hand along level pipes, no underbar, no climbing down into a hang from an edge, and no climbing of single drainpipes.
- Balance sway is untested with players. Scripts cross a 10 m long, 12 cm wide beam at a slow run.
- A late jump press at a sprint can still leave from up to a metre before the edge.
- The bot is a local planner. It does not find routes; use `src/sim/nav` for that.
- Gamepad handling is unit-tested, not tried with a real pad. Nobody has played this with a mouse yet: all judgement so far comes from scripts, bots and video.
