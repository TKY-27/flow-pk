# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| R-7 | S2 | render, city | Few true blacks outdoors. Small dark things are no longer lifted with their region, and props take all of their occlusion: L* p1 fell from 18 to 13 and from 17 to 9 where gaps and dark objects are in view, and stays at 20-25 on bare roofs, where nothing dark is. Photographs have 0.3-11.4. | `shot.mjs --scene city --random 20 --seed 1`, frames 04, 13 against 00, 17 | render; city: things on the roofs (G-8) | open |
| CV-6 | S3 | city | Window rows on the far blocks repeat without curtains, plants or open sashes. | `shot.mjs --scene city --random 20 --seed 1`, frames 09, 14 | city | open |
| CH-3 | S3 | characters | Shoulders stay square with hanging arms; no corrective shapes. | `--scene characters --param pose=stand --views ines-front` | characters | open |
| AU-2 | S2 | audio | Nobody has listened on headphones. Every judgement so far is measurement. | play `?scene=audio`, take `run` | producer | open |
| AU-3 | S3 | audio | The Kestrel measures slightly further from recordings than recordings do from each other. The tram bell is unjudged: the recordings found are mostly traffic. | `cd pipeline && uv run python -m audio.check_world drone tram` | audio | open |
| AU-4 | S3 | audio | Carpet steps are the least like recordings of all surfaces (0.50 against 0.81). | `python -m audio.check_ear carpet`, docs/audio.md | audio | open |
| AU-5 | S2 | audio | Whole runs were rendered but never studied: masking of speech, repetition, silences and interiors are unchecked, and earlier renders reached the limit of 40 voices (the count was then corrected, not re-measured). | `pipeline/audio/serve.sh; pipeline/audio/runs.sh bot:1:normal:average:ines` | audio | open |
| P-4 | S2 | pursuit | On Hard the pressure hardly ever lets go: a quiet spell in 3 of 18 bot runs. Easy has one in 14, Normal in 9 of 18. | `node tests/pursuit/presence.mjs --seeds 6 --difficulty hard` | pursuit | open, for the pacing pass on the full city |
| CV-11 | S3 | city | Two surfaces share one height in the south door of the stair core of Obra 17, 1.9 by 0.7 m on every floor. It flickered while the light was stale; with the light of 809850c nothing is seen from the view given here. The floor slab reaches 0.7 m into the core at the height of the stair landing. | camera 497.2,22.65,-224.8, yaw -0.54, pitch -0.7, fov 84 | city: let the landing in `q16.py` begin at `cy0 + 1.0`; changes the finest level and collision, so only with another export | open |
| CV-13 | S3 | city | Two escape stairs are steep: F4 of Q14.5 (47 degrees) and F1, Avenida da Linha 13 (32). Going down F1 the body takes the last 0.9 m as a drop; running down either, it may leave the treads. | `structures.tbl`, F1 and F4 | city: longer footprints; F4 has no room in its lane | open |
| CV-14 | S1 | city | 284 of 337 flights of stairs have a hole of one tread before their landing: escape stairs, viaduct, ferry, wave wall, lookouts, arches. | `uv run python -m city.routes`, `tests/test_stairs.py`: 347 of 347 in the new export; the game's body walks 42 of 43 stairs up and down | city | fixed in source, waits for the export of `build/world-next` |
| CV-15 | S1 | city | Both landing sites are shut: the helipad's safety net lies across its stair, the pilot station's stair stands in the wave wall, guards close the way out at the top. The viaduct's railing has no gate at any evacuation stair or platform. | walk up either stair | city | fixed in source, waits for the export of `build/world-next` |
| CV-16 | S1 | city | Three crossings out of the Annex quarter break: Q01.2 > E1, Q23.2 > Q23.4a, Q33.1g/1 > Q33.2. The pilot station has a single way up. | nine of nine trials each with `attempt` of `src/sim/nav/verify.ts` in the new export, and on both halves of the new ladder | city | fixed in source, waits for the export of `build/world-next` |
| CV-17 | S1 | city | Walls are missing where a house stands beside a lower terrace of its neighbour: 539 places, 1649 m. One looks through the hollow house at the sky, and whoever walks on falls out of the world. In the live city and in `build/world-next`. | `node tools/play/holes.mjs [--world build/world-next]` lists them; the widest: (353, 26.1, -596), (526, 25.7, -625), (717, 25.2, -428). Picture: `docs/evidence/city/open-party-walls.jpg` | city: `House.shell` counts neighbours roof by roof; closed openings are one surface (`Face.shut`); far zones keep caps, reveals and every wall (`Builder.hit`); parapet gaps are sawn straight; the car park Q05.1 has a ground floor; `edge.py` ends the map on all sides. Guarded by `tests/test_walls.py` and `holes.mjs` | fixed in source: `holes.mjs` finds 0 places in `build/world-next`. **Geometry final there, the map can be rebuilt**; light baked; waits for its map and the swap. With a map older than the export `holes.mjs` names places that are not there |
| CV-18 | S3 | city | The inner face of a long parapet runs from its own colour into near black towards one end, although nothing shades it. Seen in one of 40 views, so there will be more. | `shot.mjs --scene city --param world=/build/world-next --cam 966.073,26.073,-411.422,0.937,-0.312,74`, the parapet in the middle | city: probably vertex occlusion of an end that is buried in its neighbour (`geo/weather.py`), not checked; needs another export | open |
| G1-12 | S3 | city, tools | Plank texture runs across posts and bench slats; laundry hangs in rigid strips; 3 of 44 random viewpoints stand above the office ceiling. | `node tools/shot.mjs --scene city --cam 505,9.9,-329,1.8,0.08`; `--random 24 --seed 4711`, frames 04, 18; `--random 10 --seed 77`, frames 05, 06 | city | planks: cause fixed in `textures/core.py`; laundry rebuilt; the sampler is open |
| CV-7 | S2 | render | Closed shutters 37 to 42 m away show black scribbles while two levels dissolve into each other: slats and their flat stand-in lie 6 mm apart and shade each other. Same before and after the new levels. | camera 446.7,30,-316.4, yaw -0.05, pitch -0.12, fov 30; `docs/evidence/city/shutter-dissolve.png` | render | open |

