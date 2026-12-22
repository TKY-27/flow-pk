# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| R-6 | S2 | render | Interiors sit about a stop under what a camera would choose; the dark carpet loses its texture. | `shot.mjs --scene city --random 20 --seed 1`, frames 10, 18 | render | open |
| R-7 | S2 | render | Few true blacks outdoors: L* p1 is 17-19, photographs 0.3-11.4. Lit whites, sky and chroma are in range. | `shot.mjs --scene city --random 20 --seed 1`, frames 04, 13 with `tools/reference/compare.py` | render | open |
| R-8 | S2 | render | Props are copied into the vertex pools. About 12,000 instances is the practical limit, 65,536 parts the hard one. Needs GPU instancing. | docs/render.md, Props | render | open |
| R-9 | S3 | render | No depth of field; cinema has asked for it. | `optics.focus`, `optics.aperture` do not exist | render | open |
| CV-1 | S2 | city, materials | The white city reads beige. Nearly every wall is warm limewash, and streaks run evenly along whole facades. Photographs show mostly clean walls with dirt under its cause. | `shot.mjs --scene city --random 20 --seed 1`, frames 01, 09, 13, 14 | city, materials | open |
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
| MV-4 | S3 | movement | A tap two steps before the edge (0.5 s at a sprint) takes off from the step before when that clears the gap, up to 3.4 m early. | `node tests/sim/measure.mjs`, takeOffs, 500 ms | movement | open |
| MV-5 | S3 | movement | Palms stay down only 90 ms after a deep drop at a run; footage shows 130 to 200 ms. | docs/movement.md, Measured envelope | movement | open |
| P-1 | S2 | pursuit | Hands on the runner hardly ever end a run (1 of 90). Being caught is a threat without teeth. | `node tests/pursuit/matrix.mjs --seeds 10` | pursuit | open |
| P-2 | S2 | pursuit | Wardens in the street run back and forth below a runner on the roofs. | `node tests/pursuit/replay.mjs --seed 2 --skill expert`, blue lines | pursuit | open |
| P-3 | S3 | pursuit | A runner held or tethered at a roof edge can be dragged over it. | `node tests/pursuit/replay.mjs --seed 5 --difficulty hard --skill average` | pursuit | open |
| P-4 | S2 | pursuit | On Hard the pressure reaches its maximum after about a minute and never lets up. There is no quiet, so nothing stands out. | `docs/evidence/pursuit/replay-hard-seed7.png`, orange line and phase band | pursuit | open, for the pacing pass on the full city |
| CN-2 | S2 | city, for cinema | Doors that move need their leaf as a separate prop, hinge at the origin, with an empty opening in mesh and collision: roof door of the annex, house door in Travessa das Amoras. | same, shots 3 and 8 | city | open |
| CN-3 | S2 | city, for cinema | Travessa das Amoras 14: a house door with doorbell, mat and step, and room for a camera 8 to 14 m away. | same, shot 3 | city | open |
| CN-4 | S2 | city, for cinema | Largo da Cisterna: a cafe front with tables, and a window or roof edge 8 to 12 m above that sees them. | same, shot 2 | city | open |
| CN-5 | S2 | city, for cinema | Avenida do Hospital seen north from the metro deck: a clear kerb lane of 350 m for the coaches. | same, shot 4 | city | open |
| AN-1 | S2 | animation | Cloth follows the bones only: sleeves and trousers do not swing or fold. | any first-person view with an arm at rest | animation, characters | open |
| AN-2 | S2 | movement | Holds on ladders, pipes, ledges and in slides appear without notice, so the hand arrives 0.06 to 0.26 s late. In a mantle the later contact overwrites the earlier one in `Body.plan`. | `node tests/anim/measure.mjs ladder,mantle,cat-leap`; docs/animation.md, Requests | movement | open |
| AN-3 | S2 | animation | After a hard landing no palms are seen at a normal gaze: the simulation puts them beside the body. | `node tests/anim/review.mjs hard-landing` | animation, movement | open |
| AN-4 | S2 | characters | Coarser meshes of `warden` and `kenji` had torn trouser legs on 2026-12-22, 19:20. Check again after the rebuild. | `?scene=anim-people&show=walk&lod=1` | characters | open |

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
