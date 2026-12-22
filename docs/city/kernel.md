# Mesh kernel

`pipeline/geo/` turns construction calls into production geometry. One call writes LOD0 to LOD2, collision, rods and lightmap charts together, so they always agree.

| File | Content |
|------|---------|
| `mesh.py` | `Builder`: transform stack, charts, instances, stains, the two sinks `put` (picture) and `hit` (collision) |
| `shapes.py` | boxes, beams, profile sweeps, tubes, lathes, floors, slabs, walls with openings, stairs, railings, pipes, ducts, trays, ladders |
| `weather.py` | occlusion, splash, drip and stain masks from ray casts (Embree) |
| `export.py` | chart packing, meshopt GLB, collision and index files. Format: [export-format.md](export-format.md) |
| `check.py` | invariants used by the tests |

## Rules

- **Normals.** Large faces keep a flat normal. Edges shorter than `flat` (2 cm by default) are chamfers and blend between their neighbours. Winding follows the normals, so callers never set it.
- **Outside is right of travel.** Walls, sweeps and railings run counter-clockwise around a building. Closed profiles run counter-clockwise in (right, up).
- **Texture coordinates are metres.** V follows the grain of timber and brushed metal. Each element gets a random offset.
- **Charts.** All levels of an element use the same chart. Reveals fold into the hole of their wall chart, so an opening wastes no texels and has no seam at the arris.
- **Too thin for a chart.** Members under 18 cm, all props and all glass have no chart and take light from the probe volume.
- **LODs are semantic.** LOD1 drops chamfers and small parts. LOD2 keeps masses and draws windows as flush panes. Silhouette edges never move.
- **No T-junctions** where a wall, floor or slab meets itself: floors keep every boundary vertex and only subdivide inside a margin band.
- **Hidden faces.** `skip` letters name faces that touch something: `f` front, `r` right, `k` back, `l` left, `t` top, `b` bottom. They get neither triangles nor collision.
- **Far chunks.** `b.far` drops LOD0, thins balusters and louvres, and leaves out joinery.

## Masks

| Channel | Rule |
|---------|------|
| r | 1 on chamfers, 0 elsewhere |
| g | splash up to 0.7 m above a surface; streaks below projections narrower than 16 cm; nothing below wide balconies; tide marks from `b.stains`; all scaled by upkeep and age |
| b | one random value per element |
| a | occlusion within 2.5 m |

Panes of `glass_facade` use these channels for room data instead. See `docs/render.md`.

## Tests

`uv run python -m pytest geo` checks, for every primitive where it applies: watertight solids facing outward, unit normals that agree with winding, texture scale within 12 % over 97 % of the area, no lightmap overlap at 40 texels per metre, collision within 3 cm of the picture, equal silhouettes across LODs, shared charts, even risers, rods, and a round trip through the reader used by the bake.

Not tested: watertightness of whole buildings. Party walls, reveals and hidden faces are left open on purpose.
