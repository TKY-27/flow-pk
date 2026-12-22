# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| R-1 | S2 | render | The galvanised duct shows white specks and turns navy blue under a clear zenith. Texture data, reported to materials. | `node tools/shot.mjs --scene render-block --random 9 --seed 21`, frame 01 | materials | open |
| R-2 | S2 | render | In a still view, a fast shadow on gravel leaves a few dark specks for some frames. | `--scene render-block --param props=1 --file` with pos 408.6,19.62,-264.2 yaw -0.6 | render | open |
| R-3 | S2 | render | Open-roof shade reads slightly hard and blue: lit to shade 7.1 against 3.3-6.5, b* shift -14 against -5 to -12 in finished photographs. | `tools/reference/compare.py` on random seed 21, frame 08 | render | open |
| R-4 | S3 | render | Reflected edges in the curtain wall show fine serration where screen-space hits meet the probe. | `--scene render-block --views glass` | render | open |
| R-5 | S3 | render | Coated glass and shadows switch LOD without a dissolve. | move along a facade past an LOD distance | render | open |
| M1 | S2 | movement | pressing jump late at a sprint takes off up to 1 m before the edge | `node tests/sim/trace.mjs gap --why`, move the press later | movement | open |
| M2 | S3 | movement | head pan and roll are slightly calmer than raw footage (11.7 and 12.5 deg/s against 12 and 17) | docs/movement.md, Head | movement | open |
| M3 | S2 | movement | no underbar, no pipe climbing, no lowering into a hang from an edge | docs/movement.md, Known weak spots | movement | open |
| MV-2 | S2 | movement | A runner who comes to rest against a thin pole (3 cm, a laundry post) can end up with the pole inside the hull and then does not get away in any direction by walking. | `node tests/pursuit/run.mjs --difficulty easy --skill average --from 5 --limit 60 --log --body`: from 24 s the body stands at 105.7, 15.9, 53.8. Pursuers and bots now hop aside; a player cannot know to. | movement | open |
| MV-3 | S1 | movement | A roll that runs into a low wall leaves the body lying on the ground in mode `air`, verb `stumble`, for ever: no foothold is found, input only drifts it at 0.8 m/s² along the roof and in the end over the edge. | `node src/sim/nav/bake.mjs --yard 1` once, then `node tests/pursuit/cross.mjs --from 93.25,17.7,42.25 --to 97.25,15.9,42.25 --kind jump --run 6 --t 6 --every 12`: rolls at 2.4 s, clips the wall at 3.2 s, never stands up | movement | open |
| AU-1 | S2 | audio | Steps on hard ground (concrete, tile, sheet metal) can read as claps or stomps rather than shoes. Gravel is right. | `pipeline/audio/listen.sh concrete wood metal`; docs/audio.md, Evidence | audio | open |
| AU-2 | S2 | audio | Nobody has listened on headphones. Every judgement so far is measurement. | play `?scene=audio`, take `run` | producer | open |
| AU-3 | S3 | audio | Cloth, drone and tram bell measure further from recordings than recordings do from each other. | `cd pipeline && uv run python -m audio.check_world cloth drone tram` | audio | open |
| AU-4 | S3 | audio | No recordings were fetched for setfoam, flags or the score's instruments, so those rest on the physical models alone. | docs/audio.md, Evidence | audio | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
| MV-1 | movement | e80a953 | bodies stop on narrow tops; nav build accepts the crossings again |
