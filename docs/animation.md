# Animation

Owner: the same as movement (`docs/movement.md`) since 2026-12-22, evening. Code: `src/character/` except `assets/`, `src/scenes/anim.ts`, `src/scenes/anim-people.ts`, `tests/anim/`.

Every motion is computed. There are no clips and no motion capture. The simulation says where hands and feet are; this code decides how a body gets there.

## Use it

```ts
const cast = new CastLoader(app.renderer);
const me = await Actor.create(cast, 'noor', world, { firstPerson: true });
flow.dynamic.add(me.group);

// every displayed frame, after the simulation has stepped
me.runner(hunt.runner, dt);                // gun, holds, wounds; leave it out without a hunt
me.update(before, after, alpha, dt);       // two consecutive PlayerSnapshots
me.camera(app.camera);
input.yaw = me.lookYaw;                    // where the neck stops, so the mouse does not run ahead

const warden = await Actor.create(cast, 'warden', world, { seed: unit.id });
warden.unit(unitBefore, unitAfter, alpha, dt, app.camera.position);
```

| Call | For |
|------|-----|
| `bystander(snapshot, dt, eye, gaze)` | civilians and crew: a scripted `Player`, or a constant snapshot. Seated people work too: eye at sitting height, feet as contacts |
| `hit(part, impulse)`, `fire()`, `strike(kind, at)` | events of the hunt. Units flinch and fire from their snapshot by themselves |
| `speak(words, elapsed)`, `hush()` | lips from the `words` of `lines.json` |
| `hold(kind)`, `muzzle()` | weapon in the right hand; place for flashes |
| `motion.work` | hook for cinematics: fill the task of a hand after the movement has placed it |
| `motion.bias` | extra lean, twist, height and kneeling |
| `shown = null` | before a pooled body is reused for somebody else |

`seed` picks a gait: arm swing, stance width, toe angle, lean, hip sway, lag. The first-person body is scaled to the runner of the simulation (eyes at 1.66 m). Everybody else keeps their own height.

## How it works

1. **Two targets per limb.** The *free* target (`poses.ts`) moves with the trunk: gait curves, or the shape a body takes in the air or over a wall. The *bound* target is fixed to the world where the simulation touches or will touch. Time to contact blends them. When a hold ends or appears without notice, the difference is carried over together with its speed, so nothing jumps and a hand trails off a wall.
2. **The trunk hangs from the eyes.** Camera, chest, legs and shadow therefore belong to one body. Reaching for something slightly too far turns the chest.
3. **Feet.** The simulation announces the next foothold while the other leg still carries. The curve of the swing leads the foot there; when a step comes sooner than a swing takes, the announced time does. The foot stays where it visibly came down, even if the simulation chose a spot beside it in the last moment, provided there is real ground. A leg that has run out of length pushes off early instead of dragging.
4. **Hands** (`hand.ts`). A `Grip` reads the geometry: press, hook over an edge, or wrap a rod. Each finger joint closes until it touches the collision mesh. The elbow turns to where the wrist has the least to bend and twist. From one hold to the next a hand goes straight, not through its free pose. A hand that pressed on an edge turns into a hook when the body goes below it.
5. **Acting** (`acting.ts`) lays aim, reload, radio, blows, wounds and holds over the movement. **Limp** (`limp.ts`) fits the skeleton to the ragdoll and leads back through a crouch with hands on the ground. **Face** (`face.ts`) blinks, looks, breathes and speaks.

| File | Holds |
|------|-------|
| `motion.ts` | the engine: trunk, legs, arms, blending |
| `poses.ts` | all free poses and gait curves, and `person(seed)` |
| `hand.ts` | hand shapes, grips, finger solver |
| `rig.ts`, `math.ts` | skeleton without a renderer; followers, carries, springs |
| `actor.ts` | the API, camera, level of detail |
| `props.ts` | handgun, baton, rifle, foam launcher, built in code |

`rig`, `math`, `hand`, `poses`, `motion`, `acting`, `limp` and `face` run in Node.

## Look at it and measure it

