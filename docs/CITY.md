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
uv run python -m city.holes       # nobody who stands in the district sees the sea below the street
cd .. && node tools/play/holes.mjs --world build/world-next   # after every export: 0 places where a step leads into nothing; needs its nav.bin
uv run python -m city.build --near --out ../build/world-dev   # private export, then ?scene=city&world=/build/world-dev
uv run python -m city.flow        # longest stretch without a possible move on every line, as built (docs/FUN.md, rule 4)
uv run python -m city.traverse    # lines from start to landing sites, on the plan
uv run python -m city.draw        # drawings in docs/city
uv run python -m city.preview --random 6 --seed 3   # Cycles, unselected viewpoints
```

## The plan is data

| File in `pipeline/city/` | Content |
|--------------------------|---------|
| `buildings.tbl`, `parts.tbl` | The 16 buildings of the slice and their wings, drawn by hand |
| `district.tbl` | 129 rows: institutions with their plots, and zones of houses |
| `fabric.py` | Streets, old water lines, lanes, squares; how a block is divided into parcels |
| `grow.py` | Turns zones into parcels with year, height, use, upkeep and wings |
| `structures.tbl` | Bridges, arches, stairs, canopies, the deck of Linha 2, the mole. Each states why it exists. |
| `plan.py` | Terrain, levels, courtyards, `load()` for all buildings |
| `ship.py` | Ferry São Brandão and quay crane 3 as they are seen: hull, deck paint, lettering, machinery |

The result, about 650 buildings, is listed in [buildings.csv](city/buildings.csv). It is deterministic.

## Organising idea

Two ideas were drawn and compared.

**A. The engineers' grid.** After the earthquake, 84 m square modules with 14 m streets and one cornice line. It is easy to read, but every block is an island. A roof runner needs a built crossing at every street, and level cornices give no drops or climbs.

**B. Ropes and water (chosen).** The quarter grew from rope walks. Built bands run east because ropes were laid east. The old water lines fall south to the harbour and became lanes of 2 to 5 m. Wide streets came later and run along the terraces.

This gives the story its shape without signs. Running east crosses narrow lanes, so it is fast and rhythmic. Turning south crosses wide streets, so each crossing is an event on a real structure, and the ground falls 15 m on the way to the sea.

The drawing reports how many neighbouring roof pairs a body can cross unaided: 0 for A, over 200 for B. The zero follows from the 14 m streets of A. It measures the principle, not the quality of either design.

### Levels

Street level falls from 18 m at the escarpment to 2.6 m on the quay (`plan.ground`). Bands, from the north: Encosta (y 576-690), Telégrafo (462-558), Relógio and Luz (356-446), Cordoaria (200-326), lower town (86-184), quay (12-54). Avenida da Linha, 27 m wide, carries Linha 2 on its axis at y = 340 with the walkway at 16.6 m.

### How it grew

The order in `fabric.py` is historical, and it is why the plan does not read as a grid.

1. **Streams** ran from the escarpment to the harbour. Lanes followed them. They bend, and they continue across every later street.
2. **Three old roads** to the hills and the ferry (Calçada Velha, do Mirante, da Barca) cut diagonally through everything and leave wedge-shaped corner plots.
3. **Wide streets** came later and bent with the ground. South of the avenue some run on as lanes.
4. **Two straight cuts**: the avenue for the metro, and the Avenida do Hospital.
5. **Institutions** took whole plots and follow the bent street with their fronts.
6. **Houses** fill the rest. Party walls stand square to their own lane. Plots without a street became yards.

Heights follow the zone, a floor up or down. Wings depend on period: rear wings and wash terraces before 1945, set-back top floors after 1936. After the earthquake of 1755 houses were propped against each other across streets, and 26 of these arches still stand. Where touching roofs differ by more than a wall climb, up to 8.5 m, the sweeps' iron ladder hangs on the party wall.

`fabric.FROZEN` is the window around the slice. Plots inside it must not move, because the slice, its ground and its baked light were built against them. A test compares them with `tests/frozen_plots.wkt`.

## Lines

`city.traverse` tests every pair of neighbouring roofs with human limits: a level running jump reaches 4.9 m to the feet and 5.8 m to the hands, a wall climb 3.4 m, a comfortable drop 3.5 m, a hang drop 5.6 m. `tests/test_plan.py` fails if the plan loses its lines.

| Leg | Lines that share no roof | Of these without the metro deck |
|-----|--------------------------|---------------------------------|
| Records Annex to the hospital roof | 3 | 2 |
| Hospital roof to the mole | 3 | 2 |
| Records Annex to the mole | 3 | 2 |

1,192 of 1,196 roofs can be reached without touching a street. The clock tower and Torre Lusa are climbed from inside; Q13.2e and Q41.4a are not connected yet.

- **The deck line** (fast, exposed): conveyor bridge, printing works, evacuation stair 1, the walkway of Linha 2, then the car park or the freight offices.
- **The market line** (low, dense): west lanes, market hall, Arco da Praça, theatre, conference bridge, faculty, outpatients.
- **The upper line** (steep, quiet): barracks, schools' bridge, houses below the escarpment, students' bridge, teaching wing.

**Crossing the avenue** is possible on evacuation stairs 1-12, the two station canopies and the Grandella sign gantry, which is the only crossing that passes above the deck.

**Interiors matter in four places.** Q16.1: the furnished fourth floor links the west terrace to the avenue, and its stair core is the only quick way from the lanes to a 34 m roof. Hotel Miramar: corridors on levels 1-4 pass through the slab. The car park decks. The Records Annex stair, at the start.

These numbers prove the plan. In the slice, `city.routes` also measures 16 moves and 3 stair lines on the built collision mesh, and all are possible. The rest of the district has no such proof yet. Gate G3 needs it for every line, driven by bots.

## Rules that the slice and the town share

Learnt from the first critique (`docs/evidence/critique/g1-round1.md`). Each one is code, so a new block gets it for free.

- **Dirt has an address.** Runs are decals placed by `marks.weather_wall` under sill ends, slab edges, moulding joints, coping joints and steel fixings. Vertex dirt (`geo/weather.py`) holds only broad things: corners, the splash at the foot, floors. A corner that is buried behind a moulding takes the value of its visible neighbours, or it bleeds a black wedge into the wall.
- **One white per owner.** `House.tone` picks from the `[tint]` table in `materials.toml`, which runs from a fresh coat to one of thirty years. Age and upkeep decide most of it.
- **Rooms wear differently.** A chunk of kind `interior` gets no rain. `marks.wear_room` adds chair backs, hands and mops; `fittings.fit_out` adds switches at real doors, sockets, call points, exit signs and pale patches where a cupboard stood.
- **Every service ends in something.** `g.tube`, `g.pipe` and `kit.cable` record their ends, `fittings.close_ends` finishes them: a collared curb in a roof, a rose in a wall, a junction box or blank flange in the open.
- **The ground is closed.** Each change of level has a stone edge (`streets.kerbs`), each open shutter a room (`kit.back_room`), each door leaf a dark sheet behind its joints. `city.holes` proves it.
- **Every house is closed, and so is the map.** `House.shell` counts neighbours roof by roof, so a wall reaches down to the terrace beside it (`tests/test_walls.py`). In collision, a closed opening is one flat surface over all of it (`Face.shut`), because panes alone leave slits at their frames, and far zones drop only what is thinner than 0.1 m, never a wall (`Builder.hit`). `edge.py` ends the ground: canal bank in the west, motorway cutting and noise wall in the east, escarpment wall in the north, sea in the south, each with an invisible plane above it. `holes.mjs` asks the game's own collision for all of this. Never judge a district by the slice: `reviewArea` covers all that can be played.
- **A window is a unit.** In the town, `Face.units` turns frames, sashes, sills, surrounds, shutters and guards into shared props named by their size. The wall keeps glass, collision and handholds. Only houses on the three lines, and those within a jump of them, have a finest level (`mass.fine_houses`); zones off the lines fold the middle level of their units (flat frame, sill, blind) into the mesh.
- **Something to do every three seconds.** `flow.walks` turns the planned lines into the path over each roof, `flow.pace` puts something with a reason in the way where a run gets longer than about 16 m: a party wall, a lantern, a duct, a terrace rail, a barrier on the closed metro. Heights follow the vaults in `src/sim/vault.ts` (0.4 to 1.42 m) or leave 1.32 m to duck; one end often has a block to mount and leap from. `flow.corridor` keeps other clutter off the line, so the way ahead can be read.
- **Roofs and streets are lived in.** `roof_life.fill` puts groups that suit the use into the largest empty circle until none is wider than 6 m in the slice and 8 m beside the lines. `street_life` walks every street and lane.
- **The first level of a chunk is sacred.** Light and navigation come from it. Coarser levels may change alone: `Builder.aside` puts stand-ins there without touching random numbers, charts or collision, `Face.skin` paints windows on the wall from 45 m on, `build.sift` drops parts smaller than a pixel. Chunks off the lines have no lod0: their `lod1` is the first level (`coarse_ships`). Compare first levels byte by byte before copying new coarse ones into a lit world.
- **Levels switch by the distance to the middle of a chunk's box.** The index therefore adds each box's reach (`export.reach`) to 45 and 140 m, for the backdrop too: without it the hillside stood there without a window. A chunk that spreads over hundreds of metres stays at its finest level for as long, so keep chunks compact.
- **What you do not touch keeps its light.** `export.keep_places` leaves every chunk of unchanged size where the live `world.json` has it on its lightmap page, so its file stays the same to the byte. If you take something out of a house, take its random draws anyway (`Face.condenser`), or everything after it turns. Before a swap, `pipeline/bake/plan.py <new folder> public/assets/world <job folder>` lists the blocks that need new light; more than you touched means that one of these two rules is broken.
- **The ferry and the quay crane are built twice.** `backdrop.ferry` and `backdrop.portal_crane` give the chunk `mole_harbour` their shape (`Builder.shape_only`), `ship.py` gives the chunk `mole_ferry` their look (`Builder.look_only`), without collision. The navigation map stores the number and order of collision triangles, so change looks in `ship.py` and leave the shapes and the cut of the harbour (`Builder.cut`) alone, or have the map built again.
- **Stairs.** `g.stairs` ends with a riser, so its landing begins at (n - 1) goings; `escape_stair` has a tread level with the landing. Every flight registers itself (`Builder.flight`), and `tests/test_stairs.py` walks all of them: no hole over 5 cm, no step over 0.25 m, 0.6 m on to the landing. Two open treads together stay under 0.4 m, or the body takes them for a wall. A stair needs a way out at the top (`ways`), nothing at its foot (`street_life.clear_stairs`), and room beside the house, not in it.
- **Edges that stand open.** `traverse.OPEN` lists crossings on the lines whose parapets are cut and whose run-up and run-out stay clear; `flow.opened` puts the reason beside the gap. Rays only see chunk meshes: try such a crossing with the real body (`attempt` in `src/sim/nav/verify.ts`), which also meets props.
- **Ladders that stand free** need a sheet behind the lowest rungs, or bots walk past them into the space behind.
- **A crossing is walked.** `structures.tbl` rows `A > B` search a place where the span lands squarely on both roofs. `span.py` builds them, `House.landings` opens the parapets, `city.routes` walks every one.

## Budgets

| | Now | Limit |
|---|---|---|
| Slice at LOD0, before props | 1.19 M triangles | 1.2 M |
| Whole city at the finest level shipped, before props | 3.7 M | 5-10 M |
| Placed props at LOD0 | 3.1 M | shared with the city |
| Lightmap | 8 pages of 2048², 5 for the slice | - |
| Texels per metre | 8 in the slice, about 1 beyond | - |
| Meshes on disk | 120 MB | 220 MB for the whole game |

The mesh size is too large for the delivery budget once textures, light and sound are added. By part: slice 47 MB, district 51 MB, backdrop 19 MB, props 4 MB. The first cut is the district's close level (31 MB), which only matters within 140 m.

## Known weaknesses of the plan

- Only the slice has authored architecture. The other buildings come from their record through `mass.py`.
- The structures outside the slice are plan data without geometry until the district is produced.
- Blocks behind the backdrop, across the canal and the rail yard, still follow a loose grid.
