# Visual standard

What a photograph of Alvar would look like, as numbers and checks. Use it to judge screenshots from the running game.

- References live in `reference/media/visual/<category>/` (local only, never committed). `rooftops/151` below means `reference/media/visual/rooftops/151.*`. Each folder has a `sources.json` with URL, author, licence and why the image was kept.
- 466 images were kept from about 1,030 candidates. All were looked at on contact sheets about 480 px wide. About 40 were studied larger.
- Evidence tags: **[M]** measured here, **[C]** building code or manufacturer text read here, **[E]** estimate from the photographs or common practice. Treat [E] as a starting point, not a fact.

## How to review a screenshot

```
uv run tools/reference/compare.py SHOT.png reference/media/visual/camera/096.png reference/media/visual/rooftops/151.png \
  --box lit=x,y,w,h --box shade=x,y,w,h --out build/reference/sheet.jpg
```

1. Open the sheet. Walk the 25 cues in section 4 by eye, in order. They decide.
2. Box one sunlit and one shaded patch **of the same material**. Compare with section 1.
3. Read the table. Red means outside the middle 80 % of 365 photographs. Real photographs go red too: `rooftops/151` does on four rows. Red is a reason to look, never a verdict.

## 1. Measured targets

### Light, scene-linear (render and bake)

From 8 clear-sky panoramas (`tools/reference/measure_hdri.py`), sun at 33-53°, median 43°. 48 were downloaded. The 8 are those with a sun-to-sky ratio on the ground of 4-10. The other 40 had a clipped or badly rebuilt sun, the wrong sun height, or haze. White is albedo 0.75.

| Quantity | Median | 10-90 % |
|---|---|---|
| Sunlit to shaded horizontal roof, open sky | 7.6 | 6.5-8.6 |
| Sunlit to shaded white wall, dark floor (albedo 0.2) | 8.0 | 6.0-9.1 |
| Sunlit to shaded white wall, **pale floor (albedo 0.6)** | **3.9** | 3.1-4.5 |
| Sunlit roof to sunlit wall facing the sun | 0.91 | 0.77-1.19 |
| Shaded roof b* against the sunlit roof (sky light only) | -31 | -37 to -22 |

The floor sets the shade. A wall above a white roof has half the contrast of the same wall above asphalt. If shaded walls look the same over both, bounce light is missing.

Sky luminance as a multiple of the sunlit white wall [M]:

| Elevation | Toward sun | 90° to sun | Away from sun | B/R away |
|---|---|---|---|---|
| 3° | 0.45 | 0.18 | 0.15 | 1.1 |
| 8° | 0.42 | 0.20 | 0.14 | 1.4 |
| 15° | 0.35 | 0.14 | 0.14 | 2.7 |
| 25° | 0.31 | 0.12 | 0.10 | 3.4 |
| 35° | 0.28 | 0.10 | 0.07 | 3.6 |
| 50° | 0.26 | 0.09 | 0.06 | 3.7 |
| 65° | 0.17 | 0.09 | 0.06 | 3.4 |
| 80° | 0.11 | 0.09 | 0.07 | 3.1 |

- The sky is **darker than a sunlit white wall in every direction** except the glow around the sun. The darkest part is opposite the sun at 50-65°.
- Several of these sites are high and dry, so expect a coastal sky to be brighter. Accept 0.08-0.20 away from the sun [E].
- Below 10° the sky turns pale and nearly neutral. Values at 3° include trees and buildings, so they are the least reliable.

### The finished picture, display-referred

