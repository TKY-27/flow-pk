# City props

Owner: city props lead. Code: `pipeline/city/objects/`. The city places props by name, this package decides what a name looks like.
Hero objects seen in the hand or in a cutscene are in [props.md](../props.md).

## Use it

- `Builder.prop("car_small", ...)` as before. Names and origins of older props have not changed.
- One name can stand for several looks. `objects.VARIANTS` lists them, `objects.pick(name, rand)` chooses with the copy's own random number. `build.py` applies it when it assembles the world. Place a variant directly by its own name when it matters.
- `props.build_props()` merges `objects.library()` over the old functions in `pipeline/city/props.py`. What is left there: office furniture, joinery, pigeon loft, doors. Everything else in that file is shadowed and can go.

| Group | Names (variants) |
|---|---|
| Vehicles, front to +X | `car_small` (`_b`, `car_saloon`, `car_taxi`, `car_council`), `car_van` (`_b`, `lorry`), `scooter` (`_b`, `_c`, `motorbike`), `bike` (`_b`) |
| Plants | `shrub`, `pot_lemon`, `pot_agave`, `pot_geranium`, `pot_fern`, `ficus`, `grass_tuft`, `vine` (hangs off X), `bougainvillea` and `ivy` (wall at y = 0, seen from -Y), `tree_olive`, `tree_street`, `tree_orange`, `tree_cypress` |
| Laundry, line along X at z = 0 | `cloth_sheet`, `cloth_towel`, `cloth_small`, `cloth_shirt`, `cloth_trousers`, about half of them white; `wash_post`, `wash_bracket` |
| Roof and wall | `ac_small`, `ac_old`, `ac_twin`, `ahu`, `chiller`, `roof_fan`, `vent_pipe`, `cowl`, `turbine_vent`, `chimney_pot`, `chimney_cowl`, `tank_round`, `tank_steel`, `solar_heater`, `pv_panel`, `yagi`, `dish`, `meter_box`, `switch_box`, `lamp_bulkhead`, `roof_drain`, `pipe_curb` |
| Site | `chute_hopper`, `chute_section` (1.0 m pitch), `net_panel` (2.4 x 2.0 m), `pallet`, `cement_pallet`, `block_stack`, `formwork`, `rebar_bundle`, `prop_jack`, `barrow`, `mixer`, `saw_bench`, `site_box`, `site_hut`, `site_lamp`, `leftovers`, `hose` |
| Street and terrace | `bench`, `bollard`, `bin_wheelie`, `streetlamp`, `kiosk`, `table_round`, `chair_wood`, `chair_plastic`, `a_board`, `parasol`, `parasol_open`, `lounger`, `crate`, `bucket`, `broom`, `gas_bottle`, `ball`, `cat_bowl` |

`pipe_curb` is what a chilled-water pair goes down into: lagged pipes of 0.07 m radius arrive from -Y at x = ±0.17, 0.35 m up.

## Build and look

```sh
cd pipeline
uv run python -W ignore -m city.objects.review --all --fresh        # clone the shipped world into build/props-world with these props in place
uv run python -W ignore -m city.objects.review car_small            # one prop again, seconds
uv run python -W ignore -m city.objects.review --line 384.6,250,1.5,90,7.1 bench ball   # a row at x, y, step, direction[, height, rise, turn]
node ../tools/shot.mjs --scene city --port 5174 --param world=/build/props-world --cam ...
uv run python -W ignore -m city.objects.sheets [sheet_kit]          # paint the pages of small pictures
uv run python -W ignore -m city.objects.cards [olive net]           # render sprig and netting cards
uv run python bake/pack_textures.py sheet_kit                       # then pack, always after the two above
uv run python -m pytest city/tests/test_objects.py
```

The review world never touches `public/assets/world`, so it is safe while the city builds.

**After adding or resizing a picture, repaint and pack that page.** Its neighbours move, and every prop that uses the page is rebuilt with new coordinates. `layout.json` records what was painted, and a test compares it with the code.

## How it is made

| File | Does |
|---|---|
| `core.py` | `Skin` (triangles with normals), `cut` along any field, `walls` that turn an edge inwards, solids, `Thing`: collects pieces, reduces them per level, computes occlusion, writes dirt by cause |
| `coach.py` | Car bodies: one smooth skin from a side view, a plan and sections, cut into panels, glass, lamps. Wheels, seats, dashboard, plates |
| `cars.py`, `bikes.py` | The models as tables of outlines in mm; two-wheelers; the lorry |
| `leaves.py`, `plants.py` | Leaf models, sprigs photographed into cards, branches, pots, trees |
| `laundry.py` | Flat patterns, sewn and pegged, dropped in a small cloth simulation |
| `roof.py`, `plant_room.py`, `site.py`, `works.py`, `street.py` | The rest |
| `sheets.py`, `*_art.py` | Named pictures on the pages `sheet_vehicle`, `sheet_kit`, `sheet_cloth`, `sheet_leaf` (materials 42 to 45) |
| `cards.py` | Orthographic renderer with occlusion for cards and for the fan pictures |

Rules that made the difference:

- **A gap is a gap.** Panels are cut from one skin and their edges turn in. Beyond 9 m the turned edges go, the gap stays.
- **Thin wire is geometry up close and a picture further off.** The guard is modelled within 3.4 m. The picture behind it is rendered from the same model, so mips turn it into grey.
- **Leaves**: cards for the mass, modelled leaves on the outside within 4 m. A sprig must cover more than half of what it stands for, or it vanishes at a distance, because the renderer sharpens coverage. Bare twigs and netting use the anchor `panel`, which keeps coverage as it is.
- **Interiors get little light.** Occlusion there is set by hand (0.2 to 0.4). The probe grid does not know that a car has a roof.
- **Occlusion lives at vertices.** A long wall needs a row of them away from its frame, or it goes black.
- **Dirt has a cause**: spray behind wheels, splash at the foot, dust on top, old dirt in corners. The shader breaks it up.
- Lettering must read from outside: right is `cross(up, normal)`.

Channels: `COLOR_0.r` is wear, except on `sheet_cloth`, where it says how far a point may swing in the wind (0 at the line, 1 at 1.2 m below).

## Root cause of planks across posts (G1-12)

The export contract runs v along a member. The timber, plywood and brushed-metal textures were drawn with their grain along u. `textures/core.py` now turns them. `one_board()` in `core.py` also puts each narrow face inside one drawn board.

## Budgets

See the table at the end, written by the review command into `build/props-shots/all.txt`. In short: cars 40-70 k triangles within 9 m, 8 k to 26 m, 2 k to 75 m, 1 k beyond. A condenser 6 k within 3.4 m, 580, 166, 16. A copy costs 96 bytes. Cards cost 64 bytes each and are never culled one by one: the renderer asks for fewer than 100,000 in the whole district. Shrub 78, potted lemon 72, vine 38, bougainvillea 250, ivy about 320, plane 330, orange 380, olive 640, cypress 975, net panel 8.

## Known weak points

See the end of this file for the verdicts by group.
