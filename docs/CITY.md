# Alvar: master plan

Owner: city lead. Code: `pipeline/geo` (mesh kernel), `pipeline/city` (plan, buildings, export).
Coordinates are pipeline space: x east, y north, metres. The playable district is 1000 x 700.

- Drawings: [plan](city/plan.png), [axonometric](city/axonometric.png), [slice axonometric](city/axonometric-slice.png), [organising ideas](city/ideas.png)
- [World export format](city/export-format.md), [kernel](city/kernel.md), [slice notes and critique log](city/slice.md)

## Rebuild

```sh
cd pipeline
uv run python -m city.build       # everything in public/assets/world
uv run python -m pytest geo city  # invariants
uv run python -m city.verify      # built slice and exported files against the contract
uv run python -m city.routes      # the runner's moves and stairs, measured on the collision mesh
uv run python -m city.traverse    # lines from start to landing sites, on the plan
uv run python -m city.draw        # drawings in docs/city
uv run python -m city.preview --random 6 --seed 3   # Cycles, unselected viewpoints
```

## The plan is data

| File in `pipeline/city/` | Content |
|--------------------------|---------|
| `buildings.tbl` | The 16 buildings of the slice: address, use, year, plot, floors and heights, structure, wall, roof programme, upkeep, stair core, relation to neighbours |
| `district.tbl` | The other 129 buildings, same columns |
| `parts.tbl` | Wings, terraces and set-backs of the slice |
| `structures.tbl` | Bridges, stairs, canopies, gantries, the deck of Linha 2, the mole. Each states why it exists. |
| `plan.py` | Terrain, levels, courtyards, the building code |
| `streets.py` | Carriageways, lanes, kerbs |

## Organising idea

Two ideas were drawn and compared.

**A. The engineers' grid.** After the earthquake, 84 m square modules with 14 m streets and one cornice line. It is easy to read, but every block is an island. A roof runner needs a built crossing at every street, and level cornices give no drops or climbs.

**B. Ropes and water (chosen).** The quarter grew from rope walks. Built bands run east because ropes were laid east. The old water lines fall south to the harbour and became lanes of 2 to 5 m. Wide streets came later and run along the terraces.

This gives the story its shape without signs. Running east crosses narrow lanes, so it is fast and rhythmic. Turning south crosses wide streets, so each crossing is an event on a real structure, and the ground falls 15 m on the way to the sea.

The drawing reports how many neighbouring roof pairs a body can cross unaided: 0 for A, over 200 for B. The zero follows from the 14 m streets of A. It measures the principle, not the quality of either design.

### Levels

Street level falls from 18 m at the escarpment to 2.6 m on the quay (`plan.ground`). Bands, from the north: Encosta (y 576-690), Telégrafo (462-558), Relógio and Luz (356-446), Cordoaria (200-326), lower town (86-184), quay (12-54). Avenida da Linha, 27 m wide, carries Linha 2 on its axis at y = 340 with the walkway at 16.6 m.

### Building code of 1936

A house next to a lower neighbour comes down in terraces of one floor each, on a stretch near its stair. `plan.steps` applies this outside the slice. It is why roofs connect, and it breaks the big volumes. Plots deeper than 34 m have a courtyard.

## Lines

`city.traverse` tests every pair of neighbouring roofs with human limits: a level running jump reaches 4.9 m to the feet and 5.8 m to the hands, a wall climb 3.4 m, a comfortable drop 3.5 m, a hang drop 5.6 m. `tests/test_plan.py` fails if the plan loses its lines.

| Leg | Lines that share no roof | Of these without the metro deck |
|-----|--------------------------|---------------------------------|
| Records Annex to the hospital roof | 3 | 2 |
| Hospital roof to the mole | 3 | 2 |
| Records Annex to the mole | 3 | 2 |

Every roof can be reached without touching a street, except the clock tower and Torre Lusa, which are climbed from inside.

- **The deck line** (fast, exposed): conveyor bridge, printing works, evacuation stair 1, then the walkway of Linha 2 for up to 800 m. Long sightlines suit marksmen.
- **The Telégrafo line** (rhythm, height): pension fund, telegraph gantry, tax office, school, fire station, conference bridge, data centre, faculty, outpatients.
- **The market line** (low, dense): eye clinic, ironmonger's corner, market hall gutters, arcade, scenery bridge, theatre.

**Crossing the avenue** is possible on evacuation stairs 1-12, the two station canopies and the Grandella sign gantry, which is the only crossing that passes above the deck.

**Interiors matter in four places.** Q16.1: the furnished fourth floor links the west terrace to the avenue, and its stair core is the only quick way from the lanes to a 34 m roof. Hotel Miramar: corridors on levels 1-4 pass through the slab. The car park decks. The Records Annex stair, at the start.

These numbers prove the plan. In the slice, `city.routes` also measures 16 moves and 3 stair lines on the built collision mesh, and all are possible. The rest of the district has no such proof yet. Gate G3 needs it for every line, driven by bots.

## Budgets

| | Now | Limit |
|---|---|---|
| Slice at LOD0, before props | 1.18 M triangles | 1.2 M |
| Whole city at the finest level shipped, before props | 3.7 M | 5-10 M |
| Placed props at LOD0 | 3.1 M | shared with the city |
| Lightmap | 8 pages of 2048², 5 for the slice | - |
| Texels per metre | 8 in the slice, about 1 beyond | - |
| Meshes on disk | 120 MB | 220 MB for the whole game |

The mesh size is too large for the delivery budget once textures, light and sound are added. By part: slice 47 MB, district 51 MB, backdrop 19 MB, props 4 MB. The first cut is the district's close level (31 MB), which only matters within 140 m.

## Known weaknesses of the plan

- Outside the slice every plot is a rectangle on one orientation. Oblique party walls, bent lanes and small infill plots are missing.
- Plots outside the slice are 3 to 6 times larger than those inside it. They need splitting before production.
- Terrace steps outside the slice come from a rule and look alike in plan. Each building needs its own drawing in production.
