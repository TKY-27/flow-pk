# Technical architecture

Contracts between subsystems. The owner of a contract may change it in one commit that also updates every consumer and this file.

## Conventions

- Units are metres, seconds, kilograms, radians. Runtime space is right-handed, **Y up, +X east, −Z north**. Pipeline (Python, Blender) space is **Z up, +X east, +Y north**. Convert only at export: `(x, y, z)_py → (x, z, −y)_rt`.
- World origin is the south-west corner of the playable district at mean sea level.
- Sun direction, colour and intensity, sky parameters and exposure come from one file, `pipeline/world.toml`. The bake and the runtime both read it. Nothing else defines them.
- Colour is linear Rec.709 in shaders. Albedo of painted white surfaces is 0.62-0.80, never higher.
- Everything random takes an explicit seed.

## Source layout and ownership

| Path | Role | May import |
|------|------|-----------|
| `src/core/` | loop, clock, RNG, settings, input devices, asset loading, automation API | nothing above it |
| `src/sim/` | deterministic gameplay: player controller, traversal queries, pursuers, combat, objectives, scoring. No DOM, no rendering. Runs in Node. | core |
| `src/render/` | renderer, uber-material, sky, sun shadows, probes, post, camera optics, effects | core |
| `src/world/` | chunk loading, collision loading, props, navigation data | core, render |
| `src/props/` | hero objects from `pipeline/props`: loading, detail levels, rotors, doors, needles, foam stages | render, sim types |
| `src/character/` | rigs, procedural animation, IK, first-person body, ragdoll presentation | core, render, sim types |
| `src/audio/` | mixer, spatialisation, acoustics, foley, music | core, sim types |
| `src/ui/` | menus, HUD, minimap, subtitles, localisation | core, sim types |
| `src/cinema/` | intro, turn, extraction, tutorials, dialogue timing | all presentation |
| `src/game/` | composition: state machine, difficulty, director wiring | all |
| `pipeline/geo/` | mesh kernel: bevels, UVs, lightmap charts, LODs, GLB export | numpy |
| `pipeline/city/` | master plan, building grammar, interiors, props, collision and graph export | geo |
| `pipeline/textures/` | procedural PBR material synthesis | numpy |
| `pipeline/bake/` | Cycles lightmaps, probe volume, reflection probes | Blender |
| `pipeline/props/` | hero objects seen close up: helicopter, weapons, drone, radio, film can, vehicles | Blender, numpy |
| `pipeline/audio/` | synthesis, voice, music | numpy |
| `pipeline/characters/` | character conversion, retargeting, animation authoring | Blender |
| `tools/` | browser harness, screenshots, recordings, profiling, image comparison | playwright |

One specialist owns a path at a time. If you need a change in someone else's path, make it small, or write it in your report.

## Simulation

- `Sim.step(input)` advances exactly 1/120 s. The render loop accumulates time and interpolates the last two states. Slow motion scales accumulated time, never the step.
- Presentation reads snapshots and an event queue. It never writes to the simulation.
- `src/sim/contract.ts` holds the snapshot types. The player snapshot carries position, velocity, orientation, movement mode with phase, and explicit body contacts (each hand and foot: active, position, normal, weight, surface id), so animation, camera, audio and haptics all follow the same physical truth.

## Static world data

Produced by `pipeline/`, consumed by `src/world` and by the bake. The exact file format is in `docs/city/export-format.md`.

- `public/assets/world/world.json`: chunk list with bounds, LOD files, lightmap index, probe zones, spawn and landing sites, prop instances.
- Chunk mesh: GLB with meshopt compression. Attributes: `POSITION`, `NORMAL`, `TEXCOORD_0` in **metres** along the surface, `TEXCOORD_1` lightmap UV, `_MAT` (uint8 material id), `COLOR_0` (r cavity and edge wear, g dirt and streaks, b per-element random, a baked vertex AO). One primitive per chunk and LOD.
- Collision is separate geometry: `collision/<chunk>.bin` with positions, indices and a surface id (the material id) per triangle. It carries real ledges, rails, sills and pipes, and drops anything a body cannot touch. Thin round members are also exported as analytic segments in `rods.json` (`a`, `b`, `radius`, `surface`), derived from the geometry by the exporter.
- Materials are listed in `pipeline/materials.toml`: id, name, physical tile size, surface class (sound, friction, dust), shading flags. Optional keys: `detail` (close-range layer), `relief`, `pattern`, `tint`. Their meaning and the texture folder layout are in `docs/materials.md`.
- Lightmaps store indirect plus sky irradiance in HDR. Sun visibility is a separate channel, used beyond the shadow cascades. The sun itself is evaluated at runtime. `light.json` next to `world.json` holds the encodings. A vertex with `TEXCOORD_1` exactly (0, 0) has no lightmap and takes the probe volume. For `glass_facade`, `COLOR_0` carries storey height, room width and element id. Details: `docs/render.md`.

## Rendering budget (M5, High, 1080p output)

16.6 ms total. Targets: shadows 2.0, opaque 5.5, characters 1.0, ambient occlusion and screen-space GI 1.8, reflections 1.8, temporal upscale 1.0, camera optics and grade 1.0, headroom 2.5. Triangles in view under 3 M, draw calls under 400.

## Delivery

- Cloudflare Workers static assets. Single file limit is 25 MiB, so split anything larger. Hashed file names, immutable cache headers.
- Budget: 60 MB to first playable frame, 220 MB in total, streamed.

## Harness

`pnpm dev --port <yours>` serves the game. `?auto=1` exposes `window.__flow` (see `src/core/automation.ts`). `tools/` drives it in headless Chrome with real WebGPU. Add automation hooks instead of writing one-off scripts.