| Quantity | Target | Basis |
|---|---|---|
| Sunlit white wall or roof | sRGB 185-228, linear 0.50-0.73 | [M] lit patches in 7 frames |
| Sunlit to shaded, same material | **3.3-6.5** typical, seen 1.7-8.6, median 4.4 | [M] 7 pairs: `camera/058 059 080 096 097`, `streets/035`, `rooftops/151` |
| Shade b* against sunlit | **-5 to -12** typical, seen +0.6 to -12 | [M] same pairs. Mirror's Edge `games/040`: -38 |
| Clipped to white | under 1 % (action camera 90th percentile 0.8, all photographs 1.7) | [M]. Agrees with the 2 % limit in G1 |
| Lightest 1 % of the frame | L* 85-99, median 94 | [M] 40 action-camera frames |
| Darkest 1 % | L* 0-14, median 3.4 | [M] same. Blacks are usually lifted, but one frame in ten crushed 13 % or more |
| Median chroma, sky excluded | 2.4-11, median 5 | [M] same |
| 95th percentile chroma | 10-35, median 17 | [M] same. Games median 41 |
| Pixels with chroma over 60 | 0 in most frames | [M] same. Games median 0.9 % |
| Sharpening halo | 4-12 % of the edge step, 1-2 px wide | [M] action camera 1.2-12.3, median 6.7. Mirror's Edge 1.6 |
| Edge width, 10-90 % | 1.5-2 px at 1080p | [M] |
| Sky chroma high in frame | 18-40 | [M] 12 frames |

**Highlight roll-off.** Exposure is set so white walls sit below the limit, then a soft shoulder holds them. The histogram has a hump near 200-230 and falls to almost nothing at 255 (`camera/096`). A spike at 255 is a render or an exposure error (`games/040`, 10.5 % clipped).

**White balance.** One balance for the whole frame. Lit whites are neutral to slightly warm. Shade goes blue only as far as bounce light allows, and turns warm near ochre or paving: a soffit lit only by stone paving read +10 b* (`white-city/045`).

**Noise.** Not established for action cameras: every video had been compressed, which removes it. Use fine luma noise in shade that a viewer cannot name, and none in bright areas [E].

**Distortion.** The sea horizon in `camera/003` bows by roughly 5 % of frame height across the frame, a quarter of the height above centre. The fit is rough (15 px residual, tilted camera). Straight lines through the centre stay straight. Use mild barrel, not fisheye.

**Vignetting.** Not separable from scene content: corner against centre was -0.24 stops with a middle half of -1.2 to +0.5. Keep it under 0.3 stops [E]. A visible dark ring is a game cue.

**Contrast with distance.** In `distance/017` contrast (Michelson, 3rd to 97th percentile) falls 0.96 near, 0.86 in mid city, 0.42 at the ridge, while the darkest tones rise from 0.007 to 0.20. In hazy `distance/049` it falls 0.71, 0.30, 0.21. **Darks rise first. Whites barely change.** Distances were not surveyed. To set fog use `contrast = exp(-3.9 d / V)` with visibility V = 40 km for dry air after rain [E]:

| Distance | 1 km | 5 km | 10 km | 20 km |
|---|---|---|---|---|
| Contrast kept | 0.91 | 0.61 | 0.38 | 0.14 |

### Which metrics discriminate

