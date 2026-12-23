# Renderer

Owner: render lead. Code: `src/render/`, `pipeline/bake/`, `src/scenes/render-block.ts`, `tools/perf.mjs`.

## Use it

```ts
import { FlowRenderer, QUALITY } from '../render/renderer';

const flow = await FlowRenderer.create(app, QUALITY.high);   // in AppScene.init
await flow.loadWorld('/assets/world', (done, total) => {});  // folder with world.json, light.json, light/
flow.dynamic.add(mesh);                                      // any three.js mesh
flow.effects.spawn({ kind: 'dust', pos, normal, strength: 1 });
flow.time = simTime;                                         // water and wind follow slow motion
flow.render(app.camera, dt);                                 // in AppScene.render, once per frame
flow.resetHistory();                                         // after a teleport or a hard cut
```

- **Moving objects.** Add `MeshStandard`, `MeshPhysical` or node materials to `flow.dynamic`. Skinning, instancing and morphs work. Base colour, normal, roughness, metalness and emissive are used. three.js lights are ignored: sun, probe light, shadows and reflections come from the renderer. Everything in the scene casts a shadow within 42 m. Transparent three.js materials are not supported; ask for a forward pass.
  A node material may write four numbers for the G-buffer, all 0 if it does not: `flowShut` (how shut in a point is), `flowThin` (share of light that passes through a sheet), and `flowLayered` 1 with `flowKind` for materials that need their own answer to light, see "Skin and hair".
- **See-through parts of moving objects.** `flow.clear.add(mesh, 'pane' | 'rotor' | 'beam', params)` draws a mesh over the lit image (`clear.ts`, `wgsl/clear.wgsl`): scratched acrylic, a rotor as the shutter sees it, a laser beam. `HeroLoader` does it for hero props. Not in the depth buffer, not in shadows.
- **Baked occlusion on moving objects.** A node material may assign `property('float', 'flowShut')`, 0 open to 1 closed.
- **Camera.** `camera.fov` is the vertical field of view through the centre of the lens. The renderer builds its own projection (reversed infinite depth, jitter, lens), so changing `near` or `far` does nothing. The near plane is 4 cm.
- **Optics.** `flow.optics` holds distortion, shutter, glare, noise, sharpening, vignette, fringe, exposure bias and auto exposure. Each can be set to 0 alone. `ACTION_CAMERA` is the default and `PLAIN_CAMERA` switches everything off.
- **Depth of field.** `optics.focus` in metres and `optics.aperture` as the f-number of a full-frame lens with the camera's field of view. Both must be set. Without them no pass runs and no memory is taken. A wide lens hardly blurs, as in reality: at 74 degrees even f/1.4 is sharp from 3 m on.
- **Exposure.** The meter opens until a room a hundred times darker than the street is bright and lets the windows go; it takes about two seconds. White balance follows half of the way when a whole view is lit by blue light only.
- **Quality.** `QUALITY.low | medium | high | ultra`. With `minScale < scale` the renderer lowers the internal resolution when GPU frames run over 14.8 ms and raises it again below 12.8 ms. `detail` stretches the distances of the levels: at 0.55 (High) the finer one lasts almost twice as far, for no measurable time.
- **Pixels.** The picture has at most 3 million (`MOST_PIXELS` in `src/core/app.ts`). On a laptop screen of 5.1 million the last passes alone took 5.5 ms and the internal scale stayed at its floor of 0.54; now it runs at 0.73 to 0.85, on High instead of Medium, in less time.
- **Effects.** `dust`, `chips`, `sparks`, `foam`, `smoke`. `color` takes the linear colour of the material that was hit.
- **Units of light.** A white Lambertian surface that faces the sun has radiance 1. Use this for emissive values.

## Frame

1. Static shadow cascades, only when the camera has left the inner region of one. At most one per frame. Every cascade always draws the same level of detail.
2. Cull: pick levels for all chunks and prop copies, list their clusters, test each against the frustum, its facing and last frame's depth pyramid. Draw the survivors into the G-buffer.
3. Build the pyramid, retest what was rejected, draw the rest, then decals.
4. three.js draws moving objects into the same G-buffer and into two small shadow maps.
5. Ambient occlusion (half resolution), reflections, lighting, sky, sea, aerial perspective.
6. Clear glass and particles over the lit image.
7. Temporal resolve to output resolution and through the lens, exposure, depth of field if asked for, motion blur, glare, tone curve.

G-buffer: albedo or F0 as a square root plus metalness; octahedral normal, roughness, class; irradiance or emission; baked sun, micro occlusion, relief sun; motion of moving objects.

