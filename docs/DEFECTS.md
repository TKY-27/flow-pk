# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| R-10 | S1 | render | The runner's own shadow is covered with a net of thin bright lines whenever you look down. | `?scene=game`, look down on a sunlit gravel roof; `docs/evidence/animation/play-vault-lane-roll.jpg`, frames 9 to 11 | render | open |
| R-6 | S2 | render | Interiors sit about a stop under what a camera would choose; the dark carpet loses its texture. | `shot.mjs --scene city --random 20 --seed 1`, frames 10, 18 | render | open |
| R-7 | S2 | render | Few true blacks outdoors: L* p1 is 17-19, photographs 0.3-11.4. Lit whites, sky and chroma are in range. | `shot.mjs --scene city --random 20 --seed 1`, frames 04, 13 with `tools/reference/compare.py` | render | open |
| R-8 | S2 | render | Props are copied into the vertex pools. About 12,000 instances is the practical limit, 65,536 parts the hard one. Needs GPU instancing. | docs/render.md, Props | render | open |
| R-9 | S3 | render | No depth of field; cinema has asked for it. | `optics.focus`, `optics.aperture` do not exist | render | open |
| CV-1 | S2 | city, materials | The white city reads beige. Nearly every wall is warm limewash, and streaks run evenly along whole facades. Photographs show mostly clean walls with dirt under its cause. | `shot.mjs --scene city --random 20 --seed 1`, frames 01, 09, 13, 14 | city, materials | fixed in source (a8705de), awaits export: stains as decals by cause, whites by owner |
| CV-2 | S2 | city | Large roofs are emptier than real ones: few aerials, dishes, cables, chairs, tools or repairs, and no small rubbish. | `shot.mjs --scene city --random 20 --seed 1`, frames 00, 05, 16, 17 against rooftops/111, 115 | city | open |
| CV-3 | S2 | city, materials | Paving is a perfect grid: no lifted, cracked or replaced slab over 20 m. | `shot.mjs --scene city --random 20 --seed 1`, frames 03, 16, 17 | city, materials | open |
| CV-4 | S2 | city | Tree and pot leaves are large flat triangles. Leaf cards are ready to use. | `shot.mjs --scene city --random 20 --seed 1`, frames 14, 15 | city | open |
| CV-5 | S3 | city | The unfinished level (Obra 17) is one bare slab: no props, cables, dust piles or formwork. | `shot.mjs --scene city --random 20 --seed 1`, frame 18 | city | open |
| CV-6 | S3 | city | Window rows on the far blocks repeat without curtains, plants or open sashes. | `shot.mjs --scene city --random 20 --seed 1`, frames 09, 14 | city | open |
| R-2 | S2 | render | In a still view, a fast shadow on gravel leaves a few dark specks for some frames. | `--scene render-block --param props=1 --file` with pos 408.6,19.62,-264.2 yaw -0.6 | render | open |
| R-4 | S3 | render | Reflected edges in the curtain wall show fine serration where screen-space hits meet the probe. | `--scene render-block --views glass` | render | open |
| R-5 | S3 | render | Coated glass and shadows switch LOD without a dissolve. | move along a facade past an LOD distance | render | open |
| CH-1 | S2 | characters | Faces within 1.5 m look like computer graphics: no light scattering in skin, eyes cannot turn, no teeth. | `--scene characters-world --views ines-face,kenji-face` | characters, render | open |
| CH-2 | S3 | characters | A few dark slivers of lining above the hem of Noor's jacket. | `--scene characters --param cast=noor --views noor-torso` | characters | open |
| CH-3 | S3 | characters | Shoulders stay square with hanging arms; no corrective shapes. | `--scene characters --param pose=stand --views ines-front` | characters | open |
| AU-1 | S2 | audio | Steps on hard ground (concrete, tile, sheet metal) can read as claps or stomps rather than shoes. Gravel is right. | `pipeline/audio/listen.sh concrete wood metal`; docs/audio.md, Evidence | audio | open |
| AU-2 | S2 | audio | Nobody has listened on headphones. Every judgement so far is measurement. | play `?scene=audio`, take `run` | producer | open |
| AU-3 | S3 | audio | Cloth, drone and tram bell measure further from recordings than recordings do from each other. | `cd pipeline && uv run python -m audio.check_world cloth drone tram` | audio | open |
| AU-4 | S3 | audio | No recordings were fetched for setfoam, flags or the score's instruments, so those rest on the physical models alone. | docs/audio.md, Evidence | audio | open |
| P-1 | S2 | pursuit | Hands on the runner hardly ever end a run (1 of 90). Being caught is a threat without teeth. | `node tests/pursuit/matrix.mjs --seeds 10` | pursuit | open |
| P-2 | S2 | pursuit | Wardens in the street run back and forth below a runner on the roofs. | `node tests/pursuit/replay.mjs --seed 2 --skill expert`, blue lines | pursuit | open |
| P-3 | S3 | pursuit | A runner held or tethered at a roof edge can be dragged over it. | `node tests/pursuit/replay.mjs --seed 5 --difficulty hard --skill average` | pursuit | open |
| P-4 | S2 | pursuit | On Hard the pressure reaches its maximum after about a minute and never lets up. There is no quiet, so nothing stands out. | `docs/evidence/pursuit/replay-hard-seed7.png`, orange line and phase band | pursuit | open, for the pacing pass on the full city |
| CN-2 | S2 | city, for cinema | Doors that move need their leaf as a separate prop, hinge at the origin, with an empty opening in mesh and collision: roof door of the annex, house door in Travessa das Amoras. | same, shots 3 and 8 | city | open |
| CN-3 | S2 | city, for cinema | Travessa das Amoras 14: a house door with doorbell, mat and step, and room for a camera 8 to 14 m away. | same, shot 3 | city | open |
| CN-4 | S2 | city, for cinema | Largo da Cisterna: a cafe front with tables, and a window or roof edge 8 to 12 m above that sees them. | same, shot 2 | city | open |
| CN-5 | S2 | city, for cinema | Avenida do Hospital seen north from the metro deck: a clear kerb lane of 350 m for the coaches. | same, shot 4 | city | open |
| AN-1 | S2 | animation | Cloth follows the bones only: sleeves and trousers do not swing or fold. | any first-person view with an arm at rest | animation, characters | open |
| AN-4 | S2 | characters | Coarser meshes of `warden` and `kenji` had torn trouser legs on 2026-12-22, 19:20. Check again after the rebuild. | `?scene=anim-people&show=walk&lod=1` | characters | open |
| G1-1 | S1 | city | The sea shows through the ground: two slits along Travessa do Tanoeiro, one along Beco da Roupa, and the floorless workshop behind its half-open shutter (Q14.4). Collision is closed. | `node tools/shot.mjs --scene city --cam 470.5,7.6,-214,0,-0.4`; `node tools/shot.mjs --scene city --cam 425.7,8.8,-290,3.1,0`; `docs/evidence/critique/g1-1-holes.jpg` | city | fixed in source (a8705de), awaits export: `city.holes`, 2 stray rays of 792,345 |
| G1-2 | S1 | city, props | Cars and scooters are placeholders: car glass uses `solar_glass`, the rear is open, lamps are body-coloured blocks, scooters are boxes on wheels. | `node tools/shot.mjs --scene city --cam 381.9,7.2,-206.2,0.1,-0.2,60`; `node tools/shot.mjs --scene city --cam 453.76,9.05,-328.2,-1.509,-0.18`; `docs/evidence/critique/g1-1-props.jpg` | city, props | open |
| G1-3 | S1 | city, materials | Office walls and columns carry outdoor rain streaks. No indoor wear, switches, sockets or signs seen. Its darkness is R-6 and G-3. | `node tools/shot.mjs --scene city --cam 494,25.02,-300,-1.2,-0.05 --settle 400`; `docs/evidence/critique/g1-1-interior.jpg` | city, materials | fixed in source (91dc201), awaits export and bake |
| G1-6 | S2 | render, city | Condenser fan guards break into dots that change every frame at about 7 m from a moving camera. | move `--cam` from 446.7,27.97,-309,0,-0.08 to z -314 in 45 frames; `docs/evidence/critique/g1-1-shimmer.jpg` | render, city | open |
| G1-7 | S2 | city | Four chilled-water pipes on the roof of Q16.1 turn down and stop on the membrane: no curb, collar, lagging or valve. | `node tools/shot.mjs --scene city --cam 510.156,35.612,-299.059,-0.242,-0.899`; `docs/evidence/critique/g1-1-dirt-services.jpg` | city | fixed in source (91dc201), awaits export: `fittings.close_ends` |
| G1-10 | S2 | render | Open shade on white roofs is too dark and blue: lit to shade 8.0, b* 4 to -11 (standard 3.3-6.5, shift up to -12). The floor under the slabs of Obra 17 glows blue, b* -16. | `node tools/shot.mjs --scene city --random 24 --seed 4711 --size 1600x900`, frames 10, 00 | render | open |
| G1-11 | S2 | city | Obra 17 from outside: rubbish chute sections do not nest and show open rims; debris netting is a few flat opaque sheets. Bare decks are CV-5. | `node tools/shot.mjs --scene city --cam 492.66,22.57,-194.03,0.878,0.07`; `docs/evidence/critique/g1-1-props.jpg` | city | fixed in source (d9967ed), awaits export: chute and netting by city props, work on every deck |
| G1-12 | S3 | city, tools | Plank texture runs across posts and bench slats; laundry hangs in rigid strips; 3 of 44 random viewpoints stand above the office ceiling. | `node tools/shot.mjs --scene city --cam 505,9.9,-329,1.8,0.08`; `--random 24 --seed 4711`, frames 04, 18; `--random 10 --seed 77`, frames 05, 06 | city | open |

