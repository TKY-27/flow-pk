# The slice

Region x 380-540, y 180-340. Sixteen buildings, one piece of Linha 2, seven structures, four streets and lanes.

## Where things are made

| Source in `pipeline/city/` | Builds |
|----------------------------|--------|
| `kit.py` | `Face` (walls with joinery), parapets, copings, upstands, roof layers, stair heads, chimneys, rooflights, sheds, washing lines, pipe runs |
| `facades.py` | Compositions by period: masonry, loggias, sunscreen, shopfronts, lane fronts |
| `house.py` | Plan record to walls and clear roofs |
| `q14.py`, `q15.py`, `q16.py` | The buildings, one function each |
| `infra.py` | Evacuation stair, sign gantry, bridges, street furniture, cars, markings |
| `props.py` | 67 props, each modelled once. `uv run python -m city.catalogue` draws them all |
| `mass.py` | District buildings outside the slice, LOD1 and LOD2 |
| `backdrop.py` | Land, eroded mountains, sea, harbour, mole, surrounding quarters |

`Face` coordinates: s to the right seen from outside, z above the sea, out away from the wall. Floors come from `Building.level(k)`.

## Working fast

```sh
uv run python -m city.count q15_4                 # triangles, charts, errors of one chunk
uv run python -m city.clay --only q15_4 --cam x,y,z,tx,ty,tz   # CPU picture in seconds, no GPU lock
uv run python -m city.clay --near --random 6 --seed 3          # unselected viewpoints
uv run python -m city.build --dev                 # reuses old builds of distant chunks
uv run python -m city.build                       # everything from source, for a release
```

Chunks are cached in `build/city/chunks` by the source they depend on. An edit to `kit.py` or `facades.py` rebuilds all of them, an edit to `q15.py` only seven.

Never call `build.assemble` from `python -` or a heredoc. Its workers cannot import standard input and restart forever.

## The runner's reading of the slice

| Line | Moves |
|------|-------|
| Terrace of Q14.1 to the cafe | party wall step +0.9 m to Q14.2, bedroom terrace, 3.5 m lane at -2.7 m to Q14.5, escape stair F4, roof of Q14.6 |
| Cafe to the deck | 3.2 m gap to evacuation stair 7, walkway of Linha 2 |
| Cafe to the office | 2.6 m gap to escape stair F11, west terrace, open door, fourth floor |
| Office to Obra 17 | missing panel in the south wall, 3.4 m to hoist platform S2, scaffold |
| Attic of Q14.8 to the site | 4 m lane at -1.8 m to Q15.7, site cabins S1 at -3.4 m, scaffold |
| Old houses | outside stairs between terraces and lookouts, Ponte das Cordas to the west |
| South | Ponte da Cooperativa from Q15.4, training bridge B14 from the scaffold |

`uv run python -m city.routes` measures every move on the built collision mesh: gap, step, parapet heights and a free path at chest height. All 16 moves are possible, from a 4.0 m lane jump to a 3.6 m drop onto the site cabins. It also walks the stair of Q16.1 from the avenue to the plant roof, the core stair of Obra 17, and the line across the fourth floor.

## Decisions

- **Density follows the counts of the visual standard.** Quiet: Q15.5, Q14.8 upper roof, Q14.4. Ordinary: Q14.2, Q14.5, Q15.4, Q15.2, Q15.3. Dense: Q15.7, Q16.1. Lived in: Q14.1, Q14.3, Q14.6, Q14.7, Q15.1.
- **Every machine has a tail.** Condensers have pipe pairs to a wall or riser, air handlers have ducts to a riser box, chillers have pipes into the stair core side.
- **Netting, washing and awnings** collide only as simple planes or not at all.
- **District buildings** carry close detail and collision only within 110 m of the slice (`build.RING`).

## Critique log

| Round | What gave it away | Fix |
|-------|-------------------|-----|
| 1 massing | roofs were single flat slabs | wings, terraces, stair heads and shared walls from the plan |
| 2 clay | two terraces in saturated orange tile | screed, because the bible rations red |
| 2 clay | parapet of the outside stair read as separate blocks | one sloping wall |
| 2 clay | half of the office windows missing | overlap test was too strict |
| 2 clay | blank wall beside the staff terrace | fresh-air louvres for the handlers above |
| 3 clay | blank ground floors at the lane mouth | doors, meters, vents, dado, conduits |
| 4 random views | five of six points fell into the empty floors of Obra 17 | blockwork, lighting strings, stacked material by trade, formwork deck with laid steel; views now pick a building first |
| 5 backdrop | mountains looked like crumpled paper | slower uplift, hillside creep, finer distant mesh; peak 562 m, median slope 13 degrees |
| 6 measured routes | no floor on two terraces of Q14.8, no floor in the stair shaft, a flight inside a wall, a closed hoist bay, a footbridge that ended at a window | fixed, and `city.verify` and `city.routes` now fail on each kind |

| 7 random views | blank walls above a house's own terrace, plain party walls | a door and windows onto every terrace, flues, tar foot, vent stack |
| 8 random views, seed 77 | rusty rail heads | polished heads |

Rounds 1 and part of 2 were judged in Cycles. Everything later was judged in the CPU previewer `city.clay`, which has flat colours, no textures and no decals. **The slice has not yet been seen with real materials, decals and baked light.** That is the first job for whoever continues:

1. When the render lead reports a finished bake, run `node tools/shot.mjs --scene city --random 20 --seed 1 --port 5173` and hold the pictures against `docs/reference/visual-standard.md`, section 4.
2. `uv run python -m city.preview --only slice --views cafe,laundry,old_houses,terrace_door,avenue --random 3 --seed 31` gives Cycles pictures without the runtime. It needs the GPU lock.
3. Any change to slice geometry moves its lightmap charts, so export and bake belong together. Agree on it with the render lead first.

## What still looks generated

- Party walls carry flues, tar lines and pipes, but no painted advertising and no trace of the houses that stood there before.
- Row houses, loggias and window grids repeat with little variation inside one building.
- Roof floors rely on decals and textures for all their life. There are no ponding falls in the geometry.
- Cars are smooth lofts. They hold up from a roof, not from two metres.
- The fourth floor of Q16.1 has coats, notices and archive boxes, but no floor boxes, cables or worn carpet paths.
- Shop signs are blank plates until the renderer draws `signs`.
