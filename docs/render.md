# Renderer

Owner: render lead. Code: `src/render/`, `pipeline/bake/`, `src/scenes/render-block.ts`, `tools/perf.mjs`.

## Use it

```ts
import { FlowRenderer, QUALITY } from '../render/renderer';

const flow = await FlowRenderer.create(app, QUALITY.high);   // in AppScene.init
await flow.loadWorld('/assets/world', (done, total) => {});  // folder with world.json and light.json
flow.dynamic.add(mesh);                                      // any three.js mesh
flow.effects.spawn({ kind: 'dust', pos, normal, strength: 1 });
flow.time = simTime;                                         // water and wind follow slow motion
flow.render(app.camera, dt);                                 // in AppScene.render, once per frame
flow.resetHistory();                                         // after a teleport or a hard cut
```

- **Moving objects.** Add `MeshStandard`, `MeshPhysical` or node materials to `flow.dynamic`. Skinning, instancing and morphs work. Base colour, normal, roughness, metalness and emissive are used. three.js lights are ignored: sun, probe light, shadows and reflections come from the renderer. Everything in the scene casts a shadow within 42 m. Transparent three.js materials are not supported; ask for a forward pass.
- **See-through parts of moving objects.** `flow.clear.add(mesh, 'pane' | 'rotor' | 'beam', params)` draws a mesh over the lit image (`clear.ts`, `wgsl/clear.wgsl`): scratched acrylic, a rotor as the shutter sees it, a laser beam. `HeroLoader` does it for hero props. Not in the depth buffer, not in shadows.
- **Baked occlusion on moving objects.** A node material may assign `property('float', 'flowShut')`, 0 open to 1 closed.
- **Camera.** `camera.fov` is the vertical field of view through the centre of the lens. The renderer builds its own projection (reversed infinite depth, jitter, lens), so changing `near` or `far` does nothing. The near plane is 4 cm.
- **Optics.** `flow.optics` holds distortion, shutter, glare, noise, sharpening, vignette, fringe, exposure bias and auto exposure. Each can be set to 0 alone. `ACTION_CAMERA` is the default and `PLAIN_CAMERA` switches everything off.
- **Quality.** `QUALITY.low | medium | high | ultra`. With `minScale < scale` the renderer lowers the internal resolution when GPU frames run over 14.8 ms and raises it again below 11.5 ms.
- **Effects.** `dust`, `chips`, `sparks`, `foam`, `smoke`. `color` takes the linear colour of the material that was hit.
- **Units of light.** A white Lambertian surface that faces the sun has radiance 1. Use this for emissive values.

## Frame

1. Static shadow cascades, only when the camera has left the inner region of one. At most one per frame.
2. Cull clusters against last frame's depth pyramid, draw the survivors into the G-buffer.
3. Build the pyramid, retest what was rejected, draw the rest, then decals.
4. three.js draws moving objects into the same G-buffer and into two small shadow maps.
5. Ambient occlusion (half resolution), reflections, lighting, sky, sea, aerial perspective.
6. Clear glass and particles over the lit image.
7. Temporal resolve to output resolution and through the lens, exposure, motion blur, glare, tone curve.

G-buffer: albedo or F0 as a square root plus metalness; octahedral normal, roughness, class; irradiance or emission; baked sun, micro occlusion, relief sun; motion of moving objects.

| File | Holds |
|------|-------|
| `renderer.ts` | frame graph, targets, quality, optics |
| `world.ts`, `wgsl/cull.wgsl` | pools, clusters, visibility |
| `wgsl/world.wgsl` | uber-material, weathering, relief, curtain-wall glass with rooms, decals |
| `wgsl/lighting.wgsl`, `wgsl/shadow.wgsl` | sun, soft shadows, sky, sea |
| `wgsl/reflect.wgsl`, `wgsl/probes.wgsl` | screen-space rays, box-projected probes |
| `wgsl/ao.wgsl` | occlusion that skips what the bake already holds |
| `wgsl/temporal.wgsl` | anti-aliasing, upscaling, lens |
| `wgsl/camera.wgsl` | exposure, motion blur, glare, tone curve, sharpening, noise |
| `wgsl/forward.wgsl`, `effects.ts` | clear glass, particles |
| `dynamic.ts` | bridge to three.js |
| `textures.ts`, `wgsl/compress.wgsl` | loading, mips, BC compression |

