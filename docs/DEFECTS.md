# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| M1 | S2 | movement | pressing jump late at a sprint takes off up to 1 m before the edge | `node tests/sim/trace.mjs gap --why`, move the press later | movement | open |
| M2 | S3 | movement | head pan and roll are slightly calmer than raw footage (11.7 and 12.5 deg/s against 12 and 17) | docs/movement.md, Head | movement | open |
| M3 | S2 | movement | no underbar, no pipe climbing, no lowering into a hang from an edge | docs/movement.md, Known weak spots | movement | open |
| MV-1 | S1 | movement | Nobody can climb onto a parapet or wall top narrower than about 0.7 m and stay there. `overLedge` always ends 0.66 m inside the edge at 1.5 m/s or more, so the body is carried over the far side and falls. Roof edges with parapets become traps for the player and close most roof links for pursuers. Wanted: when the top is narrow or the far side drops deep, stop on top. | `node src/sim/nav/build.mjs`, then count `climb` links onto cells one wide; or press jump at a 1.1 m parapet on any slice roof | movement | open |
| AU-1 | S2 | audio | Steps on hard ground (concrete, tile, sheet metal) can read as claps or stomps rather than shoes. Gravel is right. | `pipeline/audio/listen.sh concrete wood metal`; docs/audio.md, Evidence | audio | open |
| AU-2 | S2 | audio | Nobody has listened on headphones. Every judgement so far is measurement. | play `?scene=audio`, take `run` | producer | open |
| AU-3 | S3 | audio | Cloth, drone and tram bell measure further from recordings than recordings do from each other. | `cd pipeline && uv run python -m audio.check_world cloth drone tram` | audio | open |
| AU-4 | S3 | audio | No recordings were fetched for setfoam, flags or the score's instruments, so those rest on the physical models alone. | docs/audio.md, Evidence | audio | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
