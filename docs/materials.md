# Materials

Owner: materials lead. Code in `pipeline/textures/`, table in `pipeline/materials.toml`, output in `build/textures/` (ignored by git). Every pixel is synthesised. Photoscans and photographs in `reference/media/` are for comparison and no build step reads them.

## Build

```sh
cd pipeline
uv run python -m textures.build                    # everything
uv run python -m textures.build calcada asphalt    # named sets
uv run python -m textures.build precast_white@b    # same surface, another seed
uv run python -m textures.check --seeds            # contract check, plus two byte-for-byte rebuilds
```

The full library is 144 jobs and 0.9 GB. It took 191 s on the M5 on 2026-12-22 (330 s earlier the same day, when the machine was swapping). The same code and seed give identical files, whatever the thread count, because the FFT worker count is fixed. The build runs at low priority with at most 3 processes (`--jobs`) of 3 threads. Images are replaced atomically, so readers never see half a file. The first run after an edit also compiles numba kernels.

## Output

```
build/textures/
  <name>/            albedo.png (sRGB)  normal.png (OpenGL, +Y up)  orm.png (occlusion, roughness, metalness)  height.png (16 bit)  meta.json
  <name>@<variant>/  same, another seed or colourway
  detail/<layer>.png + .json
  decals/<name>/  signs/<name>/  foliage/<name>/     albedo.png (RGBA, straight alpha)  normal.png  orm.png  meta.json (size_m, anchor, surface)
  manifest.json      every meta.json in one file
```

- Image row 0 is the top of the texture, so v grows upwards from the last row. On walls, +v is up: streaks, runs and board joints rely on it.
- Heights are real. `height_mm = height_min_mm + value * (height_max_mm - height_min_mm)`. Normals come from the same millimetres, so no material needs a strength setting.
- Normal detail that downsampling removes is added to roughness. Mips made at runtime need the same treatment.
- In `foliage/`, `orm.r` is transmission (0 at veins, 1 in thin lamina), not occlusion.
- `anchor`: `top` hangs from the edge that caused it (coping, sill, bolt). `strip` repeats along x. `bottom` is a stem. `centre` has faded edges.

## Table flags in materials.toml

| Key | Meaning |
|---|---|
| `detail` | Close-range layer. RG = tangent normal xy, B = albedo gain / 2, A = roughness offset + 0.5. All four average to neutral, so it fades by mip. **Repeat size differs per layer (0.1 to 0.5 m): read `tile_m` in its json.** Add its normal xy to the base, multiply the albedo, add the roughness. Fade out by about 2 to 3 m. |
| `relief = "parallax"` | The height map is deep enough to need parallax and a marched sun shadow: gravel, ballast, setts, pavers. |
| `pattern = true` | Joints, laps or courses line up across the tile. Stochastic tiling would cut them. Use the `@b` seed on the neighbouring building instead. |
| `tint = true` | Neutral albedo, multiplied by a hue from the `[tint]` table, index `floor(COLOR_0.b * length)`. |

At 0.4 m a 1080p frame resolves about 0.4 mm. A 3 m tile at 2048 holds 1.5 mm. The detail layer closes that gap, and without it every wall goes soft at arm's length. It is part of the material, not an extra.

## How it is made

`core.py` holds the periodic domain in millimetres: band-limited Gaussian fields, warp, blur, horizon occlusion, normals and the writer. `events.py` holds what happens to a surface:

- `drag`: a tool swept along an arc. It flattens to the local mean, scores the surface with its own edge profile and leaves a ridge. It makes floats, trowels, brushes, rollers, power-float blades and scratches.
- `cracks`: map cracking. Tips that grow through a weakness field, keep a heading, fork and stop against older cracks. For one long break use `decals.fracture`: grown cracks curl up when they run for metres.
- `spots`: voids, chips, drips and lichen, with a power-law size distribution.
- `runoff`, `weep`: water released at a point follows gravity and relief and deposits less as it goes.
- `timber`: rings of a log cut by a plane, with fibres that part round knots. It feeds oak, decking, plywood and the boards pressed into concrete.

`stones.py` drops rounded convex polyhedra onto a pile. Each slides to a local pocket and rests on what is below, and keeps its own block of 3D rock for colour. Gravel, ballast and soil use the drop; asphalt, terrazzo and sand set stones at a level in a binder. `paving.cells` gives exact distances to the walls of arbitrary periodic Voronoi cells: setts, granite crystals, zinc spangle.

Colour, roughness, normal and height always come from the same event fields. When you add a mark, change all four.

Signs read their wording from `src/game/story/world.json`. A new sign needs an entry there and, for a notice, a row in `signs.STYLE`. Fonts are under the SIL Open Font License, with the licence beside each file. The municipal mark and all pictograms are drawn in code. Red is used only for the hydrant sign and prohibition rings.

## Looking at it

