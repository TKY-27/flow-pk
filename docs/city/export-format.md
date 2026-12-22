# World export format

Producer: `pipeline/geo/export.py`. Consumers: `src/world`, `src/sim` (collision and rods), `pipeline/bake`.
Everything is under `public/assets/world/`. All coordinates are runtime space: metres, Y up, +X east, -Z north.

## world.json

| Key | Content |
|-----|---------|
| `version` | 1 |
| `lightmaps` | `lm0`, `lm1`, ... -> `size` in texels |
| `probeVolumes`, `reflectionProbes`, `reviewArea` | As in `src/render/world.ts`. The bake reads the first two; random review viewpoints use the third. List only rooms, lanes and other places that need their own: the bake adds outdoor zones and one reflection per block. Any order, up to 1,000 zones and 300 reflections. |
| `spawn`, `sliceSpawn` | `pos` (feet), `yaw` in degrees, runtime convention (0 looks north, positive turns left) |
| `landingSites` | `id`, `pos` |
| `chunks[]` | `id`, `kind` (`building`, `ground`, `infra`, `interior`, `backdrop`), `min`, `max`, `lods[]`, `collision`, `lightmap` (name), `lightmapRect` [x, y, w, h] in texels |
| `chunks[].lods[]` | `file`, `tris`, `distance` in metres at which this level takes over. All levels of a chunk use the same lightmap charts. |
| `decals[]` | As in `src/render/world.ts`: `name`, `pos` (centre), `normal`, `up`, `size`, `opacity`, `flip`. Placed by cause in `pipeline/city/marks.py`. |
| `places` | Name -> `{pos, yaw}` for cameras and the start: `annex_drawer`, `annex_stair_foot`, `annex_landing`, `annex_roof_door`, `boiler_flue`. |
| `doors[]` | `{kind: street, roof or room, pos, yaw, width, height}`. Doors that move also have `prop` (leaf along +X from its hinge) and `hinge`; their opening is empty in mesh and collision. |
| `layout` | `lines[]` `{a, b}`: washing lines. `panes[]` `{centre, normal, half}`: clear glass a body can break. Panes are not in the static collision, so the game adds a collider for each. |
| `signs[]` | Same layout, names from `build/textures/signs`. The renderer draws them. |
| `props` | Name -> `lods[]` as above, optional `collision` |
| `instances[]` | `prop`, `chunk`, `pos`, `yaw` (radians, about +Y), `tilt` [pitch, roll] in radians, `scale`, `rand` 0-1 |

Optional in `instances[]`: `tint` [r, g, b], a factor of 0 to 2 on the base colour. Every copy with a `rand` also varies by 5 % in brightness and a little in dirt.

A chunk is one building, one piece of ground or one viaduct section, never a grid cell, so an LOD switch cannot open a crack inside a building.

## Limits (renderer, 2026-12-22)

Props are instanced on the GPU: a mesh is stored once, a copy costs 96 bytes.

| What | Limit | Why |
|------|-------|-----|
| Prop instances | plan for 60,000, tested. 100,000 should work but is not tested. | 0.35 ms of culling at 60,000 |
| Levels of all chunks and props together | 65,536 | 16 bits in a cluster |
| Stored triangles, all levels of chunks and props | 60 bytes each on the GPU | the game streams, so only what is near counts |
| One file | one node, one mesh, one primitive. The load stops otherwise. | |
| Triangles of one chunk at LOD0 | 80,000. Split larger buildings where a joint would be. | one chunk is one upload, one LOD decision |
| Extent of one chunk | 1,000 m at 1/2048 m, 32 km at 1/64 m | positions have 21 bits per axis |
| Texture coordinates of one level | 128 m of range at 2 mm. Longer surfaces lose precision, so restart the coordinate at a joint. | 16 bits |
| Lightmap region of one chunk | 2,048 x 2,048 texels. Page numbers and rects may change with every export; the light stays valid while the chunk and everything within 40 m stay the same. | light is stored per chunk |
| Lightmap in total | about 50 s of baking and 0.6 MB per million texels at full quality. Plan 4 texels per metre for the district: 26 pages, 60 MB, 1.5 h (calculated). | delivery budget |
| One view, after LOD and frustum | 262,144 clusters and 5 M triangles. More is left out, with a warning in the console. | fixed buffers |

Rules for props:

- **Last level of 128 triangles or fewer.** A cluster holds up to 128 triangles of one kind (opaque, coated, clear), and a copy costs at least one cluster per kind. Several hundred copies of a prop are in view at once.
- **Put the origin at the foot, in the middle.** A copy dissolves away at 500 times its radius, measured from the origin to the farthest vertex: a 0.3 m pot at 150 m, a 2 m tank at 1,000 m.
- `scale` is uniform and does not move the LOD distances. Stay between 0.5 and 2.
- A material with `glass_facade` keeps its colour channels: `rand` does not change it.

Instance matrix: `T(pos) * Ry(yaw) * Rz(-roll) * Rx(pitch) * scale`. Roll is about +Y north in the pipeline, which is -Z here.

## GLB

One node, one mesh, one primitive. `EXT_meshopt_compression` without filters, and `KHR_mesh_quantization`.

| Attribute | Type | Meaning |
|-----------|------|---------|
| `POSITION` | f32 x3 | on a grid of 1/2048 m, 1/256 m for the district, 1/64 m for the backdrop |
| `NORMAL` | i16 x3 normalised | large faces flat, chamfers blend |
| `TEXCOORD_0` | f32 x2 | metres along the surface. V runs along the grain of timber and brushed metal. |
| `TEXCOORD_1` | u16 x2 normalised | lightmap page UV. **Exactly (0, 0) means no lightmap: light it from the probe volume.** Used for thin members, glass and all props. |
| `_MAT` | u8, stride 4 | material id |
| `COLOR_0` | u8 x4 normalised | r edge wear (0 none, 1 exposed arris); g dirt: splash, drips, corners; b per-element random; a ambient occlusion within 2.5 m. **Not for `glass_facade`, see below.** |

**Coated glass.** On `glass_facade`, `COLOR_0` is storey height / 8 m, room width / 16 m, random id, occlusion. Red 1.0 marks an opaque panel. `TEXCOORD_0.v` is 0 at the floor line behind the pane.

**Chart edges** reach 0.02 texels past the first and last texel centre, so a face one texel deep still owns a texel in a bake.

## Collision: `collision/<chunk>.bin`

Little endian. `"FCOL"`, u32 version (1), u32 vertex count V, u32 triangle count T, then V x 3 f32 positions, T x 3 u32 indices, T u8 surface ids. A surface id is a material id from `pipeline/materials.toml`.
Triangles are one-sided and face outward. Railings with infill and thin panels are two-sided.

## rods.json

`[{a, b, radius, surface, chunk}]`. Straight members a hand can close around, up to 0.12 m radius and at least 0.15 m long. The same members are also in the collision mesh.
