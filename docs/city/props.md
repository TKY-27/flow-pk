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

124 props, 20.2 MB on disk, 1.22 M stored triangles, about 73 MB on the GPU if every level is loaded. Pages, cards and materials 40 to 46 take 2.3 MB on disk. The slice places about 17,000 cards.
Cards cost 64 bytes each and are never culled one by one: the renderer asks for fewer than 100,000 in the whole district.
The last level aims at 128 triangles, one cluster; cars at 420.

Frame cost in the slice, 1920x1080 High, under the GPU lock, runs in the order new, old, new (`docs/evidence/city-props/perf-new-old-new.txt`): cafe p95 9.3 and 9.2 ms against 9.3, drying 8.8 and 8.8 against 8.7, site 8.3 and 8.3 against 9.5, avenue 11.6 and 11.6 against 16.3 (that old run was disturbed). So no measurable cost. Not measured: the full district, and other presets. Measured before the last trimming of levels.

## Verdicts

Judged in `?scene=city` in the review world, at 0.5 to 50 m and from 16 random viewpoints (seed 4711). The author's own judgement, not a critic's. Pictures in `docs/evidence/city-props/`.

| Group | Verdict | What still gives it away |
|---|---|---|
| Cars, vans, lorry | Holds beside photographs from the pavement and from a roof | Glass mirrors a bluer sky than real side windows do. Every copy of a variant has the same number plate. No car has a dent, a missing hubcap or a parking ticket. Lamps were not judged closer than 1 m |
| Two-wheelers | Strongest up close | Tyres have no tread. No locks or chains |
| Potted plants, shrubs | Hold at 1 m | Geranium leaves all have the same green |
| Trees, climbers | Good. Olive and orange best | Plane twigs are thinner than in photographs. Bougainvillea stems fan out too straight. One seed per tree except the plane |
| Laundry | Good | Sheets fall in few folds. Wind is in the renderer but was only checked for errors, not judged in motion |
| Roof and wall machines | Strongest group | The coil grid is a little bold. `ahu` and `chiller` come in one make each |
| Condenser shimmer | Fixed by eye on the critic's own path. Residual change inside the tracked fan disc fell from 3.6 to 2.9 of 255 (p99 14.9 to 10.7), which includes the disc's own edges | Wires vanish at 3.4 m, a real guard stays as a faint veil |
| Chute, netting | Good. The net is really see-through | The bake does not know the net, so it shades only the sun |
| Site, street, terrace | Good | The clay blocks lose their holes at 5 m. The mixer drum is too clean inside |

Not checked: a body vaulting a car in play, collision against the 3 cm rule of G3, long runs for pops, other quality presets.

## Next, in order of value

1. Dents, lost hubcaps, stickers and roof racks per car, and a second plate per variant.
2. A second seed for olive, orange, `ahu` and `chiller`.
3. Awnings: the city still builds its own in `kit.awning`. `parasol_open` shows the cloth and ribs to reuse.
4. Delete the shadowed functions in `pipeline/city/props.py` once the city has exported with the new ones.

## Table

Triangles per level, distance in metres at which levels 1 to 3 take over, kB on disk, cards per copy, collision triangles.