```sh
uv run python -m textures.preview concrete_raw --scans --photos 2   # CPU, seconds, no GPU lock
uv run python -m textures.sheet concrete_raw                        # Blender Cycles under the GPU lock
uv run python -m textures.decal_sheet decals|signs|foliage [names]
uv run python -m textures.fetch_scans                               # comparison scans, 270 MB, CC0
```

Sheets land in `build/textures/_sheets/`. `sheet` is the evidence: sun and sky from `world.toml`, exposure set so a white sunlit floor reads 1.0, views at 0.4 m, 1.5 m, grazing, and 8 m over a 12 m stretch, with photoscans in the same light and photographs below. Walls are lit from 52 degrees off their normal to rake the relief. `preview` shades like the game (parallax, marched shadow, one bounce) and is close enough to iterate on, but darker and less warm than Cycles.

## State, best first

Judged on 2026-12-22. 27 rows have a Cycles sheet, `_sheets/<name>.png`. `aluminium_brushed`, `rust` and `ceiling_tile` were corrected after theirs and rechecked only in the CPU previewer. 13 rows have only the previewer (`_sheets/preview_rest_2.png`), because the GPU lock was never free for them: rubber_floor, glass_facade, glass_clear, fabric_awning, plastic_white, soil, brick_common, solar_glass, ballast_rail, foliage, bark, terracotta, paint_colour. Run `textures.sheet` on those 16 next. gravel_roof, render_white, brick_common, galvanised, solar_glass, precast_white and paver_roof were also seen in the running game (`render-block` scene), before their last corrections.

"Photographic" means I would defend it beside the photograph at every distance on the sheet.

| Verdict | Materials | What still gives them away |
|---|---|---|
| Photographic | gravel_roof, calcada (and @basalt), concrete_raw, brick_common, terrazzo, render_warm, ballast_rail | Gravel lacks bald spots, leaves and twigs: scatter props or decals. Board-marked concrete shows its 3 m course order beyond 8 m, so alternate with `@b`. |
| Photographic near, plain at distance | render_white, precast_white, membrane_white, asphalt, paver_roof, granite_kerb, soil, tile_white_glazed | Large plain surfaces need their events: leaks, sill runs, patches, tar and trench decals, plus the vertex dirt channel. Pavers repeat every 2 m unless the city varies tone per slab. |
| Good | concrete_screed, bitumen_mineral, galvanised, timber_oak, timber_deck, plywood_form, carpet_office, ceiling_tile, fabric_awning, rubber_floor, terracotta, solar_glass, steel_painted_white, steel_painted_dark | Screed is less crisp than the scans in the 5-15 mm band. Zinc needs a real reflection to live. Painted steel repeats every metre on large doors. |
| Acceptable | enamel_white, plastic_white, paint_colour, plasterboard, aluminium_brushed, glass_facade, glass_clear, rust, foliage, bark (and @plane) | Mostly correct because they are nearly plain. Rust has little structure above 30 cm. Aluminium has no anisotropic highlight unless the renderer adds one. |
| Weak | copper_patina, bark@pine, leaf cards seen closer than about 1 m | Copper mottling reads as noise, not as run-off from seams. Pine plates are too even. Leaf cards look illustrated: flat lighting per leaf, no holes or curl. The plane leaf outline is wrong (it looks like oak). |

Tile sizes were checked in the renderer for gravel_roof, brick_common, render_white, paver_roof, precast_white, solar_glass and galvanised. The rest have been seen only on sheets.

## Discarded approaches

- **Bark from merged Voronoi columns.** It gave scribbled contour lines. Zero lines of a field stretched up the trunk close into lens-shaped plates, which is what bark does.
- **Paint chips with strong outline harmonics.** They look like flowers. Use weak harmonics plus a broken edge.
- **Slow hue variation in concrete and white paint.** Anything above about 1 % reads as pink and blue clouds. Vary value, not hue.
- **Screed coloured by smooth noise.** It looked like fur from afar. Worn concrete is a thin skin with crisp holes in it, so threshold a skin field and darken what shows.
- **Cracks in stochastically tiled surfaces.** The renderer tiles rows without `pattern` in patches, so a crack ends at a patch border like a stray hair. Long unique marks are decals.
- **White rust and wet stain inside the zinc tile.** It read as confetti on ducts. The tile is even, matt zinc, and `white_rust_*` decals go under seams.
- **Full albedo range in gravel.** Self-shadow already supplies the contrast. `even=0.6` compresses the stones towards their mean.
- **Smooth albedo in 8 bits without dither.** A near-uniform white splits into pink and green contours one step apart. `to_srgb8` dithers.
- **Fractal shorelines for puddles.** Drying water has a smooth edge. Use a steep spectrum.

## Adding or changing a material

1. Collect photographs and a scan of known size. Add them to `SCANS` in `fetch_scans.py` and `PHOTOS` in `sheet.py`.
2. Write a function with `@surface("name", scale)`. `scale` supersamples. Use it for anything with cliffs, such as stones, chips and joints.
3. Add the row to `materials.toml`. Ids are dense and never change.
4. Iterate with `preview`, confirm with `sheet`, then run `check`.