G2 rows come from `docs/evidence/critique/g2-round1.md` (gate G2 rejected, commit 5e19a4d).
G1 rows come from `docs/evidence/critique/g1-round1.md` (gate G1 rejected, commit 58e8722). G1-4 and G1-5 there confirm CV-1, G1-8 confirms G-17, G1-9 confirms CV-4.

## What most breaks the illusion or the fun

Ranked by the integration lead from whole runs, 2026-12-22, 22:10. Course: a stand-in of 360 m between the old houses, Obra 17 and
the southern flats. Pictures: `docs/evidence/game/`. "Bots" is `node tools/play/headless.mjs --seeds 9 --difficulty hard,normal
--skill novice,average --jobs 3`, 36 runs.

| # | id | sev | what the player sees or feels | evidence | track |
|---|----|-----|-------------------------------|----------|-------|
| 1 | G-1 | S1 | **Nobody hunts you where you can see it.** The hunt lives in the radio and on the map. | Bots: a pursuer is in the picture within 60 m for 6 to 9 % of a run, within 15 m for 1 %, on Hard as on Normal. In `run-seed2-a/b.jpg` not one appears | pursuit **Answered 2026-12-23**: docs/pursuit.md, Measured |
| 2 | G-2 | S1 | **There is no journey yet.** The Annex, the hospital and the mole cannot be stood on, so a run lasts 80 to 105 s instead of 10 to 15 minutes. | 100 of 162 chunks lack collision; `course.json` says `planned: false`; the longest legs a runner can do on verified roofs are about 200 m | city, then navigation |
| 3 | G-3 | S1 | **Inside, one sees nothing.** The stair of Obra 17 and the office floor are close to black at two in the afternoon, for about 20 s of the runs watched. | `stairwell.jpg`; `--scene city --views office-floor` | render (R-6), city: openings, lamps |
| 4 | G-4 | S1 | **A fight cannot be read.** The camera ends up inside an officer's chest, two bodies share one stair, nothing tells who holds you or how to get loose. | `stairwell.jpg`, last row; hard, novice, seed 9, `skip=48` | pursuit (distance between bodies), body, people **Answered 2026-12-23**: `docs/evidence/pursuit/people/hold-by-hand.jpg` |
| 5 | G-5 | S1 | **The big gaps kill at random.** One run in four, now one in seven, ends in a fall, mostly in the same three lanes, also for the bot with the best timing. | Bots: 10 of 36 fell, 7 of them at x 440 to 444 or 488 to 500, z -180 to -192. With the movement of 22:05 it is 9 of 63. Experts also fall at x 509, z -182. nav.bin gives two of the three crossings a risk of 0.33 | movement, city (rims, G-6) **Answered 2026-12-23**: not the lanes. The way-follower pressed jump from a standstill on a parapet and stepped back with a jump. The 16 of 36 runs that fell became 1. What is left: G-21, MV-6 |
| 6 | G-6 | S1 | **Rims stop the flow.** Every flat roof has a parapet of 0.55 to 0.6 m, and bridges begin behind it: step up over the street, step down. | `#117 climb, rise 0.6` at x 491, z -183, and `#103` back down: two of the six crossings of the course exist only because of a rim. Of 60 rims tried in Node, 27 can be climbed safely. Played by hand: sprint and jump at the wall at x 439, z -154 end with the runner standing on it at 0 m/s, the next roof 5 m away and 1.8 m lower (`parapet-stop.jpg`) | city: gaps or steps at bridges; movement |
| 7 | G-7 | S1 | **Nobody speaks.** Every line is a subtitle over silence, and the story is told by voices. | `public/assets/voice` is empty; the game picks the voices up as soon as `lines.json` exists | voice build |
| 8 | G-8 | S2 | **The roofs are deserts.** 60 m of clean tiles or gravel with nothing to vault, hide behind or read. The bible forbids empty rooftops. | `run-seed2-a.jpg`, rows 1 to 3; `open-roof.jpg`, last two rows. Same finding as CV-2 | city |
| 9 | G-9 | S2 | **Officers look like statues.** One stands with his back to a runner who passes at 5 m; others stand on a roof and wait. | `open-roof.jpg`, row 3, picture 3, just after "Lost them at the edge" | pursuit **Answered 2026-12-23**: the picture took the gaze for a point, so all of them looked at the origin of the world. They also hear steps now, turn, reach and give way |
| 11 | G-11 | S2 | **The runner has no body most of the time.** In about 30 sampled frames of a run hands appear in three, never while running; in flight both palms stand flat like a traffic officer's. | `run-seed2-a.jpg`, row 2, picture 4. The body engineer reports 17 to 24 % since 22:00, not yet judged in a run | body |
| 12 | G-12 | S3 | **The story crowds the run on the stand-in course.** 46 to 58 % of a 75-90 s run is speech, because the turn (36 s) and the silence (22 s) are the same length on any course. Causes that were real are fixed: the silence could start inside the turn, cut it off and restart itself; story lines skipped the silence rule; nothing enforced the one-fifth target. Now at most 12 s of speech in any minute outside the scenes, and 20 s of peace between the two (8 s close to the tower). By arithmetic a 12 min run stays under 23 % | `tools/play/headless.mjs --seeds 8 --lines`; measure again on the full course | integration, narrative |
| 13 | G-13 | S2 | **The mark of a hit floats in the picture** as a white splinter at a third of the way in, not at the edge, and says nothing about direction. | `stairwell.jpg`, row 1 picture 1, row 3 picture 4 | interface |
| 14 | G-14 | S2 | **The marker lies in buildings.** Below or beside the goal it jumps from edge to edge and points into walls; it never says "up". | `stairwell.jpg`: another edge in almost every picture, without leaving the stair | interface |
| 15 | G-15 | S2 | **The map is the brightest thing in a dark room**, takes almost a quarter of the picture height, and shows roofs while one stands in a stairwell. | `stairwell.jpg`, all pictures | interface |
| 16 | G-16 | S2 | **Dying is flat.** The picture stops on asphalt with the word "Fell". No body falls, no city goes on without you. | `failure` has no sequence yet; seed 2, `skip=66` | cinema |
| 17 | G-17 | S2 | **Far Alvar is a model kit.** Beyond the slice, houses are clean white boxes with equal windows; Torre Lusa is one pattern of dark and light squares. | `run-seed2-a.jpg`, rows 1 and 2; `random-41.jpg`, row 2 picture 3 | city (CV-6), materials |
| 18 | G-18 | S2 | **The first load is heavy.** Cold at 100 Mbit/s the title comes after 12.8 s and control after 18.5 s, with 81 MB loaded; the budget is 60 MB. 37 MB are far houses at their coarsest level. | `node tools/play/dist.mjs --measure` | city (coarse levels), integration |
| 19 | G-19 | S2 | Fixed: a vault is taught from 0.7 m up and only where there is ground behind it, a prompt comes at most three times in all and never twice in 45 s. | `tests/game/game.test.ts`, "teaches a vault at a table" | closed |
| 20 | G-20 | S2 | **Nobody has heard it, nobody has played it.** Every judgement of sound, difficulty, comfort and fun comes from bots, meters and still pictures. | AU-2, and no human run is on record | producer |

