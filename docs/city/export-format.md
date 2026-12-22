# World export format

Producer: `pipeline/geo/export.py`. Consumers: `src/world`, `src/sim` (collision and rods), `pipeline/bake`.
Everything is under `public/assets/world/`. All coordinates are runtime space: metres, Y up, +X east, -Z north.

## world.json

| Key | Content |
|-----|---------|
| `version` | 1 |
| `surfaces` | Names of the surface classes. A surface id in collision and rods is an index into this list. |
| `lightmap` | `pageSize` (2048), `pages`, `texelsPerMetre` at density 1 |
| `spawn`, `sliceSpawn` | `pos` (feet), `yaw` in degrees, runtime convention (0 looks north, positive turns left) |
| `landingSites` | `id`, `pos` |
| `probeZones` | `id`, `kind` (`exterior` or `interior`), `bounds` for interiors |
| `chunks[]` | `id`, `kind` (`building`, `ground`, `infra`, `interior`, `backdrop`), `bounds` [min, max], `lods[]`, `collision`, `lightmap` |
| `chunks[].lods[]` | `file`, `lod`, `tris`, `maxDistance` in metres from the camera to the bounds; `null` means no limit |
| `chunks[].lightmap` | `page`, `rect` [x, y, w, h] in texels. All LODs of a chunk use the same charts. |
| `props` | Name -> `lods[]` as above, optional `collision` |
| `instances[]` | `prop`, `chunk`, `pos`, `yaw` (radians, about +Y), `tilt` [pitch, roll] in radians, `scale`, `rand` 0-1 |

A chunk is one building, one piece of ground or one viaduct section, never a grid cell, so an LOD switch cannot open a crack inside a building.

Instance matrix: `T(pos) * Ry(yaw) * Rz(-roll) * Rx(pitch) * scale`. Roll is about +Y north in the pipeline, which is -Z here.

## GLB

One node, one mesh, one primitive. `EXT_meshopt_compression` without filters, and `KHR_mesh_quantization`.

| Attribute | Type | Meaning |
|-----------|------|---------|
| `POSITION` | f32 x3 | on a 1/4096 m grid |
| `NORMAL` | i16 x3 normalised | large faces flat, chamfers blend |
| `TEXCOORD_0` | f32 x2 | metres along the surface. V runs along the grain of timber and brushed metal. |
| `TEXCOORD_1` | u16 x2 normalised | lightmap page UV. **Exactly (0, 0) means no lightmap: light it from the probe volume.** Used for thin members, glass and all props. |
| `_MAT` | u8, stride 4 | material id |
| `COLOR_0` | u8 x4 normalised | r edge wear (0 none, 1 exposed arris); g dirt: splash, drips, corners; b per-element random; a ambient occlusion within 2.5 m |

## Collision: `collision/<chunk>.bin`

Little endian. `"FCOL"`, u32 version (1), u32 vertex count V, u32 triangle count T, then V x 3 f32 positions, T x 3 u32 indices, T u8 surface ids.
Triangles are one-sided and face outward. Railings with infill and thin panels are two-sided.

## rods.json

`[{a, b, radius, surface, chunk}]`. Straight members a hand can close around, up to 0.12 m radius and at least 0.15 m long. The same members are also in the collision mesh.
