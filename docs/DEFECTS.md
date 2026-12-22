# Open defects

Severity: S1 breaks play or illusion, S2 noticeable, S3 polish. Close a row by moving it to the bottom table with the commit that fixed it and the evidence.

| id | sev | area | what a player sees | repro | owner | status |
|----|-----|------|--------------------|-------|-------|--------|
| MV-1 | S1 | movement | Nobody can climb onto a parapet or wall top narrower than about 0.7 m and stay there. `overLedge` always ends 0.66 m inside the edge at 1.5 m/s or more, so the body is carried over the far side and falls. Roof edges with parapets become traps for the player and close most roof links for pursuers. Wanted: when the top is narrow or the far side drops deep, stop on top. | `node src/sim/nav/build.mjs`, then count `climb` links onto cells one wide; or press jump at a 1.1 m parapet on any slice roof | movement | open |

## Closed

| id | area | fixed in | evidence |
|----|------|----------|----------|