## Bake

`pipeline/bake/world.sh [draft]` bakes the city: about 15 minutes in three turns at the GPU queue. `pipeline/bake/run.sh [draft]` rebuilds the test block and its light. For another world folder:

```
uv run --project pipeline python pipeline/bake/atmosphere.py        # only when world.toml changes
uv run --project pipeline python pipeline/bake/pack_textures.py     # when build/textures changes
tools/gpu-lock.sh blender -b --factory-startup --python-exit-code 1 -P pipeline/bake/bake.py -- <world dir> <raw dir> [draft] [--only lightmaps,probes,reflections] [--pages lm0,lm1]
uv run --project pipeline python pipeline/bake/finish.py <world dir> <raw dir>
```

What a chunk needs, beyond the contract in ARCHITECTURE.md:

- **Lightmap charts.** Put chart edges 0.02 texels outside texel centres, never exactly on them, and leave at least 2 texels between charts. A row that lies exactly on an edge is not rasterised, and a two-texel chart then has no light of its own and borrows it from a neighbour (glowing window sills). The test block uses 12 texels per metre close to the player and 0.6 for the backdrop.
- **No lightmap.** A vertex with `TEXCOORD_1` exactly (0, 0) is lit by the probe volume. Use it for pipes, rails, cables and other thin parts.
- **Triangle order.** Runs of 128 triangles in the index buffer become clusters. Sort by facing inside small cells (`meshkit.coherent`), or culling loses most of its value.
- **Coated glass** (`glass_facade`): `TEXCOORD_0.v` is 0 at a floor line. `COLOR_0` means storey height / 8 m, room width / 16 m, random id, occlusion. Red 1.0 marks an opaque panel between floors. Panes are assumed 1.5 m wide.
- **Reflection probes** in `world.json` run from the smallest box to the largest. At most 16.
- **Decals and signs** in `world.json`, keys `decals` and `signs`: name from `build/textures/decals` or `build/textures/signs`, centre, normal, up, optional size, opacity, flip. Stains fade out at 22 times their size, signs at 110 times.
- **Leaf cards**: `cards` in `world.json`, or `cards` inside a prop in prop space, which every instance then repeats. Name from `build/textures/foliage`; `pos` is where the stem starts, `up` the way it grows. Two-sided, alpha-tested, lit by the probe volume with light passing through. They cast shadows within 70 m. Beyond 45 m fewer, larger cards are drawn. The bake does not see them. Each instance costs 64 bytes per card.
- **Props**: `props` and `instances` as in `docs/city/export-format.md`. Each instance becomes a copy in the vertex pool at load, so an instance costs memory like a chunk. Chunks of kind `water` are skipped, because the lighting pass draws the sea.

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

## Known limits

- At most 8 probe volumes per world. A smaller box wins inside a larger one and blends over 0.7 m outside its edge, so put the boundary of an interior volume on the inner face of its walls.
- All lightmaps share one size. All chunks load at start; there is no streaming yet.
- Prop instances are copied into the pools: plan for at most 12,000, and count their triangles. The load stops at 65,536 chunk and prop levels.
- LODs of opaque chunks and props dissolve over 7 % of their switch distance on either side. Coated glass, clear glass and shadows switch at once.
- Decals and signs change colour and roughness, not normals. Signs are packed at 38 % of their source resolution to fit one 4096 page.
- Clear glass does not cast a shadow and is not sorted.
- There is no separate contact-shadow pass. The nearest cascades have 5 mm texels for the world and 6 mm for moving objects, which gives the contact line under feet and rails directly.