| Prop | Triangles | From | kB | Cards | Hit |
|---|---|---|---|---|---|
| a_board | 92 / 92 / 28 / 28 | 5 / 16 / 45 | 15 |  | 24 |
| ac_old | 6164 / 730 / 124 / 16 | 3.4 / 14 / 45 | 106 |  | 12 |
| ac_small | 6752 / 580 / 154 / 16 | 3.4 / 14 / 45 | 109 |  | 12 |
| ac_small_b | 6176 / 580 / 154 / 16 | 3.4 / 14 / 45 | 104 |  | 12 |
| ac_small_c | 7188 / 584 / 146 / 16 | 3.4 / 14 / 45 | 116 |  | 12 |
| ac_twin | 12637 / 588 / 154 / 18 | 3.4 / 14 / 45 | 184 |  | 12 |
| ac_twin_b | 11485 / 588 / 154 / 18 | 3.4 / 14 / 45 | 175 |  | 12 |
| ahu | 4914 / 3934 / 426 / 26 | 9 / 30 / 90 | 117 |  | 118 |
| ball | 1818 / 1046 / 526 / 103 | 5 / 14 / 40 | 52 |  | 56 |
| barrow | 9039 / 6361 / 1513 / 121 | 5 / 16 / 45 | 339 |  | 332 |
| bench | 1777 / 832 / 218 / 90 | 5 / 16 / 45 | 63 |  | 120 |
| bike | 6220 / 4252 / 1460 / 90 | 5 / 14 / 40 | 214 |  | 256 |
| bike_b | 4834 / 3314 / 1236 / 90 | 5 / 14 / 40 | 172 |  | 256 |
| bin_wheelie | 1758 / 1128 / 284 / 58 | 5 / 16 / 45 | 71 |  | 60 |
| block_stack | 13476 / 2532 / 2104 / 24 | 5 / 16 / 45 | 373 |  | 24 |
| bollard | 812 / 546 / 137 / 35 | 5 / 16 / 45 | 36 |  | 88 |
| bougainvillea | 1036 / 570 / 174 / 6 | 5 / 18 / 60 | 38 | 250 | 160 |
| broom | 1954 / 156 / 34 / 12 | 4 / 13 / 38 | 41 |  |  |
| bucket | 852 / 758 / 190 / 66 | 4 / 13 / 38 | 45 |  | 62 |
| car_council | 39757 / 6389 / 1513 / 359 | 8 / 24 / 70 | 768 |  | 469 |
| car_saloon | 41625 / 6587 / 1567 / 305 | 8 / 24 / 70 | 793 |  | 555 |
| car_small | 31298 / 6245 / 1443 / 374 | 8 / 24 / 70 | 701 |  | 469 |
| car_small_b | 40082 / 6245 / 1443 / 374 | 8 / 24 / 70 | 767 |  | 469 |
| car_taxi | 34273 / 6826 / 1627 / 410 | 8 / 24 / 70 | 763 |  | 555 |
| car_van | 44205 / 6988 / 1636 / 406 | 8 / 24 / 70 | 851 |  | 614 |
| car_van_b | 35301 / 6996 / 1640 / 410 | 8 / 24 / 70 | 783 |  | 614 |
| cat_bowl | 692 / 580 / 96 / 44 | 3 / 9 / 25 | 31 |  |  |
| cement_pallet | 7164 / 2368 / 706 / 24 | 5 / 16 / 45 | 134 |  | 24 |
| chair_plastic | 6958 / 1182 / 288 / 84 | 5 / 16 / 45 | 187 |  | 650 |
| chair_wood | 1080 / 836 / 212 / 2 | 5 / 16 / 45 | 47 |  | 68 |
| chiller | 35188 / 7018 / 1508 / 84 | 8 / 28 / 90 | 658 |  | 144 |
| chimney_cowl | 1014 / 886 / 153 / 34 | 6 / 18 / 55 | 51 |  | 40 |
| chimney_pot | 862 / 830 / 387 / 90 | 6 / 18 / 55 | 48 |  | 96 |
| chimney_pot_b | 862 / 832 / 379 / 90 | 6 / 18 / 55 | 50 |  | 94 |
| chute_hopper | 2918 / 1055 / 372 / 30 | 6 / 20 / 60 | 66 |  | 198 |
| chute_section | 5424 / 1317 / 273 / 10 | 6 / 20 / 60 | 106 |  | 20 |
| chute_section_b | 5448 / 1298 / 280 / 10 | 6 / 20 / 60 | 105 |  | 20 |
| cloth_sheet | 5306 / 1252 / 203 / 59 | 6 / 18 / 50 | 94 |  |  |
| cloth_sheet_b | 5122 / 1190 / 194 / 49 | 6 / 18 / 50 | 93 |  |  |
| cloth_sheet_c | 4408 / 1042 / 159 / 42 | 6 / 18 / 50 | 80 |  |  |
| cloth_shirt | 3499 / 891 / 157 / 56 | 6 / 18 / 50 | 64 |  |  |
| cloth_shirt_b | 2822 / 767 / 140 / 50 | 6 / 18 / 50 | 56 |  |  |
| cloth_shirt_c | 3357 / 839 / 134 / 50 | 6 / 18 / 50 | 62 |  |  |
| cloth_shirt_d | 2054 / 552 / 115 / 48 | 6 / 18 / 50 | 45 |  |  |
| cloth_shirt_e | 2325 / 643 / 134 / 48 | 6 / 18 / 50 | 49 |  |  |
| cloth_small | 387 / 126 / 15 / 5 | 6 / 18 / 50 | 18 |  |  |
| cloth_small_b | 818 / 272 / 32 / 26 | 6 / 18 / 50 | 25 |  |  |
| cloth_towel | 1226 / 371 / 50 / 19 | 6 / 18 / 50 | 33 |  |  |
| cloth_towel_b | 1154 / 370 / 48 / 18 | 6 / 18 / 50 | 32 |  |  |
| cloth_towel_c | 1180 / 368 / 64 / 22 | 6 / 18 / 50 | 32 |  |  |
| cloth_towel_d | 1088 / 334 / 51 / 22 | 6 / 18 / 50 | 31 |  |  |
| cloth_trousers | 1541 / 386 / 65 / 32 | 6 / 18 / 50 | 36 |  |  |
| cloth_trousers_b | 1506 / 408 / 58 / 34 | 6 / 18 / 50 | 36 |  |  |
| cloth_trousers_c | 1476 / 392 / 58 / 37 | 6 / 18 / 50 | 36 |  |  |
| cowl | 1014 / 832 / 142 / 36 | 6 / 18 / 55 | 50 |  | 38 |
| crate | 5267 / 3068 / 60 / 48 | 4 / 13 / 38 | 170 |  | 60 |
| crate_b | 12791 / 4872 / 500 / 48 | 4 / 13 / 38 | 285 |  | 60 |
| dish | 2630 / 1669 / 240 / 72 | 7 / 22 / 65 | 72 |  | 84 |
| dish_b | 2616 / 1424 / 254 / 72 | 7 / 22 / 65 | 69 |  | 64 |
| ficus | 6710 / 1338 / 121 / 34 | 4 / 14 / 45 | 140 | 46 | 162 |
| formwork | 792 / 570 / 60 / 12 | 5 / 16 / 45 | 30 |  | 12 |
| gas_bottle | 1656 / 1128 / 258 / 87 | 5 / 16 / 45 | 66 |  | 138 |
| grass_tuft | 454 / 233 / 17 / 4 | 4 / 10 / 30 | 23 | 7 |  |
| grass_tuft_b | 457 / 216 / 10 / 4 | 4 / 10 / 30 | 23 | 7 |  |
| hose | 3722 / 3672 / 120 / 60 | 3.5 / 12 / 35 | 93 |  |  |
| ivy | 1968 / 1194 / 232 | 5 / 18 | 59 | 323 |  |
| kiosk | 5230 / 2630 / 594 / 116 | 9 / 30 / 90 | 132 |  | 142 |
| lamp_bulkhead | 832 / 645 / 93 / 10 | 4 / 13 / 40 | 34 |  |  |
| leftovers | 3644 / 1290 / 162 / 48 | 3.5 / 12 / 35 | 59 |  |  |
| lorry | 60926 / 9791 / 1907 / 296 | 8 / 24 / 70 | 1052 |  | 472 |
| lounger | 1320 / 1244 / 204 / 16 | 5 / 16 / 45 | 44 |  | 120 |
| meter_box | 290 / 202 / 76 / 12 | 5 / 18 / 50 | 20 |  | 12 |
| meter_box_b | 500 / 324 / 94 / 12 | 5 / 18 / 50 | 25 |  | 12 |
| mixer | 4094 / 3675 / 1161 / 96 | 6 / 20 / 60 | 178 |  | 318 |
| motorbike | 24200 / 9685 / 2008 / 76 | 6 / 18 / 50 | 474 |  | 336 |
| net_panel | 1596 / 1576 / 36 | 8 / 25 | 50 | 8 |  |
| net_panel_b | 1598 / 1576 / 58 | 8 / 25 | 51 | 8 |  |
| net_panel_c | 1344 / 1332 / 48 | 8 / 25 | 44 | 8 |  |
| pallet | 880 / 528 / 168 / 12 | 5 / 16 / 45 | 30 |  | 12 |
| parasol | 2436 / 1087 / 304 / 79 | 7 / 22 / 65 | 71 |  | 89 |
| parasol_open | 3253 / 1131 / 376 / 59 | 7 / 22 / 65 | 89 |  | 113 |
| pipe_curb | 1572 / 1260 / 264 / 38 | 7 / 24 / 70 | 63 |  | 24 |
| pot_agave | 6200 / 2331 / 704 / 120 | 4 / 14 / 45 | 163 |  | 170 |
| pot_agave_b | 3668 / 860 / 267 / 47 | 4 / 14 / 45 | 84 |  | 90 |
| pot_fern | 10268 / 4099 / 508 / 97 | 4 / 14 / 45 | 310 |  | 65 |
| pot_geranium | 15559 / 5779 / 970 / 79 | 4 / 14 / 45 | 406 |  | 103 |
| pot_geranium_b | 12867 / 3808 / 634 / 45 | 4 / 14 / 45 | 309 |  | 44 |
| pot_lemon | 10039 / 1817 / 507 / 54 | 4 / 14 / 50 | 191 | 72 | 200 |
| prop_jack | 1298 / 418 / 64 / 16 | 5 / 16 / 45 | 35 |  | 24 |
| pv_panel | 848 / 462 / 194 / 2 | 7 / 24 / 80 | 32 |  | 36 |
| rebar_bundle | 3606 / 2276 / 48 / 12 | 5 / 18 / 55 | 99 |  | 48 |
| roof_drain | 2010 / 1523 / 263 / 23 | 4 / 12 / 30 | 73 |  |  |
| roof_fan | 2068 / 1321 / 362 / 112 | 7 / 24 / 70 | 81 |  | 176 |
| saw_bench | 1876 / 1568 / 280 / 24 | 5 / 16 / 45 | 62 |  | 96 |
| scooter | 16801 / 6582 / 1227 / 84 | 6 / 18 / 50 | 378 |  | 546 |
| scooter_b | 20836 / 7426 / 1454 / 117 | 6 / 18 / 50 | 449 |  | 676 |
| scooter_c | 16933 / 6714 / 1291 / 96 | 6 / 18 / 50 | 383 |  | 590 |
| shrub | 10580 / 454 / 64 | 4 / 14 | 184 | 78 |  |
| shrub_b | 10519 / 426 / 54 | 4 / 14 | 183 | 78 |  |
| site_box | 3734 / 1524 / 344 / 102 | 5 / 16 / 45 | 74 |  | 122 |
| site_hut | 4000 / 3942 / 268 / 38 | 10 / 34 / 100 | 108 |  | 24 |
| site_lamp | 1028 / 264 / 78 / 24 | 3.5 / 12 / 35 | 27 |  |  |
| solar_heater | 3066 / 2224 / 652 / 78 | 8 / 26 / 80 | 104 |  | 208 |
| solar_heater_b | 2894 / 2018 / 580 / 66 | 8 / 26 / 80 | 97 |  | 192 |
| streetlamp | 2485 / 1330 / 330 / 58 | 9 / 30 / 90 | 69 |  | 96 |
| switch_box | 2660 / 634 / 56 / 24 | 5 / 16 / 45 | 59 |  | 24 |
| table_round | 948 / 900 / 178 / 40 | 5 / 16 / 45 | 52 |  | 52 |
| tank_round | 3088 / 2392 / 775 / 87 | 9 / 30 / 90 | 126 |  | 337 |
| tank_round_b | 5628 / 4780 / 2069 / 91 | 9 / 30 / 90 | 216 |  | 1047 |
| tank_steel | 6352 / 5526 / 1709 / 121 | 9 / 30 / 90 | 247 |  | 802 |
| tree_cypress | 1161 / 718 / 40 / 40 | 8 / 30 / 100 | 32 | 975 | 36 |
| tree_olive | 17322 / 7158 / 970 / 70 | 8 / 30 / 90 | 392 | 640 | 240 |
| tree_orange | 7756 / 2865 / 444 / 40 | 7 / 26 / 80 | 165 | 380 | 36 |
| tree_street | 17277 / 7578 / 1390 / 98 | 9 / 32 / 100 | 418 | 460 | 288 |
| tree_street_b | 17657 / 7667 / 1336 / 91 | 9 / 32 / 100 | 421 | 460 | 288 |
| turbine_vent | 1930 / 1301 / 371 / 90 | 6 / 18 / 55 | 76 |  | 114 |
| vent_pipe | 708 / 465 / 114 / 16 | 5 / 16 / 50 | 35 |  | 21 |
| vent_pipe_b | 1064 / 812 / 167 / 31 | 5 / 16 / 50 | 52 |  | 24 |
| vent_pipe_c | 1208 / 929 / 240 / 54 | 5 / 16 / 50 | 52 |  | 22 |
| vine | 6558 / 580 / 68 | 4 / 14 | 115 | 38 |  |
| wash_bracket | 388 / 196 / 36 / 4 | 6 / 18 / 50 | 20 |  | 12 |
| wash_post | 774 / 739 / 61 / 20 | 6 / 20 / 60 | 32 |  | 24 |
| yagi | 2460 / 1686 / 424 / 16 | 8 / 24 / 70 | 83 |  | 80 |
| yagi_b | 2454 / 1686 / 438 / 16 | 8 / 24 / 70 | 84 |  | 80 |