| Command | Shows |
|---------|-------|
| `node tests/anim/review.mjs kong,slide [--port N]` | one sheet per situation: from the side, and through the eyes |
| `node tests/anim/measure.mjs all` | foot slide, hand error, jerks, joint speeds, visibility, cost |
| `node tests/anim/measure.mjs --bots 4 --from 300 --seconds 30` | the same in random yards; look at the worst entries |
| `node tests/anim/view.mjs all [--gaze -10]` | how often hands and shoes are in the picture per verb, through the lens of the game. `kong --line` prints it moment by moment. Milliseconds, no browser |
| `node tests/anim/compare.mjs kong,mantle --port N` | real footage above the game at the same phase, into `build/one/compare/`. Never commit those: the footage is not ours |
| `node_modules/.bin/vitest run tests/anim` | regression test, 3 s |
| `tools/shot.mjs --scene anim --param place=slice --param bot=1` | the city under the real renderer |
| `tools/shot.mjs --scene anim-people --param show=gestures\|walk\|fall\|talk\|crowd` | people from outside |

A long-running dev server needs `FLOW_HARNESS_CACHE` set, or edits by other agents reload the page during a capture. Then restart it after your own edits.

## Hands for the player's eyes

`motion.carried` 0..1 lifts free arms into the picture (`carryArm`, `carryAirArm` in `poses.ts`). The game sets it to 1 in first person and 0 from behind and in films. Holds ignore it. Share of frames with a hand in the picture at a level gaze, `node tests/anim/view.mjs all --gaze 0`, 2026-12-24: run 68 %, sprint 65 %, jump 53 %, drop 52 %, fall 23 %. In a hang, a swing and on a zipline the hands are still above the picture (AN-7).

## Measured, 2026-12-22, night

60 frames a second, `noor`. "Yards" are eight random gyms of 30 s driven by the bot, seeds 300 to 303 and 400 to 403. "Before" is commit ae92164 put through the same instruments.

| Quantity | Lanes before | Lanes now | Yards before | Yards now | Gate |
|----------|------|------|------|------|------|
| Foot slide while planted, 95 % / worst, cm | 1.3 / 5.8 | 1.4 / 5.5 | 1.4 / 15.9 | 1.7 / 9.7 | 2 |
| Hand off its hold while the arm can reach it, 95 %, cm | 2.9 | 0.9 | 0.5 | 0.7 to 6.3 | 2 |
| Time a hold lies beyond a human arm | 20 % | 12 % | 45 to 61 % | 26 to 32 % | none |
| Holds and hops that come without notice | 66 of 95 | 8 of 84 | 67 of 101 | 27 of 92 | none |
| Foot more than 5 cm off its place, or gone, while the simulation has it down | 18.8 % | 13.8 % | 29 to 32 % | 28 % | none |
| Joints faster than a trained person's, share of frames: hip, knee, ankle | 1.9, 1.9, 1.4 | 1.5, 2.1, 0.7 | 3.3, 2.0, 2.3 | 4.1, 2.3, 1.2 | none |
| Fastest single joint, degrees a second | 10,150 | 5,900 | 10,500 | 5,900 | none |
| Visible foot beside the simulated contact, median / 95 %, cm | 6.5 / 24 | 3.5 / 25 | 10 to 12 / 45 | 3 / 34 | none |

- **Slide and hands miss the gate in the tail.** One yard set has two holds 6 to 7 cm off. Where a body is let down from an edge the hands turn over for 0.18 s and are up to 18 cm off meanwhile.
- **Late feet:** 6 % of the time in the lanes the foot is still within 10 cm, mostly in the first 50 ms. The rest are first steps after landings, holds and footholds nobody could foresee.
- **Hips and knees** are still too fast in 2 to 5 % of frames, mostly when a step on rough ground comes early.
- **Cost** in Node: median 0.02 ms per body. Not measured in the browser.

Hands in the picture, share of frames at a gaze of 10 degrees down, through the game's lens (104 degrees, barrelled), at least 5 % inside the edge:

| Verb | Before | Now | | Verb | Before | Now |
|------|------|------|---|------|------|------|
| run | 1 | 25 | | cat leap | 56 | 45 |
| sprint | 6 | 28 | | climb-up | 6 | 20 |
| kong | 11 | 31 | | mantle | 37 | 51 |
| speed vault | 0 | 24 | | wall climb | 47 | 53 |
| dash vault | 0 | 23 | | lower | 1 | 35 |
| lazy vault | 0 | 20 | | corner | 0 | 52 |
| hard landing | 0 | 51 | | hand over hand | 0 | 30 |
| landing | 6 | 21 | | balance | 0 | 78 |
| roll | 3 | 43 | | hang, shimmy, swing, zipline | 0 | 0 |
| jump | 45 | 37 | | wall kick | 26 | 9 |

