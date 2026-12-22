# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| R-7 | S2 | render, city | Few true blacks outdoors. Small dark things are no longer lifted with their region, and props take all of their occlusion: L* p1 fell from 18 to 13 and from 17 to 9 where gaps and dark objects are in view, and stays at 20-25 on bare roofs, where nothing dark is. Photographs have 0.3-11.4. | `shot.mjs --scene city --random 20 --seed 1`, frames 04, 13 against 00, 17 | render; city: things on the roofs (G-8) | open |
| CV-1 | S2 | city, materials | The white city reads beige. Nearly every wall is warm limewash, and streaks run evenly along whole facades. Photographs show mostly clean walls with dirt under its cause. | `shot.mjs --scene city --random 20 --seed 1`, frames 01, 09, 13, 14 | city, materials | fixed in source (a8705de), awaits export: stains as decals by cause, whites by owner |
| CV-2 | S2 | city | Large roofs are emptier than real ones: few aerials, dishes, cables, chairs, tools or repairs, and no small rubbish. | `shot.mjs --scene city --random 20 --seed 1`, frames 00, 05, 16, 17 against rooftops/111, 115 | city | open |
| CV-3 | S2 | city, materials | Paving is a perfect grid: no lifted, cracked or replaced slab over 20 m. | `shot.mjs --scene city --random 20 --seed 1`, frames 03, 16, 17 | city, materials | open |
| CV-4 | S2 | city | Tree and pot leaves are large flat triangles. Leaf cards are ready to use. | `shot.mjs --scene city --random 20 --seed 1`, frames 14, 15 | city | fixed in `city/objects`, waits for export and a critic |
| CV-5 | S3 | city | The unfinished level (Obra 17) is one bare slab: no props, cables, dust piles or formwork. | `shot.mjs --scene city --random 20 --seed 1`, frame 18 | city | open |
| CV-6 | S3 | city | Window rows on the far blocks repeat without curtains, plants or open sashes. | `shot.mjs --scene city --random 20 --seed 1`, frames 09, 14 | city | open |
| CH-1 | S2 | characters | Faces within 1.5 m look like computer graphics: no light scattering in skin, eyes cannot turn, no teeth. | `--scene characters-world --views ines-face,kenji-face` | characters, render | open |
| CH-2 | S3 | characters | A few dark slivers of lining above the hem of Noor's jacket. | `--scene characters --param cast=noor --views noor-torso` | characters | open |
| CH-3 | S3 | characters | Shoulders stay square with hanging arms; no corrective shapes. | `--scene characters --param pose=stand --views ines-front` | characters | open |
| AU-1 | S2 | audio | Steps on hard ground (concrete, tile, sheet metal) can read as claps or stomps rather than shoes. Gravel is right. | `pipeline/audio/listen.sh concrete wood metal`; docs/audio.md, Evidence | audio | open |
| AU-2 | S2 | audio | Nobody has listened on headphones. Every judgement so far is measurement. | play `?scene=audio`, take `run` | producer | open |
| AU-3 | S3 | audio | Cloth, drone and tram bell measure further from recordings than recordings do from each other. | `cd pipeline && uv run python -m audio.check_world cloth drone tram` | audio | open |
| AU-4 | S3 | audio | No recordings were fetched for setfoam, flags or the score's instruments, so those rest on the physical models alone. | docs/audio.md, Evidence | audio | open |
| P-4 | S2 | pursuit | On Hard the pressure hardly ever lets go: a quiet spell in 3 of 18 bot runs. Easy has one in 14, Normal in 9 of 18. | `node tests/pursuit/presence.mjs --seeds 6 --difficulty hard` | pursuit | open, for the pacing pass on the full city |
| G-21 | S1 | city | The stair of Obra 17 winds round an open shaft without any rail. Under pressure bots cut the corner and fall five storeys; a person will too. Three of the four falls left on Normal are here. | stand-in course, `film.mjs --task normal,average,4`; `docs/evidence/pursuit/people/run-normal-average-4.jpg` | city: a guard of site timber | open |
| MV-6 | S2 | movement | Jump pressed half a second before a 0.6 m parapet with a 5 m gap behind it is sometimes lost: the runner steps onto the parapet, slows from 5.5 to 3.8 m/s and walks off. One of the four falls left on Normal. Seen with the controller of 4a7828b, not reproduced by `cross.mjs` alone. | stand-in, x 507, z -137, bot run `normal,novice,4` | movement | open |
| CN-2 | S2 | city, for cinema | Doors that move need their leaf as a separate prop, hinge at the origin, with an empty opening in mesh and collision: roof door of the annex, house door in Travessa das Amoras. | same, shots 3 and 8 | city | open |
| CN-3 | S2 | city, for cinema | Travessa das Amoras 14: a house door with doorbell, mat and step, and room for a camera 8 to 14 m away. | same, shot 3 | city | open |
| CN-4 | S2 | city, for cinema | Largo da Cisterna: a cafe front with tables, and a window or roof edge 8 to 12 m above that sees them. | same, shot 2 | city | open |
| CN-5 | S2 | city, for cinema | Avenida do Hospital seen north from the metro deck: a clear kerb lane of 350 m for the coaches. | same, shot 4 | city | open |
| AN-1 | S2 | animation | Cloth follows the bones only: sleeves and trousers do not swing or fold. | any first-person view with an arm at rest | animation, characters | open |
| AN-4 | S2 | characters | Coarser meshes of `warden` and `kenji` had torn trouser legs on 2026-12-22, 19:20. Check again after the rebuild. | `?scene=anim-people&show=walk&lod=1` | characters | open |
| G1-1 | S1 | city | The sea shows through the ground: two slits along Travessa do Tanoeiro, one along Beco da Roupa, and the floorless workshop behind its half-open shutter (Q14.4). Collision is closed. | `node tools/shot.mjs --scene city --cam 470.5,7.6,-214,0,-0.4`; `node tools/shot.mjs --scene city --cam 425.7,8.8,-290,3.1,0`; `docs/evidence/critique/g1-1-holes.jpg` | city | fixed in source (a8705de), awaits export: `city.holes`, 2 stray rays of 792,345 |
| G1-2 | S1 | city, props | Cars and scooters are placeholders: car glass uses `solar_glass`, the rear is open, lamps are body-coloured blocks, scooters are boxes on wheels. | `node tools/shot.mjs --scene city --cam 381.9,7.2,-206.2,0.1,-0.2,60`; `node tools/shot.mjs --scene city --cam 453.76,9.05,-328.2,-1.509,-0.18`; `docs/evidence/critique/g1-1-props.jpg` | city, props | fixed in `city/objects`, waits for the city's export and a critic |
| G1-3 | S1 | city, materials | Office walls and columns carry outdoor rain streaks. No indoor wear, switches, sockets or signs seen. Its darkness is R-6 and G-3. | `node tools/shot.mjs --scene city --cam 494,25.02,-300,-1.2,-0.05 --settle 400`; `docs/evidence/critique/g1-1-interior.jpg` | city, materials | fixed in source (91dc201), awaits export and bake |
| G1-7 | S2 | city | Four chilled-water pipes on the roof of Q16.1 turn down and stop on the membrane: no curb, collar, lagging or valve. | `node tools/shot.mjs --scene city --cam 510.156,35.612,-299.059,-0.242,-0.899`; `docs/evidence/critique/g1-1-dirt-services.jpg` | city | fixed in source (91dc201), awaits export: `fittings.close_ends` |
| G1-11 | S2 | city | Obra 17 from outside: rubbish chute sections do not nest and show open rims; debris netting is a few flat opaque sheets. Bare decks are CV-5. | `node tools/shot.mjs --scene city --cam 492.66,22.57,-194.03,0.878,0.07`; `docs/evidence/critique/g1-1-props.jpg` | city | fixed in source (d9967ed), awaits export: chute and netting by city props, work on every deck |
| G1-12 | S3 | city, tools | Plank texture runs across posts and bench slats; laundry hangs in rigid strips; 3 of 44 random viewpoints stand above the office ceiling. | `node tools/shot.mjs --scene city --cam 505,9.9,-329,1.8,0.08`; `--random 24 --seed 4711`, frames 04, 18; `--random 10 --seed 77`, frames 05, 06 | city | planks: cause fixed in `textures/core.py`; laundry rebuilt; the sampler is open |
| G2-1 | S1 | movement | Jump in front of a wall is often lost: at real walls of 1.7 to 2.6 m, 83 of 150 taps got nobody over within 3 s, 73 of 150 with jump held for 1 s. The move is put off ("later") and never made. | from 430.80, 24.00, -299.91, yaw 4.649, W and Shift, tap jump for 0.12 s at 1.30 s; `docs/evidence/critique/g2-1-ignored-press.jpg` | movement | open |
| G2-2 | S1 | movement | The hands take edges the body cannot climb from, and nothing says why: 91 of 355 hangs on real roof edges were still hanging after 3 s of W and three taps. The fuzz leaves hangs out of its stuck check. | from 434.65, 24.00, -300.36, yaw 4.811, W and Shift, tap at 1.20 s; cornice below a parapet at 427.18, 24.00, -285.56; `docs/evidence/critique/g2-1-cornice.jpg` | movement | open |
| G2-3 | S1 | movement, animation | A hard landing skids on flat palms: from 2.4 m they slide 3.1 m in 0.78 s, then the body stops dead and is helpless for 1.23 s. From 2.2 m it costs 0.33 s. Footage: palms planted for 130 to 200 ms, then running on. | from 435.2, 26.5, -286.4, yaw 3.1416, W and Shift for 3.8 s; `docs/evidence/critique/g2-1-landing.jpg` | movement and animation | open |
| G2-4 | S1 | movement, animation | Running into a wall or parapet has no weight: 4.7 to 0 m/s in one tick, no hands, the head moves on 5 cm, then a still picture. | from 430, 24, -289.5, yaw -1.5708, W and Shift, tap jump at 1.7 s, run on into the parapet | movement and animation | open |
| G2-5 | S1 | movement, animation | The camera jumps up to 34 cm in one tick, 9.2 jumps over 5 cm per 10 min with erratic input, and can end inside the runner's shirt. | replay `docs/evidence/critique/g2-1-camera-jump.json`, tick 276; `docs/evidence/critique/g2-1-camera-in-shirt.jpg` | movement and animation | open |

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
| 10 | G-10 | S2 | **They look like soldiers, and like each other.** Helmets, plate carriers and one face per kind. The bible wants courteous wardens and trained runners. | `open-roof.jpg` row 2, `stairwell.jpg` row 3. One GLB per kind for up to 9 people | characters |
| 11 | G-11 | S2 | **The runner has no body most of the time.** In about 30 sampled frames of a run hands appear in three, never while running; in flight both palms stand flat like a traffic officer's. | `run-seed2-a.jpg`, row 2, picture 4. The body engineer reports 17 to 24 % since 22:00, not yet judged in a run | body |
| 12 | G-12 | S3 | **The story crowds the run on the stand-in course.** 46 to 58 % of a 75-90 s run is speech, because the turn (36 s) and the silence (22 s) are the same length on any course. Causes that were real are fixed: the silence could start inside the turn, cut it off and restart itself; story lines skipped the silence rule; nothing enforced the one-fifth target. Now at most 12 s of speech in any minute outside the scenes, and 20 s of peace between the two (8 s close to the tower). By arithmetic a 12 min run stays under 23 % | `tools/play/headless.mjs --seeds 8 --lines`; measure again on the full course | integration, narrative |
| 13 | G-13 | S2 | **The mark of a hit floats in the picture** as a white splinter at a third of the way in, not at the edge, and says nothing about direction. | `stairwell.jpg`, row 1 picture 1, row 3 picture 4 | interface |
| 14 | G-14 | S2 | **The marker lies in buildings.** Below or beside the goal it jumps from edge to edge and points into walls; it never says "up". | `stairwell.jpg`: another edge in almost every picture, without leaving the stair | interface |
| 15 | G-15 | S2 | **The map is the brightest thing in a dark room**, takes almost a quarter of the picture height, and shows roofs while one stands in a stairwell. | `stairwell.jpg`, all pictures | interface |
| 16 | G-16 | S2 | **Dying is flat.** The picture stops on asphalt with the word "Fell". No body falls, no city goes on without you. | `failure` has no sequence yet; seed 2, `skip=66` | cinema |
| 17 | G-17 | S2 | **Far Alvar is a model kit.** Beyond the slice, houses are clean white boxes with equal windows; Torre Lusa is one pattern of dark and light squares. | `run-seed2-a.jpg`, rows 1 and 2; `random-41.jpg`, row 2 picture 3 | city (CV-6), materials |
| 18 | G-18 | S2 | **The first load is heavy.** Cold at 100 Mbit/s the title comes after 12.8 s and control after 18.5 s, with 81 MB loaded; the budget is 60 MB. 37 MB are far houses at their coarsest level. | `node tools/play/dist.mjs --measure` | city (coarse levels), integration |
| 19 | G-19 | S2 | **Prompts teach the wrong thing.** "Vault it" for a step onto a rim, over and over; "ease off" on a bridge. At first it also said "Vault it" at a parapet with a five-storey light well behind it; the prompt now looks at what lies beyond. Still wrong at rims, because the simulation offers a vault there. | `run-seed2-a.jpg`, rows 2 to 4 | integration, movement (`offer`) |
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
| HP-3 | S3 | props | Panes of a moving object are sorted as whole meshes, so two panes behind each other can blend in the wrong order. | look through both sliding doors from outside | render | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
| R-10 | render | 1d9b988 | lit pixels inside the moving shadow 9.6 % before, at most 1.2 % after; `tools/shadow-holes.mjs`, `docs/evidence/render/shadow-net-before-after.jpg`. The cause was the temporal resolve of 33602e1, not the shadow map |
| R-6 | render | 33602e1 | the meter opens as far as a camera's; median L* of the critic's office view 24 to 45, windows blown; `docs/evidence/render/camera-before-after.jpg` |
| R-8 | render | 0bc43fb | 60,000 copies in a world of 15 M stored triangles, GPU p95 at most 10.3 ms over six views; `docs/evidence/render/perf-second-pass.txt` |
| R-9 | render | 40baf2d | `optics.focus`, `optics.aperture`; `src/render/dof.test.ts` |
| R-2 | render | 1d9b988 | a blade's shadow leaves nothing behind on gravel at the view of the old row |
| R-4 | render | 4568fee | the teeth were texels of the reflection probe; mirrors now filter them with a cubic |
| R-5 | render | 0bc43fb, 40baf2d | coated glass dissolves; each shadow cascade always draws the same level |
| G1-6 | render | 1d9b988 | change from frame to frame on the critic's path 7.7 to 5.5 L*, broken wires gone; what is left is the pattern of the guard itself |
| G1-10 | render | 33602e1 | lit to shade 6.3, b* 1.8 to -7.7; floor under the slabs b* -6.6 |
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
| UI-1 | S2 | interface | The subtitle box covers the action prompt ("Take the gun") in the moment you are held and need to read it. | `docs/evidence/pursuit/people/hold-by-hand.jpg`, every frame | interface, integration | open |
| P-1 | pursuit | fa0613b, 3d47705 | hands end 44 % of runs on Hard and 11 % on Normal; hold tests in `pursuit.test.ts` |
| P-2 | pursuit | ecfe99e, 85dc4a0 | 0.9 instead of 2.3 turns per minute on the street of the test quarter, 40 % less time there |
| P-3 | pursuit | 85dc4a0 | the holder braces at a rim, the cable is let out; no fall within 1.5 s of a hold in 12 runs; `pursuit.test.ts` |
| AN-2 | movement | 825beed, fbdc759 | 8 of 84 holds in the lanes come without notice, were 66 of 95; hands 95 % within 0.9 cm |
| AN-3 | animation | 80138cf, 1b494cf | palms in the picture for half of a hard landing, 0 before; `docs/evidence/animation/verbs-before-after.jpg` |