G1 rows come from `docs/evidence/critique/g1-round1.md` (gate G1 rejected, commit 58e8722). G1-4 and G1-5 there confirm CV-1, G1-8 confirms G-17, G1-9 confirms CV-4.

## What most breaks the illusion or the fun

Ranked by the integration lead from whole runs, 2026-12-22, 22:10. Course: a stand-in of 360 m between the old houses, Obra 17 and
the southern flats. Pictures: `docs/evidence/game/`. "Bots" is `node tools/play/headless.mjs --seeds 9 --difficulty hard,normal
--skill novice,average --jobs 3`, 36 runs.

| # | id | sev | what the player sees or feels | evidence | track |
|---|----|-----|-------------------------------|----------|-------|
| 1 | G-1 | S1 | **Nobody hunts you where you can see it.** The hunt lives in the radio and on the map. | Bots: a pursuer is in the picture within 60 m for 6 to 9 % of a run, within 15 m for 1 %, on Hard as on Normal. In `run-seed2-a/b.jpg` not one appears | pursuit |
| 2 | G-2 | S1 | **There is no journey yet.** The Annex, the hospital and the mole cannot be stood on, so a run lasts 80 to 105 s instead of 10 to 15 minutes. | 100 of 162 chunks lack collision; `course.json` says `planned: false`; the longest legs a runner can do on verified roofs are about 200 m | city, then navigation |
| 3 | G-3 | S1 | **Inside, one sees nothing.** The stair of Obra 17 and the office floor are close to black at two in the afternoon, for about 20 s of the runs watched. | `stairwell.jpg`; `--scene city --views office-floor` | render (R-6), city: openings, lamps |
| 4 | G-4 | S1 | **A fight cannot be read.** The camera ends up inside an officer's chest, two bodies share one stair, nothing tells who holds you or how to get loose. | `stairwell.jpg`, last row; hard, novice, seed 9, `skip=48` | pursuit (distance between bodies), body, people |
| 5 | G-5 | S1 | **The big gaps kill at random.** One run in four, now one in seven, ends in a fall, mostly in the same three lanes, also for the bot with the best timing. | Bots: 10 of 36 fell, 7 of them at x 440 to 444 or 488 to 500, z -180 to -192. With the movement of 22:05 it is 9 of 63. Experts also fall at x 509, z -182. nav.bin gives two of the three crossings a risk of 0.33 | movement, city (rims, G-6) |
| 6 | G-6 | S1 | **Rims stop the flow.** Every flat roof has a parapet of 0.55 to 0.6 m, and bridges begin behind it: step up over the street, step down. | `#117 climb, rise 0.6` at x 491, z -183, and `#103` back down: two of the six crossings of the course exist only because of a rim. Of 60 rims tried in Node, 27 can be climbed safely. Played by hand: sprint and jump at the wall at x 439, z -154 end with the runner standing on it at 0 m/s, the next roof 5 m away and 1.8 m lower (`parapet-stop.jpg`) | city: gaps or steps at bridges; movement |
| 7 | G-7 | S1 | **Nobody speaks.** Every line is a subtitle over silence, and the story is told by voices. | `public/assets/voice` is empty; the game picks the voices up as soon as `lines.json` exists | voice build |
| 8 | G-8 | S2 | **The roofs are deserts.** 60 m of clean tiles or gravel with nothing to vault, hide behind or read. The bible forbids empty rooftops. | `run-seed2-a.jpg`, rows 1 to 3; `open-roof.jpg`, last two rows. Same finding as CV-2 | city |
| 9 | G-9 | S2 | **Officers look like statues.** One stands with his back to a runner who passes at 5 m; others stand on a roof and wait. | `open-roof.jpg`, row 3, picture 3, just after "Lost them at the edge" | pursuit |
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
| R-6 | S2 | render | The runner's own shadow shows a pattern like a net on sunlit ground. | `docs/evidence/animation/play-vault-lane-roll.jpg`, frames 9 to 11 | render | open |
| HP-1 | S2 | props | The turning rotor throws no shadow on the roof or into the cabin. | `--scene hero --param only=gaivota --param rotor=1 --param up=3 --views gaivota-rear` | hero props, render | open |
| HP-2 | S3 | props | The cabin lining looks slightly mottled, like plaster, in even light. | `--scene hero --param only=gaivota --views gaivota-across` | hero props | open |
| HP-3 | S3 | props | Panes of a moving object are sorted as whole meshes, so two panes behind each other can blend in the wrong order. | look through both sliding doors from outside | render | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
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
| AN-2 | movement | 825beed, fbdc759 | 8 of 84 holds in the lanes come without notice, were 66 of 95; hands 95 % within 0.9 cm |
| AN-3 | animation | 80138cf, 1b494cf | palms in the picture for half of a hard landing, 0 before; `docs/evidence/animation/verbs-before-after.jpg` |