| File | Holds |
|------|-------|
| `renderer.ts` | frame graph, targets, quality, optics |
| `world.ts`, `pack.ts`, `free-list.ts` | pools, levels, instances; mesh files to pool format (also in a worker) |
| `wgsl/cull.wgsl`, `wgsl/geometry.wgsl` | visibility; how vertex shaders fetch a corner |
| `light.ts` | light atlas, probe zones, reflections, their loading |
| `dof.ts`, `wgsl/dof.wgsl` | depth of field |
| `wgsl/world.wgsl` | uber-material, weathering, relief, curtain-wall glass with rooms, decals |
| `wgsl/lighting.wgsl`, `wgsl/shadow.wgsl` | sun, soft shadows, sky, sea |
| `wgsl/reflect.wgsl`, `wgsl/probes.wgsl`, `wgsl/prefilter.wgsl` | screen-space rays, box-projected probes, their mips |
| `wgsl/ao.wgsl` | occlusion that skips what the bake already holds |
| `wgsl/temporal.wgsl` | anti-aliasing, upscaling, lens |
| `wgsl/camera.wgsl` | exposure, motion blur, glare, tone curve, sharpening, noise |
| `wgsl/forward.wgsl`, `effects.ts` | clear glass, particles |
| `dynamic.ts` | bridge to three.js |
| `textures.ts`, `wgsl/compress.wgsl` | loading, mips, BC compression |

## Static world

**Models and instances.** A model is a chunk or a prop with its levels. The pools hold every level once. An instance is a chunk or a copy of a prop: place, turn, scale, tint, random value, where its light lies (96 bytes). `World.open` makes the tables, `put` and `drop` bring levels in and out; whatever levels are there cover all distances together.

**Drawing.** The visible index buffer does not hold vertex numbers. It holds (place in the list of visible clusters, corner of the cluster), so one draw covers all chunks and all copies, and equal corners still share a vertex shader run. Vertices are 24 bytes on a grid per level that keeps the exporter's coordinates exact, so neighbours meet without cracks.

**Room per view:** 262,144 clusters and 5 M triangles. What does not fit is left out and the console says so.

## Surfaces in one plane

`node tools/coplanar.mjs` finds triangles that lie in one plane, face the same way and look different: more than 60,000 m², mostly party walls of neighbours and windows painted on far levels. They took turns in front (z-fighting). `vs` in `world.wgsl` therefore moves every vertex a hair towards the camera, by material and then by element, at most 0.05 % of its distance, so the same one always wins. `hidden` in `cull.wgsl` and the decals (0.08 %) allow for it; keep the three in step. `tools/flicker.mjs` with `flicker.py` measures what still changes under a camera that creeps.

Faces that touch their neighbour got no light in the bake and were black, with a smear beside them. `baked` in `world.wgsl` holds everything to 40 % of what the nearest probes see.

## Bake

```
pipeline/bake/world.sh                    light what is missing or out of date
pipeline/bake/world.sh --all              everything
pipeline/bake/world.sh --only q14_2       these chunks
        --draft                           quick and noisy        WORLD=<folder> another world
```

- Light belongs to chunks, not to pages. `plan.py` gives every chunk a key from its own triangles, its charts, its copies of props and everything within 40 m, whatever the order in the files or the page numbers. A chunk with the same key keeps its file. The same goes for probe zones and reflections. Uncharted triangles narrower than 6 cm (`THIN`: pipes, wires) do not count, nor does the corner at which the mesh compression starts a triangle.
- Work is cut into blocks of 160 m. The bake runs on a frozen copy, in turns of about eight minutes at the GPU queue, and writes each block when it is done. Stop it and start it again at will.
- Time and size on the M5: **30 to 47 s and 0.2 to 0.7 MB for a block of the far city, 7.5 minutes and 5.1 MB for the densest block of the slice** (8.5 M texels). At 1,024 samples 1 M texels take about 50 s and 0.6 MB. A district at 4 texels per metre is about 26 pages, 60 MB and 1.5 hours by this rule; that is a calculation, not a measurement.
- Outdoor probe zones (60 m, a probe every 4 m) and one reflection above the roofs of each block are made by themselves. `world.json` lists only rooms, lanes and other places that need their own.
- Every copy of a prop gets the light on the six sides of its own box.
- `pipeline/bake/run.sh [--draft]` rebuilds the test block and its light. `atmosphere.py` when `world.toml` changes. `pack_textures.py` when `build/textures` changes.
- Change of the bake that alters light: raise `VERSION` in `plan.py`.

At run time all light stays in memory and arrives nearest first: 8 MB per page of 2048, 1.4 MB per reflection. Where a tile has not arrived, a surface takes probe light. If a tile does not fit the charts of its chunk, the console names the chunk.

What a chunk needs, beyond the contract in ARCHITECTURE.md:

