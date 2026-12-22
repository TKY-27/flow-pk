# Animation

Owner: animation lead. Code: `src/character/` except `assets/`, `src/scenes/anim.ts`, `src/scenes/anim-people.ts`, `tests/anim/`.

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
3. **Feet.** The next foothold is predicted with the simulation's own rule. The foot stays where it visibly came down, even if the simulation chose a spot beside it, provided there is real ground. A leg that has run out of length pushes off early instead of dragging.
4. **Hands** (`hand.ts`). A `Grip` reads the geometry: press, hook over an edge, or wrap a rod. Each finger joint closes until it touches the collision mesh. The elbow turns to where the wrist has the least to bend and twist.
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
| `node_modules/.bin/vitest run tests/anim` | regression test, 3 s |
| `tools/shot.mjs --scene anim --param place=slice --param bot=1` | the city under the real renderer |
| `tools/shot.mjs --scene anim-people --param show=gestures\|walk\|fall\|talk\|crowd` | people from outside |

A long-running dev server needs `FLOW_HARNESS_CACHE` set, or edits by other agents reload the page during a capture. Then restart it after your own edits.

## Measured, 2026-12-22

60 frames a second, `noor`. "Yards" are eight random gyms of 30 s driven by the bot, seeds 300 to 303 and 400 to 403.

| Quantity | Gym lanes | Yards | Gate |
|----------|-----------|-------|------|
| Foot slide while planted, median / 95 % / worst | 0.6 / 1.4 / 17 cm | 0.5 / 1.4 / 11 cm | 2 cm |
| Hand off its hold while the arm can reach it, 95 % | 2.9 cm (announced), 0.5 cm (sudden) | 0.5 cm | 2 cm |
| Time a simulated hold lies beyond a human arm | 20 % | 20 to 61 % | none |
| Foot in the picture late or gone while the simulation has it down | 22 % | about 34 % | none |
| Visible foot beside the simulated contact, median / 95 % | 7 / 24 cm | 12 to 14 / 47 cm | none |
| Cost per body in Node, median / 95 % | 0.013 / 0.05 ms | 0.013 / 0.07 ms | 2 ms for all |

- **Outliers.** Single steps still slide by 5 to 17 cm: shuffling in a deep crouch, and the last push of a roll or a mantle.
- **Late feet** are the price of not sliding. After an unforeseen foothold the leg takes 0.06 to 0.26 s to get there, and a leg that is out of length leaves early. In a steady run it is 5 % of the time.
- **Cost** has spikes while fingers close on a new hold. The 99.9 % value ran from 0.2 to 5 ms on a machine shared with other jobs, so it is not a reliable number.
- **Visibility.** At a sprint a hand is in view in 26 % of frames with the gaze 11 degrees down and 47 % at 20 degrees, never both. The footage has 22 %, looking further down through a wider lens, so the arms are still carried somewhat high. In a steady run at 4.2 m/s it is 6 % and 43 %.
- **Joint speeds.** In the lanes knees and shoulders stay under 5,700 degrees a second and hips under 6,600. Single ankles reach 10,000 for one frame when a foot lets go in a roll. A human ankle does not.
- **Not measured:** the cost inside the browser with matrices and skinning, and the share of frames on a real display.

## What still looks artificial

1. **Cloth does not move.** Sleeves and trousers follow the bones only. Close up this is the strongest tell in a still arm.
2. **Hard landing.** The simulation puts the hands beside the body and gives no feet while getting up, so the slap of the palms is out of view at a normal gaze, and the rise is a blend.
3. **Low running** out of a slide or a deep landing looks squat, because the simulation stays low for several steps.
4. **Holds on ladders, pipes and ledges switch in one tick.** The hand crosses in 0.06 to 0.26 s after the fact, so it is always slightly late.
5. **Vault legs** are shaped by hand. They read well from the side, but in first person knees and shoes show less than in the footage.
6. **Ragdoll** has no twist in the forearms and no hands that brace.
7. Lips use English spelling, not phonemes. Good enough at two metres, not in a close-up.

Not judged at all: hits by location in a real hunt, and wall kicks and vault kicks in first person. They need a hunt; a standing runner has no free foot, so `strike=wall-kick` in the test bed shows nothing.

Pictures: `docs/evidence/animation/`.

## Requests to other owners

| To | Need | Why |
|----|------|-----|
| movement | `Body.plan` should keep the earliest contact of a limb. Now a later one in the same manoeuvre overwrites it: `if (c.active \|\| (c.eta >= 0 && c.eta <= eta)) return;` | in a mantle the hands learn of the first hold 0.17 s too late |
| movement | `eta` for shimmy, ladder, pipe, cat leap, slide and falls | item 4 above |
| movement | plan the next foothold of a stride, and repeat free-fall landings every tick instead of every sixth | would make the prediction in `foresee` unnecessary |
| movement | hands within about 0.62 m of the shoulder joint; `BODY.arm` is 0.76 | the arm of the rig is 0.53 m to the wrist |
| movement | foot contacts in `down` while rising | item 2 above |
| characters | check LOD 1 to 3 of `warden` and `kenji`: legs were torn on 2026-12-22, 19:20 | seen in `anim-people` |
