# Movement

Owner: movement lead. Code: `src/sim/`. Contract: `src/sim/contract.ts`. Numbers: `src/sim/tuning.ts`, built to `docs/reference/motion-standard.md`.

## Using the simulation

```ts
const world = new CollisionWorld();
world.addChunk('gym', mesh, rods);            // any triangles, two-sided, one surface id per triangle
const player = new Player(world, { at: { x, y, z }, yaw, seed, assist: ASSIST.light, head: HEAD.comfortable });
player.step(input);                           // exactly 1/120 s
const snapshot = player.snapshot();           // plain data, safe to keep
const events = player.drain();                // everything since the last call
```

Keep the last two snapshots and call `interpolate(a, b, alpha)` for display. Scale accumulated time for slow motion; never the step.

### What each consumer should read

| Consumer | Fields |
|----------|--------|
| Animation, IK | `verb` + `phase` pick the pose; `contacts` say where hands and feet are. `eta >= 0` means the limb is on its way to `point`; start reaching. While `active && !sliding` the point does not move, so pin the limb to it. `com`, `torsoPitch`, `torsoRoll`, `stature`, `yaw` place the trunk. `eye` is where the eyes are. |
| Camera | `head.position` and the view angles plus `head.yaw/pitch/roll`. The profile is already applied. `eye` is the unscaled position. |
| Audio | `footfall` (foot, surface, `force` in body weights, speed, kind), `hand`, `landing`, `scrape` (repeats about every 50 ms while it lasts), `near-miss`, `bump`; `exertion` for breath, `cadence` for its rhythm. |
| Pursuit, AI | `com`, `velocity`, `mode`, `altitude`, `surface`. The world's `raycast` and `clear` give line of sight. |
| Interface, tutorials | `offer` (what a jump press would do), `technique` (verb, quality, take-off error), `condition`. |

`phase` on the feet is the stride phase of the motion standard: 0 is the middle of the left stance, 0.5 the middle of the right one. For all other verbs it is progress from 0 to 1.

`position` is the point under the soles for shadows and AI. Never place a foot with it; use the contacts.
