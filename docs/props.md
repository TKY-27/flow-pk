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

## Build

```sh
cd pipeline
uv run python -m props.build                  # everything
uv run python -m props.build gaivota --fast   # one object, half resolution, for shape work
uv run python -m props.build pistol --maps    # PNG copies of the images in build/hero/maps
node ../tools/shot.mjs --scene hero --param only=gaivota --views gaivota-seat,gaivota-quarter
```

Scene parameters: `only=can,pistol`, `rotor=0..1`, `up=METRES`, `door=0..1`, `door_r`, `crew=0..1`, `yaw=DEGREES`, `optics=plain`, `debug=normal|albedo|occlusion|roughness`.

### How an object is made

| File in `pipeline/props/kit/` | Does |
|---|---|
| `sdf.py` | Shapes as signed distances in millimetres. Every primitive has an edge radius. Unions can have fillets, cuts can have rounded lips. `surface()` meshes one |
| `mesh.py` | `solid()` turns a shape into a part: mesh, simplify to an error in mm, charts. `patch()` cuts a panel with a real edge out of any curved surface, `sheet()` a pane. `pipe`, `ribbon`, `turned`, `loft`, `plate` for the rest. `Model` holds nodes, parts and stamps |
| `atlas.py` | Packs all charts, then paints texel by texel. Each texel knows its place on the object, its exact normal from the shape, occlusion from rays, and how exposed its edge is |
| `paint.py` | Surfaces (enamel over primer over metal, phosphated steel, moulded nylon, cloth, leather, rubber ...) and marks (wear, grime, dust, scratches, labels, screws, rivets) |
| `glb.py` | One vertex buffer per node; detail levels are index ranges over it |

Rules that keep it looking real:

- Edges come from the shape, never from the paint. Give a radius in millimetres that the real process leaves.
- Every panel gap is a gap. `patch` turns the edge over and runs it inwards.
- Wear follows `edge` and `ao`, dust follows the normal, dirt follows corners. Nothing is speckled evenly.
- `Stamp` lays pictures on by projection. `parts=[...]` limits them to named parts.
- Put new labels in Alvarese first, English small.
