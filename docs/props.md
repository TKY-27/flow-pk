# Hero props

Owner: hero props lead. Code: `pipeline/props/` (models and paint), `src/props/` (loading, moving parts), `src/scenes/hero.ts` and `hero-stage.ts` (review). Data: `public/assets/hero/`. Numbers for other code: `src/props/hero.json`, written by the build.

## Use it

```ts
import { HeroLoader } from '../props/hero';
import { Gaivota } from '../props/gaivota';

const props = new HeroLoader(flow);              // one per renderer: images are shared
const can = await props.load('can');
flow.dynamic.add(can.group);
can.turn('lid', 0.5);                            // radians about the part's own axis
can.slide('lid', 1);                             // share of its travel
can.lamp('light', 2, 0xff6020);                  // lamps by name, strength 1 = a sunlit white wall
can.point('label');                              // contact points in the object's own space
can.update(app.camera);                          // detail level by distance, once per frame

const heli = await Gaivota.load(props, flow);
flow.dynamic.add(heli.group);
heli.pose(snapshot.helicopter);                  // then, every frame:
heli.update(dt, { speed: 1, load, weight: 0 });  // rotors, coning, skids
heli.door('l', 1); heli.needle('needle_altitude_100', 2.1); heli.lights(time);
```

- Metres, Y up, the front of an object looks along −Z, right is +X.
- `hero.json` lists for each object `nodes` (parent, `pivot` in the **object's** space, `axis`, `range` in radians, `slide`, `travel`, needle `scale`), `points`, `bounds`, `triangles` per level and `lod` distances.
- `HeroProp.node(name)` returns the three.js object. Nodes without a mesh are anchors: attach things to them.
- Panes, rotors and beams are drawn by `flow.clear` (`src/render/clear.ts`), a pass over the lit image. The loader registers them. Call `dispose()` when an object goes for good.
- A material writes occlusion into the G-buffer through the node property `flowShut`, so rooms are dark inside.

## Gaivota

Light twin on skids, fictional, in the livery of the civil rescue service of Alvar. Origin between the skids at their soles, below the mast. This is what `src/game/helicopter.ts` flies.

| | Value |
|---|---|
| Length, rotors turning | 12.4 m; body 9.7 m |
| Main rotor | radius 5.1 m, 4 blades, 40.1 rad/s, hub at (0, 3.12, 0), mast 3.5° forward. Blade tips pass 2.8 m above the skids in front |
| Tail rotor | radius 0.93 m, 2 blades, 232 rad/s, centre (−0.27, 2.62, 6.36), on the left. Its tips reach down to 1.69 m |
| Skids | tubes 84 mm thick at x = ±1.02, straight from z = −1.3 to 1.45, toes up to z = −1.98. Step boards at (±1.0, 0.237), z −0.52 to 0.41 |
| Cabin floor | y = 0.665, headroom 1.28 m, 1.5 m wide |
| Sliding doors, both sides | opening z −1.045 to 0.47, y 0.69 to 1.85. They run aft 1.36 m |

| Node | Moves | Use |
|------|-------|-----|
| `door_slide_l`, `door_slide_r` | `Gaivota.door(side, 0..1)`: out 75 mm, then aft | |
| `door_crew_l`, `door_crew_r` | `crewDoor(side, 0..1)`, hinged in front | |
| `rotor`, `blade_0..3`, `tail_rotor` | `update()` | Above walking speed the blades give way to a disc that shows what the shutter would see |
| `skid_l`, `skid_r` | `weight` in `update()` | Hang inwards in flight, spread under load |
| `cyclic`, `collective`, `pedal_left_r`, `pedal_right_r` and `_l` | `turn(name, angle)`; the cyclic also rolls about `axis2` | |
| `needle_*`, `horizon`, `compass` | `needle(name, value)` in printed units, or `instruments()` | |
| `wiper_l`, `wiper_r` | `turn` | |
| `belt_pilot`, `belt_left`, `belt_runner`, `belt_rear` | visible or not | They lie open on the seats. Hide the one under somebody |
| `headset_runner`, `headset_left` | free objects | The first hangs over the runner's seat |

Anchors: `seat_pilot`, `seat_runner` (hip point on the cushion), `eye_pilot`, `eye_runner`, `grip` and `grip_l` (middle of the yellow grab handle on the door post, tube 29 mm thick, vertical), `crew` (floor beside the door for a kneeling helper). Contact points for hands and feet are under `points`.

Lamps: `beacon`, `strobe`, `nav_l`, `nav_r`, `landing`, `dome`, `map`, and legends `warn_*`.

## Handgun, `pistol`

Service pistol, model 09. The origin is the middle of the closed hand on the grip. The bore runs along −Z, 46 mm above it.

| Node | Moves |
|---|---|
| `slide` | `slide('slide', 0..1)`, 46 mm back. The sights ride on it |
| `barrel` | tips down 2° and moves 3.5 mm when the slide opens |
| `trigger` | `turn` 0 to 0.30 rad |
| `hammer` | `turn` 0 (down) to −0.95 (cocked) |
| `slide_stop`, `safety`, `magazine_catch` | small levers |
| `magazine` | `slide` 0..1, 130 mm out along the grip. Children `round_top`, `round_second`: hide them as it empties |
| `round_chambered` | visible or not |

Points for fingers and effects: `palm`, `web`, `middle_finger`, `little_finger`, `trigger_finger` (on the trigger), `finger_rest` (straight along the frame), `thumb_right`, `thumb_left`, `support_palm`, `support_index`, `muzzle`, `port`, `eject_direction`, `sight_rear`, `sight_front`, `magazine_floor`. `grip_axis` points up the grip. Aim by putting the eye on the line through `sight_rear` and `sight_front`, 0.35 to 0.6 m behind.

`case` is a fired case of its own. `holster` is the duty holster with a paddle; the gun sits at its node `gun`, `hood` turns away in front. In a pocket use the pistol at level 2.

## Film can, `can`

96 mm across, 24 mm high. `lid` turns about its axis and lifts 30 mm with `slide('lid', 1)`. `film` lifts out by 50 mm with `slide('film', 1)`; it is a spool with a wound 16 mm roll. The label is on the lid, the point `label` is its middle. The lines run along +X when the lid is at 0.

## The runner's radio, `radio`

The front looks along −Z. `key` sinks 2 mm with `slide('key', 1)`, on the left flank under the right thumb of somebody who holds it with the left hand, or the reverse. Lamp `light`. `knob_volume`, `knob_channel` turn. `cord` is the wrist cord. Points `key`, `palm`, `lamp`, `speaker`, `aerial_tip`.

## Directorate

| Object | Nodes and lamps | Notes |
|---|---|---|
| `kestrel` | `rotor_*`, `prop_*`, `gimbal_yaw`, `gimbal_pitch`, `drum`, `hook`. Lamps `nose_*`, `tail_*`, `laser` | Use the class `Kestrel` in `src/props/kestrel.ts`: `update(snapshot, dt)` does propellers, camera, lamps, cable and hook |
| `foam` | `soft`, `chunk_0..14`, `crumb_0..3` | Class `Foam` in `src/props/foam.ts`: `update(snapshot)`. Unit radius, scaled by `radius` |
| `rifle` | `bolt` (turn, then slide), `trigger`, `magazine`, `stock` folds, `bipod_r`, `bipod_l` fold forward, `sling`. Lamp `laser` | Points `muzzle`, `scope_eye`, `scope_front` (place of the glint), `laser` (start of the beam), `palm`, `support`, `butt`, `foot_*` |
| `launcher` | `barrel` tips open, `latch`, `round_0`, `round_1` | Points `muzzle`, `palm`, `support`, `butt` |
| `canister` | one body | 60 mm, tip along −Z |
| `baton` | `tube_2`, `tube_3`: `slide` 1 is closed | |
| `cuffs` | `bow_r`, `bow_l` | |
| `bodyradio` | `key`, `lead`. Lamp `light` | camera eye on top |
| `van` | `door_side` (slide and out), `door_rear_r`, `door_rear_l`. Lamps `blue_l`, `blue_r`, `head_*`, `tail_*` | benches inside |

## Story

| Object | Nodes and lamps | Notes |
|---|---|---|
| `coach` | `door_front`, `door_middle` (slide, and out by `out`), `steering`. Lamps `cabin`, `head_*`, `tail_*`, `brake_*`, `sign` | 12 m, 49 seats, complete inside. Doors on the right side. Points `driver_eye`, `driver_seat`, `wheel_left`, `wheel_right` |
| `coach_far` | none | closed body, one mesh, no panes, doors open. Make a `THREE.InstancedMesh` of its geometry and material for the queue |
| `cabinet` | `drawer`: `slide` 0..1 is 560 mm. Origin at the closed position | rows of cans inside with one gap, point `gap` |
| `phone` | Lamp `screen` | SEM SERVIÇO, cracked in a corner |
| `terminal` | Lamps `screen`, `ready` | SEM LIGAÇÃO, paper hanging out |
| `cafe` | `chair`, `saucer`, `cup`, `spoon` | table 728 mm high, a glass of water, the bill |
| `orange` | `peel` | half peeled, two segments gone |
| `column` | none | 5.2 m, four horns, points `horn_0..3` for the voice |
| `grille` | Lamp `light` | the speaker beside a stair door |

## Build

```sh
cd pipeline
uv run python -m props.build                  # everything
uv run python -m props.build gaivota --fast   # one object, half resolution, for shape work
uv run python -m props.build pistol --maps    # PNG copies of the images in build/hero/maps
uv run python -m props.build van --mesh       # geometry only, keeps the images: 1 to 40 s. Shapes and atlases must be unchanged
uv run python -m pytest -q props/tests        # meshing, charts, packing, tangent frame
node ../tools/shot.mjs --scene hero --param only=gaivota --views gaivota-seat,gaivota-quarter
```

Scene parameters: `only=can,pistol`, `roof=1` (vehicles on the roof: their street lies outside the block's light probes and looks washed out), `rotor=0..1`, `up=METRES`, `door=0..1`, `door_r`, `crew=0..1`, `yaw=DEGREES`, `optics=plain`, `debug=normal|albedo|occlusion|roughness`.

### How an object is made

| File in `pipeline/props/kit/` | Does |
|---|---|
| `sdf.py` | Shapes as signed distances in millimetres. Every primitive has an edge radius. Unions can have fillets, cuts can have rounded lips. `surface()` meshes one |
| `mesh.py` | `solid()` turns a shape into a part: mesh, simplify to an error in mm, charts. `patch()` cuts a panel with a real edge out of any curved surface, `sheet()` a pane. `pipe`, `ribbon`, `turned`, `loft`, `plate` for the rest. `Model` holds nodes, parts and stamps |
| `atlas.py` | Splits and packs all charts (own MaxRects packer: charts cannot overlap, and the same input gives the same place), then paints texel by texel. Each texel knows its place on the object, its exact normal from the shape, occlusion from rays, and how exposed its edge is |
| `paint.py` | Surfaces (enamel over primer over metal, phosphated steel, moulded nylon, cloth, leather, rubber ...) and marks (wear, grime, dust, scratches, labels, screws, rivets) |
| `glb.py` | One vertex buffer per node; detail levels are index ranges over it |

Rules that keep it looking real:

- Edges come from the shape, never from the paint. Give a radius in millimetres that the real process leaves.
- Every panel gap is a gap. `patch` turns the edge over and runs it inwards.
- Wear follows `edge` and `ao`, dust follows the normal, dirt follows corners. Nothing is speckled evenly.
- `Stamp` lays pictures on by projection. `parts=[...]` limits them to named parts.
- Put new labels in Alvarese first, English small.
- `mesh.coarse[0]` at the top of an object scales every shape error. Turn it up before you cut detail: the image carries the true normals.
- Large flat shells need `span`, or slivers metres long ruin the packing.
- A material name that starts with `glass` makes a see-through pane drawn by `flow.clear`. A name with `#lamp` makes a lamp.
- Moving parts are painted where they rest. `Part.pose` moves one for the occlusion pass, as for the open drawer.
- Build times on a busy M5: small objects 10 to 90 s, helicopter 5 to 9 min, coach 4 to 10 min.

## State, best first

Judged on 2026-12-22 and 23 in `?scene=hero` on the baked roof, at 1280x720, from the named views and for the helicopter from six random ones. Frames are in `docs/evidence/props/`. Photographs for comparison are in `reference/media/props/` (local): `heli/002` for the cabin, `heli/003`, `051` and `052` for the rotor, `pistol/001` and `003`, `radio/005` and `006`, `gear/006` for the cuffs.

| Verdict | Objects | What still gives them away |
|---|---|---|
| Holds beside photographs at every distance the script uses | film can, archive cabinet, handgun, radio, card reader, orange, phone, cuffs | Engraving on the pistol is soft below 15 cm. The radio's corners could be more worn. The steel of the can shows no fingerprints |
| Holds, with a weak spot | helicopter outside, helicopter cabin, Kestrel, rifle, launcher, café | Cabin: greys are close to each other and the lining looks a little mottled, like plaster. Outside: no blade shadows while the rotor turns. Kestrel: propeller blades are plain |
| Good from the distance they are made for | van, coach, coach_far, column, foam, holster, baton | Vehicle fronts are simple and their paint has no reflective depth. Coach texels are 5.5 mm, so nothing closer than 3 m. Foam: broken faces are too smooth within 1 m |

Never checked: the helicopter over a full landing in motion, instruments with a pilot in the seat, hands on any grip, frame time with all panes in view.

## Discarded approaches

- **xatlas** for charts and packing. It shredded simplified shapes into a thousand charts, merged charts that share a texture coordinate, and left slivers lying across others as black lines.
- **Blade shadows while the rotor turns.** Sharp shadows that jump 38 degrees a frame leave a star of lines in the temporal filter. A soft sector drawn into the shadow map would be right; nobody has built it.
- **Rays that start 0.02 mm above the surface.** Flats hit themselves and turned black. The start now follows the size of a texel.
- **Occlusion for the drawer in its closed place.** It came out black inside.
- **Mirror-like blades.** With a glossy Fresnel term the flat-seen rotor took the colour of the sky and vanished.