AUC is the chance that a random photograph scores above a random game frame. 0.5 is useless; 0 and 1 are perfect. 38 game frames (Mirror's Edge, its remix, Catalyst, Unrecord, Bodycam) against 43 action-camera frames and 199 stills. The last column compares 20 photographs with **the same photographs after H.264**.

| Metric | Action camera | Stills | H.264 only | Verdict |
|---|---|---|---|---|
| `vivid_%`, `chroma_p50`, `chroma_p95` | 0.14-0.19 | 0.19-0.22 | 0.53-0.57 | **Trust.** Catches stylised games. Unrecord passes it |
| `halo_%` | 0.66 | 0.82 | 0.62 | Useful. Stills are inflated by thumbnail resizing |
| `plain_drift_%` | 0.33 | 0.28 | 0.36 | Weak. Compression alone moves it as much |
| `clipped_%`, `white_spike` | 0.35 | 0.41-0.44 | 0.47-0.56 | Weak on average, decisive when large |
| `--box` lit/shade and b* | - | - | - | **Trust**, if both boxes are one material and `contrast` is under 0.25 |
| `noise_floor`, `dead_flat_%` | 0.47-0.51 | 0.84, 0.16 | **0.90, 0.06** | **Do not trust.** They detect video compression, not games |
| `texture_p50`, `spectrum_slope`, `edge_width_px`, `noise_dark/bright` | 0.37-0.52 | 0.24-0.82 | 0.38-0.61 | Compression and lens, not realism |
| `L_*`, `crushed_%`, `sky_*` | 0.29-0.65 | 0.33-0.67 | 0.37-0.57 | Exposure guidance only |

**No metric here separates a good photoreal game from footage.** Unrecord sits inside the photographic range for chroma and halo. The numbers catch gross errors. The cues below catch the rest.

## 2. What a real rooftop holds

### Counts per 100 m²

Counted in single photographs. Areas are estimated from known sizes such as 1 m roofing laps, so allow ±40 % [E].

| Roof type | Example | Large plant | Small penetrations | Other |
|---|---|---|---|---|
| Institutional felt | `rooftops/044` | 0 | 5-6 vents and cowls | 3 rooflights, 4-5 lightning rods on weights, about 30 conductor holders at 1 m |
| Commercial white membrane | `rooftops/151` | 1-2 package units, 0.7 fan | 3 pipe boots | 1 condensate or gas line, 5+ patches, 20+ bits of debris |
| Dense condenser roof | `rooftops/089` | 13 condensers in rows | few | ducts on sleepers, one louvred box |
| Quiet gravel roof | `rooftops/007` | 0.3 condenser | 1 | 2 rooflights, bare patches at edges |
| Mediterranean house or flats | `rooftops/018 103 111` | 1-2 solar collectors with tank, 1-3 condensers | 1-3 flues | stair head, dish or aerial, railing, laundry, chairs, stored pipes |

**Use this mix.** Of ten roofs: three quiet, four ordinary, two dense, one lived in as a terrace. Uniform density is as false as emptiness. Within a roof, 60-70 % of the area is clear and plant clusters near the stair head, the riser and the edge away from the street [E].

### Why things are where they are

- **Drainage.** Falls are 1-5 % [C]. Outlets sit at least 0.5 m from walls [C]. A roof fully enclosed by parapets with one downpipe needs an overflow through the parapet [C]. Stains, silt and algae gather on the line to the outlet.
- **Edges.** Membrane turns up walls at least 200 mm above the finished surface [C], ends under a metal bar with screws or a flashing, and is sealed. No wall meets a roof in a bare 90° line (`rooftops/174 169`).
- **Joints.** Movement joints at most 15 m apart; fixed paving also has joints at most 5 m apart [C]. Membrane laps about 1 m apart (`rooftops/044 213`).
- **Gravel.** 16-32 mm stones, at least 50 mm deep, only on falls under 5 % [C]. It thins at corners and is kept back from outlets.
- **Plant** stands on a wrapped curb, steel rails on rubber feet, or concrete blocks. It never touches the membrane directly (`rooftops/153 202 254`).
- **Every machine has a tail**: insulated refrigerant pair or duct, power through an isolator within reach, and a condensate line to a drain. Follow each to a wall, riser or boot. A machine with no tail is a prop.
- **Pipes and trays** run parallel to walls, on sleepers or feet every 1-2 m [E], and cross walkways under a step-over (`rooftops/043`).
- **Condensers** need over 50 mm behind and, with walls on three sides, over 300 mm in front; a wall facing the outlet is 1.2 m high or less [C, Daikin RXM20-35M].
- **Penetrations** each have a boot with a clamp, or a tar collar (`rooftops/159 054`).
- **Access.** Walkway pads or pavers link the door to the plant (`rooftops/168 180 254`).
- **Masts** use ballast blocks or a tripod, with looped spare cable (`rooftops/043 184`).

### Dimensions

| Element | Size | Tag |
|---|---|---|
| Guarding, drop up to 6 m | 0.90 m high or more | [C] |
| Guarding, drop over 6 m | 1.10 m high or more | [C] |
| Parapet, roof not open to people | 0.3-0.6 m | [E] |
| Parapet thickness | 0.15-0.30 m | [E] |
| Coping | 30-60 mm overhang, 2-3 m lengths, 5-10 mm joints, falls inward | [E] |
| Stair handrail | 0.90-1.10 m high; tube 40-50 mm | [C]; [E] |
| Railing posts | 1.0-1.5 m apart | [E] |
| Split condenser, small | 765 x 550 x 285 mm, feet 574 x 311 mm | [C] |
| Split condenser, two fans | 0.9-1.0 x 1.3-1.4 x 0.35 m | [E] |
| Package unit | 2-3 x 1.2-2 x 1.2-1.6 m on a 0.3 m curb | [E] |
| Air-cooled chiller | 3-9 x 2.2 x 2.3 m | [E] |
| Rectangular duct | 0.3-1.2 m sides, flanges every 1.2-1.5 m | [E] |
| Stair head | 2.5-3.5 x 4-6 m, 2.4-2.8 m high | [E] |
| Rooflight | 1.0-1.2 m square, curb 0.15-0.30 m | [E] |
| Cable tray | 100-600 mm wide, 50-60 mm deep | [E] |
| Vent pipe | 75-110 mm diameter, 0.3-1 m high | [E] |
| Extract cowl | 0.4-0.8 m diameter, curb 0.3 m | [E] |
| Fixed ladder | rungs at one pitch of 225-300 mm; 400-600 mm clear width | [C], ISO 14122-4 preview; [E], trade source |
| Ladder fall protection | needed above 3 m; cage starts 2.2-3.0 m up, 650-800 mm clear | [C] preview; cage start from a trade source |
| Roof door | 0.8-0.9 x 2.0-2.1 m, sill 0.15-0.20 m | [E] |
| Window module | 1.2-1.5 m wide, sill 0.9-1.1 m, reveal 0.10-0.25 m | [E] |
| Curtain-wall pane | 1.2-1.5 m wide, floor height 3.3-4.0 m | [E] |
| Balcony | 1.0-1.5 m deep, slab 0.15-0.20 m | [E] |
| Stairs | tread 280 mm or more, riser 130-185 mm | [C] |
| Kerb | 0.10-0.15 m high, 0.12-0.15 m wide | [E] |

Sources: Spanish building code [DB-SUA](https://soluciones-cte.com/documents/DB%20SUA%202019.pdf) (2019 mirror) and [DB-HS 1](https://normatia.com/es/normativa/cte-db-hs/2022/seccion-hs-1-proteccion-frente-a-la-humedad/) (2022 mirror), [Daikin installation manual](http://www.daikintech.co.uk/Data/Split-Sky-Air-Outdoor/RXM/2016/RXM-M2V1B/RXM20-35M2V1B_IM_3PEN386697-2C.pdf), [ISO 14122-4 preview](https://cdn.standards.iteh.ai/samples/61283/f3f5b84931a74f4f890b2047d720adcb/ISO-14122-4-2016.pdf), [ladder trade guide](https://metronel.com/blog/fixed-ladder-safety-cage). Spanish rules stand in for a fictional country. Portuguese rules were not checked.

## 3. Ageing by material

Water, touch, sun and repair cause nearly all of it. Ask which one before adding dirt.

| Material | Where and what | Why | See |
|---|---|---|---|
| White render | Grey vertical runs below sills, copings and slab ends; clean under deep eaves | water drops its dust where it leaves an edge | `white-city/001 materials/023` |
| | Grey-green or flaking band in the lowest 0.2-0.6 m | splash and rising damp | `white-city/101` |
| | Corners rounded and chipped, hand grime by doors and rails | contact | `white-city/016 materials/008` |
| | Rectangular patches in a slightly wrong white, with roller edges | repair | `white-city/012 camera/092` |
| Limewash | Soft layered patches, chalky, older colours below | many thin coats | `materials/003` |
| Precast | Dark run under **every** joint, drip-free zones between | joints collect water | `infrastructure/117 materials/026` |
| Raw concrete | Board marks, tie holes, dark tops, pale runs | casting, then water | `rooftops/046 materials/052` |
| Steel fixings | Narrow orange runs, strongest at the source, fading down, stopped by ledges | rust carried by water | `materials/017 032 infrastructure/103` |
| Painted steel | Chips at edges, welds and hand height; rust creeps under paint | contact, thin paint | `rooftops/210 materials/021` |
| Galvanised | Spangle when new, dull grey later, white bloom where wet, rust at cut edges and screws | zinc loss | `rooftops/202 materials/081` |
| White membrane | Ponding rings, silt, footprints, dirt on raised laps, bright new patches on grey | water, traffic, repair | `rooftops/154 105 165 160` |
| Bitumen felt | Shiny black bleed at laps, bald granules, tar collars, silver paint over black | heat, wear, repair | `rooftops/054 162` |
| Gravel | Bald spots by edges and routes, weeds at outlets | wind, feet, silt | `rooftops/047 051` |
| Coping | Lichen on sun side, algae on inner edge, polished where touched | damp and contact | `rooftops/117 122 264` |
| Asphalt | Polished wheel tracks, sealed cracks, square trench patches, oil in bays | traffic, utilities | `materials/013 062` |
| Calçada | Tops polished, joints dark or mossy, dips and replaced areas | feet, roots, repair | `materials/066 069 073` |
| Glass | Dust at the bottom of panes, drip marks from the top frame | rain, missed cleaning | [E] |

Two days after rain: horizontals are dry with faint tide lines, outlets and north corners still damp, dust partly washed off verticals.

## 4. The 25 cues, ranked

Ranked by how fast each breaks the illusion, by judgement from the side-by-sides. Each check is pass or fail.

| # | Cue | Reference | Check |
|---|---|---|---|
| 1 | White holds tone in sun | `camera/096` | Box a lit white wall: sRGB 185-228, grain and joints visible |
| 2 | Shade is open and mildly blue | `camera/097` | Same material lit/shade 3.3-6.5, b* shift no further than -12 |
| 3 | Bounce light changes with the floor | `white-city/023` | Undersides are brightest near lit ground and take its colour |
| 4 | Colour is scarce | `rooftops/151` | Median chroma under 11, almost nothing above 60 |
| 5 | No large plain surface is uniform | `camera/058` | Any 2 m of wall or roof shows at least three slow tone changes |
| 6 | Dirt has a cause | `white-city/001` | Trace five stains to an edge, joint, fixing or drain. One orphan fails |
| 7 | Edges are soft and damaged | `materials/008` | At 2 m every corner shows a radius or highlight, and some chips |
| 8 | Junctions are built | `rooftops/174` | Wall to roof shows upstand, flashing and sealant, not a line |
| 9 | Objects are fixed and fed | `rooftops/254` | Every machine has feet, a pipe or cable, and an isolator |
| 10 | Contact shadows | `camera/080` | Nothing floats: dark line under feet, hands, rails and curbs |
| 11 | Shadow edges soften with distance | `camera/097` | Edge is sharp at the foot and about 10 mm wide per metre of throw |
| 12 | Repairs and mismatches | `rooftops/165` | At least two repairs per 100 m² of roof, each a different age |
| 13 | Nothing repeats | `rooftops/115` | No matching stain, crack or prop pose twice in frame |
| 14 | Lines are not quite straight | `rooftops/162` | Laps, cables, railings and gravel edges wander by millimetres to centimetres |
| 15 | Glass reflects a bent world | `glass/022` | Reflected straight lines break or bow at every pane |
| 16 | Glass shows sky high, rooms low | `glass/003` | Reflection rises toward grazing angles; blinds differ by window (`glass/036`) |
| 17 | Sky is darker than white walls | `camera/096` | Sky away from the sun is under half the lit wall in linear light |
| 18 | Sky pales to the horizon | `distance/065` | Lowest 10° is paler and less blue, with no hard band |
| 19 | Distance lifts blacks | `distance/017` | Darkest far tone is lighter than darkest near tone; far whites stay |
| 20 | Fine clutter exists | `rooftops/111` | Within 10 m find cable, clip, screw, tag, leaf and bit of rubbish |
| 21 | People have been here | `rooftops/269` | Laundry, chair, plant pot, tool or sign in every wide view |
| 22 | Camera sharpening | `camera/101` | Halo 4-12 %, 1-2 px. Zero looks rendered, over 15 % looks cheap |
| 23 | Sun in frame veils | `camera/011` | Contrast drops across the frame and blacks lift. No neat ghost chain |
| 24 | Metal is dull | `materials/081` | Reflections on zinc are broad and uneven, with dents and seams |
| 25 | Blur follows motion | `camera/018` | Frame edges smear in fast turns while the direction of travel stays readable |

Cue 11 follows from the sun's 0.545° disc in `world.toml`: a penumbra is about 9.5 mm per metre.

## 5. Traps

| Category | How games and generated images get it wrong | Do instead |
|---|---|---|
| White city | Pure white plus bloom (`games/098 099`), or cyan shade (`games/040`) | Lower exposure, keep albedo 0.62-0.80, let bounce fill shade |
| | Every building the same white | Vary warmth, age and finish per owner, with visible party lines |
| Rooftops | Large clean slab tiles, a few clean boxes, saturated walls (`games/056 085`) | Section 2 counts, laps, patches and services |
| | Generated images: ducts that end nowhere, fused fans, railings that dissolve | Trace every run end to end |
| Glass | Perfect mirror, or uniform blue panel | Tilt and bow each pane, show rooms behind |
| Materials | Even grunge everywhere, equal wear on all edges | Cause first, then dirt. Leave clean areas |
| | One roughness; everything slightly shiny | White render and dry concrete show almost no highlight |
| Streets | Straight kerbs, no meters, cables, drains or signs | Services on every facade, parked cars, patches |
| Structures | Viaducts with no drains, joints, bearings or parapet runs | `infrastructure/110 116 117` |
| Interiors | Even light, no switch, socket, vent or skirting | Light falls off fast from windows (`interiors/017`); marks where furniture stood (`interiors/031`) |
| Distance | Blue fog laid over everything, or crisp to the horizon | Lift darks with distance, keep whites, lose detail to grain |
| Sea | Regular sparkle texture, white band | Discrete points, dense centre, ragged edge (`distance/035 infrastructure/066`) |
| Camera | Black mask, heavy fringe, strong vignette, film grain (Bodycam) | Quiet optics. The body-camera look is a costume; exposure and motion carry it |
| | Unrecord hides weak areas in crushed black: 2-38 % of the frame | Our daylight has nowhere to hide. Fix the surface |

**What Mirror's Edge gets right:** bounce light on white, colour used with restraint of placement, readable silhouettes, believable plant shapes. **What still reads as a game:** clipped whites, cyan or violet shade, spotless repeated slabs, sharp corners, no repairs, no cables, no people.

## 6. Not established

- Action-camera noise, vignetting and exact distortion: footage was compressed and no calibrated clip was found.
- Haze against true distance: no surveyed distances. The table is a formula with an assumed visibility.
- Light ratios rest on 8 panoramas, none from the Portuguese coast. The display ratios rest on 7 pairs.
- Roof densities come from single photographs, few of them Portuguese. No plan or survey was used.
- Thin sets: Portuguese hospitals, plant rooms, and eye-level roofs in Lisbon or Porto. Openverse and Commons limited anonymous search.
- Images generated by AI were not collected or measured. Those traps are from general knowledge.

## Rebuilding

`tools/reference/library.py` fetches, sheets and files images. `compare.py --calibrate DIR...` rewrites `photo_ranges.json`. `compare.py --separate PHOTOS -- GAMES` prints the AUC table. `measure_optics.py` gives band contrast, corner falloff and horizon bow.