About P-4: not reproduced on this course. On Hard the director's stress is above 0.9 for 14 to 17 % of a run, nobody knows of the
runner for 27 to 48 % of it, and the longest stretch without a pursuer who sees the runner has a median of 11 s for novices and
38 s for average bots. Runs of 100 s cannot settle it; the same table will, on the full course.
| AN-5 | S2 | animation | Knees and shoes are missing from the picture in precision landings, drops and most vaults; footage shows them. | `node tests/anim/compare.mjs precision,far-gap-drop,speed-vault` | movement and animation | open |
| AN-6 | S2 | animation | On rough ground the first steps after a landing come late: a foot is more than 5 cm off its place in 28 % of the time on the ground, and hips turn faster than a person's in 4 % of frames. | `node tests/anim/measure.mjs --bots 4 --from 300` | movement and animation | open |
| AN-7 | S3 | animation | No hands press at the lower corners at the end of a climb-up. Hands and arms leave the picture in hangs and swings. | `node tests/anim/compare.mjs climb-up,bar-swing` | movement and animation | open |
| AN-8 | S3 | animation | Looking back in a hang, or held by somebody in a narrow place, a sleeve fills up to a third of the picture. | `?scene=game`, lower into a hang and look away from the wall | movement and animation | open |
| HP-1 | S2 | props | The turning rotor throws no shadow on the roof or into the cabin. | `--scene hero --param only=gaivota --param rotor=1 --param up=3 --views gaivota-rear` | hero props, render | open |
| HP-2 | S3 | props | The cabin lining looks slightly mottled, like plaster, in even light. | `--scene hero --param only=gaivota --views gaivota-across` | hero props | open |
| HP-4 | S3 | animation, props | The web of the shooting hand goes a few millimetres through the tang of the pistol. | `node tools/play/arms.mjs --port 5188 --only gun`, `docs/evidence/game/hands-on-guns.jpg` | movement and animation | open |
| HP-3 | S3 | props | Panes of a moving object are sorted as whole meshes, so two panes behind each other can blend in the wrong order. | look through both sliding doors from outside | render | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
| AU-1 | audio | "hard ground is a tap and a scuff" | `check_shape`, `check_ear`: concrete 0.66 against 0.65 between real recordings, tile 0.62/0.57, wood 0.69/0.67, sheet metal 0.62/0.55, hand claps 0.29 to 0.42 |
| R-10 | render | 1d9b988 | lit pixels inside the moving shadow 9.6 % before, at most 1.2 % after; `tools/shadow-holes.mjs`, `docs/evidence/render/shadow-net-before-after.jpg`. The cause was the temporal resolve of 33602e1, not the shadow map |
| R-6 | render | 33602e1 | the meter opens as far as a camera's; median L* of the critic's office view 24 to 45, windows blown; `docs/evidence/render/camera-before-after.jpg` |
| R-8 | render | 0bc43fb | 60,000 copies in a world of 15 M stored triangles, GPU p95 at most 10.3 ms over six views; `docs/evidence/render/perf-second-pass.txt` |
| R-9 | render | 40baf2d | `optics.focus`, `optics.aperture`; `src/render/dof.test.ts` |
| R-2 | render | 1d9b988 | a blade's shadow leaves nothing behind on gravel at the view of the old row |
| R-4 | render | 4568fee | the teeth were texels of the reflection probe; mirrors now filter them with a cubic |
| R-5 | render | 0bc43fb, 40baf2d | coated glass dissolves; each shadow cascade always draws the same level |
| G1-6 | render | 1d9b988 | change from frame to frame on the critic's path 7.7 to 5.5 L*, broken wires gone; what is left is the pattern of the guard itself |
| G1-10 | render | 33602e1 | lit to shade 6.3, b* 1.8 to -7.7; floor under the slabs b* -6.6 |
| G2-1 | movement | c42fd1e, e0ecfa7 | taps before real walls of 1.7 to 2.6 m: 95 to 97 % get up on seeds 1, 2 and 5, was 37 % by the same sampler; `node tests/sim/answers.mjs`, `flow.test.ts` |
| G2-2 | movement | c42fd1e, e0ecfa7 | presses in hangs at any real edge: 4 to 9 of 350 lead nowhere, was 286 still hanging; fuzz reports a second without an answer, hangs included; `answers.mjs`, `flow.test.ts` |
| G2-3 | movement | c42fd1e, e0ecfa7 | palms planted 167 ms without sliding, upright and running on 0.6 s after a 2.4 m drop, no step in cost from 1.5 to 4.3 m; `node tests/sim/flow-run.mjs`, `flow.test.ts` |
| G2-4 | movement | c42fd1e | hands on the wall 0.2 s before the stop, 3 g instead of 57, a step back of 15 cm; `flow-run.mjs`, `flow.test.ts` |
| G2-5 | movement | c42fd1e | no camera step over 5 cm against the body in 3,500 s of erratic input, was 23 in 600 s on real roofs; `fuzz-run.mjs --city` |
| MV-6 | movement | 1c5a3ec | presses 0.3 to 0.6 s before a parapet with a gap behind it: 0.6 m high and 4 m of gap 95 of 96 across (was 90), 0.9 m high 86 of 96 (was 70), 1.05 m high 60 of 96 (was 5); what does not get across stops on the parapet and leaps from there with the next press. The cause was a wait for one more step, which then landed too close to rise. A 5 m gap stays a gamble: 55 of 96 |
| MV-7 | movement, nav | f527097 | `tests/sim/collision.test.ts`: 60,000 rays and balls in a closed room, on round and on random numbers, at corners, edges and along the planes of the tree: none gets out (of 30,000 rays on round numbers about 4500 did). Sweeps never had the fault. 1.5 us per ray down, 1.4 level, 3.0 over 60 m, as before. 60,000 random rays in the city: the same hits. 750 trials on proven ways: one ends differently |
| MV-1 | movement | e80a953 | bodies stop on narrow tops; nav build accepts the crossings again |
| M1 | movement | e80a953 | taps 400 to 30 ms before the edge: median take-off 5 to 9 cm from it, 90 % within 0.3 m, worst 0.42 m, no visible change of speed; `tops.test.ts` |
| M2 | movement | 03afa07 | tracked from video: pan 14 to 16, roll 18 to 20 deg/s, sway 5.7 to 6.6 cm; docs/movement.md, Head |
| M3 | movement | 03afa07 | gym lanes underbar, lower, pipe, level-pipe, back-fall in `player.test.ts` |
| MV-2 | movement | 3649b45 | `details.test.ts`, never stuck |
| MV-3 | movement | 4248f71 | `details.test.ts`; the original `cross.mjs` repro now gets up and arrives |
| CN-1 | city | 4a33d75 | walk from the drawer to the roof in `city.routes`: 34.44 of 34.44 m, head room 2.10 m; `city.clay --inside --only q01_1,q01_1_in,q01_3`. In the source, not yet in `public/assets/world` |
| CN-6 | city | 4a33d75 | `places`, `doors` and `layout` in world.json, `Builder.fact`. In the source, not yet in `public/assets/world` |
| CI-1 | city | this commit | 3.03 m clear under the first deck along the whole lane; 16 of 16 moves. In the source, not yet in `public/assets/world` |
| MV-4 | movement | 959bbeb | tap 0.5 s before the edge: worst take-off 0.50 m from it, was 3.48; `node tests/sim/measure.mjs`, takeOffs |
| MV-5 | movement | 825beed | palms down 167 ms after the feet for 165 to 200 ms; `details.test.ts` |
| P-1 | pursuit | fa0613b, 3d47705 | hands end 44 % of runs on Hard and 11 % on Normal; hold tests in `pursuit.test.ts` |
| P-2 | pursuit | ecfe99e, 85dc4a0 | 0.9 instead of 2.3 turns per minute on the street of the test quarter, 40 % less time there |
| P-3 | pursuit | 85dc4a0 | the holder braces at a rim, the cable is let out; no fall within 1.5 s of a hold in 12 runs; `pursuit.test.ts` |
| AN-2 | movement | 825beed, fbdc759 | 8 of 84 holds in the lanes come without notice, were 66 of 95; hands 95 % within 0.9 cm |
| AN-3 | animation | 80138cf, 1b494cf | palms in the picture for half of a hard landing, 0 before; `docs/evidence/animation/verbs-before-after.jpg` |
| UI-1 | interface | this commit | prompt and subtitle are both measured from the bottom in one unit; clean at 1280x720, 1512x860, 1920x1080 in English and Japanese, at the largest subtitle size too |
| CH-1 | characters | 0f3a41d | faces with scattered light, eyes that turn, teeth; `docs/evidence/characters/faces-after.jpg` |
| CH-2 | characters | 0f3a41d | lining removed by what it can see of the outside; `docs/evidence/characters/run-after.jpg` |
| AN-1 | characters | d326ec9 | sleeves, trousers and hems fold and swing; `docs/evidence/characters/clothes-after.jpg` |
| G-10 | characters | 0f3a41d | four wardens and four interceptors, one helmet among them; `docs/evidence/characters/people-after.jpg` |
| AN-4 | characters | d326ec9 | far levels drop small parts instead of tearing large ones |
| CN-2 to CN-5 | city | 4a33d75, in public/assets/world | both doors move, the cafe, the house door and the line of coaches are filmed: `docs/evidence/cinema/intro.jpg` |
| CV-1 | city | in public/assets/world, 2026-12-23 | stains as decals by cause, whites by owner: 20 random views, seed 31337 |
| CV-2 | city | in public/assets/world, 2026-12-23 | `city/roof_life.py`: no empty circle over 6 m in the slice; seed 31337 |
| CV-4 | city | in public/assets/world, 2026-12-23 | `city/objects`, leaf cards |
| CV-5 | city | in public/assets/world, 2026-12-23 | `q16.site_work` on every deck |
| G1-1 | city | in public/assets/world, 2026-12-23 | `city.holes`: 2 stray rays of 792,345 |
| G1-2 | city | in public/assets/world, 2026-12-23 | `city/objects/cars.py` |
| G1-3 | city | in public/assets/world, 2026-12-23 | `marks.wear_room`, `fittings.fit_out`; darkness was R-6 |
| G1-7 | city | in public/assets/world, 2026-12-23 | `fittings.close_ends`, a hood over the riser of Q16.1 |
| G1-11 | city | in public/assets/world, 2026-12-23 | chute and netting by city props, work on every deck |
| CV-3 | city | e17ee17 | replaced, cracked and weedy slabs as decals on the paving grid, `marks.old_slabs`, `tests/test_marks.py` |
| CV-8 | city | e17ee17 | no pipes without a machine, `kit.Face.condenser` |
| CV-9 | city | e17ee17 | `city.routes`: 91 of 91 planned moves work as built, 14 spoilt ones are out of the plan (`traverse.SPOILT`) |
| CV-10 | city | e17ee17 | `city.flow`: longest stretch 28.5 m; four places of 26 to 28.5 m remain (Q21.2d, C3, G1, C2); new ferry deck |
| G-21 | city | e17ee17 | guard of site timber on both sides of the stair; one open point of 189 is left, the entrance at ground level |
| CV-12 | city | 3b9edc5 | the disc on the wheelhouse roof is the open lid of a round deck hatch with the same collision; the dish hangs on the mast |