The measure counts brief passes: in the running game a sheet of twelve sprint frames often shows a hand in one or two.

**Last pass, 2026-12-23** (lanes, same instruments): foot slide 95 % / worst 1.3 / 7.9 cm, holds 95 % within 1.0 cm, 2 of 83 over 2 cm, worst 4.4 (lowering over an edge, was 18.3). New in the picture, `docs/evidence/animation/last-pass.jpg`, two rows each: a landing from 2.4 m, running into a wall, a tap before a wall under a projecting roof, a hang and up.

- In a deep landing both palms are in view for 0.35 s before they strike and 0.08 s after, because the eyes go down earlier and further.
- Hands go up against a wall and the chest follows (`brace.ts`).
- A finished roll or climb holds its last pose until the first step. Before, its arms swung up through the view a second time.
- After a wall run the free arm settles about twice as fast. Set by calculation, not looked at in pictures.

## Beside real footage

Judged at the same phase around the first contact. Ranked by how much the difference still betrays the game, worst first. Pictures: `docs/evidence/animation/verbs-before-after.jpg` (red line above the row before today), `docs/evidence/animation/play-vault-lane-roll.jpg` (real city).

| Verb | Against | What still differs |
|------|------|------|
| swing, zipline, hang | no footage in first person | The arms leave the picture as soon as the hands hold. Real swings show the legs coming up |
| climb-up | LUjR 29.1 s | The wall, the edge and the top pass in the right order. Real hands reappear at the lower corners and press; ours stay behind the eyes. Ours takes 1 s, the real one 1.5 to 2 s |
| speed vault | LUjR 22.3 s, a turn vault | The hand is down in view, then the head has passed it after 40 ms. Real knees and shoes sweep the picture, ours show one shoe |
| kong | z8Gx 67.9 s | Reach and touch agree within a frame. Real palms stay in view 100 ms and more because the runner is slower; ours 50 ms. The real gaze goes about 10 degrees deeper |
| deep drop | LUjR 57.8 s | Palms go down at the right moment at the lower edge. The real ones land in the middle of the frame, with shoes seen before |
| precision | LUjR 73.6 s | Arms agree. Real knees and shoes fill the lower third at the landing, ours are missing |
| slide | no footage in first person | One hand is held stiffly in front. Shins without shoes |
| wall climb | LUjR 100 s | Both hands reach together; the real ones go one after the other |
| running | LUjR 38.6 and 44.3 s | Rhythm and height agree. Real hands come from the sides and show the wrist |
| lazy vault, dash vault, underbar, ladder, wall run | no footage in first person | Read well, unproven |
| cat leap, mantle, pipe | LUjR 28.4 and 37.7 s, dtQ5 99 s | Agree within a frame or two |
| hard landing, roll, balance | LUjR 96.3, 49.7 and 76.6 s | Closest of all. In the roll real knees stay longer in view |

## What still looks artificial

1. **Cloth does not move.** Sleeves and trousers follow the bones only. Close up this is the strongest tell in a still arm.
2. **Shoes and knees** are missing in precision landings, drops and most vaults.
3. **The first steps** after a landing on rough ground: feet arrive late, hips turn too fast.
4. **A shoulder close to the lens:** looking back in a hang, or with somebody holding on, a sleeve fills up to a third of the picture.
5. **In the middle of a roll** the runner's own clothes fill most of the picture for about 0.1 s. Footage shows knees there.
6. **Ragdoll** has no twist in the forearms and no hands that brace.
7. Lips use English spelling, not phonemes. Good enough at two metres, not in a close-up.

Not judged at all: hits by location in a real hunt, and wall kicks and vault kicks in first person. They need a hunt; a standing runner has no free foot, so `strike=wall-kick` in the test bed shows nothing.

Pictures: `docs/evidence/animation/`.

## Requests to other owners

| To | Need | Why |
|----|------|-----|
| characters | check LOD 1 to 3 of `warden` and `kenji`: legs were torn on 2026-12-22, 19:20 | seen in `anim-people` |
| render | the runner's own shadow shows a pattern like a net on sunlit ground | `docs/evidence/animation/play-vault-lane-roll.jpg`, frames 9 to 11 |
| pursuit, integration | rebuild `nav.bin` with the present controller | vaults, drops, edges and shimmying changed |
| anybody with a head camera | first-person takes of slide, underbar, swing, ladder, dash and lazy vault | no footage to judge them by |