- **Lightmap charts.** Put chart edges 0.02 texels outside texel centres, never exactly on them, and leave at least 2 texels between charts. A row that lies exactly on an edge is not rasterised, and a two-texel chart then has no light of its own and borrows it from a neighbour (glowing window sills). The test block uses 12 texels per metre close to the player and 0.6 for the backdrop.
- **No lightmap.** A vertex with `TEXCOORD_1` exactly (0, 0) is lit by the probe volume. Use it for pipes, rails, cables and other thin parts.
- **Triangle order.** Runs of 128 triangles in the index buffer become clusters. Sort by facing inside small cells (`meshkit.coherent`), or culling loses most of its value.
- **Coated glass** (`glass_facade`): `TEXCOORD_0.v` is 0 at a floor line. `COLOR_0` means storey height / 8 m, room width / 16 m, random id, occlusion. Red 1.0 marks an opaque panel between floors. Panes are assumed 1.5 m wide.
- **Rooms** need an entry in `probeVolumes` (box on the inner face of the walls, spacing 1.5 to 2.5 m) and one in `reflectionProbes`. The order does not matter.
- **Indoor chunks** need kind `interior`: no rain streaks, little dirt.
- **Laundry**: `sheet_cloth` swings by the red channel, 0 at the line, 1 at 1.2 m below.
- **Decals and signs** in `world.json`, keys `decals` and `signs`: name from `build/textures/decals` or `build/textures/signs`, centre, normal, up, optional size, opacity, flip. Stains fade out at 22 times their size, signs at 110 times.
- **Leaf cards**: `cards` in `world.json`, or `cards` inside a prop in prop space, which every instance then repeats. Name from `build/textures/foliage`; `pos` is where the stem starts, `up` the way it grows. Two-sided, alpha-tested, lit by the probe volume with light passing through. They cast shadows within 70 m. Beyond 45 m fewer, larger cards are drawn. The bake does not see them. Kinds with anchor `panel` (netting) neither thin out nor sway and keep their coverage. Each copy costs 64 bytes per card and cards are not culled: stay under 100,000.
- **Props**: `props` and `instances` as in `docs/city/export-format.md`, with their limits. Chunks of kind `water` are skipped, because the lighting pass draws the sea.

Without `light.json` the runtime warns in the console and shows flat placeholder light, so geometry can be reviewed before a bake. Any other missing file stops the load with its name.

How it works:

- Cycles bakes irradiance / pi. A light-path gate lets the sun light a surface only after one bounce, so sky and bounce come from one bake and direct sun stays real-time.
- Three more bakes with the normal tilted by 40 degrees give the dominant direction. The runtime uses it to make normal maps respond in shade.
- Sun visibility is a separate bake with the receiver turned to the sun.
- Dark walls get a local scale map, so 8 bits are enough for a lane that receives 1/50 of the light on a roof.
- A leak test marks texels that see the back of geometry; they take the value of their nearest good neighbour.
- The denoiser gets a constant albedo as a guide. Without it, it keeps noise in dark areas as if it were texture.

## Measure

`tools/gpu-lock.sh node tools/perf.mjs --scene render-block --passes` prints GPU timestamps. `--prove` plants a known load and fails if the numbers do not follow it. `--live --param run=1` measures while the scene moves the camera, which includes shadow refreshes. Without vsync the browser queues hundreds of frames, so the harness keeps two in flight and refuses a result with too few GPU samples. Never trust a run without the lock: other jobs use the same GPU.

Other checks:

- `node tools/shadow-holes.mjs`: is the runner's shadow closed? Every runner on gravel, paving and membrane, standing, running, sliding, rolling. Run it after any change to the resolve or the shadows.
- `python3 -I pipeline/bake/stress.py` writes a world of 60,000 copies and 10 M triangles; `?scene=city&world=/build/stress`.

## Temporal resolve, before you change it

Three things pull against each other, and each has broken the others once:

- A wire thinner than a pixel is missing from most frames. History knows its average, so the clip box stays open to the range seen lately, and a frame without the wire does not count as a change of light. Otherwise grilles crawl.
- In the shadow of a moving object the same patience locks alternate rows of pixels into a net (R-10). The lighting pass marks these pixels with a negative distance, and for about fifteen frames they get the strict rules.
- Thresholds are relative to the metered exposure. With a fixed one nothing is ever rejected in a dark room.

## Skin and hair

Class 3 in the G-buffer is free for them. A material writes `flowLayered` = 1, and `flowKind` as a parameter. `lighting.wgsl` lights class 3 like class 2 today; the place for another answer is where `direct` and `ambientDiffuse` are computed.

## Known limits

- Clear glass switches levels at once, does not cast a shadow and is not sorted.
- Decals and signs change colour and roughness, not normals. Signs are packed at 38 % of their source resolution to fit one 4096 page.
- Probe zones out of doors have a probe every 4 m: in a lane of 2 m, people and rails take light from a blend of lane and roof.
- A change further than 40 m away does not light a chunk again. After a new tower, use `--all`.
- There is no separate contact-shadow pass. The nearest cascades have 5 mm texels for the world and 6 mm for moving objects.
